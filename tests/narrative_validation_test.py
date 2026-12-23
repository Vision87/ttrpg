import pytest

from quest.map_vision import MapVisionResult
from quest.narrative_validation import validate_narrative_stage_result
from quest.pdf_text_analysis import OllamaTextAnalysis


def _evidence() -> dict[str, object]:
    return {"quote": "The stone hall", "source_page": 2}


def test_validates_narrow_location_and_relationship_results() -> None:
    locations = validate_narrative_stage_result(
        "narrative_locations",
        {"locations": [{"name": "Hall", "aliases": ["Stone Hall"], "evidence": _evidence()}]},
    )
    assert locations["locations"][0]["name"] == "Hall"

    relationships = validate_narrative_stage_result(
        "narrative_relationships",
        {
            "relationships": [{
                "from_location": "Hall",
                "to_location": "Vault",
                "kind": "leads_to",
                "evidence": _evidence(),
            }],
            "starting_location": {"location": "Hall", "evidence": _evidence()},
        },
    )
    assert relationships["relationships"][0]["kind"] == "leads_to"


def test_validates_entity_interactions_and_stage_warnings() -> None:
    result = validate_narrative_stage_result(
        "narrative_entities",
        {
            "warnings": ["One entity location needs review"],
            "entities": [{
                "name": "Merchant",
                "kind": "NPC",
                "location": "Wide Room",
                "role": "merchant",
                "placement": "in front of the fireplace",
                "interactions": [{
                    "trigger": "interaction",
                    "response": "Hello my friend!",
                    "evidence": {
                        "quote": 'he will say "Hello my friend!"',
                        "source_page": 0,
                    },
                }],
                "evidence": _evidence(),
            }],
        },
    )

    assert result["warnings"] == ["One entity location needs review"]
    assert result["entities"][0]["placement"] == "in front of the fireplace"
    assert result["entities"][0]["interactions"][0]["response"] == "Hello my friend!"


def test_rejects_invalid_interaction_trigger() -> None:
    with pytest.raises(ValueError, match="interaction trigger"):
        validate_narrative_stage_result(
            "narrative_entities",
            {
                "entities": [{
                    "name": "Merchant",
                    "kind": "NPC",
                    "location": "Wide Room",
                    "role": "merchant",
                    "interactions": [{
                        "trigger": "unsupported",
                        "response": "Hello",
                        "evidence": _evidence(),
                    }],
                    "evidence": _evidence(),
                }],
            },
        )


def test_text_adapter_uses_narrow_stage_schema(monkeypatch) -> None:
    model = OllamaTextAnalysis(
        "http://127.0.0.1:11434", "local-text", local_only_acknowledged=True,
    )
    request = {}

    def generate(payload):
        request.update(payload)
        return MapVisionResult({
            "locations": [{
                "name": "Hall",
                "aliases": [],
                "evidence": _evidence(),
            }],
        }, "local-text")

    monkeypatch.setattr(model, "_generate", generate)
    result = model.analyze_locations("The stone hall")

    assert result.output["locations"][0]["name"] == "Hall"
    assert request["model"] == "local-text"


def test_text_adapter_reports_invalid_narrow_output(monkeypatch) -> None:
    model = OllamaTextAnalysis(
        "http://127.0.0.1:11434", "local-text", local_only_acknowledged=True,
    )
    monkeypatch.setattr(
        model, "_generate",
        lambda payload: MapVisionResult({"locations": [{"name": "Hall"}]}, "local-text"),
    )

    with pytest.raises(ValueError, match="narrative_locations returned invalid output"):
        model.analyze_locations("The stone hall")


def test_text_adapter_drops_noisy_optional_entity_role(monkeypatch) -> None:
    model = OllamaTextAnalysis(
        "http://127.0.0.1:11434", "local-text", local_only_acknowledged=True,
    )
    monkeypatch.setattr(
        model,
        "_generate",
        lambda payload: MapVisionResult({
            "entities": [{
                "name": "Merchant",
                "kind": "NPC",
                "location": "Hall",
                "role": {"merchant": True},
                "evidence": _evidence(),
            }],
        }, "local-text"),
    )

    result = model.analyze_entities("A merchant stands in the hall.")

    assert "role" not in result.output["entities"][0]
    assert "invalid or unbounded role" in result.output["warnings"][0]


def test_entity_validation_normalizes_omitted_optional_fields() -> None:
    result = validate_narrative_stage_result(
        "narrative_entities",
        {
            "entities": [{
                "name": "Merchant",
                "kind": "NPC",
                "evidence": _evidence(),
            }],
        },
    )

    assert result["entities"][0]["location"] == ""
    assert result["entities"][0]["role"] == ""


def test_text_adapter_omits_unsupported_metadata_placeholders(monkeypatch) -> None:
    model = OllamaTextAnalysis(
        "http://127.0.0.1:11434", "local-text", local_only_acknowledged=True,
    )
    monkeypatch.setattr(
        model, "_generate",
        lambda payload: MapVisionResult({
            "items": [
                {"kind": "required_level", "value": None, "evidence": {}},
                {"kind": "title", "value": "The Vault", "evidence": _evidence()},
            ],
        }, "local-text"),
    )

    result = model.analyze_metadata("Title: The Vault")

    assert [item["kind"] for item in result.output["items"]] == ["title"]
    assert "Omitted unsupported metadata item" in result.output["warnings"][0]


def test_text_adapter_omits_environmental_observations_with_invalid_quotes(monkeypatch) -> None:
    model = OllamaTextAnalysis(
        "http://127.0.0.1:11434", "local-text", local_only_acknowledged=True,
    )
    monkeypatch.setattr(
        model, "_generate",
        lambda payload: MapVisionResult({
            "observations": [
                {
                    "location": "Wide Room",
                    "kind": "furniture",
                    "description": "A table",
                    "evidence": {"quote": ["A table"], "source_page": 0},
                },
                {
                    "location": "Wide Room",
                    "kind": "furniture",
                    "description": "A fireplace",
                    "evidence": {"quote": "A lit fireplace", "source_page": 0},
                },
            ],
        }, "local-text"),
    )

    result = model.analyze_location_evidence("A table and a lit fireplace.")

    assert [item["description"] for item in result.output["observations"]] == ["A fireplace"]
    assert "invalid or unbounded evidence quote" in result.output["warnings"][0]


@pytest.mark.parametrize("stage_name,result", [
    ("narrative_metadata", {
        "items": [{"kind": "title", "value": "Hall", "evidence": {}}],
    }),
    ("narrative_entities", {
        "entities": [{
            "name": "Guard", "kind": "npc", "location": "Hall",
            "role": "watcher", "evidence": {},
        }],
    }),
    ("narrative_location_evidence", {
        "observations": [{
            "location": "Hall", "kind": "room", "description": "Stone",
            "evidence": {},
        }],
    }),
])
def test_rejects_missing_or_invalid_source_evidence(
    stage_name: str, result: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="Narrative result|Evidence|evidence"):
        validate_narrative_stage_result(stage_name, result)
