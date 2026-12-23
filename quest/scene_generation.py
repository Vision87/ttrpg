"""Validated, source-grounded tactical scene draft generation."""

from __future__ import annotations

import re
from collections import deque
from typing import Any

from quest.map_vision import MapVisionError
from quest.map_grid import CELL_KINDS, validate_map_grid
from quest.scene_assets import NONVISUAL_KINDS


MAX_SCENE_EDGE = 32
_DIMENSIONS = re.compile(r"\b\d+(?:\.\d+)?\s*(?:(?:ft|feet|m|meters?)\s*)?(?:x|by|×)\s*\d+(?:\.\d+)?\b", re.I)
_DIMENSION_VALUES = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:(?:ft|feet|m|meters?)\s*)?(?:x|by|×)\s*(\d+(?:\.\d+)?)\b",
    re.I,
)
_SPATIAL_KINDS = frozenset({"layout", "map", "map_grid", "floorplan", "dimensions"})


def has_spatial_evidence(location: dict[str, Any]) -> bool:
    for component in location.get("components", []):
        if component.get("kind", "").casefold() in _SPATIAL_KINDS:
            return True
        for evidence in component.get("evidence", []):
            source = " ".join(
                str(evidence.get(key, ""))
                for key in ("quote", "description")
            )
            if _DIMENSIONS.search(source):
                return True
    return False


def _visual_components(location: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        component for component in location.get("components", [])
        if component.get("kind", "").casefold() not in NONVISUAL_KINDS
        and component.get("kind", "").casefold() not in _SPATIAL_KINDS
    ]


def _scene_dimensions(location: dict[str, Any]) -> tuple[int, int]:
    for component in location.get("components", []):
        sources = [
            str(component.get("description", "")),
            str(component.get("placement", "")),
        ]
        sources.extend(
            " ".join(str(item.get(key, "")) for key in ("quote", "description"))
            for item in component.get("evidence", [])
            if isinstance(item, dict)
        )
        for source in sources:
            match = _DIMENSION_VALUES.search(source)
            if match:
                width = max(3, min(MAX_SCENE_EDGE, round(float(match.group(1)))))
                height = max(3, min(MAX_SCENE_EDGE, round(float(match.group(2)))))
                return width, height
    return 8, 8


def _placement_point(
    placement: str | None, width: int, height: int, occupied: set[tuple[int, int]],
) -> tuple[int, int]:
    text = (placement or "").casefold()
    x = width // 2
    y = height // 2
    if "left" in text or "west" in text:
        x = 1
    elif "right" in text or "east" in text:
        x = width - 2
    if "north" in text or "top" in text or "back" in text:
        y = 1
    elif "south" in text or "bottom" in text or "front" in text:
        y = height - 2
    candidates = [
        (x, y),
        *((x + dx, y + dy) for radius in range(1, max(width, height))
          for dx, dy in ((radius, 0), (-radius, 0), (0, radius), (0, -radius))),
    ]
    for point in candidates:
        if 1 <= point[0] < width - 1 and 1 <= point[1] < height - 1 and point not in occupied:
            return point
    raise ValueError("Deterministic scene has no free placement tile")


