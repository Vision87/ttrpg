import base64
import json
import threading
import time
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from campaign.party import templates_from_package
from clients.creation_service import (
    CharacterCreationApplication,
    StaleRegenerationError,
    _assert_regeneration_revisions,
    _regeneration_job,
    _regeneration_request,
    _replace_regeneration_draft,
    _regeneration_target,
)


def test_regeneration_contracts_normalize_targeted_and_bulk_requests() -> None:
    targeted = _regeneration_request({
        "target_kind": "asset",
        "target_id": "component-1",
        "source_revision": "source-1",
        "dependency_revisions": {"blueprint": "blueprint-1"},
    })
    assert targeted == {
        "target_kind": "asset",
        "target_id": "component-1",
        "source_revision": "source-1",
        "dependency_revisions": {"blueprint": "blueprint-1"},
        "all_drafts": False,
    }

    bulk = _regeneration_job(
        "job-1",
        {
            "target_kind": "stage",
            "source_revision": "source-1",
            "all_drafts": True,
        },
        status="running",
    )
    assert bulk["status"] == "running"
    assert bulk["all_drafts"] is True
    assert bulk["targets"] == []

    target = _regeneration_target(
        "scene",
        "location-1",
        source_revision="source-1",
        result_revision="result-1",
    )
    assert target["status"] == "pending"
    assert target["result_revision"] == "result-1"


@pytest.mark.parametrize(
    "payload, message",
    [
        ({}, "target_kind"),
        ({"target_kind": "unknown"}, "target_kind"),
        ({"target_kind": "asset", "source_revision": "source"}, "target_id"),
        ({
            "target_kind": "asset",
            "target_id": "component",
            "source_revision": "",
        }, "source_revision"),
        ({
            "target_kind": "asset",
            "target_id": "component",
            "source_revision": "source",
            "dependency_revisions": {"blueprint": 1},
        }, "dependency_revisions"),
    ],
)
def test_regeneration_contracts_reject_invalid_requests(payload, message) -> None:
    with pytest.raises(ValueError, match=message):
        _regeneration_request(payload)


def test_regeneration_revisions_and_draft_replacement_protect_accepted_results() -> None:
    request = {
        "target_kind": "asset",
        "target_id": "proposal-1",
        "source_revision": "source-1",
        "dependency_revisions": {"blueprint": "blueprint-1"},
    }
    _assert_regeneration_revisions(request, "source-1", {"blueprint": "blueprint-1"})
    with pytest.raises(StaleRegenerationError, match="blueprint"):
        _assert_regeneration_revisions(request, "source-1", {"blueprint": "blueprint-2"})

    drafts = [{"proposal_id": "proposal-1", "status": "draft"}]
    assert _replace_regeneration_draft(
        drafts,
        "proposal-1",
        {"proposal_id": "proposal-1", "status": "draft", "revision": 2},
        accepted_predicate=lambda draft: draft.get("status") == "accepted",
    ) == "replaced"
    assert drafts[0]["revision"] == 2

    drafts = [{"proposal_id": "proposal-1", "status": "accepted"}]
    assert _replace_regeneration_draft(
        drafts,
        "proposal-1",
        {"proposal_id": "proposal-2", "status": "draft"},
        accepted_predicate=lambda draft: draft.get("status") == "accepted",
    ) == "appended"
    assert drafts[0]["status"] == "accepted"
    assert drafts[1]["regenerated_from_id"] == "proposal-1"


def test_running_regeneration_job_is_retryable_after_restart(tmp_path) -> None:
    app = _application(str(tmp_path))
    with patch("clients.creation_service.extract_pdf_pages", return_value=[
        {"page": 1, "method": "native", "text": "# Quest: Test", "error": ""}
    ]):
        _, response = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
        )
    adventure = response["adventure"]
    adventure["regeneration_jobs"] = {
        "job-1": _regeneration_job(
            "job-1",
            {
                "target_kind": "stage",
                "target_id": "text_analysis",
                "source_revision": adventure["source_revision"],
            },
            status="running",
        )
    }
    app._write_adventure("dnd35-core", adventure)
    restarted = _application(str(tmp_path))
    recovered = restarted._find_adventure("dnd35-core", adventure["id"])
    job = recovered["regeneration_jobs"]["job-1"]
    assert job["status"] == "failed"
    assert "interrupted" in job["error"]
    assert job["finished_at"]


def test_targeted_stage_regeneration_uses_background_job_polling(tmp_path) -> None:
    app = _application(str(tmp_path))
    status, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"text": "# Quest: Test"},
    )
    assert status == 201
    adventure = response["adventure"]
    calls = []

    def regenerate(ruleset_id, adventure_id, stage_name):
        calls.append(stage_name)
        return {"adventure": app._find_adventure(ruleset_id, adventure_id)}

    with patch.object(app, "_retry_narrative_stage", side_effect=regenerate):
        status, started = app.handle(
            "POST",
            f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs",
            {
                "target_kind": "stage",
                "target_id": "narrative_metadata",
                "source_revision": adventure["source_revision"],
            },
        )
        assert status == 202
        for _ in range(50):
            status, job = app.handle(
                "GET",
                f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs/{started['job_id']}",
            )
            if job["status"] != "running":
                break
            time.sleep(0.01)

    assert status == 200
    assert job["status"] == "complete"
    assert job["targets"][0]["status"] == "complete"
    assert calls == ["narrative_metadata"]


def test_failed_regeneration_keeps_previous_stage_result(tmp_path) -> None:
    app = _application(str(tmp_path))
    status, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"text": "# Quest: Test"},
    )
    assert status == 201
    adventure = response["adventure"]
    stored = app._find_adventure("dnd35-core", adventure["id"])
    stored["analysis_stages"]["narrative_metadata"].update(
        status="complete",
        result={"title": "Existing", "analysis_revision": "analysis-1"},
    )
    app._write_adventure("dnd35-core", stored)
    with patch.object(
        app,
        "_retry_narrative_stage",
        side_effect=ValueError("local model failed"),
    ):
        status, started = app.handle(
            "POST",
            f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs",
            {
                "target_kind": "stage",
                "target_id": "narrative_metadata",
                "source_revision": adventure["source_revision"],
            },
        )
        assert status == 202
        for _ in range(50):
            _, job = app.handle(
                "GET",
                f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs/{started['job_id']}",
            )
            if job["status"] != "running":
                break
            time.sleep(0.01)

    assert job["status"] == "failed"
    assert job["targets"][0]["error"] == "local model failed"
    current = app._find_adventure("dnd35-core", adventure["id"])
    assert current["analysis_stages"]["narrative_metadata"]["result"] == {
        "title": "Existing",
        "analysis_revision": "analysis-1",
    }


def test_asset_regeneration_replaces_drafts_and_preserves_accepted_proposals(tmp_path) -> None:
    app = _application(str(tmp_path))
    status, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"text": "# Quest: Test"},
    )
    assert status == 201
    adventure = response["adventure"]
    stored = app._find_adventure("dnd35-core", adventure["id"])
    stored["analysis_stages"]["blueprint"].update(
        status="complete",
        result={"revision": "blueprint-1", "partial": False},
    )
    stored["asset_generation"] = {
        "proposals": [
            {
                "proposal_id": "draft-1",
                "asset_id": "generated.draft-1",
                "revision": 1,
                "component_id": "box",
                "kind": "prop",
                "description": "wooden box",
                "blueprint_revision": "blueprint-1",
                "status": "draft",
            },
            {
                "proposal_id": "accepted-1",
                "asset_id": "generated.accepted-1",
                "revision": 1,
                "component_id": "table",
                "kind": "prop",
                "description": "wooden table",
                "blueprint_revision": "blueprint-1",
                "status": "accepted",
            },
        ],
    }
    app._write_adventure("dnd35-core", stored)
    parts = [{
        "type": "box",
        "position": [0, 0, 0],
        "size": [1, 1, 1],
        "rotation": [0, 0, 0],
        "material": "#808080",
    }]

    class AssetModel:
        def generate(self, components):
            return SimpleNamespace(
                output={"proposals": [{
                    "component_id": components[0]["component_id"],
                    "name": "Regenerated",
                    "parts": parts,
                }]},
                provider="test",
                model="asset-model",
            )

    app.asset_generator = AssetModel()
    with patch.object(app, "_regenerate_asset_proposal", wraps=app._regenerate_asset_proposal):
        status, started = app.handle(
            "POST",
            f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs",
            {
                "target_kind": "asset",
                "target_id": "draft-1",
                "source_revision": adventure["source_revision"],
            },
        )
        assert status == 202
        for _ in range(50):
            _, job = app.handle(
                "GET",
                f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs/{started['job_id']}",
            )
            if job["status"] != "running":
                break
            time.sleep(0.01)

    assert job["status"] == "complete"
    proposals = app._find_adventure("dnd35-core", adventure["id"])["asset_generation"]["proposals"]
    assert len(proposals) == 2
    assert proposals[0]["proposal_id"] != "draft-1"
    assert proposals[0]["status"] == "draft"


def test_bulk_regeneration_runs_content_in_dependency_order(tmp_path) -> None:
    app = _application(str(tmp_path))
    status, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"text": "# Quest: Test"},
    )
    assert status == 201
    adventure = response["adventure"]
    calls = []

    def regenerate(ruleset_id, adventure_id, stage_name):
        calls.append(stage_name)
        current = app._find_adventure(ruleset_id, adventure_id)
        current["analysis_stages"][stage_name].update(
            status="complete", result={"analysis_revision": stage_name + "-revision"},
        )
        app._write_adventure(ruleset_id, current)
        return {"adventure": current}

    def regenerate_blueprint(ruleset_id, adventure_id):
        calls.append("blueprint")
        current = app._find_adventure(ruleset_id, adventure_id)
        current["analysis_stages"]["blueprint"].update(
            status="complete", result={"revision": "blueprint-1", "partial": False},
        )
        app._write_adventure(ruleset_id, current)
        return {"adventure": current}

    with (
        patch.object(app, "_retry_narrative_stage", side_effect=regenerate),
        patch.object(app, "_assemble_adventure_blueprint", side_effect=regenerate_blueprint),
    ):
        status, started = app.handle(
            "POST",
            f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs",
            {
                "target_kind": "stage",
                "source_revision": adventure["source_revision"],
                "all_drafts": True,
            },
        )
        assert status == 202
        for _ in range(100):
            _, job = app.handle(
                "GET",
                f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/regeneration/jobs/{started['job_id']}",
            )
            if job["status"] != "running":
                break
            time.sleep(0.01)

    assert job["status"] == "complete"
    assert calls == [
        "narrative_metadata",
        "narrative_locations",
        "narrative_entities",
        "narrative_location_evidence",
        "narrative_relationships",
    ]
    assert any(target["status"] == "skipped" for target in job["targets"])


def _application(data_directory: str) -> CharacterCreationApplication:
    return CharacterCreationApplication(
        Path.cwd(),
        Path(data_directory),
    )


def _pdf_with_text(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    escaped_lines = [
        line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        for line in text.splitlines()
    ]
    stream = DecodedStreamObject()
    content = " T* ".join(f"({line}) Tj" for line in escaped_lines)
    stream.set_data(f"BT /F1 12 Tf 14 TL 10 250 Td {content} ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_upload_extracts_text_without_running_model_analysis_or_blueprint(
    tmp_path,
) -> None:
    app = _application(str(tmp_path))
    app.text_analysis = object()
    pdf = _pdf_with_text("# Quest: Saved before analysis")

    def reject_unrequested_stage(data):
        records = app._list_adventures("dnd35-core")
        assert len(records) == 1
        path = tmp_path / "adventures" / "dnd35-core" / records[0]["id"] / "source.pdf"
        assert path.read_bytes() == data == pdf
        raise AssertionError("This stage must wait for an explicit user action")

    with (
        patch.object(app, "_analyze_adventure_images", side_effect=reject_unrequested_stage),
        patch.object(app, "_assemble_adventure_blueprint", side_effect=reject_unrequested_stage),
        patch("clients.creation_service.analyze_pdf_text") as analyze_text,
    ):
        status, _ = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(pdf).decode("ascii")},
        )
    assert status == 201
    adventure = app._list_adventures("dnd35-core")[0]
    stages = adventure["analysis_stages"]
    assert stages["extraction"]["status"] == "complete"
    assert stages["text_analysis"]["status"] == "pending"
    assert stages["text_analysis"]["result"] is None
    assert stages["image_analysis"]["status"] == "pending"
    assert stages["blueprint"]["status"] == "pending"
    assert stages["narrative_metadata"]["warnings"] == []
    analyze_text.assert_not_called()
    assert (tmp_path / "adventures" / "dnd35-core" / adventure["id"] / "source.txt").read_text()


