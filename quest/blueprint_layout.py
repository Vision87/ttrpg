"""Validation and fallback layout for the non-playable adventure overview."""

from __future__ import annotations

import math
from typing import Any


MAX_BLUEPRINT_EDGE = 8
MAX_BLUEPRINT_CELLS = 64
MAX_BLUEPRINT_CONNECTIONS = 128


def validate_blueprint_layout(output: Any, locations: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(output, dict) or set(output) != {"width", "height", "spaces", "connections"}:
        raise ValueError("Invalid 2D adventure blueprint layout")
    width, height = output["width"], output["height"]
    if (type(width) is not int or type(height) is not int or
        not (1 <= width <= MAX_BLUEPRINT_EDGE and 1 <= height <= MAX_BLUEPRINT_EDGE) or
        width * height > MAX_BLUEPRINT_CELLS):
        raise ValueError("2D blueprint dimensions exceed the supported limits")
    expected = {location["id"] for location in locations}
    spaces = output["spaces"]
    if not isinstance(spaces, list) or len(spaces) != len(expected):
        raise ValueError("2D blueprint must include each identified space exactly once")
    normalized_spaces = []
    seen_locations = set()
    seen_cells = set()
    for space in spaces:
        if not isinstance(space, dict) or set(space) != {"location_id", "x", "y"}:
            raise ValueError("Invalid 2D blueprint space")
        location_id, x, y = space["location_id"], space["x"], space["y"]
        if not isinstance(location_id, str) or location_id not in expected or location_id in seen_locations:
            raise ValueError("2D blueprint space has an unknown or duplicate ID")
        if (type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height)):
            raise ValueError("2D blueprint space has an invalid position")
        if (x, y) in seen_cells:
            raise ValueError("2D blueprint spaces cannot overlap")
        seen_locations.add(location_id)
        seen_cells.add((x, y))
        normalized_spaces.append({
            "location_id": location_id, "x": x, "y": y, "certainty": "inferred",
        })
    if seen_locations != expected:
        raise ValueError("2D blueprint must include each identified space exactly once")

    raw_connections = output["connections"]
    if not isinstance(raw_connections, list) or len(raw_connections) > MAX_BLUEPRINT_CONNECTIONS:
        raise ValueError("Invalid 2D blueprint connections")
    connections = []
    seen_connections = set()
    for connection in raw_connections:
        if not isinstance(connection, dict) or set(connection) != {"from_location_id", "to_location_id"}:
            raise ValueError("Invalid 2D blueprint connection")
        start, end = connection["from_location_id"], connection["to_location_id"]
        if not isinstance(start, str) or not isinstance(end, str):
            raise ValueError("2D blueprint connection IDs must be strings")
        key = (start, end)
        if (start not in expected or end not in expected or start == end or
            key in seen_connections):
            raise ValueError("2D blueprint connection references an unknown or duplicate space")
        seen_connections.add(key)
        connections.append({
            "from_location_id": start, "to_location_id": end, "certainty": "inferred",
        })
    return {
        "status": "generated", "width": width, "height": height,
        "spaces": normalized_spaces, "connections": connections,
    }


def unknown_blueprint_layout(locations: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep locations visible as squares without implying spatial relationships."""
    count = len(locations)
    if not count:
        return {"status": "unknown", "width": 0, "height": 0, "spaces": [], "connections": []}
    width = min(MAX_BLUEPRINT_EDGE, math.ceil(math.sqrt(count)))
    height = math.ceil(count / width)
    return {
        "status": "unknown", "width": width, "height": height,
        "spaces": [
            {
                "location_id": location["id"], "x": index % width, "y": index // width,
                "certainty": "unknown",
            }
            for index, location in enumerate(locations)
        ],
        "connections": [],
    }
