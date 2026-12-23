import pytest

from quest.map_vision import MapVisionResult
from quest.narrative_pipeline import (
    analyze_narrative_stage,
    merge_narrative_results,
    resolve_narrative_relationships,
)


def _evidence(quote: str) -> dict[str, object]:
    return {"quote": quote, "source_page": 1}


def _results() -> dict[str, object]:
    return {
        "narrative_metadata": {"items": []},
        "narrative_locations": {
            "locations": [{
                "name": "Hall", "aliases": ["Stone Hall"],
                "evidence": _evidence("the stone hall"),
            }],
        },
        "narrative_entities": {
            "entities": [{
                "name": "Guard", "kind": "npc", "location": "Stone Hall",
                "role": "watcher", "evidence": _evidence("a guard"),
            }],
        },
        "narrative_location_evidence": {
            "observations": [{
                "location": "Hall", "kind": "room", "description": "stone",
                "quantity": None, "placement": None,
                "evidence": _evidence("stone hall"),
            }],
        },
    }


def test_merges_aliases_into_stable_location_and_entity_ids() -> None:
    normalized = merge_narrative_results(_results())

    assert len(normalized["locations"]) == 1
    assert normalized["locations"][0]["entities"] == [normalized["entities"][0]["id"]]
    assert normalized["locations"][0]["observations"][0]["location_id"] == normalized["locations"][0]["id"]


def test_resolves_generic_single_location_evidence_reference() -> None:
    results = _results()
    results["narrative_location_evidence"]["observations"][0]["location"] = "The room"

    normalized = merge_narrative_results(results)

    assert normalized["locations"][0]["observations"][0]["location_id"] == normalized["locations"][0]["id"]


def test_consolidates_overlapping_location_aliases_and_uses_evidence_context() -> None:
    results = _results()
    results["narrative_locations"]["locations"] = [
        {
            "name": "wooden room",
            "aliases": ["wide room"],
            "evidence": _evidence("There's a wide room with a table."),
        },
        {
            "name": "fireplace room",
            "aliases": ["wooden room"],
            "evidence": _evidence("There's a lit fireplace on the other side of the room."),
        },
        {
            "name": "merchant's room",
            "aliases": ["fireplace room"],
            "evidence": _evidence("There's a man in front of the fireplace."),
        },
        {
            "name": "entrance hall",
            "aliases": ["entrance door"],
            "evidence": _evidence("where you came in"),
        },
    ]
    results["narrative_location_evidence"]["observations"] = [{
        "location": "room",
        "kind": "furniture",
        "description": "lit fireplace",
        "quantity": None,
        "placement": "other side",
        "evidence": _evidence("There's a lit fireplace on the other side of the room."),
    }]

    normalized = merge_narrative_results(results)

    assert len(normalized["locations"]) == 2
    assert normalized["locations"][0]["observations"][0]["location_id"] == normalized["locations"][0]["id"]


def test_resolves_relationships_to_normalized_ids() -> None:
    normalized = merge_narrative_results(_results())

    class Model:
        def analyze_relationships(self, locations):
            return MapVisionResult({
                "relationships": [{
                    "from_location": "Stone Hall",
                    "to_location": "Hall",
                    "kind": "connected",
                    "evidence": _evidence("the hall connects"),
                }],
                "starting_location": {"location": "Hall", "evidence": _evidence("begins in the hall")},
            }, "local-text")

    resolved = resolve_narrative_relationships(normalized, Model())
    assert resolved["relationships"][0]["from_location_id"] == normalized["locations"][0]["id"]
    assert resolved["starting_location_id"] == normalized["locations"][0]["id"]


def test_resolves_generic_single_location_relationship_reference() -> None:
    normalized = merge_narrative_results(_results())

    class Model:
        def analyze_relationships(self, locations):
            return MapVisionResult({
                "relationships": [],
                "starting_location": {
                    "location": "The room",
                    "evidence": _evidence("where you came in"),
                },
            }, "local-text")

    resolved = resolve_narrative_relationships(normalized, Model())

    assert resolved["starting_location_id"] == normalized["locations"][0]["id"]


def test_rejects_evidence_for_unknown_location() -> None:
    results = _results()
    results["narrative_location_evidence"] = {
        "observations": [{
            "location": "Vault", "kind": "room", "description": "stone",
            "quantity": None, "placement": None,
            "evidence": _evidence("the vault"),
        }],
    }
    with pytest.raises(ValueError, match="unknown location"):
        merge_narrative_results(results)


def test_links_unique_contextual_entity_location_and_preserves_placement() -> None:
    results = _results()
    results["narrative_entities"]["entities"][0].update({
        "location": "in front of the fireplace",
        "placement": None,
    })

    normalized = merge_narrative_results(results)
    entity = normalized["entities"][0]

    assert entity["location_id"] == normalized["locations"][0]["id"]
    assert entity["location_resolution"] == "unique_context"
    assert entity["placement"] == "in front of the fireplace"
    assert normalized["locations"][0]["entities"] == [entity["id"]]


def test_keeps_ambiguous_entity_location_unresolved() -> None:
    results = _results()
    results["narrative_locations"]["locations"].append({
        "name": "Vault", "aliases": [], "evidence": _evidence("the vault"),
    })
    results["narrative_entities"]["entities"][0].update({
        "location": "near the door",
        "placement": None,
    })

    normalized = merge_narrative_results(results)
    entity = normalized["entities"][0]

    assert entity["location_id"] is None
    assert entity["location_resolution"] == "unresolved"
    assert entity["unresolved_location"] == "near the door"


def test_metadata_without_explicit_markers_uses_empty_deterministic_result() -> None:
    class Model:
        def analyze_metadata(self, text):
            raise AssertionError("Metadata model should not run without metadata markers")

    result = analyze_narrative_stage(
        [{"page": 0, "text": "There's a wide room with a merchant."}],
        Model(),
        "narrative_metadata",
    )

    assert result == {
        "result": {"items": [], "warnings": []},
        "provider": "deterministic",
        "model": None,
    }