@pytest.mark.parametrize("legacy", [False, True])
def test_text_journey_can_generate_blueprint_without_pdf(tmp_path, legacy) -> None:
    from quest.map_vision import MapVisionResult

    class Model:
        def analyze_text(self, text):
            return MapVisionResult({"observations": [{
                "kind": "room", "description": "Stone hall", "location": "Hall",
                "quote": "stone hall", "certainty": "source_supported",
            }]}, "qwen3:8b")

        def generate_blueprint_layout(self, locations):
            return MapVisionResult({
                "width": 1, "height": 1,
                "spaces": [{"location_id": locations[0]["id"], "x": 0, "y": 0}],
                "connections": [],
            }, "qwen3:8b")

    app = _application(str(tmp_path))
    app.text_analysis = Model()
    status, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"text": "# Quest: My Journey\nA stone hall"},
    )
    assert status == 201
    journey = response["adventure"]
    assert journey["has_text_source"] is True
    assert journey["analysis_stages"]["text_analysis"]["status"] == "pending"
    if legacy:
        del journey["analysis_stages"]
        del journey["source_revision"]
        del journey["has_text_source"]
        app._write_adventure("dnd35-core", journey)
    review_status, review = app.handle(
        "GET", f"/api/rulesets/dnd35-core/adventures/{journey['id']}/review", None,
    )
    assert review_status == 200 and review["adventure"]["has_text_source"] is True
    status, response = app.handle(
        "POST", f"/api/rulesets/dnd35-core/adventures/{journey['id']}/analysis/text-blueprint", {},
    )
    assert status == 200
    journey = response["adventure"]
    assert journey["title"] == "My Journey"
    stages = journey["analysis_stages"]
    assert stages["text_analysis"]["status"] == "complete"
    assert stages["image_analysis"]["status"] == "not_applicable"
    blueprint = stages["blueprint"]["result"]
    assert not blueprint["partial"]
    assert blueprint["locations"][0]["components"][0]["evidence"][0]["page"] == 0
    assert blueprint["layout"]["provenance"]["model"] == "qwen3:8b"
    assert app._find_adventure("dnd35-core", journey["id"])["analysis_stages"] == stages
    assert app.handle(
        "POST", f"/api/rulesets/dnd35-core/adventures/{journey['id']}/analysis/image-analysis", {},
    )[0] == 400


def test_adventure_resources_compatibility_endpoint_returns_scene_catalog(tmp_path) -> None:
    app = _application(str(tmp_path))
    status, response = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "text": "# Quest: Resources\nA stone hall",
    })
    assert status == 201
    adventure_id = response["adventure"]["id"]

    status, resources = app.handle(
        "GET",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/resources",
        None,
    )

    assert status == 200
    assert isinstance(resources["resources"], list)


def test_legacy_analysis_stages_migrate_without_fabricating_narrative_results(tmp_path) -> None:
    app = _application(str(tmp_path))
    _, response = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "text": "# Quest: Legacy\nA stone hall",
    })
    adventure = response["adventure"]
    legacy_stages = {
        name: adventure["analysis_stages"][name]
        for name in ("extraction", "text_analysis", "blueprint")
    }
    legacy_stages["text_analysis"]["result"] = {"chunks": [{"observations": []}]}
    adventure["analysis_stages"] = legacy_stages
    adventure.pop("analysis_stage_version", None)
    app._write_adventure("dnd35-core", adventure)

    migrated = app._find_adventure("dnd35-core", adventure["id"])
    assert migrated["analysis_stage_version"] == 1
    for name in (
        "narrative_metadata", "narrative_locations", "narrative_entities",
        "narrative_location_evidence", "narrative_relationships",
    ):
        assert migrated["analysis_stages"][name]["status"] == "unavailable"
        assert "legacy journey" in migrated["analysis_stages"][name]["error"]
    assert migrated["analysis_stages"]["text_analysis"]["result"] == {"chunks": [{"observations": []}]}


def test_failed_narrative_stage_blocks_dependents_and_supports_targeted_retry(tmp_path) -> None:
    from quest.map_vision import MapVisionResult

    class Model:
        model = "local-text"
        fail_locations = True
        calls = []

        def analyze_metadata(self, text):
            self.calls.append("metadata")
            return MapVisionResult({"items": []}, self.model)

        def analyze_locations(self, text):
            self.calls.append("locations")
            if self.fail_locations:
                raise ValueError("location extraction failed")
            return MapVisionResult({"locations": [{
                "name": "Hall", "aliases": [], "evidence": {"quote": "hall", "source_page": 0},
            }]}, self.model)

        def analyze_entities(self, text):
            self.calls.append("entities")
            return MapVisionResult({"entities": []}, self.model)

        def analyze_location_evidence(self, text):
            self.calls.append("evidence")
            return MapVisionResult({"observations": []}, self.model)

        def analyze_relationships(self, locations):
            self.calls.append("relationships")
            return MapVisionResult({"relationships": [], "starting_location": None}, self.model)

    model = Model()
    app = CharacterCreationApplication(Path.cwd(), tmp_path, text_analysis=model)
    _, response = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "text": "# Quest: Staged\nA hall",
    })
    adventure_id = response["adventure"]["id"]
    _, response = app.handle(
        "POST",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/text-blueprint",
        {},
    )
    stages = response["adventure"]["analysis_stages"]
    assert stages["narrative_metadata"]["status"] == "complete"
    assert stages["narrative_locations"]["status"] == "failed"
    assert stages["narrative_location_evidence"]["status"] == "pending"

    status, blocked = app.handle(
        "POST",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/narrative/"
        "narrative_location_evidence/retry",
        {},
    )
    assert status == 400
    assert "narrative_locations (failed" in blocked["error"]["message"]

    model.fail_locations = False
    status, retried = app.handle(
        "POST",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/narrative/"
        "narrative_locations/retry",
        {},
    )
    assert status == 200
    assert retried["adventure"]["analysis_stages"]["narrative_locations"]["status"] == "complete"
    assert model.calls == ["metadata", "locations", "locations"]


def test_narrative_interactions_survive_persistence_and_review(tmp_path) -> None:
    from quest.map_vision import MapVisionResult

    class Model:
        model = "local-text"

        def analyze_metadata(self, text):
            return MapVisionResult({"items": []}, self.model)

        def analyze_locations(self, text):
            return MapVisionResult({"locations": [{
                "name": "Wide Room",
                "aliases": [],
                "evidence": {"quote": "wide room", "source_page": 0},
            }]}, self.model)

        def analyze_entities(self, text, *, locations=None):
            assert locations and locations[0]["name"] == "Wide Room"
            return MapVisionResult({"entities": [{
                "name": "Merchant",
                "kind": "NPC",
                "location": "in front of the fireplace",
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
                "evidence": {
                    "quote": "there's a man, he looks a merchant",
                    "source_page": 0,
                },
            }]}, self.model)

        def analyze_location_evidence(self, text):
            return MapVisionResult({"observations": [{
                "location": "Wide Room",
                "kind": "furniture",
                "description": "A lit fireplace",
                "quantity": 1,
                "placement": "other side of the room",
                "evidence": {
                    "quote": "There's a lit fireplace on the other side of the room",
                    "source_page": 0,
                },
            }]}, self.model)

        def analyze_relationships(self, locations):
            return MapVisionResult({
                "relationships": [],
                "starting_location": {
                    "location": "Wide Room",
                    "evidence": {
                        "quote": "entrance door where you came in",
                        "source_page": 0,
                    },
                },
            }, self.model)

    app = CharacterCreationApplication(Path.cwd(), tmp_path, text_analysis=Model())
    _, response = app.handle(
        "POST",
        "/api/rulesets/dnd35-core/adventures/ingest",
        {"text": "There's a wide room with a merchant in front of the fireplace."},
    )
    adventure_id = response["adventure"]["id"]

    status, response = app.handle(
        "POST",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/text-blueprint",
        {},
    )

    assert status == 200
    normalized = response["adventure"]["analysis_stages"]["text_analysis"]["result"]["normalized"]
    entity = normalized["entities"][0]
    assert entity["location_id"] == normalized["locations"][0]["id"]
    assert entity["interactions"][0]["response"] == "Hello my friend!"

    review_status, review = app.handle(
        "GET",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/review",
        None,
    )
    assert review_status == 200
    review_entity = review["adventure"]["analysis_stages"]["text_analysis"]["result"]["normalized"]["entities"][0]
    assert review_entity["interactions"][0]["trigger"] == "interaction"


def test_image_analysis_enriches_existing_text_blueprint(tmp_path, monkeypatch) -> None:
    from quest.map_vision import MapVisionResult

    class TextModel:
        layout_calls = 0

        def generate_blueprint_layout(self, locations):
            self.layout_calls += 1
            return MapVisionResult({
                "width": 1, "height": 1,
                "spaces": [{"location_id": locations[0]["id"], "x": 0, "y": 0}],
                "connections": [],
            }, "qwen3:8b")

    app = _application(str(tmp_path))
    app.map_vision = object()
    app.text_analysis = TextModel()
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "A stone wall", "error": ""}
    ])
    monkeypatch.setattr("clients.creation_service.analyze_pdf_text", lambda pages, model: [{
        "page": 1, "provider": "ollama", "model": "qwen3:8b", "error": "",
        "observations": [{
            "kind": "wall", "description": "Stone wall", "location": "Hall",
            "quote": "A stone wall", "quantity": 1, "placement": "west",
            "certainty": "inferred",
        }],
    }])
    monkeypatch.setattr("clients.creation_service.analyze_pdf_images", lambda data, model: [{
        "page": 2, "provider": "ollama", "model": "qwen2.5vl:7b", "error": "",
        "observations": [{
            "kind": "wall", "description": "Stone wall", "location": "Hall",
            "quantity": 2, "placement": "north", "certainty": "source_supported",
        }],
    }])
    _, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
    )
    adventure_id = response["adventure"]["id"]
    stages = response["adventure"]["analysis_stages"]
    assert stages["image_analysis"]["status"] == "pending"
    assert stages["text_analysis"]["status"] == "pending"
    assert stages["blueprint"]["status"] == "pending"
    assert app.text_analysis.layout_calls == 0

    status, response = app.handle(
        "POST",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/text-blueprint",
        {},
    )
    assert status == 200
    assert response["adventure"]["analysis_stages"]["text_analysis"]["result"]["chunks"][0]["model"] == "qwen3:8b"
    initial = response["adventure"]["analysis_stages"]["blueprint"]["result"]
    assert initial["layout"]["provenance"]["model"] == "qwen3:8b"
    assert initial["locations"][0]["components"][0]["evidence"][0]["stage"] == "text_analysis"

    status, response = app.handle(
        "POST",
        f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/image-analysis",
        {},
    )
    assert status == 200
    enriched = response["adventure"]["analysis_stages"]["blueprint"]["result"]
    component = enriched["locations"][0]["components"][0]
    assert len(enriched["locations"][0]["components"]) == 1
    assert (component["certainty"], component["quantity"], component["placement"]) == (
        "source_supported", 2, "north",
    )
    assert [evidence["stage"] for evidence in component["evidence"]] == [
        "text_analysis", "image_analysis",
    ]
    assert app.text_analysis.layout_calls == 2


def test_text_blueprint_retains_valid_observations_when_some_quotes_are_invalid(tmp_path, monkeypatch) -> None:
    from quest.map_vision import MapVisionResult

    class Model:
        def analyze_text(self, text):
            return MapVisionResult({"observations": [
                {"kind": "room", "description": "Stone hall", "location": "Hall",
                 "quote": "stone hall"},
                {"kind": "door", "description": "Door", "location": "Hall",
                 "quote": "missing door"},
            ]}, "qwen3:8b")

    app = _application(str(tmp_path))
    app.text_analysis = Model()
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "A stone hall", "error": ""},
    ])
    _, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
    )
    adventure_id = response["adventure"]["id"]
    status, response = app.handle(
        "POST", f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/text-blueprint", {},
    )
    stages = response["adventure"]["analysis_stages"]
    assert status == 200
    assert stages["text_analysis"]["status"] == "failed"
    assert "unsupported source evidence" in stages["text_analysis"]["error"]
    blueprint = stages["blueprint"]["result"]
    assert blueprint["partial"] is True
    assert [item["description"] for item in blueprint["locations"][0]["components"]] == ["Stone hall"]