def generate_deterministic_scene_draft(location: dict[str, Any]) -> dict[str, Any]:
    """Create a bounded, reviewable room draft without a model call."""
    width, height = _scene_dimensions(location)
    cells = []
    for y in range(height):
        for x in range(width):
            boundary = x in (0, width - 1) or y in (0, height - 1)
            cells.append({"x": x, "y": y, "kind": "wall" if boundary else "floor"})

    components = _visual_components(location)
    placements = []
    occupied: set[tuple[int, int]] = set()
    door_components = [
        component for component in components
        if component.get("kind", "").casefold() == "door"
    ]
    if door_components:
        door = door_components[0]
        point = (width // 2, 0)
        cells[point[1] * width + point[0]]["kind"] = "door"
        placements.append({
            "component_id": door["id"], "x": point[0], "y": point[1],
            "certainty": "inferred",
        })
        occupied.add(point)

    for component in components:
        if component in door_components:
            continue
        kind = component.get("kind", "").casefold()
        if kind == "wall":
            point = (1, 0)
            for candidate in (
                *((x, 0) for x in range(1, width - 1)),
                *((x, height - 1) for x in range(1, width - 1)),
                *((0, y) for y in range(1, height - 1)),
                *((width - 1, y) for y in range(1, height - 1)),
            ):
                if candidate not in occupied:
                    point = candidate
                    break
        else:
            point = _placement_point(component.get("placement"), width, height, occupied)
        placements.append({
            "component_id": component["id"], "x": point[0], "y": point[1],
            "certainty": "inferred",
        })
        occupied.add(point)

    geometry = validate_scene_geometry(
        {"width": width, "height": height, "cells": cells},
        {"x": 1 if width > 2 else 0, "y": 1 if height > 2 else 0},
        placements,
        location,
    )
    return {
        **geometry,
        "provenance": {"provider": "deterministic", "model": None, "fallback": True},
        "geometry_certainty": "inferred",
    }


def validate_scene_geometry(
    grid: Any, entry_anchor: Any, placements: Any, location: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(grid, dict):
        raise ValueError("Scene grid must be an object")
    width, height = grid.get("width"), grid.get("height")
    if (type(width) is not int or type(height) is not int or
        not (3 <= width <= MAX_SCENE_EDGE and 3 <= height <= MAX_SCENE_EDGE)):
        raise ValueError(f"Scene dimensions must be between 3 and {MAX_SCENE_EDGE} cells")
    raw_cells = grid.get("cells")
    if not isinstance(raw_cells, list) or len(raw_cells) != width * height:
        raise ValueError("Scene grid must provide every cell exactly once")
    cells = []
    seen = set()
    for raw in raw_cells:
        if not isinstance(raw, dict) or set(raw) - {"x", "y", "kind", "confidence"}:
            raise ValueError("Invalid scene cell")
        x, y, kind = raw.get("x"), raw.get("y"), raw.get("kind")
        if type(x) is not int or type(y) is not int or not isinstance(kind, str) or kind not in CELL_KINDS:
            raise ValueError("Invalid scene cell coordinates or kind")
        if not (0 <= x < width and 0 <= y < height) or (x, y) in seen:
            raise ValueError("Scene grid cells must have unique, in-bounds coordinates")
        seen.add((x, y))
        cells.append({"x": x, "y": y, "kind": kind, "confidence": 0.5})
    if len(seen) != width * height:
        raise ValueError("Scene grid must provide every cell exactly once")
    normalized_grid = validate_map_grid({
        "width": width, "height": height, "bounds": [0, 0, width, height],
        "cells": cells, "confidence": 0.5,
    }, width, height).to_dict()

    def coordinate(point: Any, name: str) -> tuple[int, int]:
        if (not isinstance(point, dict) or set(point) != {"x", "y"} or
            type(point["x"]) is not int or type(point["y"]) is not int or
            not (0 <= point["x"] < width and 0 <= point["y"] < height)):
            raise ValueError(f"{name} must be an in-bounds grid coordinate")
        return point["x"], point["y"]

    anchor = coordinate(entry_anchor, "Scene entry anchor")
    kinds = {(cell["x"], cell["y"]): cell["kind"] for cell in normalized_grid["cells"]}
    walkable = {point for point, kind in kinds.items() if kind in ("floor", "door")}
    if anchor not in walkable:
        raise ValueError("Scene entry anchor must be on a walkable tile")
    reachable = {anchor}
    frontier = deque([anchor])
    while frontier:
        x, y = frontier.popleft()
        for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if neighbor in walkable and neighbor not in reachable:
                reachable.add(neighbor)
                frontier.append(neighbor)
    if reachable != walkable:
        raise ValueError("All walkable scene tiles must connect to the entry anchor")

    components = _visual_components(location)
    expected = {component["id"]: component for component in components}
    if not isinstance(placements, list) or len(placements) != len(expected):
        raise ValueError("Scene placement must include every visual component exactly once")
    result = []
    placed = set()
    for item in placements:
        if (not isinstance(item, dict) or
            set(item) not in ({"component_id", "x", "y"}, {"component_id", "x", "y", "certainty"}) or
            ("certainty" in item and item["certainty"] != "inferred")):
            raise ValueError("Invalid scene component placement")
        component_id = item["component_id"]
        if not isinstance(component_id, str) or component_id not in expected or component_id in placed:
            raise ValueError("Scene placement references an unknown or duplicate component")
        point = coordinate({"x": item["x"], "y": item["y"]}, "Component placement")
        cell_kind = kinds[point]
        category = expected[component_id]["kind"].casefold()
        if category == "wall":
            valid_tile = cell_kind == "wall"
        elif category == "door":
            valid_tile = cell_kind == "door"
        else:
            valid_tile = point in walkable
        if not valid_tile:
            raise ValueError("Scene component placement is incompatible with its tile")
        placed.add(component_id)
        result.append({"component_id": component_id, "x": point[0], "y": point[1], "certainty": "inferred"})
    return {"grid": normalized_grid, "entry_anchor": {"x": anchor[0], "y": anchor[1]}, "placements": result}


def validate_generated_layout(output: dict[str, Any], location: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(output, dict) or set(output) != {"width", "height", "cells", "entry_anchor", "placements"}:
        raise ValueError("Invalid generated scene layout")
    return validate_scene_geometry(
        {"width": output["width"], "height": output["height"], "cells": output["cells"]},
        output["entry_anchor"], output["placements"], location,
    )


def generate_location_scene_draft(
    location: dict[str, Any],
    overview: dict[str, Any],
    model: Any,
) -> dict[str, Any]:
    """Generate and validate one location without traversing unrelated locations."""
    layout = overview.get("layout", {})
    location_id = location.get("id")
    space = next(
        (item for item in layout.get("spaces", []) if item.get("location_id") == location_id),
        None,
    )
    if space is None:
        raise ValueError("Selected location is missing from the 2D adventure overview")
    request = {
        **location,
        "adventure_layout": {
            "space": space,
            "connections": [
                item for item in layout.get("connections", [])
                if location_id in (item.get("from_location_id"), item.get("to_location_id"))
            ],
        },
    }
    baseline = generate_deterministic_scene_draft(location)
    first_error = None
    for attempt in range(2):
        try:
            response = model.generate_scene_layout({
                **request,
                "_scene_repair": first_error,
            })
            geometry = validate_generated_layout(response.output, location)
            return {
                **geometry,
                "provenance": {
                    "provider": response.provider, "model": response.model,
                    "repair_attempted": attempt == 1,
                },
                "geometry_certainty": "inferred",
            }
        except (MapVisionError, ValueError) as error:
            first_error = str(error) or "Scene layout validation failed"
    return {
        **baseline,
        "provenance": {
            **baseline["provenance"],
            "model_error": first_error,
            "repair_attempted": True,
        },
        "fallback_reason": first_error,
    }
