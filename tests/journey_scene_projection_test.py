from types import SimpleNamespace

from quest.model import IntermediateSceneManifest
from quest.synthesizer import synthesize_board
from quest.journey_session import JourneySession


def _board():
    tiles = {
        f"{x},{y}": SimpleNamespace(
            x=x, y=y, terrain="stone_floor", walkable=True, blocks_vision=False,
        )
        for x in range(3)
        for y in range(3)
    }

    def get_tile(x, y):
        return tiles.get(f"{x},{y}")

    return SimpleNamespace(
        width=3, height=3, tiles=tiles, entities={}, get_tile=get_tile,
    )


def _adventure():
    return {
        "starting_location": "crypt",
        "locations": [{"id": "crypt", "status": "accepted", "links": [{"destination_location": "hall"}]}],
        "analysis_stages": {
            "blueprint": {
                "result": {
                    "locations": [
                        {"id": "crypt", "components": [{"id": "altar"}]},
                    ],
                },
            },
        },
        "generated_scene": {
            "location_id": "crypt",
            "review_status": "accepted",
            "grid": {
                "width": 3,
                "height": 3,
                "bounds": [0, 0, 3, 3],
                "confidence": 0.5,
                "status": "accepted",
                "cells": [
                    {"x": x, "y": y, "kind": "floor", "confidence": 0.5}
                    for x in range(3)
                    for y in range(3)
                ],
            },
            "entry_anchor": {"x": 1, "y": 1},
            "placements": [{"component_id": "altar", "x": 2, "y": 1, "certainty": "inferred"}],
            "assets": [{
                "component_id": "altar",
                "asset_id": "altar-mesh",
                "mesh": {
                    "vertices": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
                    "triangles": [[0, 1, 2]],
                    "color": "#AABBCC",
                },
            }],
        },
    }


def test_accepted_generated_scene_projects_components_and_preserves_links():
    adventure = _adventure()
    session = JourneySession.start(
        "session-1",
        adventure,
        [{"id": "hero", "kind": "character"}],
        {},
        lambda _location_id: _board(),
    )

    snapshot = session.envelope()["snapshot"]

    assert snapshot["location_id"] == "crypt"
    assert snapshot["transitions"] == adventure["locations"][0]["links"]
    assert snapshot["scene_components"] == [{
        "component_id": "altar",
        "position": {"x": 2, "y": 1},
        "certainty": "inferred",
        "asset_id": "altar-mesh",
        "resource": None,
        "name": "altar",
        "mesh": {
            "vertices": [
                {"x": 0.0, "y": 0.0, "z": 0.0},
                {"x": 1.0, "y": 0.0, "z": 0.0},
                {"x": 0.0, "y": 1.0, "z": 0.0},
            ],
            "triangles": [0, 1, 2],
            "color": "#AABBCC",
        },
    }]


def test_legacy_location_remains_unchanged_without_generated_scene():
    location = {"id": "crypt", "status": "accepted", "entry_anchor": {"x": 1, "y": 1}}

    assert JourneySession.location({"locations": [location]}, "crypt") is location


def test_generated_scene_supplies_board_geometry_without_replacing_saved_map():
    adventure = _adventure()
    existing_location = adventure["locations"][0]
    location = JourneySession.location(adventure, "crypt")
    board_location = JourneySession.board_location(location)
    board = synthesize_board(
        IntermediateSceneManifest(quest_id="quest-1", title="Crypt"),
        location=board_location,
    )

    assert board.fallback_reason is None
    assert (board.width, board.height) == (3, 3)
    assert board.get_tile(1, 1).walkable
    assert adventure["locations"][0] is existing_location
    assert adventure["locations"][0] == {"id": "crypt", "status": "accepted", "links": [{"destination_location": "hall"}]}