def test_evidence_review_validates_revisions_and_reassembles_persistently(tmp_path, monkeypatch) -> None:
    from quest.map_vision import MapVisionError, MapVisionResult

    class Model:
        fail_conflicts = True

        def identify_conflicts(self, components):
            if self.fail_conflicts:
                self.fail_conflicts = False
                raise MapVisionError("Conflict analysis unavailable")
            return MapVisionResult({"conflicts": []}, "qwen3:8b")

        def analyze_text(self, text):
            return MapVisionResult({"observations": [
                {"kind": "room", "description": "Stone hall", "location": "Hall", "quote": "stone hall"},
                {"kind": "door", "description": "Door", "location": "Hall", "quote": "missing door"},
                {"kind": "table", "description": "Table", "location": "Hall", "quote": "missing table"},
            ]}, "qwen3:8b")

    app = _application(str(tmp_path))
    app.text_analysis = Model()
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "A stone hall with a door", "error": ""},
    ])
    _, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
    )
    adventure_id = response["adventure"]["id"]
    prefix = f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis"
    _, response = app.handle("POST", prefix + "/text-blueprint", {})
    adventure = response["adventure"]
    result = adventure["analysis_stages"]["text_analysis"]["result"]
    chunk = result["chunks"][0]
    assert chunk["passage"] == "A stone hall with a door"
    assert [item["reason"] for item in chunk["rejected_observations"]] == [
        "Text observation quote must occur in the passage",
        "Text observation quote must occur in the passage",
    ]
    review = {
        "id": chunk["rejected_observations"][0]["id"],
        "analysis_revision": result["analysis_revision"],
        "source_revision": adventure["source_revision"],
        "action": "correct",
        "quote": "DOOR",
    }
    assert app.handle("POST", prefix + "/evidence-review", review)[0] == 400
    review["quote"] = "door"
    status, response = app.handle("POST", prefix + "/evidence-review", review)
    assert status == 200
    adventure = response["adventure"]
    stage = adventure["analysis_stages"]["text_analysis"]
    assert stage["status"] == "failed"
    assert stage["result"]["chunks"][0]["observations"][-1]["source_page"] == 1
    assert adventure["analysis_stages"]["blueprint"]["result"]["partial"]
    review["id"] = chunk["rejected_observations"][1]["id"]
    review["action"] = "discard"
    del review["quote"]
    assert app.handle("POST", prefix + "/evidence-review", review)[0] == 400
    review["analysis_revision"] = stage["result"]["analysis_revision"]
    status, response = app.handle("POST", prefix + "/evidence-review", review)
    assert status == 200
    adventure = response["adventure"]
    assert adventure["analysis_stages"]["text_analysis"]["status"] == "complete"
    assert "Conflict analysis unavailable" in adventure["analysis_stages"]["blueprint"]["error"]
    assert adventure["analysis_stages"]["blueprint"]["result"]["partial"]
    assert [component["description"] for component in adventure["analysis_stages"]["blueprint"]["result"]["locations"][0]["components"]] == [
        "Stone hall", "Door",
    ]
    reloaded = _application(str(tmp_path))._find_adventure("dnd35-core", adventure_id)
    assert reloaded["analysis_stages"]["text_analysis"] == adventure["analysis_stages"]["text_analysis"]
    _, response = app.handle("POST", prefix + "/blueprint", {})
    assert "Conflict analysis unavailable" not in response["adventure"]["analysis_stages"]["blueprint"]["result"]["errors"]
    legacy = app._find_adventure("dnd35-core", adventure_id)
    legacy_result = legacy["analysis_stages"]["text_analysis"]["result"]
    del legacy_result["analysis_revision"]
    legacy_result["chunks"][0].pop("rejected_observations")
    app._write_adventure("dnd35-core", legacy)
    assert app.handle("POST", prefix + "/evidence-review", review)[0] == 400
    status, response = app.handle("POST", prefix + "/text-analysis", {})
    assert status == 200
    assert len(response["adventure"]["analysis_stages"]["text_analysis"]["result"]["chunks"][0]["rejected_observations"]) == 2


def test_scanned_pdf_saved_before_text_extraction(tmp_path) -> None:
    app = _application(str(tmp_path))
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    output = BytesIO()
    writer.write(output)
    pdf = output.getvalue()

    def extract(data):
        record = app._list_adventures("dnd35-core")[0]
        assert (tmp_path / "adventures" / "dnd35-core" / record["id"] / "source.pdf").read_bytes() == data
        return [{"page": 1, "method": "ocr", "text": "", "error": "OCR unavailable"}]

    with patch("clients.creation_service.extract_pdf_pages", side_effect=extract):
        status, response = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(pdf).decode("ascii")},
        )
    assert status == 201
    stage = response["adventure"]["analysis_stages"]["extraction"]
    assert stage["status"] == "failed"
    assert "OCR" in stage["error"]
    assert stage["result"][0]["method"] == "ocr"
    adventure_id = response["adventure"]["id"]
    with patch("clients.creation_service.extract_pdf_pages", return_value=[
        {"page": 1, "method": "ocr", "text": "# Quest: Recovered", "error": ""}
    ]):
        status, response = app.handle(
            "POST", f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/extraction", {}
        )
    assert status == 200
    assert response["adventure"]["analysis_stages"]["extraction"]["status"] == "complete"
    assert (tmp_path / "adventures" / "dnd35-core" / adventure_id / "source.txt").read_text() == "# Quest: Recovered"


def test_partial_ocr_results_are_retained_and_marked_incomplete(tmp_path) -> None:
    app = _application(str(tmp_path))
    pages = [
        {"page": 1, "method": "native", "text": "# Quest: Native", "error": ""},
        {"page": 2, "method": "ocr", "text": "", "error": "OCR unavailable"},
    ]
    with patch("clients.creation_service.extract_pdf_pages", return_value=pages):
        status, response = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
        )
    assert status == 201
    adventure = response["adventure"]
    stage = adventure["analysis_stages"]["extraction"]
    assert stage["status"] == "failed"
    assert stage["result"] == pages
    assert "Page 2" in stage["error"]
    status, text = app.handle("GET", f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/text")
    assert status == 200
    assert text == {"text": "# Quest: Native", "complete": False}


def test_changed_extraction_marks_dependent_results_stale(tmp_path) -> None:
    app = _application(str(tmp_path))
    with patch("clients.creation_service.extract_pdf_pages", return_value=[
        {"page": 1, "method": "native", "text": "# Quest: Original", "error": ""}
    ]):
        _, response = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
        )
    adventure_id = response["adventure"]["id"]
    app._run_adventure_stage("dnd35-core", adventure_id, "text_analysis", lambda data: {"saved": True})
    app._run_adventure_stage("dnd35-core", adventure_id, "blueprint", lambda data: {"saved": True})
    with patch("clients.creation_service.extract_pdf_pages", return_value=[
        {"page": 1, "method": "ocr", "text": "# Quest: Recovered", "error": ""}
    ]):
        status, response = app.handle(
            "POST", f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/extraction", {}
        )
    assert status == 200
    for name in ("text_analysis", "blueprint"):
        stage = response["adventure"]["analysis_stages"][name]
        assert stage["status"] == "pending"
        assert stage["result"] == {"saved": True}
        assert "retry required" in stage["error"]


def test_running_asset_generation_is_retryable_after_restart(tmp_path) -> None:
    app = _application(str(tmp_path))
    with patch("clients.creation_service.extract_pdf_pages", return_value=[
        {"page": 1, "method": "native", "text": "# Quest: Test", "error": ""}
    ]):
        _, response = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
        )
    adventure = response["adventure"]
    adventure["asset_generation"] = {"status": "running", "job_id": "interrupted", "proposals": []}
    app._write_adventure("dnd35-core", adventure)
    restarted = _application(str(tmp_path))
    recovered = restarted._find_adventure("dnd35-core", adventure["id"])
    assert recovered["asset_generation"]["status"] == "failed"
    assert "interrupted" in recovered["asset_generation"]["error"]


def test_running_scene_generation_is_retryable_after_restart(tmp_path) -> None:
    app = _application(str(tmp_path))
    with patch("clients.creation_service.extract_pdf_pages", return_value=[
        {"page": 1, "method": "native", "text": "# Quest: Test", "error": ""}
    ]):
        _, response = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
        )
    adventure = response["adventure"]
    adventure["scene_generation"] = {"status": "running", "job_id": "interrupted", "drafts": []}
    app._write_adventure("dnd35-core", adventure)
    restarted = _application(str(tmp_path))
    recovered = restarted._find_adventure("dnd35-core", adventure["id"])
    assert recovered["scene_generation"]["status"] == "failed"
    assert "interrupted" in recovered["scene_generation"]["error"]


def test_stage_results_survive_failure_retry_and_restart(tmp_path) -> None:
    app = _application(str(tmp_path))
    status, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
    )
    assert status == 201
    adventure_id = response["adventure"]["id"]
    app._run_adventure_stage("dnd35-core", adventure_id, "text_analysis", lambda data: {"text": "kept"})
    with pytest.raises(ValueError, match="unavailable"):
        app._run_adventure_stage(
            "dnd35-core", adventure_id, "image_analysis",
            lambda data: (_ for _ in ()).throw(ValueError("unavailable")),
        )
    app._run_adventure_stage("dnd35-core", adventure_id, "image_analysis", lambda data: {"maps": 1})
    record = app._find_adventure("dnd35-core", adventure_id)
    assert record["analysis_stages"]["text_analysis"]["result"] == {"text": "kept"}
    assert record["analysis_stages"]["image_analysis"]["result"] == {"maps": 1}
    record["analysis_stages"]["blueprint"]["status"] = "running"
    app._write_adventure("dnd35-core", record)
    restarted = _application(str(tmp_path))
    stages = restarted._find_adventure("dnd35-core", adventure_id)["analysis_stages"]
    assert stages["blueprint"]["status"] == "failed"
    assert "interrupted" in stages["blueprint"]["error"]
    assert stages["image_analysis"]["result"] == {"maps": 1}


def test_stage_concurrency_and_review_changes_are_protected(tmp_path) -> None:
    app = _application(str(tmp_path))
    _, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"pdf_base64": base64.b64encode(_pdf_with_text("# Quest: Test")).decode("ascii")},
    )
    adventure_id = response["adventure"]["id"]
    started, release = threading.Event(), threading.Event()
    errors = []

    def worker(data):
        started.set()
        assert release.wait(5)
        return {"result": True}

    def run():
        try:
            app._run_adventure_stage("dnd35-core", adventure_id, "extraction", worker)
        except ValueError as error:
            errors.append(str(error))

    thread = threading.Thread(target=run)
    thread.start()
    try:
        assert started.wait(5)
        with pytest.raises(ValueError, match="already running"):
            app._run_adventure_stage("dnd35-core", adventure_id, "image_analysis", worker)
        assert app.handle("DELETE", f"/api/rulesets/dnd35-core/adventures/{adventure_id}")[0] == 400
        record = app._find_adventure("dnd35-core", adventure_id)
        record["starting_location"] = "narrative"
        app._write_adventure("dnd35-core", record)
    finally:
        release.set()
        thread.join(timeout=5)
    assert errors and "changed during analysis" in errors[0]
    record = app._find_adventure("dnd35-core", adventure_id)
    assert record["starting_location"] == "narrative"
    assert record["analysis_stages"]["extraction"]["status"] == "failed"


def test_legacy_pdf_is_retained_before_retry_analysis(tmp_path) -> None:
    app = _application(str(tmp_path))
    _, response = app.handle(
        "POST", "/api/rulesets/dnd35-core/adventures/ingest",
        {"text": "# Quest: Legacy"},
    )
    adventure = response["adventure"]
    adventure["map_analysis"] = {"warnings": [], "has_pdf_source": False}
    app._write_adventure("dnd35-core", adventure)
    pdf = _pdf_with_text("# Quest: Legacy")

    def fail(data):
        source = tmp_path / "adventures" / "dnd35-core" / adventure["id"] / "source.pdf"
        assert source.read_bytes() == data
        raise ValueError("unavailable")

    with patch.object(app, "_analyze_pdf_maps", side_effect=fail):
        status, _ = app.handle(
            "POST", f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analyze-maps',
            {"pdf_base64": base64.b64encode(pdf).decode("ascii")},
        )
    assert status == 400
    assert app._find_adventure("dnd35-core", adventure["id"])["map_analysis"]["has_pdf_source"]


def test_ruleset_adventure_api_persists_and_scopes_text_adventures() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, dnd = app.handle(
            "POST",
            "/api/rulesets/dnd35-core/adventures/ingest",
            {
                "text": (
                    "# Quest: The Village Watch\n"
                    "Required Level: 3\n"
                    "Party Size: 4\n"
                    "A village outpost offers supplies."
                )
            },
        )
        assert status == 201
        dnd_adventure = dnd["adventure"]

        status, dark_heresy = app.handle(
            "POST",
            "/api/rulesets/dark-heresy-core/adventures/ingest",
            {"text": "# Quest: The Ash Station\nRequired Level: 2"},
        )
        assert status == 201
        dark_adventure = dark_heresy["adventure"]

        status, dnd_list = app.handle(
            "GET",
            "/api/rulesets/dnd35-core/adventures",
        )
        assert status == 200
        assert [item["id"] for item in dnd_list["adventures"]] == [
            dnd_adventure["id"]
        ]
        assert dnd_adventure["ruleset_id"] == "dnd35-core"
        assert dnd_adventure["required_level"] == 3
        assert dnd_adventure["party_size"] == 4
        assert dnd_adventure["shop_tier"] == "basic"
        assert dnd_adventure["shop_inventory"]

        status, dark_list = app.handle(
            "GET",
            "/api/rulesets/dark-heresy-core/adventures",
        )
        assert status == 200
        assert [item["id"] for item in dark_list["adventures"]] == [
            dark_adventure["id"]
        ]


