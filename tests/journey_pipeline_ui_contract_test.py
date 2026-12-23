from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "UnityClient" / "Assets" / "Scripts" / "CharacterCreationClient.cs"
DTOS = ROOT / "UnityClient" / "Assets" / "Scripts" / "SessionDtos.cs"


def test_journey_review_exposes_analysis_blueprint_assets_and_scene_actions():
    client = CLIENT.read_text()
    dtos = DTOS.read_text()

    for label in (
        "Text extraction", "Image/map analysis", "Qwen3 text analysis", "2D blueprint",
        "Generate 2D blueprint from text", "Analyze images/maps",
        "Inspect blueprint", "Check asset readiness", "Generate missing visual assets",
        "Generate playable 3D map draft", "Accept scene", "Reject scene",
    ):
        assert label in client
    for route in (
        '"/readiness"', '"/assets/jobs"', '"/assets/review"',
        '"/scene-drafts/jobs"', '"/scene-drafts/review"',
    ):
        assert route in client
    assert '"image-analysis"' in client
    assert '"text-blueprint"' in client
    assert 'stageName == "blueprint" && reviewAdventure.has_text_source' in client
    assert "public bool has_text_source;" in dtos
    assert 'reviewAdventure.analysis_stages = new AdventureAnalysisStagesDto()' in client
    assert '"Journey text"' in client
    assert "Update blueprint with images/maps" in client
    assert "Extract PDF text before generating the text blueprint." in client
    assert "FormatModelProvenance(page.provider, page.model)" in client
    assert "FormatModelProvenance(chunk.provider, chunk.model)" in client
    assert "FormatModelProvenance(provenance.provider, provenance.model)" in client
    assert "class AdventureAnalysisStagesDto" in dtos
    assert "class ImageAnalysisPageDto" in dtos
    assert "class TextAnalysisChunkDto" in dtos
    assert "class BlueprintModelProvenanceDto" in dtos
    assert "class SceneAssetReadinessDto" in dtos
    assert "class SceneDraftDto" in dtos
    assert "class BlueprintLayoutDto" in dtos
    assert "2D adventure blueprint (space squares only; not a playable tactical map)" in client
    assert "Asset proposals are component-level and can be previewed before" in client


def test_journey_review_exposes_narrative_substages_and_location_scene_status():
    client = CLIENT.read_text()
    dtos = DTOS.read_text()
    service = (ROOT / "clients" / "creation_service.py").read_text()

    for stage in (
        "narrative_metadata",
        "narrative_locations",
        "narrative_entities",
        "narrative_location_evidence",
        "narrative_relationships",
    ):
        assert stage in dtos
        assert stage in client
    assert "location_scene_status" in service
    assert "Prerequisite stages are incomplete:" in service
    assert "class NarrativeStageDto" in dtos
    assert "class LocationSceneStatusDto" in dtos
    assert "class NarrativeInteractionDto" in dtos
    assert "location_resolution" in dtos
    assert "unresolved_location" in dtos
    assert "fallback_reason" in dtos
    assert "public string[] warnings;" in dtos
    assert "Per-location scene status" in client
    assert '"narrative/" + stageName + "/retry"' in client


def test_background_scene_jobs_poll_every_minute_without_attempt_limit():
    client = CLIENT.read_text()
    for method in ("PollSceneAssetGeneration", "PollSceneDraftGeneration"):
        body = client.split("private IEnumerator " + method, 1)[1].split(
            "\n    private ", 1
        )[0]
        assert "while (true)" in body
        assert "new WaitForSecondsRealtime(MapAnalysisPollIntervalSeconds)" in body


def test_text_evidence_review_exposes_source_actions_and_legacy_retry():
    client = CLIENT.read_text()
    dtos = DTOS.read_text()
    for label in (
        "Unsupported observation:", "Reason:", "Exact replacement quote:",
        "Validate corrected quote", "Discard unsupported observation",
        "unsupported observation(s) still require review.",
        "Retry text analysis for evidence review",
    ):
        assert label in client
    assert 'JourneyAnalysisPath() + "/evidence-review"' in client
    assert 'RetryJourneyAnalysisStage("text-analysis", "blueprint")' in client
    for field in ("observation_display", "page_ranges", "passage", "analysis_revision", "source_revision"):
        assert field in dtos
    assert "class EvidenceCorrectionRequestDto" in dtos
    assert "class EvidenceDiscardRequestDto" in dtos


def test_asset_proposal_preview_modal_exposes_turntable_carousel_and_actions():
    client = CLIENT.read_text()
    dtos = DTOS.read_text()

    for label in (
        "Asset proposal preview", "< Previous", "Next >", "Accept proposal", "Reject proposal",
        "Close preview", "Drag to rotate, scroll to zoom", "Retry asset generation",
    ):
        assert label in client
    assert "AssetTurntablePreview" in client
    assert "EnsureAssetTurntablePreview" in client
    assert "OpenAssetPreviewModal" in client
    assert "CloseAssetPreviewModal" in client
    assert "DrawAssetProposalPreviewOverlay" in client
    assert "class SceneAssetProposalDto" in dtos
    assert "public ProceduralMeshDto mesh;" in dtos
