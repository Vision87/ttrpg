"""Authoritative in-memory journey state and reviewed location transitions."""

from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import dataclass, field
from threading import RLock
from typing import Any, Callable

from quest.model import SynthesizedBoard


def _point(value: Any) -> tuple[int, int]:
    if not isinstance(value, dict) or set(value) != {"x", "y"}:
        raise ValueError("A tile position must contain x and y")
    x, y = value["x"], value["y"]
    if type(x) is not int or type(y) is not int:
        raise ValueError("Tile coordinates must be integers")
    return x, y


def _placement(board: SynthesizedBoard, entry: Any, count: int) -> list[dict[str, int]]:
    x, y = _point(entry)
    if (tile := board.get_tile(x, y)) is None or not tile.walkable:
        raise ValueError("Destination entry must be a walkable tile")
    queue = deque([(x, y)])
    seen = {(x, y)}
    positions = []
    while queue and len(positions) < count:
        px, py = queue.popleft()
        positions.append({"x": px, "y": py})
        for nx, ny in ((px + 1, py), (px - 1, py), (px, py + 1), (px, py - 1)):
            if (nx, ny) not in seen:
                seen.add((nx, ny))
                neighbor = board.get_tile(nx, ny)
                if neighbor is not None and neighbor.walkable:
                    queue.append((nx, ny))
    if len(positions) != count:
        raise ValueError("Destination has insufficient connected walkable tiles for the party")
    return positions


@dataclass
class JourneySession:
    session_id: str
    adventure: dict[str, Any]
    party: list[dict[str, Any]]
    current_location: str
    board: SynthesizedBoard
    theme: dict[str, Any]
    board_for_location: Callable[[str], SynthesizedBoard]
    lock: RLock = field(default_factory=RLock, repr=False)

    @classmethod
    def start(cls, session_id: str, adventure: dict[str, Any], party: list[dict[str, Any]],
              theme: dict[str, Any], board_for_location: Callable[[str], SynthesizedBoard]) -> JourneySession:
        location_id = adventure.get("starting_location")
        if not isinstance(location_id, str) or not location_id:
            raise ValueError("Review and select a starting location before launching the journey")
        location = cls.location(adventure, location_id)
        board = board_for_location(location_id)
        positions = _placement(board, location.get("entry_anchor"), len(party))
        party = deepcopy(party)
        for entity, position in zip(party, positions):
            entity["position"] = position
        return cls(session_id, deepcopy(adventure), party, location_id, board, theme, board_for_location)

    @staticmethod
    def location(adventure: dict[str, Any], location_id: str) -> dict[str, Any]:
        if location_id == "narrative":
            location = adventure.get("narrative_fallback")
            if not isinstance(location, dict):
                raise ValueError("Narrative fallback needs review")
            return location
        location = next((item for item in adventure.get("locations", []) if item.get("id") == location_id), None)
        generated_scene = adventure.get("generated_scene", {})
        if (
            isinstance(generated_scene, dict)
            and generated_scene.get("review_status") == "accepted"
            and generated_scene.get("location_id") == location_id
        ):
            if location is None:
                blueprint = adventure.get("analysis_stages", {}).get("blueprint", {}).get("result", {})
                location = next(
                    (item for item in blueprint.get("locations", []) if item.get("id") == location_id),
                    None,
                )
            if location is None:
                raise ValueError("Generated scene location is missing from the journey")
            return {
                **location,
                "entry_anchor": generated_scene.get("entry_anchor"),
                "_generated_scene": generated_scene,
            }
        if location is None or location.get("status") != "accepted":
            raise ValueError("Destination map is missing or not accepted")
        return location

    @staticmethod
    def board_location(location: dict[str, Any]) -> dict[str, Any]:
        generated_scene = location.get("_generated_scene")
        if not isinstance(generated_scene, dict):
            return location
        grid = deepcopy(generated_scene["grid"])
        grid.pop("status", None)
        return {
            **location,
            "status": "accepted",
            "source": {"width": grid["width"], "height": grid["height"]},
            "grid": grid,
        }

    def move(self, position: Any) -> None:
        x, y = _point(position)
        origin = self.party[0]["position"]
        if abs(x - origin["x"]) + abs(y - origin["y"]) != 1:
            raise ValueError("Move must be to an adjacent tile")
        tile = self.board.get_tile(x, y)
        if tile is None or not tile.walkable:
            raise ValueError("Destination tile is not walkable")
        for entity in self.party[1:]:
            if entity["position"] == {"x": x, "y": y}:
                entity["position"] = dict(origin)
                break
        self.party[0]["position"] = {"x": x, "y": y}

    def transition(self, index: Any) -> None:
        location = self.location(self.adventure, self.current_location)
        links = location.get("links", [])
        if type(index) is not int or not 0 <= index < len(links):
            raise ValueError("Transition is missing or not reviewed")
        link = links[index]
        if _point(link["source"]) != _point(self.party[0]["position"]):
            raise ValueError("The party must be on the transition tile")
        destination = link["destination_location"]
        self.location(self.adventure, destination)
        board = self.board_for_location(destination)
        positions = _placement(board, link["destination_entry"], len(self.party))
        for entity, position in zip(self.party, positions):
            entity["position"] = position
        self.current_location = destination
        self.board = board

    def envelope(self) -> dict[str, Any]:
        location = self.location(self.adventure, self.current_location)
        party_ids = {entity["id"] for entity in self.party}
        scene_components = []
        generated_scene = location.get("_generated_scene")
        if isinstance(generated_scene, dict):
            assets = {
                asset["component_id"]: asset
                for asset in generated_scene.get("assets", [])
                if isinstance(asset, dict) and isinstance(asset.get("component_id"), str)
            }
            for placement in generated_scene.get("placements", []):
                if not isinstance(placement, dict):
                    raise ValueError("Accepted scene contains an invalid component placement")
                component_id = placement.get("component_id")
                asset = assets.get(component_id)
                if asset is None:
                    raise ValueError("Accepted scene component has no matched visual asset")
                component = {
                    "component_id": component_id,
                    "position": {"x": placement["x"], "y": placement["y"]},
                    "certainty": placement.get("certainty", "inferred"),
                    "asset_id": asset.get("asset_id"),
                    "resource": asset.get("resource"),
                    "name": asset.get("name", component_id),
                    "mesh": deepcopy(asset.get("mesh")),
                }
                if component["mesh"] is not None:
                    component["mesh"]["vertices"] = [
                        {"x": vertex[0], "y": vertex[1], "z": vertex[2]}
                        for vertex in component["mesh"]["vertices"]
                    ]
                    component["mesh"]["triangles"] = [
                        index for triangle in component["mesh"]["triangles"] for index in triangle
                    ]
                scene_components.append(component)
        return {
            "snapshot": {
                "session_id": self.session_id, "location_id": self.current_location,
                "entities": deepcopy(self.party) + [
                    deepcopy(entity) for entity_id, entity in self.board.entities.items()
                    if entity_id not in party_ids
                ],
                "tilemap": {
                    "width": self.board.width, "height": self.board.height,
                    "tiles": [
                        {"x": tile.x, "y": tile.y, "terrain": tile.terrain,
                         "walkable": tile.walkable, "blocks_vision": tile.blocks_vision}
                        for tile in self.board.tiles.values()
                    ],
                },
                "transitions": deepcopy(location.get("links", [])),
                "scene_components": scene_components,
            },
            "events": [], "theme": deepcopy(self.theme),
        }