def test_ruleset_adventure_api_ingests_base64_pdf() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        pdf_data = _pdf_with_text("# Quest: PDF Adventure")

        status, response = app.handle(
            "POST",
            "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(pdf_data).decode("ascii")},
        )

        assert status == 201
        assert response["adventure"]["title"] == "PDF Adventure"

        status, error = app.handle(
            "POST",
            "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": "!!!!"},
        )
        assert status == 400
        assert error["error"]["code"] == "invalid-request"


def test_journey_presentation_and_complete_text_are_available_separately() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        route = "/api/rulesets/dnd35-core/adventures"
        source = (
            "# Quest: Vault\nSynopsis: A scout seeks a lost seal.\n"
            "## Area 1\nA secret waits behind the door.\n"
        )
        status, response = app.handle("POST", route + "/ingest", {"text": source})
        assert status == 201
        adventure = response["adventure"]
        assert adventure["presentation"] == "A scout seeks a lost seal."
        assert "secret waits" not in adventure["presentation"]
        app = _application(directory)
        status, text = app.handle("GET", f"{route}/{adventure['id']}/text")
        assert status == 200 and text == {"text": source, "complete": True}
        assert app.handle(
            "GET", f"/api/rulesets/dark-heresy-core/adventures/{adventure['id']}/text"
        )[0] == 404
        asset_directory = Path(directory) / "adventures" / "dnd35-core" / adventure["id"]
        assert app.handle("DELETE", f"{route}/{adventure['id']}")[0] == 200
        assert not asset_directory.exists()


def test_existing_pdf_and_legacy_journey_text_fallback() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        route = "/api/rulesets/dnd35-core/adventures"
        pdf = _pdf_with_text("# Quest: PDF\nA secret room lies beyond.")
        _, response = app.handle("POST", route + "/ingest", {
            "pdf_base64": base64.b64encode(pdf).decode("ascii"),
        })
        adventure = response["adventure"]
        root = Path(directory) / "adventures" / "dnd35-core"
        (root / adventure["id"] / "source.txt").unlink()
        status, text = app.handle("GET", f"{route}/{adventure['id']}/text")
        assert status == 200 and text["complete"] is True
        assert "secret room" in text["text"]
        record_path = root / f"{adventure['id']}.json"
        adventure.pop("presentation")
        adventure["map_analysis"]["has_pdf_source"] = False
        record_path.write_text(json.dumps(adventure))
        status, text = app.handle("GET", f"{route}/{adventure['id']}/text")
        assert status == 200 and not text["complete"]
        assert text["text"] == adventure["description"]
        assert "presentation" in app.handle("GET", route)[1]["adventures"][0]


def test_journey_preview_is_bounded_and_preserves_explicit_synopsis() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        source = "# Quest: Test\nIntroduction\n\n" + ("A long journey awaits. " * 100)
        _, response = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {"text": source})
        preview = response["adventure"]["presentation"]
        assert 0 < len(preview) <= 360
        assert preview.endswith(".")
        assert "Introduction" not in preview


def test_pdf_metadata_ranges_persist_and_party_size_is_selectable() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        manifest, _, _ = app._resolve_ruleset("dnd35-core")
        character = templates_from_package(manifest, ruleset_id="dnd35-core")[0].apply(
            character_id="range-hero", name="Hero"
        )
        app.store.save_character(character)
        pdf = _pdf_with_text(
            "The Vault\nA short adventure for 2-4 characters of levels 3-5."
        )
        status, response = app.handle(
            "POST", "/api/rulesets/dnd35-core/adventures/ingest",
            {"pdf_base64": base64.b64encode(pdf).decode("ascii")},
        )
        assert status == 201
        adventure = response["adventure"]
        assert adventure["title"] == "The Vault"
        assert adventure["required_level"] is None
        assert (adventure["recommended_level_min"], adventure["recommended_level_max"]) == (3, 5)
        assert (adventure["party_size"], adventure["party_size_max"]) == (2, 4)
        status, listed = _application(directory).handle(
            "GET", "/api/rulesets/dnd35-core/adventures"
        )
        assert status == 200
        assert listed["adventures"][0]["recommended_level_max"] == 5
        assert listed["adventures"][0]["party_size_max"] == 4
        route = f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/party"
        status, party = app.handle(
            "POST", route, {"character_id": character.character_id, "party_size": 3}
        )
        assert status == 200
        assert party["party"]["party_size"] == 3
        assert party["party"]["primary_level"] == 1
        for invalid in [1, 5, True, None, "3"]:
            status, _ = app.handle(
                "POST", route, {"character_id": character.character_id, "party_size": invalid}
            )
            assert status == 400


def test_adventure_party_api_reuses_the_primary_characters_campaign() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        manifest, _, _ = app._resolve_ruleset("dnd35-core")
        templates = templates_from_package(
            manifest,
            ruleset_id="dnd35-core",
        )
        assert templates
        character = templates[0].apply(
            character_id="primary-character",
            name="Primary Character",
        )
        app.store.save_character(character)

        status, ingested = app.handle(
            "POST",
            "/api/rulesets/dnd35-core/adventures/ingest",
            {"text": "# Quest: The First Journey\nRequired Level: 1\nParty Size: 2"},
        )
        assert status == 201
        adventure_id = ingested["adventure"]["id"]
        route = f"/api/rulesets/dnd35-core/adventures/{adventure_id}/party"
        status, first = app.handle(
            "POST",
            route,
            {"character_id": character.character_id},
        )
        assert status == 200
        assert first["party"]["primary_character_id"] == character.character_id
        assert first["party"]["party_size"] == 2
        assert first["party"]["npcs"][0]["player_controlled"] is False

        status, repeated = app.handle(
            "POST",
            route,
            {"character_id": character.character_id},
        )
        assert status == 200
        assert repeated["party"]["campaign_id"] == first["party"]["campaign_id"]
        assert repeated["party"]["npcs"][0]["id"] == first["party"]["npcs"][0]["id"]


def test_delete_draft_does_not_require_its_package_version() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Unavailable package"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        record_path = Path(directory) / "drafts" / f"{draft_id}.json"
        record = json.loads(record_path.read_text())
        record["package_versions"]["dnd35-core"] = "missing-version"
        record_path.write_text(json.dumps(record))

        status, deleted = app.handle("DELETE", f"/api/drafts/{draft_id}")

        assert status == 200
        assert deleted == {"deleted": draft_id}
        assert not record_path.exists()


def test_delete_adventure_removes_only_its_record_assets_and_cached_parties() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        route = "/api/rulesets/dnd35-core/adventures"
        _, created = app.handle("POST", route + "/ingest", {"text": "# Quest: Delete me"})
        _, other = app.handle("POST", route + "/ingest", {"text": "# Quest: Keep me"})
        adventure_id = created["adventure"]["id"]
        other_id = other["adventure"]["id"]
        root = Path(directory) / "adventures" / "dnd35-core"
        assets = root / adventure_id
        (assets / "map.png").write_bytes(b"map")
        app._journey_parties[("dnd35-core", adventure_id, "hero")] = {}
        app._journey_parties[("dnd35-core", other_id, "hero")] = {}

        assert app.handle("DELETE", f"/api/rulesets/dark-heresy-core/adventures/{adventure_id}")[0] == 404
        assert assets.exists()
        status, response = app.handle("DELETE", f"{route}/{adventure_id}")
        assert (status, response) == (200, {"deleted": adventure_id})
        assert not assets.exists()
        assert not (root / f"{adventure_id}.json").exists()
        assert (root / f"{other_id}.json").exists()
        assert ("dnd35-core", adventure_id, "hero") not in app._journey_parties
        assert ("dnd35-core", other_id, "hero") in app._journey_parties
        assert app.handle("DELETE", f"{route}/{adventure_id}")[0] == 404
        assert [item["id"] for item in app.handle("GET", route)[1]["adventures"]] == [other_id]


def test_delete_adventure_rejects_active_sessions_and_symlinked_assets() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        route = "/api/rulesets/dnd35-core/adventures"
        _, created = app.handle("POST", route + "/ingest", {"text": "# Quest: Protected"})
        adventure = created["adventure"]
        adventure_id = adventure["id"]
        record = Path(directory) / "adventures" / "dnd35-core" / f"{adventure_id}.json"
        app._journey_sessions["active"] = SimpleNamespace(adventure=adventure)
        status, error = app.handle("DELETE", f"{route}/{adventure_id}")
        assert status == 400
        assert "active session" in error["error"]["message"]
        assert record.exists()
        del app._journey_sessions["active"]

        outside = Path(directory) / "unrelated"
        outside.mkdir()
        (outside / "keep").write_text("safe")
        (record.parent / adventure_id / "source.txt").unlink()
        (record.parent / adventure_id).rmdir()
        (record.parent / adventure_id).symlink_to(outside, target_is_directory=True)
        assert app.handle("DELETE", f"{route}/{adventure_id}")[0] == 500
        assert record.exists()
        assert (outside / "keep").read_text() == "safe"


def test_draft_exposes_only_compatible_portrait_packs_without_rules_dependencies() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        expected = {
            "dnd35-core": {
                "portrait-pack.dnd35-original",
                "portrait-pack.open-original-expansion",
            },
            "dark-heresy-core": {
                "portrait-pack.dark-heresy-original",
                "portrait-pack.open-original-expansion",
            },
        }

        for ruleset_id, expected_pack_ids in expected.items():
            _, package_versions, _ = app._resolve_ruleset(ruleset_id)
            status, response = app.handle(
                "POST",
                "/api/drafts",
                {"ruleset_id": ruleset_id, "name": "Portrait Test"},
            )

            assert status == 201
            assert {pack["id"] for pack in response["portrait_packs"]} == (
                expected_pack_ids
            )
            assert response["draft"]["package_versions"] == package_versions
            portraits = [
                portrait
                for pack in response["portrait_packs"]
                for portrait in pack["portraits"]
            ]
            assert all(
                portrait["asset_reference"]
                == f'{portrait["id"]}@{portrait["revision"]}'
                for portrait in portraits
            )


def test_selected_portrait_revision_survives_draft_reload() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Portrait Test"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        original_choices = created["draft"]["choices"]
        original_abilities = created["draft"]["abilities"]
        portrait_reference = "portrait.expansion.veteran@1"

        status, applied = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "portrait", "value": portrait_reference},
        )
        assert status == 200
        assert applied["draft"]["choices"] == original_choices
        assert applied["draft"]["abilities"] == original_abilities

        resumed_app = _application(directory)
        status, resumed = resumed_app.handle("GET", f"/api/drafts/{draft_id}")

        assert status == 200
        portrait_value = next(
            value
            for value in resumed["field_values"]
            if value["field_id"] == "portrait"
        )
        assert portrait_value["text_value"] == portrait_reference
        assert resumed["draft"]["choices"] == original_choices
        assert resumed["draft"]["abilities"] == original_abilities


def test_creation_service_lists_flows_and_runs_template_to_board() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, response = app.handle("GET", "/api/rulesets")
        assert status == 200
        packages = {item["id"]: item for item in response["rulesets"]}
        assert set(packages) == {"dnd35-core", "dark-heresy-core"}
        assert packages["dnd35-core"]["theme"]["tokens"]["accent"] == "#D5AE67"
        assert packages["dnd35-core"]["theme"]["assets"] == [
            {"slot": "board_frame", "asset": "theme.dnd35.frame@1"},
            {"slot": "display_font", "asset": "theme.cinzel@1"},
            {"slot": "metal_trim", "asset": "theme.dnd35.metal@1"},
            {"slot": "ui_background", "asset": "theme.dnd35.wood@1"},
            {"slot": "ui_control", "asset": "theme.dnd35.wood@1"},
            {"slot": "ui_control_active", "asset": "theme.dnd35.wood-active@1"},
            {"slot": "ui_control_hover", "asset": "theme.dnd35.wood-hover@1"},
            {"slot": "ui_panel", "asset": "theme.dnd35.wood@1"},
        ]
        assert packages["dnd35-core"]["theme"]["diagnostics"] == []
        assert packages["dark-heresy-core"]["theme"]["assets"] == [
            {"slot": "display_font", "asset": "theme.medievalsharp@1"}
        ]
        for ruleset_id in packages:
            status, ruleset_flow = app.handle(
                "GET",
                f"/api/rulesets/{ruleset_id}/flow",
            )
            assert status == 200
            package_flow = app._resolve_ruleset(ruleset_id)[0]["creation_flow"]
            steps = ruleset_flow["creation_flow"]["steps"]
            assert [step["id"] for step in steps] == [
                "gender-presentation",
                *[step["id"] for step in package_flow["steps"]],
            ]
            assert steps[0]["fields"] == [
                {
                    "id": "gender_presentation",
                    "label": "Gender presentation",
                    "type": "presentation",
                    "slot": "gender_presentation",
                    "required": True,
                }
            ]
        status, flow = app.handle("GET", "/api/rulesets/dnd35-core/flow")
        assert status == 200
        assert flow["creation_flow"]["steps"][1]["id"] == "abilities"
        race_field = flow["creation_flow"]["steps"][2]["fields"][0]
        race_options = {
            choice["id"]: choice for choice in race_field["options"]
        }
        assert {
            option_id: option["label"]
            for option_id, option in race_options.items()
            if not option["parent_id"]
        } == {
            "race.dwarf": "Dwarf",
            "race.elf": "Elf",
            "race.gnome": "Gnome",
            "race.half-elf": "Half-Elf",
            "race.half-orc": "Half-Orc",
            "race.halfling": "Halfling",
            "race.human": "Human",
        }
        assert {
            option["label"]
            for option in race_options.values()
            if option["parent_id"] == "race.elf"
        } == {
            "High Elf",
            "Gray Elf",
            "Wild Elf",
            "Wood Elf",
            "Aquatic Elf",
            "Drow",
        }
        class_field = flow["creation_flow"]["steps"][3]["fields"][0]
        assert {
            option["id"]: option["label"]
            for option in class_field["options"]
            if not option["parent_id"]
        } == {
            "class.barbarian": "Barbarian",
            "class.bard": "Bard",
            "class.cleric": "Cleric",
            "class.druid": "Druid",
            "class.fighter": "Fighter",
            "class.monk": "Monk",
            "class.paladin": "Paladin",
            "class.ranger": "Ranger",
            "class.rogue": "Rogue",
            "class.sorcerer": "Sorcerer",
            "class.wizard": "Wizard",
        }
        assert {
            option["id"]: option["label"]
            for option in class_field["options"]
            if option["parent_id"] == "class.wizard"
        } == {
            "class.wizard.abjurer": "Abjurer",
            "class.wizard.conjurer": "Conjurer",
            "class.wizard.diviner": "Diviner",
            "class.wizard.enchanter": "Enchanter",
            "class.wizard.evoker": "Evoker",
            "class.wizard.illusionist": "Illusionist",
            "class.wizard.necromancer": "Necromancer",
            "class.wizard.transmuter": "Transmuter",
        }
        skills_field = flow["creation_flow"]["steps"][4]["fields"][0]
        assert skills_field["skill_selection"] == "ranks"
        assert len(skills_field["options"]) >= 35
        assert all(option["label"] and option["detail"] for option in skills_field["options"])
        assert "skill.appraise" in {option["id"] for option in skills_field["options"]}
        feats_field = flow["creation_flow"]["steps"][5]["fields"][0]
        assert feats_field["max_selections"] == 1
        feat_options = {option["id"]: option for option in feats_field["options"]}
        assert len(feat_options) >= 100
        assert feat_options["feat.power-attack"]["label"] == "Power Attack"
        assert all(
            option["description"].strip()
            for option in feat_options.values()
        )
        assert feat_options["feat.cleave"]["prerequisites"] == [
            {"rule": "strength", "minimum": 13},
            {
                "rule": "feat",
                "definition_id": "feat.power-attack",
                "description": "Power Attack",
            },
        ]

        status, draft_response = app.handle(
            "POST",
            "/api/drafts",
            {
                "ruleset_id": "dnd35-core",
                "name": "Arannis",
                "template_id": "template.defensive-fighter",
            },
        )
        assert status == 201
        draft = draft_response["draft"]
        assert draft["template_id"] == "template.defensive-fighter"
        draft_id = draft["id"]

        status, presentation = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "male"},
        )
        assert status == 200

        status, selected_race = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.elf.wood"},
        )
        assert status == 200
        assert selected_race["draft"]["choices"]["race"] == ["race.elf.wood"]
        status, selected_subclass = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "class", "value": "class.wizard.abjurer"},
        )
        assert status == 200
        assert selected_subclass["draft"]["choices"]["class"] == [
            "class.wizard.abjurer"
        ]

        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert resumed["current_step"] == "gender-presentation"
        assert resumed["review"]["can_finalize"] is False

        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "strength", "value": 18},
        )
        assert status == 200
        assert updated["draft"]["provenance"]["abilities"]["strength"] == "user"

        skill_ranks = [
            {"skill_id": "skill.concentration", "ranks": 4},
            {"skill_id": "skill.spellcraft", "ranks": 4},
        ]
        status, skill_update = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "skills", "value": skill_ranks},
        )
        assert status == 200
        allocation = next(
            value["skill_allocation"]
            for value in skill_update["field_values"]
            if value["field_id"] == "skills"
        )
        assert allocation["class_name"] == "Wizard"
        assert allocation["available_points"] == 8
        assert allocation["spent_points"] == 8

        status, reviewed = app.handle("POST", f"/api/drafts/{draft_id}/review")
        assert status == 200
        assert reviewed["can_finalize"] is True
        assert reviewed["package_versions"] == {"dnd35-core": "1.0.0"}

        status, finalized = app.handle("POST", f"/api/drafts/{draft_id}/finalize")
        assert status == 200
        character_id = finalized["character"]["id"]

        status, started = app.handle(
            "POST",
            f"/api/characters/{character_id}/start",
        )
        assert status == 200
        assert started["snapshot"]["controller_id"] == "local-human"
        entities = {entity["id"]: entity for entity in started["snapshot"]["entities"]}
        assert entities[character_id]["position"] == {"x": 2, "y": 1, "z": 0}
        assert "npc-1" in entities
        assert started["theme"] == updated["theme"]


def test_draft_step_selection_validates_and_persists_package_steps() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Step Navigator"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        assert created["current_step"] == "gender-presentation"
        assert created["draft"]["current_step_id"] == "gender-presentation"
        assert created["requires_gender_presentation"] is True

        status, blocked = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/step",
            {"step_id": "abilities"},
        )
        assert status == 400
        assert "before continuing" in blocked["error"]["message"]

        status, invalid_presentation = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "unspecified"},
        )
        assert status == 400
        assert invalid_presentation["error"]["code"] == "invalid-request"

        status, selected_presentation = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "female"},
        )
        assert status == 200
        assert (
            selected_presentation["draft"]["presentation"]["gender_presentation"]
            == "female"
        )
        assert selected_presentation["model_recipe"]["gender_presentation"] == "female"
        assert next(
            value
            for value in selected_presentation["field_values"]
            if value["field_id"] == "gender_presentation"
        )["text_value"] == "female"

        status, selected = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.human"},
        )
        assert status == 200

        status, navigated = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/step",
            {"step_id": "feats"},
        )
        assert status == 200
        assert navigated["current_step"] == "feats"
        assert navigated["draft"]["current_step_id"] == "feats"
        assert navigated["draft"]["choices"]["race"] == ["race.human"]

        status, invalid = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/step",
            {"step_id": "not-a-package-step"},
        )
        assert status == 400
        assert invalid["error"]["code"] == "invalid-request"

        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert resumed["current_step"] == "feats"
        assert resumed["draft"]["current_step_id"] == "feats"
        assert resumed["draft"]["choices"]["race"] == ["race.human"]
        assert resumed["draft"]["presentation"]["gender_presentation"] == "female"


def test_creation_service_uses_generic_flows_and_validation_for_dark_heresy() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, flow = app.handle(
            "GET",
            "/api/rulesets/dark-heresy-core/flow",
        )
        assert status == 200
        assert flow["creation_flow"].get("score_groups", []) == []
        numeric_fields = [
            field
            for step in flow["creation_flow"]["steps"]
            for field in step["fields"]
            if field["type"] == "number"
        ]
        assert numeric_fields
        assert all("roll" not in field for field in numeric_fields)

        status, response = app.handle(
            "POST",
            "/api/drafts",
            {
                "ruleset_id": "dark-heresy-core",
                "name": "Kaelen",
                "template_id": "template.guardsman-scout",
                "policy": "strict",
            },
        )
        assert status == 201
        draft_id = response["draft"]["id"]
        assert response["current_step"] == "gender-presentation"
        assert response["review"]["can_finalize"] is False
        status, selected = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "male"},
        )
        assert status == 200
        assert selected["review"]["can_finalize"] is True
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/roll",
            {"field_id": numeric_fields[0]["id"]},
        )
        assert status == 400
        assert "does not support rolling" in error["error"]["message"]
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/roll-group",
            {"group_id": "ability-scores"},
        )
        assert status == 400
        assert "Unknown ability score group" in error["error"]["message"]

        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert resumed["draft"]["package_versions"] == {
            "dark-heresy-core": "1.0.0"
        }
        status, finalized = app.handle("POST", f"/api/drafts/{draft_id}/finalize")
        assert status == 200
        assert finalized["character"]["package_versions"] == {
            "dark-heresy-core": "1.0.0"
        }
        character_id = finalized["character"]["id"]
        status, started = app.handle(
            "POST",
            f"/api/characters/{character_id}/start",
        )
        assert status == 200
        assert started["theme"]["tokens"]["accent"] == "#A7463D"
        assert started["snapshot"]["controller_id"] == "local-human"
        entities = {entity["id"]: entity for entity in started["snapshot"]["entities"]}
        assert entities[character_id]["position"] == {"x": 2, "y": 1, "z": 0}
        assert "npc-1" in entities


def test_creation_service_uses_skill_ranks_for_dnd_and_training_for_dark_heresy() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, dnd_flow = app.handle(
            "GET",
            "/api/rulesets/dnd35-core/flow",
        )
        assert status == 200
        dnd_skills = next(
            field
            for step in dnd_flow["creation_flow"]["steps"]
            for field in step["fields"]
            if field["id"] == "skills"
        )
        assert dnd_skills["skill_selection"] == "ranks"
        assert len(dnd_skills["options"]) == 45
        assert {
            option["label"] for option in dnd_skills["options"]
        } >= {
            "Appraise",
            "Bluff",
            "Climb",
            "Disable Device",
            "Knowledge (Arcana)",
            "Listen",
            "Search",
            "Speak Language (one point per language)",
            "Use Magic Device",
        }

        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Skill Expert"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "male"},
        )
        assert status == 200
        for field_id, value in (
            ("strength", 10),
            ("dexterity", 10),
            ("constitution", 10),
            ("intelligence", 10),
            ("wisdom", 10),
            ("charisma", 10),
            ("race", "race.human"),
            ("class", "class.rogue"),
        ):
            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": field_id, "value": value},
            )
            assert status == 200

        incomplete = [
            {"skill_id": "skill.hide", "ranks": 4},
            {"skill_id": "skill.climb", "ranks": 4},
        ]
        status, partial = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "skills", "value": incomplete},
        )
        assert status == 200
        assert partial["review"]["can_finalize"] is False
        assert any(
            "Spend all skill points" in issue["message"]
            for issue in partial["review"]["issues"]
        )

        allocation = [
            {"skill_id": "skill.hide", "ranks": 4},
            {"skill_id": "skill.climb", "ranks": 4},
            {"skill_id": "skill.listen", "ranks": 4},
            {"skill_id": "skill.move_silently", "ranks": 4},
            {"skill_id": "skill.search", "ranks": 4},
            {"skill_id": "skill.spot", "ranks": 4},
            {"skill_id": "skill.swim", "ranks": 4},
            {"skill_id": "skill.use_magic_device", "ranks": 2},
            {"skill_id": "skill.heal", "ranks": 1.5},
            {"skill_id": "skill.concentration", "ranks": 1.5},
        ]
        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "skills", "value": allocation},
        )
        assert status == 200
        assert updated["draft"]["skill_ranks"] == {
            "skill.hide": 4.0,
            "skill.climb": 4.0,
            "skill.listen": 4.0,
            "skill.move_silently": 4.0,
            "skill.search": 4.0,
            "skill.spot": 4.0,
            "skill.swim": 4.0,
            "skill.use_magic_device": 2.0,
            "skill.heal": 1.5,
            "skill.concentration": 1.5,
        }
        points = next(
            value["skill_allocation"]
            for value in updated["field_values"]
            if value["field_id"] == "skills"
        )
        assert points["available_points"] == points["spent_points"] == 36
        assert updated["review"]["can_finalize"] is True

        status, error = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {
                "field_id": "skills",
                "value": allocation
                + [{"skill_id": "skill.heal", "ranks": 0.5}],
            },
        )
        assert status == 400
        assert "Duplicate skill rank entry" in error["error"]["message"]
        status, error = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {
                "field_id": "skills",
                "value": [
                    {"skill_id": "skill.hide", "ranks": 4},
                    {"skill_id": "skill.climb", "ranks": 4},
                    {"skill_id": "skill.listen", "ranks": 4},
                    {"skill_id": "skill.move_silently", "ranks": 4},
                    {"skill_id": "skill.search", "ranks": 4},
                    {"skill_id": "skill.spot", "ranks": 4},
                    {"skill_id": "skill.swim", "ranks": 4},
                    {"skill_id": "skill.use_magic_device", "ranks": 2},
                    {"skill_id": "skill.heal", "ranks": 3},
                ],
            },
        )
        assert status == 400
        assert "cross-class and is capped at 2" in error["error"]["message"]
        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert resumed["draft"]["skill_ranks"] == updated["draft"]["skill_ranks"]
        status, changed_class = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "class", "value": "class.fighter"},
        )
        assert status == 200
        assert changed_class["review"]["can_finalize"] is False
        status, restored_class = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "class", "value": "class.rogue"},
        )
        assert status == 200
        assert restored_class["review"]["can_finalize"] is True

        status, dark_heresy_flow = app.handle(
            "GET",
            "/api/rulesets/dark-heresy-core/flow",
        )
        assert status == 200
        dh_skills = next(
            field
            for step in dark_heresy_flow["creation_flow"]["steps"]
            for field in step["fields"]
            if field["id"] == "skills"
        )
        assert dh_skills["skill_selection"] == "trained"
        assert len(dh_skills["options"]) >= 40
        assert all(
            option["label"] and option["detail"] for option in dh_skills["options"]
        )
        dh_skill_options = {
            option["id"]: option for option in dh_skills["options"]
        }
        assert dh_skill_options["skill.command"]["trained_only"] is True
        assert dh_skill_options["skill.awareness"]["trained_only"] is False

        status, dh_draft = app.handle(
            "POST",
            "/api/drafts",
            {
                "ruleset_id": "dark-heresy-core",
                "name": "Trained Acolyte",
                "template_id": "template.guardsman-scout",
            },
        )
        assert status == 201
        dh_id = dh_draft["draft"]["id"]
        status, trained = app.handle(
            "PUT",
            f"/api/drafts/{dh_id}",
            {
                "field_id": "skills",
                "value": ["skill.awareness", "skill.command"],
            },
        )
        assert status == 200
        assert trained["draft"]["choices"]["skills"] == [
            "skill.awareness",
            "skill.command",
        ]
        assert trained["draft"]["skill_ranks"] == {}


def test_creation_service_returns_actionable_errors_for_invalid_inputs() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, error = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "missing-rpg", "name": "Test"},
        )
        assert status == 400
        assert "not installed" in error["error"]["message"]

        status, error = app.handle("PUT", "/api/drafts/../outside", {})
        assert status == 400
        assert "Record id" in error["error"]["message"]


def test_creation_service_rolls_and_rerolls_individual_ability_scores() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Test Adventurer"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "male"},
        )
        assert status == 200

        with patch("character.workflow.secrets.SystemRandom") as random_source:
            random_source.return_value.randint.side_effect = [6, 5, 2, 1]
            status, rolled = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/roll",
                {"field_id": "strength"},
            )
        assert status == 200
        strength_value = next(
            value for value in rolled["field_values"]
            if value["field_id"] == "strength"
        )
        assert strength_value["number_value"] == 13
        assert strength_value["roll_dice"] == [6, 5, 2, 1]
        assert strength_value["roll_dropped"] == [1]
        assert strength_value["roll_score"] == 13
        assert strength_value["roll_count"] == 1
        assert rolled["draft"]["provenance"]["abilities"]["strength"] == "rolled"

        with patch("character.workflow.secrets.SystemRandom") as random_source:
            random_source.return_value.randint.side_effect = [3, 4, 2, 1]
            status, rerolled = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/roll",
                {"field_id": "strength"},
            )
        assert status == 200
        rerolled_strength = next(
            value for value in rerolled["field_values"]
            if value["field_id"] == "strength"
        )
        assert rerolled_strength["number_value"] == 9
        assert rerolled_strength["roll_score"] == 9
        assert rerolled_strength["roll_count"] == 2
        assert rerolled["draft"]["provenance"]["abilities"]["strength"] == "rerolled"
        assert len(
            rerolled["draft"]["provenance"]["ability_rolls"]["strength"]
        ) == 2

        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert resumed["field_values"] == rerolled["field_values"]
        assert len(resumed["draft"]["ability_rolls"]["strength"]) == 2

        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/roll",
            {"field_id": "race"},
        )
        assert status == 400
        assert "does not support rolling" in error["error"]["message"]

        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/roll",
            {"field_id": "strength", "value": 18, "dice": [6, 6, 6, 6]},
        )
        assert status == 400
        assert "only field_id" in error["error"]["message"]


def test_creation_service_rolls_and_rerolls_ability_score_groups_atomically() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Set Roller"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "male"},
        )
        assert status == 200

        with patch("character.workflow.secrets.SystemRandom") as random_source:
            random_source.return_value.randint.side_effect = [6, 5, 2, 1] * 6
            status, rolled = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/roll-group",
                {"group_id": "ability-scores"},
            )
        assert status == 200
        values = {value["field_id"]: value for value in rolled["field_values"]}
        abilities = {
            "strength", "dexterity", "constitution",
            "intelligence", "wisdom", "charisma",
        }
        assert all(values[field_id]["number_value"] == 13 for field_id in abilities)
        assert all(values[field_id]["roll_dice"] == [6, 5, 2, 1] for field_id in abilities)
        assert all(values[field_id]["roll_dropped"] == [1] for field_id in abilities)
        assert all(values[field_id]["roll_count"] == 1 for field_id in abilities)

        with patch("character.workflow.secrets.SystemRandom") as random_source:
            random_source.return_value.randint.side_effect = [2, 4, 3, 1]
            status, individually_rerolled = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/roll",
                {"field_id": "strength"},
            )
        assert status == 200
        strength = next(
            value
            for value in individually_rerolled["field_values"]
            if value["field_id"] == "strength"
        )
        assert strength["number_value"] == 9
        assert strength["roll_count"] == 2

        with patch("character.workflow.secrets.SystemRandom") as random_source:
            random_source.return_value.randint.side_effect = [3, 4, 2, 1] * 6
            status, rerolled = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/roll-group",
                {"group_id": "ability-scores"},
            )
        assert status == 200
        rerolled_values = {
            value["field_id"]: value for value in rerolled["field_values"]
        }
        assert all(
            rerolled_values[field_id]["number_value"] == 9
            for field_id in abilities
        )
        assert rerolled_values["strength"]["roll_count"] == 3
        assert all(
            rerolled_values[field_id]["roll_count"] == 2
            for field_id in abilities - {"strength"}
        )
        events = rerolled["draft"]["ability_roll_events"]
        assert [event["scope"] for event in events] == [
            "group",
            "individual",
            "group",
        ]
        assert set(events[0]["results"]) == abilities
        assert set(events[1]["results"]) == {"strength"}
        assert set(events[2]["results"]) == abilities

        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/roll-group",
            {"group_id": "ability-scores", "scores": {"strength": 18}},
        )
        assert status == 400
        assert "only group_id" in error["error"]["message"]

        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert resumed["draft"]["ability_roll_events"] == events
        assert {
            value["field_id"]: value["number_value"]
            for value in resumed["field_values"]
            if value["field_id"] in abilities
        } == {
            field_id: 9
            for field_id in abilities
        }
        for field_id, value in (
            ("race", "race.human"),
            ("class", "class.fighter"),
        ):
            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": field_id, "value": value},
            )
            assert status == 200
        status, allocated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {
                "field_id": "skills",
                "value": [
                    {"skill_id": "skill.climb", "ranks": 4},
                    {"skill_id": "skill.jump", "ranks": 4},
                ],
            },
        )
        assert status == 200
        status, finalized = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/finalize",
        )
        assert status == 200
        assert finalized["character"]["provenance"]["ability_roll_events"] == events
        assert len(
            finalized["character"]["provenance"]["ability_rolls"]["strength"]
        ) == 3


def test_creation_service_group_roll_failure_preserves_existing_scores() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Atomic Roller"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]

        with patch("character.workflow.secrets.SystemRandom") as random_source:
            random_source.return_value.randint.side_effect = [6, 5, 2, 1] * 6
            status, rolled = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/roll-group",
                {"group_id": "ability-scores"},
            )
        assert status == 200
        original_values = {
            item["field_id"]: item["number_value"]
            for item in rolled["field_values"]
            if "number_value" in item
        }

        manifest = app.manifests[("dnd35-core", "1.0.0")]
        charisma_field = manifest["creation_flow"]["steps"][0]["fields"][-1]
        charisma_field["maximum"] = 3
        with patch("character.workflow.secrets.SystemRandom") as random_source:
            random_source.return_value.randint.return_value = 6
            status, error = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/roll-group",
                {"group_id": "ability-scores"},
            )
        assert status == 400
        assert "above 3" in error["error"]["message"]

        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert {
            item["field_id"]: item["number_value"]
            for item in resumed["field_values"]
            if "number_value" in item
        } == original_values
        assert len(resumed["draft"]["ability_roll_events"]) == 1
        charisma_field["maximum"] = 18

        for field_id, value in (
            ("race", "race.human"),
            ("class", "class.fighter"),
        ):
            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": field_id, "value": value},
            )
            assert status == 200
        status, allocation_preview = app.handle(
            "GET",
            f"/api/drafts/{draft_id}",
        )
        assert status == 200
        skill_budget = next(
            value["skill_allocation"]
            for value in allocation_preview["field_values"]
            if value["field_id"] == "skills"
        )["available_points"]
        skill_ranks = []
        remaining = skill_budget
        for skill_id in (
            "skill.climb",
            "skill.craft",
            "skill.handle_animal",
            "skill.intimidate",
            "skill.jump",
            "skill.ride",
            "skill.swim",
        ):
            if remaining <= 0:
                break
            rank = min(4, remaining)
            skill_ranks.append({"skill_id": skill_id, "ranks": rank})
            remaining -= rank
        assert remaining == 0
        status, allocated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "skills", "value": skill_ranks},
        )
        assert status == 200
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "male"},
        )
        assert status == 200
        status, finalized = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/finalize",
        )
        assert status == 200
        character = finalized["character"]
        assert character["provenance"]["ability_roll_events"] == [
            {
                "scope": "group",
                "group_id": "ability-scores",
                "results": rolled["draft"]["ability_roll_events"][0]["results"],
            }
        ]
        assert len(character["provenance"]["ability_rolls"]["strength"]) == 1


def test_individual_roll_requires_score_group_configuration() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        manifest = app.manifests[("dnd35-core", "1.0.0")]
        manifest["creation_flow"]["score_groups"] = []
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Ungrouped"},
        )
        assert status == 201
        status, error = app.handle(
            "POST",
            f"/api/drafts/{created['draft']['id']}/roll",
            {"field_id": "strength"},
        )
        assert status == 400
        assert "not enabled for rolling by a score group" in error["error"]["message"]


def test_creation_service_selects_and_persists_starting_wealth() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Wealthy Fighter"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]

        # Attempting before selecting class
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "average"},
        )
        assert status == 400
        assert "Choose a class before selecting starting wealth" in error["error"]["message"]

        # Select Fighter class (6d4 * 10 gp, average = 150 gp = 15000 cp)
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "class", "value": "class.fighter"},
        )
        assert status == 200

        # Invalid method
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "magic"},
        )
        assert status == 400
        assert "method must be roll or average" in error["error"]["message"]

        # Select average
        status, response = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "average"},
        )
        assert status == 200
        shop = response["equipment_shop"]
        assert shop["state"]["wealth_method"] == "average"
        assert shop["state"]["wealth_definition_id"] == "class.fighter"
        assert shop["state"]["starting_wealth"] == 15000
        assert shop["state"]["remaining_wealth"] == 15000
        assert shop["state"]["wealth_roll"] is None

        # Idempotent re-selection of the same method
        status, reselected = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "average"},
        )
        assert status == 200
        assert reselected["equipment_shop"]["state"]["starting_wealth"] == 15000

        # Conflicting method rejected
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "roll"},
        )
        assert status == 400
        assert "Starting wealth has already been selected" in error["error"]["message"]

        # Persistence on GET
        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        assert resumed["equipment_shop"]["state"]["wealth_method"] == "average"
        assert resumed["equipment_shop"]["state"]["starting_wealth"] == 15000
        assert resumed["draft"]["equipment_state"]["starting_wealth"] == 15000

        # Dark Heresy roll method
        status, dh_created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dark-heresy-core", "name": "Guardsman Wealth"},
        )
        assert status == 201
        dh_draft_id = dh_created["draft"]["id"]

        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{dh_draft_id}",
            {"field_id": "career", "value": "career.guardsman"},
        )
        assert status == 200

        with patch("secrets.SystemRandom.randint", return_value=7):
            status, dh_response = app.handle(
                "POST",
                f"/api/drafts/{dh_draft_id}/equipment/wealth",
                {"method": "roll"},
            )
            assert status == 200
            dh_shop = dh_response["equipment_shop"]
            assert dh_shop["state"]["wealth_method"] == "roll"
            assert dh_shop["state"]["wealth_definition_id"] == "career.guardsman"
            # 1d10 * 10 + base 50 with roll 7 => 50 + 70 = 120
            assert dh_shop["state"]["starting_wealth"] == 120
            assert dh_shop["state"]["remaining_wealth"] == 120
            assert dh_shop["state"]["wealth_roll"] == [7]


def test_legacy_dnd_wealth_state_migrates_from_gp_to_cp_once() -> None:
    with TemporaryDirectory() as directory:
            app = _application(directory)
            status, created = app.handle(
                "POST",
                "/api/drafts",
                {"ruleset_id": "dnd35-core", "name": "Legacy Wealth"},
            )
            assert status == 201
            draft_id = created["draft"]["id"]
            for field_id, value in (("class", "class.fighter"), ("strength", 16)):
                status, _ = app.handle(
                    "PUT",
                    f"/api/drafts/{draft_id}",
                    {"field_id": field_id, "value": value},
                )
                assert status == 200
            status, _ = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/equipment/wealth",
                {"method": "average"},
            )
            assert status == 200
            status, _ = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/equipment/purchase",
                {"item_id": "item.longsword"},
            )
            assert status == 200

            record = app.store.load_draft_record(draft_id)
            record["equipment_state"]["starting_wealth"] = 150
            record["equipment_state"]["remaining_wealth"] = 135
            record["equipment_state"].pop("currency_base_unit")
            app.store._write_named_record("drafts", draft_id, record)

            status, migrated = app.handle("GET", f"/api/drafts/{draft_id}")
            assert status == 200
            state = migrated["equipment_shop"]["state"]
            assert state["starting_wealth"] == 15000
            assert state["remaining_wealth"] == 13500
            assert state["currency_base_unit"] == "copper_piece"

            status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
            assert status == 200
            assert resumed["equipment_shop"]["state"] == state


def test_creation_service_equipment_migration_and_persistence() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {
                "ruleset_id": "dnd35-core",
                "name": "Template Fighter",
                "template_id": "template.defensive-fighter",
            },
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "gender_presentation", "value": "male"},
        )
        assert status == 200

        # Template defensive-fighter has choices.equipment == ["item.longsword"]
        shop_state = created["equipment_shop"]["state"]
        assert shop_state["template_migration_complete"] is True
        assert len(shop_state["items"]) == 1
        assert shop_state["items"][0]["item_id"] == "item.longsword"
        assert shop_state["items"][0]["slot"] is None

        # Select starting wealth with method "average" (150 gp = 15000 cp)
        status, response = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "average"},
        )
        assert status == 200
        state = response["equipment_shop"]["state"]
        assert state["starting_wealth"] == 15000
        # Longsword costs 15 gp = 1500 cp.
        assert state["remaining_wealth"] == 13500

        # Resume draft and verify idempotency of template migration
        status, resumed = app.handle("GET", f"/api/drafts/{draft_id}")
        assert status == 200
        resumed_state = resumed["equipment_shop"]["state"]
        assert resumed_state["starting_wealth"] == 15000
        assert resumed_state["remaining_wealth"] == 13500
        assert len(resumed_state["items"]) == 1

        # Allocate skills to make draft finalizable
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {
                "field_id": "skills",
                "value": [
                    {"skill_id": "skill.climb", "ranks": 4},
                    {"skill_id": "skill.jump", "ranks": 4},
                    {"skill_id": "skill.swim", "ranks": 4},
                ],
            },
        )
        assert status == 200

        status, finalized = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/finalize",
        )
        assert status == 200
        char_record = finalized["character"]
        assert "equipment_state" in char_record
        assert char_record["equipment_state"]["starting_wealth"] == 15000
        assert char_record["equipment_state"]["remaining_wealth"] == 13500
        assert len(char_record["equipment_state"]["items"]) == 1

        # Load from store
        loaded_char = app.store.load_character(
            char_record["id"],
            available_package_versions={"dnd35-core": "1.0.0"},
        )
        assert loaded_char.equipment_state["starting_wealth"] == 15000
        assert loaded_char.equipment_state["remaining_wealth"] == 13500


def test_creation_service_equipment_purchase_equip_and_unequip_operations() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Shopping Fighter"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]

        # Attempt purchase before wealth selection
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/purchase",
            {"item_id": "item.longsword"},
        )
        assert status == 400
        assert "Select starting wealth" in error["error"]["message"]

        # Select class and wealth (150 gp = 15000 cp)
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "class", "value": "class.fighter"},
        )
        assert status == 200
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "strength", "value": 16},
        )
        assert status == 200
        status, _ = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "average"},
        )
        assert status == 200

        # Purchase longsword (cost 15 gp = 1500 cp)
        status, bought1 = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/purchase",
            {"item_id": "item.longsword"},
        )
        assert status == 200
        state = bought1["equipment_shop"]["state"]
        assert state["remaining_wealth"] == 13500
        assert len(state["items"]) == 1
        item1_id = state["items"][0]["instance_id"]
        assert state["items"][0]["slot"] is None

        # Purchase second longsword
        status, bought2 = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/purchase",
            {"item_id": "item.longsword"},
        )
        assert status == 200
        state = bought2["equipment_shop"]["state"]
        assert state["remaining_wealth"] == 12000
        assert len(state["items"]) == 2
        item2_id = state["items"][1]["instance_id"]

        # Equip item 1 to main_hand
        status, equipped1 = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/equip",
            {"instance_id": item1_id, "slot": "main_hand"},
        )
        assert status == 200
        state = equipped1["equipment_shop"]["state"]
        assert state["remaining_wealth"] == 12000  # No extra charge!
        item1 = next(it for it in state["items"] if it["instance_id"] == item1_id)
        assert item1["slot"] == "main_hand"

        # Incompatible slot rejected
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/equip",
            {"instance_id": item2_id, "slot": "body"},
        )
        assert status == 400
        assert "not compatible with slot body" in error["error"]["message"]

        # Occupied slot rejected
        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/equip",
            {"instance_id": item2_id, "slot": "main_hand"},
        )
        assert status == 400
        assert "Slot main_hand is already occupied" in error["error"]["message"]

        # Equip item 2 to off_hand
        status, equipped2 = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/equip",
            {"instance_id": item2_id, "slot": "off_hand"},
        )
        assert status == 200
        state = equipped2["equipment_shop"]["state"]
        assert state["remaining_wealth"] == 12000

        # Unequip item 1
        status, unequipped = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/unequip",
            {"instance_id": item1_id},
        )
        assert status == 200
        state = unequipped["equipment_shop"]["state"]
        assert state["remaining_wealth"] == 12000
        item1 = next(it for it in state["items"] if it["instance_id"] == item1_id)
        assert item1["slot"] is None

        # Verify catalog is exposed
        assert len(unequipped["equipment_shop"]["catalog"]) >= 1
        assert len(unequipped["equipment_shop"]["catalog"]) == 1625
        sword_entry = next(
            cat for cat in unequipped["equipment_shop"]["catalog"]
            if cat["id"] == "item.longsword"
        )
        assert sword_entry["cost"] == 1500
        assert "main_hand" in sword_entry["equipment_slots"]
        assert sword_entry["image_asset"] == "item.longsword@1"
        assert sword_entry["source_reference"] == (
            "https://www.d20srd.org/srd/equipment/weapons.htm"
        )
        assert sword_entry["details"][0] == {
            "label": "Weapon category",
            "value": "Martial, one-handed melee",
        }

        # Insufficient funds rejection in Dark Heresy
        status, broke_draft = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dark-heresy-core", "name": "Poor Acolyte"},
        )
        broke_id = broke_draft["draft"]["id"]
        app.handle("PUT", f"/api/drafts/{broke_id}", {"field_id": "career", "value": "career.guardsman"})
        app.handle("PUT", f"/api/drafts/{broke_id}", {"field_id": "strength", "value": 30})
        app.handle("POST", f"/api/drafts/{broke_id}/equipment/wealth", {"method": "average"})
        # 1d10*10 average is 55 + base 50 = 105
        # First lasgun cost is 100
        status, _ = app.handle("POST", f"/api/drafts/{broke_id}/equipment/purchase", {"item_id": "item.lasgun"})
        assert status == 200
        # Second lasgun would cost 100 but remaining is 5 -> fails
        status, error = app.handle("POST", f"/api/drafts/{broke_id}/equipment/purchase", {"item_id": "item.lasgun"})
        assert status == 400
        assert "Insufficient funds" in error["error"]["message"]

        # Two-handed weapon equip and unequip
        lasgun_instance = app.handle("GET", f"/api/drafts/{broke_id}")[1]["equipment_shop"]["state"]["items"][0]["instance_id"]
        status, _ = app.handle("POST", f"/api/drafts/{broke_id}/equipment/equip", {"instance_id": lasgun_instance, "slot": "two_handed"})
        assert status == 200
        res = app.handle("GET", f"/api/drafts/{broke_id}")[1]
        assert res["equipment_shop"]["state"]["items"][0]["slot"] == "two_handed"


def test_equipment_rules_reject_overweight_and_revalidate_proficiency() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Equipment Validation"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        for field_id, value in (
            ("class", "class.fighter"),
            ("strength", 10),
            ("race", "race.halfling"),
        ):
            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": field_id, "value": value},
            )
            assert status == 200
        status, _ = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "average"},
        )
        assert status == 200

        bought = []
        for _ in range(7):
            status, response = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/equipment/purchase",
                {"item_id": "item.longsword"},
            )
            assert status == 200
            bought = response["equipment_shop"]["state"]["items"]

        status, error = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/equip",
            {"instance_id": bought[0]["instance_id"], "slot": "main_hand"},
        )
        assert status == 400
        assert "Encumbrance limit exceeded" in error["error"]["message"]
        state = app.handle("GET", f"/api/drafts/{draft_id}")[1]["equipment_shop"]["state"]
        assert state["items"][0]["slot"] is None

        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.human"},
        )
        assert status == 200
        status, equipped = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/equip",
            {"instance_id": bought[0]["instance_id"], "slot": "main_hand"},
        )
        assert status == 200

        status, changed_class = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "class", "value": "class.rogue"},
        )
        assert status == 200
        assert changed_class["equipment_shop"]["state"]["items"][0]["slot"] == "main_hand"
        review_status, review = app.handle(
            "POST", f"/api/drafts/{draft_id}/review"
        )
        assert review_status == 200
        equipment_issues = [
            issue for issue in review["issues"]
            if issue["code"] == "invalid-equipment"
        ]
        assert any("Not proficient with item.longsword" in issue["message"] for issue in equipment_issues)


def test_equipment_wealth_recalculates_for_changed_class_and_preserves_inventory() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Changing Class"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        for field_id, value in (("class", "class.fighter"), ("strength", 10)):
            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": field_id, "value": value},
            )
            assert status == 200

        with patch("secrets.SystemRandom.randint", return_value=4):
            status, response = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/equipment/wealth",
                {"method": "roll"},
            )
        assert status == 200
        assert response["equipment_shop"]["state"]["starting_wealth"] == 24000
        for _ in range(5):
            status, response = app.handle(
                "POST",
                f"/api/drafts/{draft_id}/equipment/purchase",
                {"item_id": "item.longsword"},
            )
            assert status == 200

        with patch("secrets.SystemRandom.randint", return_value=1):
            status, same_class = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": "class", "value": "class.fighter"},
            )
        assert status == 200
        assert same_class["equipment_shop"]["state"]["wealth_roll"] == [4] * 6

        with patch("secrets.SystemRandom.randint", return_value=2):
            status, changed_class = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": "class", "value": "class.wizard"},
            )
        assert status == 200
        state = changed_class["equipment_shop"]["state"]
        assert state["wealth_definition_id"] == "class.wizard"
        assert state["wealth_method"] == "roll"
        assert state["wealth_roll"] == [2, 2, 2]
        assert state["starting_wealth"] == 6000
        assert state["remaining_wealth"] == -1500
        assert len(state["items"]) == 5

        with patch("secrets.SystemRandom.randint", return_value=1):
            status, same_class = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": "class", "value": "class.wizard"},
            )
        assert status == 200
        assert same_class["equipment_shop"]["state"]["wealth_roll"] == [2, 2, 2]
        review_status, review = app.handle(
            "POST", f"/api/drafts/{draft_id}/review"
        )
        assert review_status == 200
        assert review["can_finalize"] is False
        assert any(
            issue["code"] == "equipment-budget-exceeded"
            for issue in review["issues"]
        )


def test_equipment_wealth_recalculates_after_dark_heresy_career_change() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dark-heresy-core", "name": "Changing Career"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        for field_id, value in (("career", "career.guardsman"), ("strength", 30)):
            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": field_id, "value": value},
            )
            assert status == 200
        status, response = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/wealth",
            {"method": "average"},
        )
        assert status == 200
        assert response["equipment_shop"]["state"]["starting_wealth"] == 105
        status, response = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/purchase",
            {"item_id": "item.chainsword"},
        )
        assert status == 200

        status, changed = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "career", "value": "career.psyker"},
        )
        assert status == 200
        state = changed["equipment_shop"]["state"]
        assert state["wealth_definition_id"] == "career.psyker"
        assert state["starting_wealth"] == 77.5
        assert state["remaining_wealth"] == 2.5
        assert len(state["items"]) == 1
        resumed = app.handle("GET", f"/api/drafts/{draft_id}")[1]
        assert resumed["equipment_shop"]["state"] == state


def test_creation_service_model_recipe_in_draft_payload() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "3D Model Character"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        assert "model_recipe" in created
        assert "model_recipe" in created["draft"]
        recipe = created["model_recipe"]
        assert recipe["race_profile"] == "human"
        assert "slices" in recipe
        assert "sockets" in recipe
        assert "bone_scales" in recipe
        assert "bone_scales_list" in recipe
        assert "slices_list" in recipe

        # Select race: dwarf
        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.dwarf"},
        )
        assert status == 200
        recipe = updated["model_recipe"]
        assert recipe["race_profile"] == "dwarf"
        assert recipe["bone_scales"]["legs"][1] < 1.0
        assert recipe["slices"]["hair"] == "beard_braided"

        # Select class: fighter and wealth
        app.handle("PUT", f"/api/drafts/{draft_id}", {"field_id": "class", "value": "class.fighter"})
        app.handle("PUT", f"/api/drafts/{draft_id}", {"field_id": "strength", "value": 14})
        app.handle("POST", f"/api/drafts/{draft_id}/equipment/wealth", {"method": "average"})

        # Purchase and equip longsword
        status, bought = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/purchase",
            {"item_id": "item.longsword"},
        )
        assert status == 200
        instance_id = bought["equipment_shop"]["state"]["items"][0]["instance_id"]

        status, equipped = app.handle(
            "POST",
            f"/api/drafts/{draft_id}/equipment/equip",
            {"instance_id": instance_id, "slot": "main_hand"},
        )
        assert status == 200
        recipe = equipped["model_recipe"]
        assert recipe["sockets"]["main_hand"] == "wpn_sword"


def test_appearance_colors_validate_and_persist_with_draft() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Color Test"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        colors = {
            "skin": "#D9A77E",
            "hair": "#432B1E",
            "cloths": "#4567A8",
            "secondary": "#9A5F31",
        }

        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            colors,
        )

        assert status == 200
        shared_colors = {
            name: color
            for name, color in colors.items()
            if name not in {"skin", "hair", "iris"}
        }
        assert updated["draft"]["presentation"]["material_tints"] == shared_colors
        assert updated["draft"]["presentation"]["material_tints_by_race"] == {
            "race.human": {"skin": colors["skin"], "hair": colors["hair"]}
        }
        assert {
            name: updated["model_recipe"]["palette_tints"][name]
            for name in colors
        } == colors

        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            {**colors, "skin": "not-a-color"},
        )
        assert status == 400

        extended_colors = {
            **colors,
            "pants": "#385D47",
            "iris": "#78614A",
        }
        extended_shared_colors = {
            name: color
            for name, color in extended_colors.items()
            if name not in {"skin", "hair", "iris"}
        }
        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            extended_colors,
        )
        assert status == 200
        assert updated["draft"]["presentation"]["material_tints"] == extended_shared_colors
        assert {
            name: updated["model_recipe"]["palette_tints"][name]
            for name in extended_colors
        } == extended_colors

        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            colors,
        )
        assert status == 200
        assert updated["draft"]["presentation"]["material_tints"] == extended_shared_colors

        status, resumed = _application(directory).handle(
            "GET",
            f"/api/drafts/{draft_id}",
        )
        assert status == 200
        assert resumed["draft"]["presentation"]["material_tints"] == extended_shared_colors


def test_appearance_color_api_accepts_single_tint_updates() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Single Color Test"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        colors = {
            "skin": "#D9A77E",
            "hair": "#432B1E",
            "cloths": "#4567A8",
            "secondary": "#9A5F31",
            "pants": "#385D47",
            "iris": "#78614A",
        }

        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            colors,
        )
        assert status == 200

        updated_colors = {**colors, "skin": "#E1AF8C"}
        shared_colors = {
            name: color
            for name, color in colors.items()
            if name not in {"skin", "hair", "iris"}
        }
        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            {"skin": "#E1AF8C"},
        )
        assert status == 200
        assert updated["draft"]["presentation"]["material_tints"] == shared_colors
        assert updated["draft"]["presentation"]["material_tints_by_race"] == {
            "race.human": {
                "skin": updated_colors["skin"],
                "hair": updated_colors["hair"],
                "iris": updated_colors["iris"],
            }
        }

        updated_colors["iris"] = "#436B4D"
        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            {"tint_name": "iris", "color": "#436B4D"},
        )
        assert status == 200
        assert updated["draft"]["presentation"]["material_tints"] == shared_colors

        shared_colors.pop("pants")
        status, updated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            {"tint_name": "pants", "color": ""},
        )
        assert status == 200
        assert updated["draft"]["presentation"]["material_tints"] == shared_colors

        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            {},
        )
        assert status == 400

        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            {"tint_name": "headgear", "color": "#AABBCC"},
        )
        assert status == 400


def test_skin_hair_and_iris_colors_are_remembered_per_race() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Race Colors Test"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]

        workflow = app._load_workflow(draft_id)
        workflow.presentation.material_tints.update(
            {"skin": "#D9A77E", "hair": "#432B1E", "iris": "#78614A"}
        )
        app.store.save_draft(workflow)

        status, dwarf = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.dwarf"},
        )
        assert status == 200
        assert dwarf["draft"]["presentation"]["material_tints"] == {}
        assert dwarf["draft"]["presentation"]["material_tints_by_race"] == {
            "race.human": {
                "skin": "#D9A77E",
                "hair": "#432B1E",
                "iris": "#78614A",
            }
        }
        assert dwarf["model_recipe"]["palette_tints"]["skin"] == 4
        assert dwarf["model_recipe"]["palette_tints"]["hair"] == 12

        dwarf_colors = {
            "skin": "#A66B47",
            "hair": "#C89643",
            "iris": "#735B37",
        }
        status, dwarf = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            dwarf_colors,
        )
        assert status == 200
        assert {
            name: dwarf["model_recipe"]["palette_tints"][name]
            for name in dwarf_colors
        } == dwarf_colors

        status, human = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.human"},
        )
        assert status == 200
        assert human["model_recipe"]["palette_tints"]["skin"] == "#D9A77E"
        assert human["model_recipe"]["palette_tints"]["hair"] == "#432B1E"
        assert human["model_recipe"]["palette_tints"]["iris"] == "#78614A"

        status, resumed_dwarf = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.dwarf"},
        )
        assert status == 200
        assert resumed_dwarf["model_recipe"]["palette_tints"]["skin"] == "#A66B47"
        assert resumed_dwarf["model_recipe"]["palette_tints"]["hair"] == "#C89643"
        assert resumed_dwarf["model_recipe"]["palette_tints"]["iris"] == "#735B37"

        status, reloaded = _application(directory).handle(
            "GET",
            f"/api/drafts/{draft_id}",
        )
        assert status == 200
        assert reloaded["draft"]["presentation"]["material_tints_by_race"] == {
            "race.human": {
                "skin": "#D9A77E",
                "hair": "#432B1E",
                "iris": "#78614A",
            },
            "race.dwarf": dwarf_colors,
        }


def test_subrace_colors_persist_independently_and_reject_unavailable_swatches() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Subrace Colors Test"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]

        status, wood_elf = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.elf.wood"},
        )
        assert status == 200
        wood_colors = {
            "skin": "#E1AF8C",
            "hair": "#7A4A35",
            "iris": "#436B4D",
        }
        status, wood_elf = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            wood_colors,
        )
        assert status == 200
        assert wood_elf["model_recipe"]["race_profile"] == "elf"
        assert wood_elf["model_recipe"]["race_choice_id"] == "race.elf.wood"
        assert wood_elf["draft"]["presentation"]["material_tints_by_race"] == {
            "race.elf.wood": wood_colors
        }

        status, drow = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.elf.drow"},
        )
        assert status == 200
        assert drow["model_recipe"]["race_profile"] == "elf"
        assert drow["model_recipe"]["race_choice_id"] == "race.elf.drow"
        assert drow["model_recipe"]["appearance_color_options_list"] != (
            wood_elf["model_recipe"]["appearance_color_options_list"]
        )
        assert drow["model_recipe"]["palette_tints"]["skin"] == "#49302A"
        assert drow["model_recipe"]["palette_tints"]["hair"] == "#AFAFB5"
        assert drow["model_recipe"]["palette_tints"]["iris"] == "#67688E"

        for unavailable_skin in ("#FADCC3", "#69412D"):
            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}/appearance/colors",
                {"tint_name": "skin", "color": unavailable_skin},
            )
            assert status == 400
        status, after_rejection = app.handle(
            "GET",
            f"/api/drafts/{draft_id}",
        )
        assert status == 200
        assert "race.elf.drow" not in after_rejection["draft"]["presentation"][
            "material_tints_by_race"
        ]

        drow_colors = {
            "skin": "#49302A",
            "hair": "#AFAFB5",
            "iris": "#67688E",
        }
        status, drow = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            drow_colors,
        )
        assert status == 200
        assert drow["draft"]["presentation"]["material_tints_by_race"] == {
            "race.elf.wood": wood_colors,
            "race.elf.drow": drow_colors,
        }

        status, wood_elf = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.elf.wood"},
        )
        assert status == 200
        assert {
            name: wood_elf["model_recipe"]["palette_tints"][name]
            for name in wood_colors
        } == wood_colors

        status, drow = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.elf.drow"},
        )
        assert status == 200
        assert {
            name: drow["model_recipe"]["palette_tints"][name]
            for name in drow_colors
        } == drow_colors

        status, reloaded = _application(directory).handle(
            "GET",
            f"/api/drafts/{draft_id}",
        )
        assert status == 200
        assert reloaded["draft"]["presentation"]["material_tints_by_race"] == {
            "race.elf.wood": wood_colors,
            "race.elf.drow": drow_colors,
        }


def test_subrace_skin_palettes_accept_only_their_own_tones() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Subrace Skin Palette Test"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        cases = (
            ("race.dwarf.duergar", "#A5A9B2", "#AF7D5A"),
            ("race.elf.gray", "#F0E8E2", "#E7C7A1"),
            ("race.elf.aquatic", "#D8E9E0", "#C89673"),
            ("race.gnome.deep", "#B5B8C0", "#AF7D5A"),
        )

        for race_choice_id, allowed_skin, unavailable_skin in cases:
            status, selected = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}",
                {"field_id": "race", "value": race_choice_id},
            )
            assert status == 200
            assert selected["model_recipe"]["race_choice_id"] == race_choice_id

            status, updated = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}/appearance/colors",
                {"tint_name": "skin", "color": allowed_skin},
            )
            assert status == 200
            assert updated["model_recipe"]["palette_tints"]["skin"] == allowed_skin

            status, _ = app.handle(
                "PUT",
                f"/api/drafts/{draft_id}/appearance/colors",
                {"tint_name": "skin", "color": unavailable_skin},
            )
            assert status == 400

            status, current = app.handle("GET", f"/api/drafts/{draft_id}")
            assert status == 200
            assert current["model_recipe"]["palette_tints"]["skin"] == allowed_skin


def test_legacy_base_profile_colors_migrate_only_when_allowed() -> None:
    with TemporaryDirectory() as directory:
        app = _application(directory)
        status, created = app.handle(
            "POST",
            "/api/drafts",
            {"ruleset_id": "dnd35-core", "name": "Legacy Palette Migration Test"},
        )
        assert status == 201
        draft_id = created["draft"]["id"]
        status, _ = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}",
            {"field_id": "race", "value": "race.elf.wood"},
        )
        assert status == 200

        workflow = app._load_workflow(draft_id)
        workflow.presentation.material_tints.update(
            {
                "skin": "#D9A77E",
                "hair": "#502D19",
                "iris": "#67688E",
            }
        )
        workflow.presentation.material_tints_by_race["elf"] = {
            "skin": "#FADCC3",
            "hair": "#7A4A35",
            "iris": "#426A9D",
        }
        app.store.save_draft(workflow)

        status, migrated = app.handle(
            "PUT",
            f"/api/drafts/{draft_id}/appearance/colors",
            {"tint_name": "skin", "color": "#E1AF8C"},
        )
        assert status == 200
        assert migrated["draft"]["presentation"]["material_tints"] == {}
        assert migrated["draft"]["presentation"]["material_tints_by_race"] == {
            "race.elf.wood": {
                "skin": "#E1AF8C",
                "hair": "#7A4A35",
                "iris": "#426A9D",
            }
        }
        assert migrated["model_recipe"]["palette_tints"]["skin"] == "#E1AF8C"
        assert migrated["model_recipe"]["palette_tints"]["hair"] == "#7A4A35"
        assert migrated["model_recipe"]["palette_tints"]["iris"] == "#426A9D"
