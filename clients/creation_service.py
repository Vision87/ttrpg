"""Local JSON application service for package-driven character creation."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import RLock, Thread
from typing import Any, Callable
from urllib.parse import unquote, urlsplit

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from assets.registry import AssetRegistry, AssetRevision
from assets.portrait_packs import (
    load_portrait_packs,
    portrait_packs_for_ruleset,
)
from campaign.model import CharacterIncarnation
from campaign.party import assemble_party, templates_from_package
from campaign.store import CampaignNPCStore
from character.model import Character
from character.presentation import generate_model_recipe
from character.store import (
    CharacterStore,
    PackageVersionUnavailableError,
)
from character.templates import CharacterTemplate
from character.workflow import (
    GENDER_PRESENTATION_STEP_ID,
    CreationWorkflow,
)
from clients.portrait_generation import (
    GeneratedPortraitStorage,
    PortraitGenerationError,
    PortraitGenerationService,
    PortraitGenerationUnavailableError,
)
from quest.parser import parse_quest_text
from quest.pdf_extractor import extract_pdf_pages, extract_pdf_text
from quest.pdf_image_analysis import analyze_pdf_images
from quest.pdf_text_analysis import OllamaTextAnalysis, analyze_pdf_text, validate_text_observation
from quest.narrative_pipeline import (
    analyze_narrative_stage,
    merge_narrative_results,
    resolve_narrative_relationships,
)
from quest.scene_blueprint import assemble_scene_blueprint
from quest.scene_assets import REQUIRED_RENDERERS, load_scene_assets, scene_readiness
from quest.shared_scene_assets import library_lock, load_shared_assets, prepare_asset, publish_asset, source_attributes
from quest.procedural_assets import (
    MAX_PROPOSALS,
    OllamaAssetGenerator,
    validate_mesh,
    validate_proposals,
)
from quest.scene_generation import (
    generate_location_scene_draft,
    validate_scene_geometry,
)
from quest.map_extraction import MAX_LOCATIONS, extract_map_candidates
from quest.map_grid import MAX_GRID_CELLS, validate_map_grid
from quest.journey_session import JourneySession
from quest.model import IntermediateSceneManifest, SceneEntity, SceneRoom, SceneTrigger
from quest.map_vision import MapVisionError, OllamaMapVision
from quest.synthesizer import synthesize_board
from rules.package_resolver import (
    Package,
    PackageResolutionError,
    PackageResolver,
)
from rules.schema import (
    DefinitionValidationError,
    validate_creation_flow,
    validate_creation_flow_references,
    validate_ruleset_package,
)
from rules.theme import resolve_theme_profile
from session.runtime import Controller, Session


_SYSTEM_PRESENTATION_STEP = {
    "id": GENDER_PRESENTATION_STEP_ID,
    "label": "Gender presentation",
    "fields": [
        {
            "id": "gender_presentation",
            "label": "Gender presentation",
            "type": "presentation",
            "slot": "gender_presentation",
            "required": False,
        }
    ],
}
_MAX_ADVENTURE_PDF_BYTES = 8 * 1024 * 1024
_ANALYSIS_STAGE_VERSION = 1
_CORE_STAGE_DEPENDENCIES = {
    "extraction": (),
    "image_analysis": ("extraction",),
    "text_analysis": ("extraction",),
    "blueprint": ("text_analysis", "image_analysis"),
}
_NARRATIVE_STAGE_DEPENDENCIES = {
    "narrative_metadata": ("extraction",),
    "narrative_locations": ("extraction",),
    "narrative_entities": ("extraction",),
    "narrative_location_evidence": ("extraction", "narrative_locations"),
    "narrative_relationships": (
        "narrative_metadata",
        "narrative_locations",
        "narrative_entities",
        "narrative_location_evidence",
    ),
}
_REGENERATION_TARGET_KINDS = frozenset({"stage", "scene", "asset"})
_REGENERATION_JOB_STATUSES = frozenset(
    {"pending", "running", "complete", "failed", "cancelled", "stale"}
)
_REGENERATION_TARGET_STATUSES = frozenset(
    {"pending", "running", "complete", "failed", "skipped", "stale"}
)
_LOGGER = logging.getLogger(__name__)


class StaleRegenerationError(ValueError):
    """Raised when a regeneration job no longer matches current revisions."""

    def __init__(
        self,
        revision_name: str,
        expected: str | None,
        actual: str | None,
    ) -> None:
        self.revision_name = revision_name
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"Regeneration request is stale: {revision_name} revision changed"
        )


def _analysis_stage(
    status: str,
    source_revision: str | None,
    depends_on: tuple[str, ...] = (),
    *,
    legacy: bool = False,
) -> dict[str, Any]:
    return {
        "version": _ANALYSIS_STAGE_VERSION,
        "status": status,
        "depends_on": list(depends_on),
        "source_revision": source_revision,
        "input_revisions": {},
        "provider": None,
        "model": None,
        "warnings": [],
        "error": (
            "Stage was not available on this legacy journey"
            if legacy else None
        ),
        "result": None,
        "updated_at": None,
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _regeneration_request(body: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize the common regeneration request contract."""
    allowed = {
        "target_kind",
        "target_id",
        "source_revision",
        "dependency_revisions",
        "all_drafts",
    }
    if not isinstance(body, dict) or set(body) - allowed:
        raise ValueError(
            "Regeneration requests may contain only target_kind, target_id, "
            "source_revision, dependency_revisions, and all_drafts"
        )
    target_kind = body.get("target_kind")
    if target_kind not in _REGENERATION_TARGET_KINDS:
        raise ValueError("Regeneration target_kind must be stage, scene, or asset")
    all_drafts = body.get("all_drafts", False)
    if not isinstance(all_drafts, bool):
        raise ValueError("Regeneration all_drafts must be boolean")
    target_id = body.get("target_id")
    if target_id is not None and (not isinstance(target_id, str) or not target_id):
        raise ValueError("Regeneration target_id must be a nonempty string")
    if all_drafts and target_id is not None:
        raise ValueError("Bulk regeneration cannot include target_id")
    source_revision = body.get("source_revision")
    if not isinstance(source_revision, str) or not source_revision:
        raise ValueError("Regeneration source_revision must be a nonempty string")
    dependency_revisions = body.get("dependency_revisions", {})
    if not isinstance(dependency_revisions, dict) or any(
        not isinstance(key, str) or not key or
        not isinstance(value, str) or not value
        for key, value in dependency_revisions.items()
    ):
        raise ValueError("Regeneration dependency_revisions must map names to revisions")
    if not all_drafts and target_id is None:
        raise ValueError("Targeted regeneration requires target_id")
    return {
        "target_kind": target_kind,
        "target_id": target_id,
        "source_revision": source_revision,
        "dependency_revisions": dict(dependency_revisions),
        "all_drafts": all_drafts,
    }


def _regeneration_target(
    target_kind: str,
    target_id: str,
    *,
    status: str = "pending",
    error: str | None = None,
    source_revision: str | None = None,
    result_revision: str | None = None,
) -> dict[str, Any]:
    if target_kind not in _REGENERATION_TARGET_KINDS:
        raise ValueError("Unknown regeneration target kind")
    if status not in _REGENERATION_TARGET_STATUSES:
        raise ValueError("Unknown regeneration target status")
    if not isinstance(target_id, str) or not target_id:
        raise ValueError("Regeneration target ID must be a nonempty string")
    return {
        "target_kind": target_kind,
        "target_id": target_id,
        "status": status,
        "error": error,
        "source_revision": source_revision,
        "result_revision": result_revision,
    }


def _assert_regeneration_revisions(
    request: dict[str, Any],
    current_source_revision: str | None,
    current_dependency_revisions: dict[str, str] | None = None,
) -> None:
    normalized = _regeneration_request(request)
    if normalized["source_revision"] != current_source_revision:
        raise StaleRegenerationError(
            "source",
            normalized["source_revision"],
            current_source_revision,
        )
    current_dependencies = current_dependency_revisions or {}
    for name, expected in normalized["dependency_revisions"].items():
        actual = current_dependencies.get(name)
        if expected != actual:
            raise StaleRegenerationError(name, expected, actual)


def _replace_regeneration_draft(
    drafts: list[dict[str, Any]],
    target_id: str,
    replacement: dict[str, Any],
    *,
    accepted_predicate: Callable[[dict[str, Any]], bool],
) -> str:
    """Replace an unaccepted draft, or append a protected-result revision."""
    for index, draft in enumerate(drafts):
        if draft.get("proposal_id", draft.get("draft_id")) != target_id:
            continue
        if accepted_predicate(draft):
            protected_id = draft.get("proposal_id", draft.get("draft_id"))
            replacement = deepcopy(replacement)
            replacement["regenerated_from_id"] = protected_id
            drafts.append(replacement)
            return "appended"
        drafts[index] = replacement
        return "replaced"
    raise ValueError(f"Regeneration target not found: {target_id}")


def _regeneration_job(
    job_id: str,
    request: dict[str, Any],
    *,
    status: str = "pending",
) -> dict[str, Any]:
    if not isinstance(job_id, str) or not job_id:
        raise ValueError("Regeneration job ID must be a nonempty string")
    if status not in _REGENERATION_JOB_STATUSES:
        raise ValueError("Unknown regeneration job status")
    normalized = _regeneration_request(request)
    return {
        "job_id": job_id,
        "status": status,
        "error": None,
        "target_kind": normalized["target_kind"],
        "target_id": normalized["target_id"],
        "all_drafts": normalized["all_drafts"],
        "source_revision": normalized["source_revision"],
        "dependency_revisions": normalized["dependency_revisions"],
        "targets": [],
        "created_at": _utc_now(),
        "started_at": _utc_now() if status == "running" else None,
        "updated_at": _utc_now(),
        "finished_at": None,
        "attempt": 1,
    }


def _new_analysis_stages(
    source_revision: str,
    *,
    has_pdf: bool,
) -> dict[str, dict[str, Any]]:
    stages = {
        "extraction": _analysis_stage("pending", source_revision),
        "image_analysis": _analysis_stage(
            "pending", source_revision, ("extraction",)
        ),
        "text_analysis": _analysis_stage(
            "pending", source_revision, ("extraction",)
        ),
        "blueprint": _analysis_stage(
            "pending", source_revision, ("text_analysis", "image_analysis")
        ),
    }
    for name, dependencies in _NARRATIVE_STAGE_DEPENDENCIES.items():
        stages[name] = _analysis_stage("pending", source_revision, dependencies)
    if not has_pdf:
        stages["image_analysis"]["status"] = "not_applicable"
    return stages


def _ensure_analysis_stage_metadata(adventure: dict[str, Any]) -> bool:
    """Add staged-analysis metadata without changing legacy stage results."""
    stages = adventure.get("analysis_stages")
    if not isinstance(stages, dict):
        return False
    source_revision = adventure.get("source_revision")
    changed = adventure.get("analysis_stage_version") != _ANALYSIS_STAGE_VERSION
    adventure["analysis_stage_version"] = _ANALYSIS_STAGE_VERSION
    for name, stage in list(stages.items()):
        if not isinstance(stage, dict):
            continue
        defaults = _analysis_stage(
            stage.get("status", "pending"),
            stage.get("source_revision") or source_revision,
            _CORE_STAGE_DEPENDENCIES.get(name, ()),
        )
        for key, value in defaults.items():
            if key not in stage or (
                key == "source_revision" and stage[key] is None and value is not None
            ):
                stage[key] = value
                changed = True
    for name, dependencies in _NARRATIVE_STAGE_DEPENDENCIES.items():
        if name not in stages:
            stages[name] = _analysis_stage(
                "unavailable", source_revision, dependencies, legacy=True
            )
            changed = True
        else:
            stage = stages[name]
            if stage.get("depends_on") != list(dependencies):
                stage["depends_on"] = list(dependencies)
                changed = True
    return changed


def _blocked_stage_error(
    stages: dict[str, Any], stage_name: str,
) -> str | None:
    stage = stages[stage_name]
    dependencies = stage.get("depends_on", [])
    incomplete = [
        dependency for dependency in dependencies
        if stages.get(dependency, {}).get("status") not in ("complete", "not_applicable")
    ]
    if not incomplete:
        return None
    details = []
    for dependency in incomplete:
        dependency_stage = stages.get(dependency, {})
        status = dependency_stage.get("status", "missing")
        error = dependency_stage.get("error")
        details.append(f"{dependency} ({status}{f': {error}' if error else ''})")
    return "Prerequisite stages are incomplete: " + ", ".join(details)


def _adventure_presentation(text: str) -> str:
    explicit = re.search(r"(?im)^\s*(?:synopsis|summary|premise)\s*:\s*(.+)", text)
    if explicit:
        candidate = explicit.group(1).strip()
    else:
        introduction = re.search(
            r"(?im)^\s*#{0,6}\s*(?:introduction|overview|adventure background)\s*:?\s*$",
            text,
        )
        content = text[introduction.end():] if introduction else text
        paragraphs = re.split(r"\n\s*\n", content)
        candidate = ""
        for paragraph in paragraphs:
            lines = [
                line.strip() for line in paragraph.splitlines()
                if line.strip()
                and not line.lstrip().startswith("#")
                and not re.match(
                    r"(?:title|quest|system|(?:required\s+)?level|party size|written by|credits|version)\s*:",
                    line.strip(), re.IGNORECASE,
                )
            ]
            cleaned = " ".join(lines)
            if len(cleaned) >= 30 and re.search(r"[.!?]", cleaned):
                candidate = cleaned
                break
    candidate = re.sub(r"\s+", " ", candidate).strip()
    if len(candidate) <= 360:
        return candidate
    prefix = candidate[:360]
    sentences = list(re.finditer(r"[.!?](?=\s|$)", prefix))
    if sentences and sentences[-1].end() >= 80:
        return prefix[:sentences[-1].end()]
    return prefix.rsplit(" ", 1)[0].rstrip(" ,;:") + "..."


def _blueprint_has_text_evidence(blueprint: Any) -> bool:
    if not isinstance(blueprint, dict):
        return False
    components = list(blueprint.get("unassigned", []))
    for location in blueprint.get("locations", []):
        if isinstance(location, dict):
            components.extend(location.get("components", []))
    return any(
        isinstance(evidence, dict) and evidence.get("stage") == "text_analysis"
        for component in components if isinstance(component, dict)
        for evidence in component.get("evidence", [])
    ) or any(
        isinstance(evidence, dict) and evidence.get("stage") == "text_analysis"
        for starting_location in blueprint.get("starting_locations", [])
        if isinstance(starting_location, dict)
        for evidence in starting_location.get("evidence", [])
    )


def _text_analysis_error(result: dict[str, Any]) -> str | None:
    errors = [
        f"Document offset {chunk['start']}: {chunk['error']}"
        for chunk in result["chunks"] if chunk["error"]
    ]
    if not result["extraction_complete"]:
        errors.append("PDF text extraction is incomplete")
    if not any(chunk.get("observations") for chunk in result["chunks"]) and not errors:
        errors.append("Text analysis found no source-grounded observations")
    return "; ".join(errors) or None


class SceneAssetGenerationUnavailable(RuntimeError):
    """Raised when the separately configured local asset model is unavailable."""


class SceneGenerationUnavailable(RuntimeError):
    """Raised when the local scene-layout model is unavailable."""


class SceneGenerationBlocked(ValueError):
    """Raised when source or asset readiness blocks scene generation."""


class CharacterCreationApplication:
    def __init__(
        self,
        project_root: Path,
        data_directory: Path,
        portrait_generation: PortraitGenerationService | None = None,
        map_vision: OllamaMapVision | None = None,
        text_analysis: OllamaTextAnalysis | None = None,
        asset_generator: OllamaAssetGenerator | None = None,
    ) -> None:
        self.project_root = project_root
        self.store = CharacterStore(data_directory)
        self.portrait_storage = GeneratedPortraitStorage(data_directory)
        self.portrait_generation = portrait_generation
        self.map_vision = map_vision
        self.text_analysis = text_analysis
        self.asset_generator = asset_generator
        self._journey_lock = RLock()
        self._journey_parties: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._journey_sessions: dict[str, JourneySession] = {}
        self._map_analysis_jobs: dict[str, dict[str, Any]] = {}
        self._active_generation_jobs: set[str] = set()
        self._active_analysis_stages: set[tuple[str, str]] = set()
        self.portrait_packs = load_portrait_packs(
            project_root / "content" / "portrait-packs"
        )
        self.asset_registry = AssetRegistry()
        self.asset_registry.register(
            AssetRevision(
                "theme.cinzel",
                1,
                "font",
                frozenset({"display", "cinzel"}),
                frozenset({"ui"}),
                "Unity Resources: theme.cinzel",
            )
        )
        self.asset_registry.register(
            AssetRevision(
                "theme.medievalsharp",
                1,
                "font",
                frozenset({"display", "medievalsharp"}),
                frozenset({"ui"}),
                "Unity Resources: theme.medievalsharp",
            )
        )
        for asset_id, tags, resource in (
            (
                "theme.dnd35.wood",
                frozenset({"theme", "wood", "ui"}),
                "theme.dnd35.wood",
            ),
            (
                "theme.dnd35.metal",
                frozenset({"theme", "metal", "ui"}),
                "theme.dnd35.metal",
            ),
            (
                "theme.dnd35.wood-active",
                frozenset({"theme", "wood", "ui", "active"}),
                "theme.dnd35.wood-active",
            ),
            (
                "theme.dnd35.wood-hover",
                frozenset({"theme", "wood", "ui", "hover"}),
                "theme.dnd35.wood-hover",
            ),
            (
                "theme.dnd35.frame",
                frozenset({"theme", "wood", "metal", "frame", "ui"}),
                "theme.dnd35.frame",
            ),
        ):
            self.asset_registry.register(
                AssetRevision(
                    asset_id,
                    1,
                    "texture",
                    tags,
                    frozenset({"ui"}),
                    f"Unity Resources: {resource}",
                )
            )
        self.manifests: dict[tuple[str, str], dict[str, Any]] = {}
        packages: list[Package] = []
        for package_path in sorted((project_root / "content").glob("*/package.json")):
            manifest: dict[str, Any] = json.loads(package_path.read_text())
            validate_ruleset_package(manifest)
            package_id = manifest.get("id", manifest.get("package_id"))
            package_version = manifest["version"]
            key = (package_id, package_version)
            if key in self.manifests:
                raise ValueError(
                    f"Duplicate rules package found: {package_id}@{package_version}"
                )
            self.manifests[key] = manifest
            packages.append(
                Package(
                    package_id=package_id,
                    version=package_version,
                    dependencies=manifest.get("dependencies", {}),
                    definitions=manifest.get("definitions", {}),
                    operations=manifest.get("operations", []),
                )
            )
        self.resolver = PackageResolver(packages)
        self._recover_analysis_stages()
        self._recover_shared_scene_assets()

    def handle(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        route = unquote(urlsplit(path).path)
        body = payload or {}
        try:
            return self._dispatch(method.upper(), route, body)
        except FileNotFoundError:
            return self._error(404, "not-found", "The requested record was not found")
        except PortraitGenerationUnavailableError as error:
            return self._error(503, "portrait-generation-unavailable", str(error))
        except PortraitGenerationError as error:
            return self._error(502, "portrait-generation-failed", str(error))
        except SceneAssetGenerationUnavailable as error:
            return self._error(503, "scene-asset-generation-unavailable", str(error))
        except SceneGenerationUnavailable as error:
            return self._error(503, "scene-generation-unavailable", str(error))
        except SceneGenerationBlocked as error:
            return self._error(409, "scene-generation-blocked", str(error))
        except PackageVersionUnavailableError as error:
            return self._error(409, "package-version-unavailable", str(error))
        except (DefinitionValidationError, PackageResolutionError, ValueError) as error:
            return self._error(400, "invalid-request", str(error))
        except OSError as error:
            return self._error(500, "storage-failure", str(error))

    def handle_image(
        self,
        method: str,
        path: str,
    ) -> tuple[int, bytes, str]:
        route = unquote(urlsplit(path).path)
        try:
            if method.upper() != "GET":
                return 405, b"", "application/octet-stream"
            parts = route.removeprefix("/api/rulesets/").split("/")
            if (
                route.startswith("/api/rulesets/")
                and len(parts) == 6
                and parts[1] == "adventures"
                and parts[3] == "locations"
                and parts[5] == "image"
            ):
                return 200, self._read_adventure_map_image(parts[0], parts[2], parts[4]), "image/png"
            library_suffix = route.removeprefix(
                "/api/portraits/generated/"
            ).split("/")
            if (
                route.startswith("/api/portraits/generated/")
                and len(library_suffix) == 2
                and library_suffix[1] == "image"
            ):
                data, content_type, _ = self.portrait_storage.read_library_asset(
                    library_suffix[0]
                )
                return 200, data, content_type
            suffix = route.removeprefix("/api/drafts/").split("/")
            if (
                len(suffix) == 4
                and suffix[1] == "portrait-candidates"
                and suffix[3] == "image"
            ):
                draft_id, candidate_id = suffix[0], suffix[2]
                self._load_workflow(draft_id)
                data, content_type, _ = self.portrait_storage.read_candidate(
                    draft_id,
                    candidate_id,
                )
                return 200, data, content_type
            if (
                len(suffix) == 4
                and suffix[1] == "portraits"
                and suffix[3] == "image"
            ):
                draft_id, portrait_id = suffix[0], suffix[2]
                workflow = self._load_workflow(draft_id)
                reference = workflow.presentation.portrait
                if reference != f"generated-portrait:{portrait_id}":
                    raise FileNotFoundError(portrait_id)
                data, content_type, _ = self.portrait_storage.read_applied(
                    draft_id,
                    reference,
                )
                return 200, data, content_type
            return 404, b"", "application/octet-stream"
        except FileNotFoundError:
            return 404, b"", "application/octet-stream"
        except ValueError:
            return 400, b"", "application/octet-stream"
        except OSError:
            return 500, b"", "application/octet-stream"

    def _dispatch(
        self, method: str, route: str, body: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        if route == "/api/rulesets" and method == "GET":
            return 200, {"rulesets": self.list_rulesets()}
        if route.startswith("/api/rulesets/") and route.endswith("/flow") and method == "GET":
            package_id = route.removeprefix("/api/rulesets/").removesuffix("/flow").strip("/")
            manifest, versions, definitions = self._resolve_ruleset(package_id)
            return 200, self._flow_payload(manifest, versions, definitions)
        ruleset_prefix = "/api/rulesets/"
        if route.startswith(ruleset_prefix):
            suffix = route.removeprefix(ruleset_prefix).split("/")
            ruleset_id = suffix[0]
            if len(suffix) == 2 and suffix[1] == "adventures" and method == "GET":
                self._resolve_ruleset(ruleset_id)
                return 200, {"adventures": self._list_adventures(ruleset_id)}
            if len(suffix) == 3 and suffix[1] == "adventures" and method == "DELETE":
                with self._journey_lock:
                    return 200, self._delete_adventure(ruleset_id, suffix[2])
            if (
                len(suffix) == 3
                and suffix[1:] == ["adventures", "ingest"]
                and method == "POST"
            ):
                return 201, self._ingest_adventure(ruleset_id, body)
            if (
                len(suffix) == 4 and suffix[1:] == ["adventures", "ingest", "jobs"]
                and method == "POST"
            ):
                if set(body) != {"pdf_base64"}:
                    raise ValueError("Provide exactly one PDF for background import")
                self._resolve_ruleset(ruleset_id)
                self._decode_adventure_pdf(body["pdf_base64"])
                with self._journey_lock:
                    return 202, self._launch_map_analysis_job(ruleset_id, None, body)
            if (
                len(suffix) == 5 and suffix[1:4] == ["adventures", "ingest", "jobs"]
                and method == "GET"
            ):
                return 200, self._map_analysis_job(ruleset_id, None, suffix[4])
            if (
                len(suffix) == 4
                and suffix[1] == "adventures"
                and suffix[3] == "text"
                and method == "GET"
            ):
                return 200, self._adventure_text(ruleset_id, suffix[2])
            if (
                len(suffix) == 5 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "extraction"] and method == "POST"
            ):
                if body:
                    raise ValueError("Text extraction retry does not accept a request body")
                return 200, self._extract_adventure_pages(ruleset_id, suffix[2])
            if (
                len(suffix) == 5 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "image-analysis"] and method == "POST"
            ):
                if body:
                    raise ValueError("Image analysis retry does not accept a request body")
                return 200, self._analyze_adventure_images(ruleset_id, suffix[2])
            if (
                len(suffix) == 5 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "text-analysis"] and method == "POST"
            ):
                if body:
                    raise ValueError("Text analysis retry does not accept a request body")
                return 200, self._generate_text_blueprint(ruleset_id, suffix[2])
            if (
                len(suffix) == 7 and suffix[1] == "adventures"
                and suffix[3:5] == ["analysis", "narrative"]
                and suffix[6] == "retry"
                and method == "POST"
            ):
                if body:
                    raise ValueError("Narrative stage retry does not accept a request body")
                return 200, self._retry_narrative_stage(
                    ruleset_id, suffix[2], suffix[5]
                )
            if (
                len(suffix) == 5 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "evidence-review"] and method == "POST"
            ):
                return 200, self._review_text_evidence(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 5 and suffix[1] == "adventures"
                and suffix[3:] in (
                    ["analysis", "text-blueprint"],
                    ["analysis", "blueprint"],
                )
                and method == "POST"
            ):
                if body:
                    raise ValueError("Text blueprint generation does not accept a request body")
                if suffix[4] == "blueprint":
                    return 200, self._assemble_adventure_blueprint(ruleset_id, suffix[2])
                return 200, self._generate_text_blueprint(ruleset_id, suffix[2])
            if (
                len(suffix) == 5 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "readiness"] and method == "POST"
            ):
                return 200, self._adventure_scene_readiness(ruleset_id, suffix[2], body or {})
            if (
                len(suffix) == 4 and suffix[1] == "adventures"
                and suffix[3] == "resources" and method == "GET"
            ):
                return 200, self._adventure_resources(ruleset_id, suffix[2])
            if (
                len(suffix) == 6 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "assets", "jobs"] and method == "POST"
            ):
                return 202, self._start_scene_asset_job(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 7 and suffix[1] == "adventures"
                and suffix[3:6] == ["analysis", "assets", "jobs"] and method == "GET"
            ):
                return 200, self._scene_asset_job(ruleset_id, suffix[2], suffix[6])
            if (
                len(suffix) == 6 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "regeneration", "jobs"] and method == "POST"
            ):
                return 202, self._start_regeneration_job(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 7 and suffix[1] == "adventures"
                and suffix[3:6] == ["analysis", "regeneration", "jobs"] and method == "GET"
            ):
                return 200, self._regeneration_job_status(ruleset_id, suffix[2], suffix[6])
            if (
                len(suffix) == 6 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "assets", "accept"] and method == "POST"
            ):
                return 200, self._accept_scene_asset_proposals(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 6 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "assets", "review"] and method == "POST"
            ):
                return 200, self._review_scene_asset_proposals(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 6 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "scene-drafts", "jobs"] and method == "POST"
            ):
                return 202, self._start_scene_draft_job(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 7 and suffix[1] == "adventures"
                and suffix[3:6] == ["analysis", "scene-drafts", "jobs"] and method == "GET"
            ):
                return 200, self._scene_draft_job(ruleset_id, suffix[2], suffix[6])
            if (
                len(suffix) == 6 and suffix[1] == "adventures"
                and suffix[3:] == ["analysis", "scene-drafts", "review"] and method == "POST"
            ):
                return 200, self._review_scene_draft(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 4
                and suffix[1] == "adventures"
                and suffix[3] == "review"
                and method == "GET"
            ):
                return 200, self._adventure_review(ruleset_id, suffix[2])
            if (
                len(suffix) == 4
                and suffix[1] == "adventures"
                and suffix[3] == "review"
                and method == "PUT"
            ):
                with self._journey_lock:
                    return 200, self._review_adventure(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 4
                and suffix[1] == "adventures"
                and suffix[3] == "analyze-maps"
                and method == "POST"
            ):
                adventure = self._find_adventure(ruleset_id, suffix[2])
                return 200, self._reanalyze_adventure_maps(
                    ruleset_id, suffix[2], body, initial=not adventure.get("locations"),
                )
            if (
                len(suffix) == 5 and suffix[1] == "adventures"
                and suffix[3:] == ["analyze-maps", "jobs"] and method == "POST"
            ):
                return 202, self._start_map_analysis_job(ruleset_id, suffix[2], body)
            if (
                len(suffix) == 6 and suffix[1] == "adventures"
                and suffix[3:5] == ["analyze-maps", "jobs"] and method == "GET"
            ):
                return 200, self._map_analysis_job(ruleset_id, suffix[2], suffix[5])
            if (
                len(suffix) == 4
                and suffix[1] == "adventures"
                and suffix[3] == "party"
                and method == "POST"
            ):
                with self._journey_lock:
                    return 200, self._assemble_adventure_party(
                        ruleset_id,
                        suffix[2],
                        body,
                    )
            if (
                len(suffix) == 4 and suffix[1] == "adventures"
                and suffix[3] == "start" and method == "POST"
            ):
                with self._journey_lock:
                    return 200, self._start_journey(ruleset_id, suffix[2], body)
        if route.startswith("/api/journey-sessions/"):
            suffix = route.removeprefix("/api/journey-sessions/").split("/")
            if len(suffix) == 1 and method == "GET":
                return 200, self._journey_action(suffix[0], None, {})
            if len(suffix) == 2 and suffix[1] in ("move", "transition") and method == "POST":
                return 200, self._journey_action(suffix[0], suffix[1], body)
        if route == "/api/drafts" and method == "GET":
            return 200, {"drafts": self.store.list_drafts()}
        if route == "/api/drafts" and method == "POST":
            workflow = self._create_draft(body)
            self.store.save_draft(workflow)
            return 201, self._draft_payload(workflow)

        draft_prefix = "/api/drafts/"
        if route.startswith(draft_prefix):
            suffix = route.removeprefix(draft_prefix).split("/")
            draft_id = suffix[0]
            if len(suffix) == 1 and method == "DELETE":
                self.store.load_draft_record(draft_id)
                self.portrait_storage.delete_candidates(draft_id)
                self.store.delete_draft_record(draft_id)
                return 200, {"deleted": draft_id}
            workflow = self._load_workflow(draft_id)
            if len(suffix) == 1 and method == "GET":
                return 200, self._draft_payload(workflow)
            if len(suffix) == 1 and method == "PUT":
                if body.get("field_id") == "race":
                    self._migrate_legacy_race_tints(workflow)
                workflow.set_field(body.get("field_id"), body.get("value"))
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if (
                len(suffix) == 3
                and suffix[1:] == ["appearance", "colors"]
                and method == "PUT"
            ):
                color_names = {
                    "skin",
                    "hair",
                    "cloths",
                    "secondary",
                    "pants",
                    "iris",
                }
                if not isinstance(body, dict):
                    raise ValueError("Appearance color updates must be a JSON object")

                if set(body) == {"tint_name", "color"}:
                    tint_name = body["tint_name"]
                    if not isinstance(tint_name, str) or tint_name not in color_names:
                        raise ValueError("Unknown appearance color tint")
                    color_updates = {tint_name: body["color"]}
                else:
                    color_updates = body
                    if not color_updates:
                        raise ValueError(
                            "Appearance color updates must include at least one tint"
                        )
                    unknown_colors = set(color_updates) - color_names
                    if unknown_colors:
                        raise ValueError(
                            "Unsupported appearance color field(s): "
                            + ", ".join(sorted(unknown_colors))
                        )

                race_tints = None
                recipe = None
                if {"skin", "hair", "iris"} & set(color_updates):
                    self._migrate_legacy_race_tints(workflow)
                    recipe = generate_model_recipe(workflow)
                    race_choice_id = recipe.race_choice_id
                    race_tints = workflow.presentation.material_tints_by_race.setdefault(
                        race_choice_id, {}
                    )
                    race_color_options = recipe.appearance_color_options

                for color_name, color in color_updates.items():
                    if not isinstance(color, str):
                        raise ValueError(f"{color_name} color must be text")
                    if color and re.fullmatch(r"#[0-9A-Fa-f]{6}", color) is None:
                        raise ValueError(
                            f"{color_name} color must be a #RRGGBB hex value"
                        )
                    if color_name in {"skin", "hair", "iris"}:
                        if color:
                            normalized_color = color.upper()
                            if normalized_color not in race_color_options.get(
                                color_name, []
                            ):
                                raise ValueError(
                                    f"{color_name} color is not available for "
                                    f"{recipe.race_choice_id}"
                                )
                            race_tints[color_name] = color.upper()
                        else:
                            race_tints.pop(color_name, None)
                    elif color:
                        workflow.configure_appearance(
                            **{f"tint:{color_name}": color.upper()}
                        )
                    else:
                        workflow.presentation.material_tints.pop(color_name, None)
                if race_tints is not None and not race_tints:
                    workflow.presentation.material_tints_by_race.pop(
                        recipe.race_choice_id, None
                    )
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if (
                len(suffix) == 2
                and suffix[1] == "portrait-candidates"
                and method == "POST"
            ):
                if set(body) - {"description"}:
                    raise ValueError("Portrait generation accepts only description")
                description = body.get("description", "")
                if not isinstance(description, str):
                    raise ValueError("description must be text")
                if self.portrait_generation is None:
                    raise PortraitGenerationUnavailableError(
                        "Configure ComfyUI with --comfyui-workflow before "
                        "generating portraits"
                    )
                if self.portrait_storage.list_candidates(draft_id):
                    return self._error(
                        409,
                        "portrait-candidate-exists",
                        "Use or discard the current portrait candidate first",
                    )
                image, provenance = self.portrait_generation.generate(
                    workflow,
                    description,
                )
                self.portrait_storage.save_candidate(
                    draft_id,
                    image,
                    provenance,
                )
                return 201, self._draft_payload(workflow)
            if (
                len(suffix) == 4
                and suffix[1] == "portrait-candidates"
                and suffix[3] == "apply"
                and method == "POST"
            ):
                if body:
                    raise ValueError("Portrait apply requests do not accept a body")
                reference, _ = self.portrait_storage.promote_candidate(
                    draft_id,
                    suffix[2],
                )
                workflow.configure_appearance(portrait=reference)
                self.store.save_draft(workflow)
                self.portrait_storage.delete_candidate(draft_id, suffix[2])
                return 200, self._draft_payload(workflow)
            if (
                len(suffix) == 4
                and suffix[1] == "portrait-candidates"
                and suffix[3] == "discard"
                and method == "POST"
            ):
                if body:
                    raise ValueError("Portrait discard requests do not accept a body")
                self.portrait_storage.promote_candidate(draft_id, suffix[2])
                self.portrait_storage.delete_candidate(draft_id, suffix[2])
                return 200, self._draft_payload(workflow)
            if len(suffix) == 2 and suffix[1] == "roll" and method == "POST":
                if set(body) != {"field_id"}:
                    raise ValueError("Roll requests accept only field_id")
                field_id = body.get("field_id")
                if not isinstance(field_id, str):
                    raise ValueError("field_id must be a string")
                workflow.roll_field(field_id)
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if len(suffix) == 2 and suffix[1] == "roll-group" and method == "POST":
                if set(body) != {"group_id"}:
                    raise ValueError("Group roll requests accept only group_id")
                group_id = body.get("group_id")
                if not isinstance(group_id, str):
                    raise ValueError("group_id must be a string")
                workflow.roll_group(group_id)
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if len(suffix) == 2 and suffix[1] == "advance" and method == "POST":
                workflow.advance_step()
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if len(suffix) == 2 and suffix[1] == "step" and method == "POST":
                if set(body) != {"step_id"}:
                    raise ValueError("Step selection requests accept only step_id")
                step_id = body.get("step_id")
                if not isinstance(step_id, str):
                    raise ValueError("step_id must be a string")
                workflow.set_current_step(step_id)
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if (
                len(suffix) == 3
                and suffix[1:] == ["equipment", "wealth"]
                and method == "POST"
            ):
                if set(body) != {"method"}:
                    raise ValueError(
                        "Starting wealth requests accept only method"
                    )
                wealth_method = body.get("method")
                if not isinstance(wealth_method, str):
                    raise ValueError("method must be roll or average")
                workflow.choose_starting_wealth(wealth_method)
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if (
                len(suffix) == 3
                and suffix[1:] == ["equipment", "purchase"]
                and method == "POST"
            ):
                if set(body) != {"item_id"}:
                    raise ValueError(
                        "Purchase requests accept only item_id"
                    )
                item_id = body.get("item_id")
                if not isinstance(item_id, str):
                    raise ValueError("item_id must be a string")
                workflow.purchase_item(item_id)
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if (
                len(suffix) == 3
                and suffix[1:] == ["equipment", "equip"]
                and method == "POST"
            ):
                if set(body) != {"instance_id", "slot"}:
                    raise ValueError(
                        "Equip requests accept only instance_id and slot"
                    )
                instance_id = body.get("instance_id")
                slot = body.get("slot")
                if not isinstance(instance_id, str) or not isinstance(slot, str):
                    raise ValueError("instance_id and slot must be strings")
                workflow.equip_item(instance_id, slot)
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if (
                len(suffix) == 3
                and suffix[1:] == ["equipment", "unequip"]
                and method == "POST"
            ):
                if set(body) != {"instance_id"}:
                    raise ValueError(
                        "Unequip requests accept only instance_id"
                    )
                instance_id = body.get("instance_id")
                if not isinstance(instance_id, str):
                    raise ValueError("instance_id must be a string")
                workflow.unequip_item(instance_id)
                self.store.save_draft(workflow)
                return 200, self._draft_payload(workflow)
            if len(suffix) == 2 and suffix[1] == "review" and method == "POST":
                return 200, workflow.review()
            if len(suffix) == 2 and suffix[1] == "finalize" and method == "POST":
                character = workflow.finalize()
                self.store.save_character(character)
                return 200, {"character": character.to_record()}
            return self._error(404, "not-found", "Unknown draft operation")

        character_prefix = "/api/characters/"
        if route.startswith(character_prefix) and route.endswith("/start") and method == "POST":
            character_id = route.removeprefix(character_prefix).removesuffix("/start").strip("/")
            return 200, self._start_character(character_id)
        return self._error(404, "not-found", "Unknown API route")

    def _adventure_directory(self, ruleset_id: str, *, create: bool = False) -> Path:
        safe_id = self.store._validate_record_id(ruleset_id)
        data_root = self.store.path.resolve()
        adventures_root = self.store.path / "adventures"
        directory = adventures_root / safe_id
        for path in (adventures_root, directory):
            if path.is_symlink():
                raise OSError("Adventure storage cannot use symbolic links")
            try:
                path.resolve().relative_to(data_root)
            except ValueError as error:
                raise OSError("Adventure storage escapes the data directory") from error
        if create:
            directory.mkdir(parents=True, exist_ok=True)
        return directory

    def _list_adventures(self, ruleset_id: str) -> list[dict[str, Any]]:
        directory = self._adventure_directory(ruleset_id)
        if not directory.exists():
            return []
        if not directory.is_dir():
            raise OSError("Adventure storage path is not a directory")
        adventures = []
        for record_path in sorted(directory.glob("*.json")):
            if record_path.is_symlink():
                raise OSError("Adventure manifests cannot be symbolic links")
            record = json.loads(record_path.read_text(encoding="utf-8"))
            if not isinstance(record, dict):
                raise ValueError("Adventure manifest is invalid")
            if record.get("ruleset_id") == ruleset_id:
                record_id = self.store._validate_record_id(record["id"])
                assets = directory / record_id
                source = assets / "source.txt"
                if assets.is_symlink() or source.is_symlink():
                    raise OSError("Adventure assets cannot be symbolic links")
                record["has_text_source"] = (
                    record.get("map_analysis") is None and source.is_file()
                )
                if "presentation" not in record:
                    record["presentation"] = _adventure_presentation(
                        str(record.get("description") or "")
                    )
                if _ensure_analysis_stage_metadata(record):
                    self._write_adventure(ruleset_id, record)
                adventures.append(record)
        return adventures

    def _find_adventure(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        self.store._validate_record_id(adventure_id)
        adventure = next(
            (item for item in self._list_adventures(ruleset_id) if item.get("id") == adventure_id),
            None,
        )
        if adventure is None:
            raise FileNotFoundError(adventure_id)
        return adventure

    def _delete_adventure(self, ruleset_id: str, adventure_id: str) -> dict[str, str]:
        self._resolve_ruleset(ruleset_id)
        self._recover_shared_scene_assets()
        self._find_adventure(ruleset_id, adventure_id)
        if (ruleset_id, adventure_id) in self._active_analysis_stages or any(
            job["status"] == "running"
            and (job["ruleset_id"], job["adventure_id"]) == (ruleset_id, adventure_id)
            for job in self._map_analysis_jobs.values()
        ):
            raise ValueError("Cannot delete a journey while analysis is running")
        if any(
            session.adventure.get("id") == adventure_id
            and session.adventure.get("ruleset_id") == ruleset_id
            for session in self._journey_sessions.values()
        ):
            raise ValueError(
                "Cannot delete a journey with an active session; "
                "restart the service after finishing the session"
            )

        directory = self._adventure_directory(ruleset_id)
        record_path = directory / f"{adventure_id}.json"
        asset_directory = directory / adventure_id
        if record_path.is_symlink() or asset_directory.is_symlink():
            raise OSError("Adventure storage cannot use symbolic links")
        if not record_path.is_file():
            raise FileNotFoundError(adventure_id)
        if asset_directory.exists():
            if not asset_directory.is_dir():
                raise OSError("Adventure asset path is not a directory")
            shutil.rmtree(asset_directory)
        record_path.unlink()
        for key in list(self._journey_parties):
            if key[:2] == (ruleset_id, adventure_id):
                del self._journey_parties[key]
        return {"deleted": adventure_id}

    def _adventure_text(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        self._resolve_ruleset(ruleset_id)
        adventure = self._find_adventure(ruleset_id, adventure_id)
        assets = self._adventure_directory(ruleset_id) / adventure_id
        text_path = assets / "source.txt"
        pdf_path = assets / "source.pdf"
        if assets.is_symlink() or text_path.is_symlink() or pdf_path.is_symlink():
            raise OSError("Adventure assets cannot be symbolic links")
        if text_path.is_file():
            extraction = adventure.get("analysis_stages", {}).get("extraction", {})
            complete = not extraction or extraction.get("status") == "complete"
            return {"text": text_path.read_text(encoding="utf-8"), "complete": complete}
        if adventure.get("map_analysis", {}).get("has_pdf_source"):
            if not pdf_path.is_file():
                raise ValueError("The saved journey PDF is missing")
            with pdf_path.open("rb") as source:
                pdf_data = source.read(_MAX_ADVENTURE_PDF_BYTES + 1)
            if len(pdf_data) > _MAX_ADVENTURE_PDF_BYTES:
                raise ValueError("Adventure PDFs must be 8 MiB or smaller")
            text = extract_pdf_text(pdf_data)
            return {"text": text, "complete": bool(text.strip())}
        return {"text": adventure.get("description") or "", "complete": False}

    def _read_adventure_map_image(self, ruleset_id: str, adventure_id: str, location_id: str) -> bytes:
        self.store._validate_record_id(location_id)
        adventure = self._find_adventure(ruleset_id, adventure_id)
        location = next(
            (item for item in adventure.get("locations", []) if item.get("id") == location_id),
            None,
        )
        if location is None or location.get("source", {}).get("image") != f"{adventure_id}/{location_id}.png":
            raise FileNotFoundError(location_id)
        directory = self._adventure_directory(ruleset_id)
        asset_directory = directory / adventure_id
        image_path = asset_directory / f"{location_id}.png"
        if asset_directory.is_symlink() or image_path.is_symlink():
            raise OSError("Map assets cannot be symbolic links")
        with image_path.open("rb") as image_file:
            data = image_file.read(16 * 1024 * 1024 + 1)
        if len(data) > 16 * 1024 * 1024:
            raise ValueError("Map image exceeds the size limit")
        return data

    def _narrative_board(self, adventure: dict[str, Any]):
        rooms = []
        total = 0
        for item in adventure.get("rooms", []):
            origin = item["origin"]
            width, height = item["width"], item["height"]
            x, y = origin["x"], origin["y"]
            if (
                any(type(v) is not int for v in (width, height, x, y))
                or not (1 <= width <= 128 and 1 <= height <= 128)
                or not (0 <= x <= 4096 and 0 <= y <= 4096)
            ):
                raise ValueError("Narrative room dimensions exceed review limits")
            total += width * height
            if total > 65536:
                raise ValueError("Narrative board exceeds review limits")
            rooms.append(SceneRoom(
                item["room_id"], item["name"], width, height, x, y,
                item.get("terrain", "stone_floor"), item.get("description", ""),
                item.get("ambient_light", "bright"),
            ))
        manifest = IntermediateSceneManifest(
            quest_id=adventure["quest_id"], title=adventure["title"],
            rooms=rooms, entry_points=adventure.get("entry_points", []),
            entities=[
                SceneEntity(
                    entity_id=item["entity_id"], name=item["name"], kind=item["kind"],
                    position=item.get("position", {"x": 0, "y": 0}),
                    definition_ref=item.get("definition_ref"),
                    ruleset_system=item.get("ruleset_system", "dnd35"),
                    stats_override=item.get("stats_override", {}),
                )
                for item in adventure.get("entities", [])
            ],
            triggers=[
                SceneTrigger(
                    trigger_id=item["trigger_id"], name=item["name"], kind=item["kind"],
                    position=item.get("position", {"x": 0, "y": 0}),
                    test_requirement=item.get("test_requirement", {}),
                    effect=item.get("effect", {}),
                )
                for item in adventure.get("triggers", [])
            ],
        )
        return synthesize_board(manifest)

    def _adventure_review(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        self._resolve_ruleset(ruleset_id)
        adventure = self._find_adventure(ruleset_id, adventure_id)
        adventure = deepcopy(adventure)
        stages = adventure.get("analysis_stages", {})
        for stage_name, stage in stages.items():
            if not isinstance(stage, dict) or stage.get("status") != "pending":
                continue
            blocked_error = _blocked_stage_error(stages, stage_name)
            if blocked_error:
                stage["status"] = "blocked"
                stage["error"] = blocked_error
        adventure["location_scene_status"] = self._location_scene_status(adventure)
        board = self._narrative_board(adventure)
        fallback = deepcopy(adventure.get("narrative_fallback", {}))
        fallback["tiles"] = [
            {"x": tile.x, "y": tile.y, "walkable": tile.walkable}
            for tile in board.tiles.values()
        ]
        return {"adventure": adventure, "fallback": fallback}

    @staticmethod
    def _location_scene_status(adventure: dict[str, Any]) -> list[dict[str, Any]]:
        """Summarize independently generated scene state for every blueprint location."""
        blueprint = adventure.get("analysis_stages", {}).get("blueprint", {}).get("result")
        locations = blueprint.get("locations", []) if isinstance(blueprint, dict) else []
        blueprint_stage = adventure.get("analysis_stages", {}).get("blueprint", {})
        blueprint_ready = (
            blueprint_stage.get("status") == "complete"
            and isinstance(blueprint, dict)
            and blueprint.get("layout", {}).get("status") == "generated"
        )
        generation = adventure.get("scene_generation", {})
        drafts = generation.get("drafts", []) if isinstance(generation, dict) else []
        generated = adventure.get("generated_scene", {})
        statuses = []
        for location in locations:
            location_id = location.get("id")
            matching = [draft for draft in drafts if draft.get("location_id") == location_id]
            accepted = next(
                (draft for draft in matching if draft.get("review_status") == "accepted"),
                None,
            )
            pending = next(
                (draft for draft in matching if draft.get("status") == "pending_review"),
                None,
            )
            if not blueprint_ready:
                status = "blocked"
                error = "A reviewed 2D blueprint layout is required before scene generation"
            elif accepted or (
                isinstance(generated, dict)
                and generated.get("location_id") == location_id
                and generated.get("review_status") == "accepted"
            ):
                status = "accepted"
                error = None
            elif pending:
                status = "pending_review"
                error = None
            elif (
                isinstance(generation, dict)
                and generation.get("status") == "running"
                and generation.get("location_id") == location_id
            ):
                status = "running"
                error = None
            elif (
                isinstance(generation, dict)
                and generation.get("status") == "failed"
                and generation.get("location_id") == location_id
            ):
                status = "failed"
                error = generation.get("error")
            else:
                status = "not_started"
                error = None
            statuses.append({
                "location_id": location_id,
                "location_name": location.get("name", location_id),
                "status": status,
                "error": error,
                "warnings": (
                    generation.get("warnings", [])
                    if isinstance(generation, dict)
                    and generation.get("location_id") == location_id
                    else []
                ),
            })
        return statuses

    def _write_adventure(self, ruleset_id: str, adventure: dict[str, Any]) -> None:
        directory = self._adventure_directory(ruleset_id)
        record_path = directory / f"{self.store._validate_record_id(adventure['id'])}.json"
        if record_path.is_symlink():
            raise OSError("Adventure manifests cannot be symbolic links")
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as record_file:
                temp_path = Path(record_file.name)
                json.dump(adventure, record_file, sort_keys=True, indent=2)
                record_file.write("\n")
                record_file.flush()
                os.fsync(record_file.fileno())
            os.replace(temp_path, record_path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def _recover_shared_scene_assets(self) -> None:
        directory = self.store.path / "shared-scene-assets"
        if directory.is_symlink():
            raise OSError("Shared asset library cannot be a symbolic link")
        if not directory.exists():
            return
        with library_lock(self.store.path) as library:
            for path in library.glob(".generated.*.pending"):
                if path.is_symlink():
                    raise OSError("Pending asset records cannot be symbolic links")
                record = json.loads(path.read_text(encoding="utf-8"))
                source = record.get("source")
                if not isinstance(source, dict):
                    raise ValueError("Invalid pending asset source")
                try:
                    adventure = self._find_adventure(source["ruleset_id"], source["adventure_id"])
                except FileNotFoundError:
                    _LOGGER.warning("Pending asset source journey is unavailable: %s", path.name)
                    continue
                proposal = next((
                    item for item in adventure.get("asset_generation", {}).get("proposals", [])
                    if item.get("proposal_id") == source["proposal_id"]
                ), None)
                if proposal is None or proposal.get("status") != "accepted":
                    continue
                if (proposal.get("asset_id") != record.get("asset_id")
                    or proposal.get("shared_asset_id") != record.get("asset_id")
                    or proposal.get("revision") != record.get("revision")
                    or validate_mesh(proposal.get("mesh")) != validate_mesh(record.get("mesh"))):
                    raise ValueError("Pending asset does not match the accepted proposal")
                publish_asset(library, record)

    def _recover_analysis_stages(self) -> None:
        root = self.store.path / "adventures"
        if root.is_symlink():
            raise OSError("Adventure storage cannot use symbolic links")
        if not root.exists():
            return
        for directory in root.iterdir():
            if not directory.is_dir() or directory.is_symlink():
                continue
            ruleset_id = self.store._validate_record_id(directory.name)
            for adventure in self._list_adventures(ruleset_id):
                stages = adventure.get("analysis_stages", {})
                changed = False
                if _ensure_analysis_stage_metadata(adventure):
                    stages = adventure["analysis_stages"]
                    changed = True
                for stage in stages.values():
                    if not isinstance(stage, dict):
                        continue
                    if stage.get("status") == "running":
                        stage.update(status="failed", error="Analysis interrupted by service restart")
                        changed = True
                asset_generation = adventure.get("asset_generation", {})
                if asset_generation.get("status") == "running":
                    asset_generation.update(
                        status="failed", error="Asset generation interrupted by service restart"
                    )
                    changed = True
                scene_generation = adventure.get("scene_generation", {})
                if scene_generation.get("status") == "running":
                    scene_generation.update(
                        status="failed", error="Scene generation interrupted by service restart"
                    )
                    changed = True
                regeneration_jobs = adventure.get("regeneration_jobs", {})
                if isinstance(regeneration_jobs, dict):
                    for job in regeneration_jobs.values():
                        if not isinstance(job, dict) or job.get("status") != "running":
                            continue
                        job.update(
                            status="failed",
                            error="Regeneration interrupted by service restart",
                            finished_at=_utc_now(),
                            updated_at=_utc_now(),
                        )
                        changed = True
                if changed:
                    self._write_adventure(ruleset_id, adventure)

    def _run_adventure_stage(
        self, ruleset_id: str, adventure_id: str, stage_name: str,
        worker: Callable[[bytes], Any],
        *, commit: Callable[[dict[str, Any], Any], None] | None = None,
        result_error: Callable[[Any], str | None] | None = None,
    ) -> Any:
        key = (ruleset_id, adventure_id)
        with self._journey_lock:
            adventure = self._find_adventure(ruleset_id, adventure_id)
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            has_pdf = adventure.get("map_analysis", {}).get("has_pdf_source", False)
            if not has_pdf and stage_name in ("extraction", "image_analysis"):
                raise ValueError("This analysis stage requires a source PDF")
            path = self._adventure_directory(ruleset_id) / adventure_id / (
                "source.pdf" if has_pdf else "source.txt"
            )
            if path.parent.is_symlink() or path.is_symlink():
                raise OSError("Adventure assets cannot be symbolic links")
            with path.open("rb") as source:
                pdf_data = source.read(_MAX_ADVENTURE_PDF_BYTES + 1)
            if len(pdf_data) > _MAX_ADVENTURE_PDF_BYTES:
                raise ValueError("Adventure source must be 8 MiB or smaller")
            stages = adventure.get("analysis_stages")
            if stages is None:
                if has_pdf:
                    self._validate_adventure_pdf(pdf_data)
                adventure["source_revision"] = hashlib.sha256(pdf_data).hexdigest()
                adventure["analysis_stage_version"] = _ANALYSIS_STAGE_VERSION
                stages = adventure["analysis_stages"] = _new_analysis_stages(
                    adventure["source_revision"], has_pdf=has_pdf
                )
                if not has_pdf:
                    text = pdf_data.decode("utf-8")
                    stages["extraction"].update(
                        status="complete", result=[{"page": 0, "method": "text", "text": text, "error": ""}],
                        source_revision=adventure["source_revision"],
                    )
            elif _ensure_analysis_stage_metadata(adventure):
                stages = adventure["analysis_stages"]
            if not isinstance(stages, dict) or stage_name not in stages:
                raise ValueError("Unknown analysis stage")
            if hashlib.sha256(pdf_data).hexdigest() != adventure["source_revision"]:
                raise ValueError("Journey source changed; reload and retry")
            stage = stages[stage_name]
            blocked_error = (
                _blocked_stage_error(stages, stage_name)
                if stage_name.startswith("narrative_") else None
            )
            if blocked_error:
                if stage_name.startswith("narrative_"):
                    stage.update(
                        status="blocked", error=blocked_error, updated_at=_utc_now()
                    )
                    self._write_adventure(ruleset_id, adventure)
                raise ValueError(f"{stage_name} is blocked: {blocked_error}")
            stage.update(status="running", error=None, updated_at=_utc_now())
            self._write_adventure(ruleset_id, adventure)
            self._active_analysis_stages.add(key)
            snapshot = deepcopy(adventure)
        try:
            result = worker(pdf_data)
            with self._journey_lock:
                current = self._find_adventure(ruleset_id, adventure_id)
                if current != snapshot:
                    raise ValueError("Journey changed during analysis; reload and retry")
                if commit is not None:
                    commit(current, result)
                error = result_error(result) if result_error is not None else None
                provider = result.get("provider") if isinstance(result, dict) else None
                model = result.get("model") if isinstance(result, dict) else None
                current["analysis_stages"][stage_name].update(
                    status="failed" if error else "complete", error=error, result=result,
                    source_revision=current["source_revision"], provider=provider,
                    model=model, updated_at=_utc_now(),
                )
                if snapshot["analysis_stages"][stage_name].get("result") != result:
                    dependencies = {
                        "extraction": ("text_analysis", "blueprint"),
                        "image_analysis": ("blueprint",),
                        "text_analysis": ("blueprint",),
                    }
                    for dependent in dependencies.get(stage_name, ()):
                        stage = current["analysis_stages"][dependent]
                        if stage.get("status") != "pending":
                            stage.update(status="pending", error=f"{stage_name} changed; retry required")
                    for dependent, dependent_stage in current["analysis_stages"].items():
                        if (
                            dependent.startswith("narrative_")
                            and stage_name in dependent_stage.get("depends_on", [])
                            and dependent_stage.get("status") != "running"
                        ):
                            dependent_stage.update(
                                status="pending", error=f"{stage_name} changed; retry required",
                                updated_at=_utc_now(),
                            )
                self._write_adventure(ruleset_id, current)
            return result
        except Exception as error:
            with self._journey_lock:
                try:
                    current = self._find_adventure(ruleset_id, adventure_id)
                    current_stage = current["analysis_stages"][stage_name]
                    if current_stage.get("status") == "running":
                        current_stage.update(
                            status="failed", error=str(error), updated_at=_utc_now()
                        )
                        self._write_adventure(ruleset_id, current)
                except FileNotFoundError:
                    _LOGGER.warning("Journey deleted during analysis: %s", adventure_id)
            raise
        finally:
            with self._journey_lock:
                self._active_analysis_stages.discard(key)

    def _extract_adventure_pages(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        ruleset, _, _ = self._resolve_ruleset(ruleset_id)

        def commit(adventure: dict[str, Any], pages: list[dict[str, Any]]) -> None:
            text = "\n".join(page["text"] for page in pages if page["text"]).strip()
            if text:
                parsed = parse_quest_text(
                    text, ruleset.get("system_hint", ruleset_id.removesuffix("-core")),
                    self._equipment_inventory(ruleset_id),
                )
                extracted = parsed.to_dict()
                extracted["quest_id"] = adventure["quest_id"]
                adventure.update(extracted, presentation=_adventure_presentation(text))
            path = self._adventure_directory(ruleset_id) / adventure_id / "source.txt"
            if path.is_symlink():
                raise OSError("Adventure assets cannot be symbolic links")
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
                temporary = Path(output.name)
                try:
                    output.write(text)
                    output.flush()
                    os.fsync(output.fileno())
                except Exception:
                    temporary.unlink(missing_ok=True)
                    raise
            try:
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)

        self._run_adventure_stage(
            ruleset_id, adventure_id, "extraction", extract_pdf_pages, commit=commit,
            result_error=lambda pages: "; ".join(
                f"Page {page['page']}: {page['error']}" for page in pages if page["error"]
            ) or None,
        )
        return {"adventure": self._find_adventure(ruleset_id, adventure_id)}

    def _analyze_adventure_images(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        existing = self._find_adventure(ruleset_id, adventure_id)
        blueprint = existing.get("analysis_stages", {}).get("blueprint", {}).get("result")
        had_text_blueprint = _blueprint_has_text_evidence(blueprint)

        def analyze(pdf_data: bytes) -> list[dict[str, Any]]:
            if self.map_vision is None:
                raise ValueError("Local image analysis is not configured")
            return analyze_pdf_images(pdf_data, self.map_vision)

        self._run_adventure_stage(
            ruleset_id, adventure_id, "image_analysis", analyze,
            result_error=lambda pages: "; ".join(
                f"Page {page['page']}: {page['error']}" for page in pages if page["error"]
            ) or None,
        )
        map_result = self._reanalyze_adventure_maps(
            ruleset_id, adventure_id, {}, initial=not existing.get("locations"),
        )
        if had_text_blueprint:
            return self._assemble_adventure_blueprint(
                ruleset_id, adventure_id, include_images=True,
            )
        return map_result

    def _analyze_adventure_text(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        if self.text_analysis is not None and all(
            callable(getattr(self.text_analysis, method, None))
            for method in (
                "analyze_metadata",
                "analyze_locations",
                "analyze_entities",
                "analyze_location_evidence",
                "analyze_relationships",
            )
        ):
            stage_names = (
                "narrative_metadata",
                "narrative_locations",
                "narrative_entities",
                "narrative_location_evidence",
            )
            for stage_name in stage_names:
                try:
                    location_candidates = None
                    if stage_name == "narrative_entities":
                        location_stage = self._find_adventure(
                            ruleset_id, adventure_id,
                        )["analysis_stages"]["narrative_locations"]
                        location_result = location_stage.get("result") or {}
                        if isinstance(location_result.get("result"), dict):
                            location_result = location_result["result"]
                        location_candidates = location_result.get("locations", [])
                    self._run_adventure_stage(
                        ruleset_id,
                        adventure_id,
                        stage_name,
                        lambda _data, name=stage_name,
                        candidates=location_candidates: analyze_narrative_stage(
                            self._find_adventure(ruleset_id, adventure_id)
                            ["analysis_stages"]["extraction"]["result"],
                            self.text_analysis,
                            name,
                            location_candidates=candidates,
                        ),
                    )
                except ValueError:
                    break
            current = self._find_adventure(ruleset_id, adventure_id)
            stages = current["analysis_stages"]
            if all(stages[name]["status"] == "complete" for name in stage_names):
                normalized = merge_narrative_results({
                    name: stages[name]["result"] for name in stage_names
                })

                def relationships(_data: bytes) -> dict[str, Any]:
                    result = resolve_narrative_relationships(
                        normalized, self.text_analysis
                    )
                    return {
                        "result": result["relationships"],
                        "normalized": result,
                        "provider": "local",
                        "model": getattr(self.text_analysis, "model", None),
                    }

                try:
                    self._run_adventure_stage(
                        ruleset_id, adventure_id, "narrative_relationships", relationships,
                    )
                except ValueError:
                    pass
            current = self._find_adventure(ruleset_id, adventure_id)
            stages = current["analysis_stages"]
            if stages["narrative_relationships"]["status"] == "complete":
                normalized = stages["narrative_relationships"]["result"]["normalized"]

                self._run_adventure_stage(
                    ruleset_id,
                    adventure_id,
                    "text_analysis",
                    lambda _data: {
                        "mode": "staged",
                        "analysis_revision": uuid.uuid4().hex,
                        "normalized": normalized,
                        "provider": "local",
                        "model": getattr(self.text_analysis, "model", None),
                    },
                )
            return {"adventure": self._find_adventure(ruleset_id, adventure_id)}

        def analyze(pdf_data: bytes) -> dict[str, Any]:
            if self.text_analysis is None:
                raise ValueError("Local text analysis is not configured")
            extraction = self._find_adventure(ruleset_id, adventure_id)["analysis_stages"]["extraction"]
            pages = extraction.get("result")
            if not isinstance(pages, list) or not any(page.get("text") for page in pages):
                raise ValueError("No extracted PDF text is available for analysis")
            return {
                "chunks": analyze_pdf_text(pages, self.text_analysis),
                "extraction_complete": extraction["status"] == "complete",
                "analysis_revision": uuid.uuid4().hex,
            }

        self._run_adventure_stage(
            ruleset_id, adventure_id, "text_analysis", analyze, result_error=_text_analysis_error,
        )
        return {"adventure": self._find_adventure(ruleset_id, adventure_id)}

    def _retry_narrative_stage(
        self, ruleset_id: str, adventure_id: str, stage_name: str,
    ) -> dict[str, Any]:
        supported = {
            "narrative_metadata",
            "narrative_locations",
            "narrative_entities",
            "narrative_location_evidence",
            "narrative_relationships",
        }
        if stage_name not in supported:
            raise ValueError("Unknown narrative analysis stage")
        if self.text_analysis is None:
            raise ValueError("Local text analysis is not configured")
        if stage_name != "narrative_relationships":
            location_candidates = None
            if stage_name == "narrative_entities":
                location_stage = self._find_adventure(
                    ruleset_id, adventure_id,
                )["analysis_stages"]["narrative_locations"]
                location_result = location_stage.get("result") or {}
                if isinstance(location_result.get("result"), dict):
                    location_result = location_result["result"]
                location_candidates = location_result.get("locations", [])
            self._run_adventure_stage(
                ruleset_id,
                adventure_id,
                stage_name,
                lambda _data: analyze_narrative_stage(
                    self._find_adventure(ruleset_id, adventure_id)
                    ["analysis_stages"]["extraction"]["result"],
                    self.text_analysis,
                    stage_name,
                    location_candidates=location_candidates,
                ),
            )
        else:
            current = self._find_adventure(ruleset_id, adventure_id)
            names = (
                "narrative_metadata",
                "narrative_locations",
                "narrative_entities",
                "narrative_location_evidence",
            )
            normalized = merge_narrative_results({
                name: current["analysis_stages"][name]["result"] for name in names
            })

            def relationships(_data: bytes) -> dict[str, Any]:
                result = resolve_narrative_relationships(normalized, self.text_analysis)
                return {
                    "result": result["relationships"],
                    "normalized": result,
                    "provider": "local",
                    "model": getattr(self.text_analysis, "model", None),
                }

            self._run_adventure_stage(
                ruleset_id, adventure_id, stage_name, relationships,
            )
        return {"adventure": self._find_adventure(ruleset_id, adventure_id)}

    def _review_text_evidence(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(body, dict) or set(body) not in (
            {"id", "analysis_revision", "source_revision", "action"},
            {"id", "analysis_revision", "source_revision", "action", "quote"},
        ):
            raise ValueError("Provide evidence id, source and analysis revisions, and review action")
        action = body["action"]
        if action not in ("discard", "correct") or (action == "correct") != ("quote" in body):
            raise ValueError("Review action must be discard or correct with a quote")
        if action == "correct" and (not isinstance(body["quote"], str) or not body["quote"]):
            raise ValueError("Corrected quote must be nonempty text")
        key = (ruleset_id, adventure_id)
        with self._journey_lock:
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            current = self._find_adventure(ruleset_id, adventure_id)
            stage = current.get("analysis_stages", {}).get("text_analysis", {})
            result = stage.get("result") or {}
            if (
                stage.get("status") not in ("failed", "complete")
                or stage.get("source_revision") != current.get("source_revision")
                or body["source_revision"] != current.get("source_revision")
                or body["analysis_revision"] != result.get("analysis_revision")
                or not result.get("analysis_revision")
            ):
                raise ValueError("Evidence review is stale or unavailable; reload or retry text analysis")
            source_name = "source.pdf" if current.get("map_analysis", {}).get("has_pdf_source") else "source.txt"
            path = self._adventure_directory(ruleset_id) / adventure_id / source_name
            if path.parent.is_symlink() or path.is_symlink():
                raise OSError("Adventure assets cannot be symbolic links")
            with path.open("rb") as source:
                source_bytes = source.read(_MAX_ADVENTURE_PDF_BYTES + 1)
            if hashlib.sha256(source_bytes).hexdigest() != current["source_revision"]:
                raise ValueError("Journey source changed; reload and retry")
            updated = deepcopy(current)
            new_stage = updated["analysis_stages"]["text_analysis"]
            new_result = new_stage["result"]
            matching = [
                (chunk, item)
                for chunk in new_result["chunks"]
                for item in chunk.get("rejected_observations", [])
                if item.get("id") == body["id"] and item.get("status") == "pending"
            ]
            if len(matching) != 1:
                raise ValueError("Evidence item is unavailable or already reviewed")
            chunk, item = matching[0]
            if action == "correct":
                observation = item.get("observation")
                if not isinstance(observation, dict):
                    raise ValueError("This observation cannot be corrected; discard it or retry analysis")
                ranges = [(entry["start"], entry["end"], entry["page"]) for entry in chunk["page_ranges"]]
                corrected = validate_text_observation(
                    {**observation, "quote": body["quote"]}, chunk["passage"], ranges,
                    chunk["start"], exact=True,
                )
                chunk["observations"].append(corrected)
            item["status"] = "corrected" if action == "correct" else "discarded"
            unresolved = sum(entry.get("status") == "pending" for entry in chunk["rejected_observations"])
            chunk["error"] = (
                f"{unresolved} observation(s) had invalid or unsupported source evidence" if unresolved else ""
            )
            new_result["analysis_revision"] = uuid.uuid4().hex
            error = _text_analysis_error(new_result)
            new_stage.update(status="failed" if error else "complete", error=error)
            snapshot = deepcopy(current)
            self._active_analysis_stages.add(key)
        try:
            previous = snapshot["analysis_stages"]["blueprint"].get("result") or {}
            components = list(previous.get("unassigned", []))
            for location in previous.get("locations", []):
                components.extend(location.get("components", []))
            include_images = any(
                evidence.get("stage") == "image_analysis"
                for component in components for evidence in component.get("evidence", [])
            )
            try:
                blueprint = assemble_scene_blueprint(
                    updated["analysis_stages"], self.text_analysis, include_images=include_images,
                    previous_errors=previous.get("errors", []),
                )
                blueprint_error = "; ".join(blueprint["errors"]) or None
            except ValueError as exc:
                blueprint = None
                blueprint_error = str(exc)
            updated["analysis_stages"]["blueprint"].update(
                status="failed" if blueprint_error else "complete", error=blueprint_error,
                result=blueprint, source_revision=updated["source_revision"],
            )
            with self._journey_lock:
                if self._find_adventure(ruleset_id, adventure_id) != snapshot:
                    raise ValueError("Journey changed during evidence review; reload and retry")
                self._write_adventure(ruleset_id, updated)
            return {"adventure": updated}
        finally:
            with self._journey_lock:
                self._active_analysis_stages.discard(key)

    def _assemble_adventure_blueprint(
        self, ruleset_id: str, adventure_id: str, *, include_images: bool = False,
    ) -> dict[str, Any]:
        def assemble(pdf_data: bytes) -> dict[str, Any]:
            adventure = self._find_adventure(ruleset_id, adventure_id)
            return assemble_scene_blueprint(
                adventure["analysis_stages"], self.text_analysis, include_images=include_images,
            )

        self._run_adventure_stage(
            ruleset_id, adventure_id, "blueprint", assemble,
            result_error=lambda result: "; ".join(result["errors"]) or None,
        )
        return {"adventure": self._find_adventure(ruleset_id, adventure_id)}

    def _generate_text_blueprint(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        result = self._analyze_adventure_text(ruleset_id, adventure_id)
        analysis = result["adventure"]["analysis_stages"]["text_analysis"]
        if not any(chunk.get("observations") for chunk in (analysis.get("result") or {}).get("chunks", [])):
            return result
        return self._assemble_adventure_blueprint(ruleset_id, adventure_id)

    def _check_scene_readiness(
        self, adventure: dict[str, Any], blueprint: dict[str, Any], location_id: str | None,
    ) -> dict[str, Any]:
        shared_assets = load_shared_assets(self.store.path / "shared-scene-assets")
        generated_scene = adventure.get("generated_scene", {})
        pinned_assets = (
            generated_scene.get("assets", [])
            if generated_scene.get("review_status") == "accepted"
            and generated_scene.get("location_id") == location_id
            else []
        )
        return scene_readiness(
            blueprint, load_scene_assets(self.project_root), location_id=location_id,
            supported_renderers=REQUIRED_RENDERERS,
            accepted_generated_assets=adventure.get("asset_generation", {}).get("proposals", []),
            shared_assets=shared_assets,
            pinned_assets=pinned_assets,
        )

    def _adventure_scene_readiness(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        if set(body) not in (set(), {"location_id"}):
            raise ValueError("Provide only an optional blueprint location ID")
        location_id = body.get("location_id")
        if location_id is not None and (not isinstance(location_id, str) or not location_id):
            raise ValueError("Blueprint location ID must be a nonempty string")
        self._resolve_ruleset(ruleset_id)
        adventure = self._find_adventure(ruleset_id, adventure_id)
        stage = adventure.get("analysis_stages", {}).get("blueprint", {})
        result = stage.get("result")
        if not isinstance(result, dict):
            raise ValueError("A blueprint result is required to check scene readiness")
        result = {**result, "partial": result.get("partial", True) or stage.get("status") != "complete"}
        return self._check_scene_readiness(adventure, result, location_id)

    def _adventure_resources(self, ruleset_id: str, adventure_id: str) -> dict[str, Any]:
        """Compatibility catalog endpoint for clients loading scene resources."""
        self._resolve_ruleset(ruleset_id)
        self._find_adventure(ruleset_id, adventure_id)
        return {"resources": load_scene_assets(self.project_root)}

    @staticmethod
    def _regeneration_stage_order(
        stages: dict[str, Any], requested: list[str],
    ) -> list[str]:
        ordered: list[str] = []
        visiting: set[str] = set()

        def visit(name: str) -> None:
            if name in ordered:
                return
            if name in visiting:
                raise ValueError(f"Cyclic regeneration dependency at {name}")
            visiting.add(name)
            for dependency in stages.get(name, {}).get("depends_on", []):
                if dependency in requested:
                    visit(dependency)
            visiting.remove(name)
            ordered.append(name)

        for name in requested:
            visit(name)
        return ordered

    def _regeneration_targets(
        self, adventure: dict[str, Any], request: dict[str, Any],
    ) -> list[dict[str, Any]]:
        kind = request["target_kind"]
        if kind == "asset":
            proposals = adventure.get("asset_generation", {}).get("proposals", [])
            eligible = [
                proposal.get("proposal_id") for proposal in proposals
                if isinstance(proposal, dict) and proposal.get("proposal_id")
                and proposal.get("status") in ("draft", "accepted")
            ]
            if request["target_id"] is not None:
                if request["target_id"] not in eligible:
                    raise ValueError("Unknown regeneration asset proposal")
                eligible = [request["target_id"]]
            elif not request["all_drafts"]:
                raise ValueError("Targeted regeneration requires an asset proposal ID")
            return [_regeneration_target("asset", proposal_id) for proposal_id in eligible]
        if kind == "stage":
            stages = adventure.get("analysis_stages", {})
            eligible = [
                name for name in (
                    "narrative_metadata",
                    "narrative_locations",
                    "narrative_entities",
                    "narrative_location_evidence",
                    "narrative_relationships",
                    "blueprint",
                )
                if isinstance(stages.get(name), dict)
            ]
            if request["target_id"] is not None:
                if request["target_id"] not in eligible:
                    raise ValueError("Unknown regeneration stage")
                eligible = [request["target_id"]]
            elif not request["all_drafts"]:
                raise ValueError("Targeted regeneration requires a stage ID")
            return [
                _regeneration_target("stage", name)
                for name in self._regeneration_stage_order(stages, eligible)
            ]
        drafts = adventure.get("scene_generation", {}).get("drafts", [])
        eligible = [
            draft.get("draft_id") for draft in drafts
            if isinstance(draft, dict) and draft.get("draft_id")
            and draft.get("status") in ("pending_review", "accepted")
        ]
        if request["target_id"] is not None:
            if request["target_id"] not in eligible:
                raise ValueError("Unknown regeneration scene draft")
            eligible = [request["target_id"]]
        elif not request["all_drafts"]:
            raise ValueError("Targeted regeneration requires a scene draft ID")
        return [_regeneration_target("scene", draft_id) for draft_id in eligible]

    def _start_regeneration_job(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any],
    ) -> dict[str, Any]:
        request = _regeneration_request(body)
        key = (ruleset_id, adventure_id)
        with self._journey_lock:
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            if len(self._active_generation_jobs) >= 4:
                raise ValueError("Too many generation requests are running")
            adventure = self._find_adventure(ruleset_id, adventure_id)
            if any(
                isinstance(job, dict) and job.get("status") == "running"
                for job in adventure.get("regeneration_jobs", {}).values()
            ):
                raise ValueError("Regeneration is already running for this journey")
            _assert_regeneration_revisions(
                request,
                adventure.get("source_revision"),
                {
                    name: stage.get("result", {}).get("analysis_revision")
                    for name, stage in adventure.get("analysis_stages", {}).items()
                    if isinstance(stage, dict) and isinstance(stage.get("result"), dict)
                },
            )
            targets = self._regeneration_targets(adventure, request)
            if not targets:
                raise ValueError("No eligible drafts were found for regeneration")
            job_id = uuid.uuid4().hex
            job = _regeneration_job(job_id, request, status="running")
            job["targets"] = targets
            jobs = adventure.setdefault("regeneration_jobs", {})
            jobs[job_id] = job
            self._write_adventure(ruleset_id, adventure)
            self._active_generation_jobs.add(job_id)
        try:
            Thread(
                target=self._run_regeneration_job,
                args=(ruleset_id, adventure_id, job_id),
                daemon=True,
            ).start()
        except RuntimeError:
            with self._journey_lock:
                current = self._find_adventure(ruleset_id, adventure_id)
                failed = current.get("regeneration_jobs", {}).get(job_id)
                if failed is not None:
                    failed.update(
                        status="failed",
                        error="Unable to start regeneration",
                        finished_at=_utc_now(),
                        updated_at=_utc_now(),
                    )
                    self._write_adventure(ruleset_id, current)
                self._active_generation_jobs.discard(job_id)
            raise
        return {"job_id": job_id, "status": "running"}

    def _regenerate_scene_draft(
        self, ruleset_id: str, adventure_id: str, target_id: str,
    ) -> None:
        adventure = self._find_adventure(ruleset_id, adventure_id)
        blueprint_stage = adventure.get("analysis_stages", {}).get("blueprint", {})
        blueprint = blueprint_stage.get("result")
        if not isinstance(blueprint, dict) or blueprint_stage.get("status") != "complete":
            raise SceneGenerationBlocked("A complete blueprint is required before scene generation")
        drafts = adventure.get("scene_generation", {}).get("drafts", [])
        previous = next(
            draft for draft in drafts
            if draft.get("draft_id") == target_id
        )
        location_id = previous.get("location_id")
        location = next(
            location for location in blueprint.get("locations", [])
            if location.get("id") == location_id
        )
        geometry = generate_location_scene_draft(location, blueprint, self.text_analysis)
        assets = self._check_scene_readiness(adventure, blueprint, location_id)
        if not assets["ready"]:
            raise SceneGenerationBlocked("Scene assets changed during generation; check readiness again")
        replacement = {
            "draft_id": uuid.uuid4().hex,
            "location_id": location_id,
            "blueprint_revision": blueprint["revision"],
            "input_revisions": blueprint.get("inputs", {}),
            **geometry,
            "assets": assets["matches"],
            "status": "pending_review",
        }
        with self._journey_lock:
            current = self._find_adventure(ruleset_id, adventure_id)
            current_blueprint = current.get("analysis_stages", {}).get("blueprint", {}).get("result", {})
            if current_blueprint.get("revision") != blueprint.get("revision"):
                raise StaleRegenerationError(
                    "blueprint", blueprint.get("revision"), current_blueprint.get("revision")
                )
            state = current.setdefault("scene_generation", {"drafts": []})
            _replace_regeneration_draft(
                state.setdefault("drafts", []),
                target_id,
                replacement,
                accepted_predicate=lambda draft: (
                    draft.get("status") == "accepted"
                    or draft.get("review_status") == "accepted"
                ),
            )
            state.update(status="complete", error=None, warnings=[])
            self._write_adventure(ruleset_id, current)

    def _regenerate_asset_proposal(
        self, ruleset_id: str, adventure_id: str, target_id: str,
    ) -> None:
        if self.asset_generator is None:
            raise SceneAssetGenerationUnavailable("Local asset model is not configured")
        adventure = self._find_adventure(ruleset_id, adventure_id)
        proposals = adventure.get("asset_generation", {}).get("proposals", [])
        previous = next(
            proposal for proposal in proposals
            if proposal.get("proposal_id") == target_id
        )
        blueprint = adventure.get("analysis_stages", {}).get("blueprint", {}).get("result", {})
        if previous.get("blueprint_revision") != blueprint.get("revision"):
            raise StaleRegenerationError(
                "blueprint",
                previous.get("blueprint_revision"),
                blueprint.get("revision"),
            )
        component = {
            "component_id": previous["component_id"],
            "kind": previous["kind"],
            "description": previous["description"],
        }
        response = self.asset_generator.generate([component])
        validated = validate_proposals(response.output, {component["component_id"]})
        replacement = validated[0]
        proposal_id = uuid.uuid4().hex
        replacement.update(
            proposal_id=proposal_id,
            asset_id=f"generated.{proposal_id}",
            revision=previous.get("revision", 1) + 1,
            location_id=previous.get("location_id"),
            blueprint_revision=blueprint.get("revision"),
            status="draft",
            provider=response.provider,
            model=response.model,
            source=deepcopy(previous.get("source")),
        )
        with self._journey_lock:
            current = self._find_adventure(ruleset_id, adventure_id)
            current_blueprint = current.get("analysis_stages", {}).get("blueprint", {}).get("result", {})
            if current_blueprint.get("revision") != blueprint.get("revision"):
                raise StaleRegenerationError(
                    "blueprint", blueprint.get("revision"), current_blueprint.get("revision")
                )
            state = current.setdefault("asset_generation", {"proposals": []})
            _replace_regeneration_draft(
                state.setdefault("proposals", []),
                target_id,
                replacement,
                accepted_predicate=lambda proposal: proposal.get("status") == "accepted",
            )
            state.update(status="complete", error=None)
            self._write_adventure(ruleset_id, current)

    def _run_regeneration_job(
        self, ruleset_id: str, adventure_id: str, job_id: str,
    ) -> None:
        key = (ruleset_id, adventure_id)
        try:
            with self._journey_lock:
                adventure = self._find_adventure(ruleset_id, adventure_id)
                job = adventure.get("regeneration_jobs", {}).get(job_id)
                if not isinstance(job, dict):
                    raise FileNotFoundError(job_id)
                request = {
                    "target_kind": job["target_kind"],
                    "target_id": job.get("target_id"),
                    "source_revision": job["source_revision"],
                    "dependency_revisions": job.get("dependency_revisions", {}),
                    "all_drafts": job.get("all_drafts", False),
                }
            for target in job["targets"]:
                with self._journey_lock:
                    current = self._find_adventure(ruleset_id, adventure_id)
                    current_job = current["regeneration_jobs"][job_id]
                    target_id = target["target_id"]
                    if target["target_kind"] == "stage":
                        stage = current.get("analysis_stages", {}).get(target_id, {})
                        incomplete = [
                            dependency for dependency in stage.get("depends_on", [])
                            if current.get("analysis_stages", {}).get(dependency, {}).get("status")
                            not in ("complete", "not_applicable")
                        ]
                        if incomplete:
                            target.update(
                                status="skipped",
                                error=f"Blocked by incomplete stage(s): {', '.join(incomplete)}",
                            )
                            current_job["targets"] = job["targets"]
                            current_job["updated_at"] = _utc_now()
                            self._write_adventure(ruleset_id, current)
                            continue
                    target.update(status="running")
                    current_job["updated_at"] = _utc_now()
                    self._write_adventure(ruleset_id, current)
                try:
                    with self._journey_lock:
                        current = self._find_adventure(ruleset_id, adventure_id)
                        _assert_regeneration_revisions(
                            request,
                            current.get("source_revision"),
                            {
                                name: stage.get("result", {}).get("analysis_revision")
                                for name, stage in current.get("analysis_stages", {}).items()
                                if isinstance(stage, dict) and isinstance(stage.get("result"), dict)
                            },
                        )
                    if target["target_kind"] == "stage":
                        if target_id == "blueprint":
                            self._assemble_adventure_blueprint(ruleset_id, adventure_id)
                        else:
                            self._retry_narrative_stage(ruleset_id, adventure_id, target_id)
                    elif target["target_kind"] == "scene":
                        self._regenerate_scene_draft(ruleset_id, adventure_id, target_id)
                    else:
                        self._regenerate_asset_proposal(ruleset_id, adventure_id, target_id)
                    target.update(status="complete")
                except StaleRegenerationError as error:
                    target.update(status="stale", error=str(error))
                except Exception as error:
                    target.update(status="failed", error=str(error) or "Regeneration failed")
                with self._journey_lock:
                    current = self._find_adventure(ruleset_id, adventure_id)
                    current_job = current["regeneration_jobs"][job_id]
                    current_job["targets"] = job["targets"]
                    current_job["updated_at"] = _utc_now()
                    self._write_adventure(ruleset_id, current)
            with self._journey_lock:
                current = self._find_adventure(ruleset_id, adventure_id)
                current_job = current["regeneration_jobs"][job_id]
                failures = [
                    target for target in current_job["targets"]
                    if target.get("status") in ("failed", "stale")
                ]
                current_job.update(
                    status="failed" if failures and len(failures) == len(current_job["targets"]) else "complete",
                    error="; ".join(item.get("error", "") for item in failures) or None,
                    finished_at=_utc_now(),
                    updated_at=_utc_now(),
                )
                self._write_adventure(ruleset_id, current)
        except Exception as error:
            with self._journey_lock:
                try:
                    current = self._find_adventure(ruleset_id, adventure_id)
                    job = current.get("regeneration_jobs", {}).get(job_id)
                    if isinstance(job, dict):
                        job.update(
                            status="failed",
                            error=str(error) or "Regeneration failed",
                            finished_at=_utc_now(),
                            updated_at=_utc_now(),
                        )
                        self._write_adventure(ruleset_id, current)
                except FileNotFoundError:
                    _LOGGER.warning("Journey deleted during regeneration: %s", adventure_id)
        finally:
            with self._journey_lock:
                self._active_analysis_stages.discard(key)
                self._active_generation_jobs.discard(job_id)

    def _regeneration_job_status(
        self, ruleset_id: str, adventure_id: str, job_id: str,
    ) -> dict[str, Any]:
        self.store._validate_record_id(job_id)
        with self._journey_lock:
            adventure = self._find_adventure(ruleset_id, adventure_id)
            job = adventure.get("regeneration_jobs", {}).get(job_id)
            if not isinstance(job, dict):
                raise FileNotFoundError(job_id)
            return deepcopy(job)

    def _start_scene_draft_job(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        if set(body) != {"location_id"} or not isinstance(body["location_id"], str) or not body["location_id"]:
            raise ValueError("Provide the blueprint location ID for scene generation")
        if self.text_analysis is None:
            raise SceneGenerationUnavailable("Configure the local text model and acknowledge local-only use")
        key = (ruleset_id, adventure_id)
        with self._journey_lock:
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            if len(self._active_generation_jobs) >= 4:
                raise ValueError("Too many scene and asset generation requests are running")
            adventure = self._find_adventure(ruleset_id, adventure_id)
            blueprint_stage = adventure.get("analysis_stages", {}).get("blueprint", {})
            blueprint = blueprint_stage.get("result")
            if not isinstance(blueprint, dict) or blueprint_stage.get("status") != "complete":
                raise SceneGenerationBlocked("A complete blueprint is required before scene generation")
            layout = blueprint.get("layout", {})
            if layout.get("status") != "generated":
                raise SceneGenerationBlocked(
                    "Generate a reviewed 2D adventure blueprint layout before playable scene generation"
                )
            if not any(space.get("location_id") == body["location_id"] for space in layout.get("spaces", [])):
                raise SceneGenerationBlocked("The selected location is missing from the 2D adventure blueprint")
            readiness = self._check_scene_readiness(adventure, blueprint, body["location_id"])
            if not readiness["ready"]:
                raise SceneGenerationBlocked("; ".join(readiness["blockers"] + [
                    f"Missing asset: {item['description']}" for item in readiness["unresolved"]
                ]))
            location = next(item for item in blueprint["locations"] if item["id"] == body["location_id"])
            if adventure.get("generated_scene", {}).get("status") == "accepted":
                raise SceneGenerationBlocked("A generated scene has already been accepted for this journey")
            job_id = uuid.uuid4().hex
            state = adventure.setdefault("scene_generation", {"drafts": []})
            if len(state.get("drafts", [])) >= 32:
                raise ValueError("This journey has reached its scene draft limit")
            state.update(
                status="running", error=None, warnings=[], job_id=job_id, location_id=location["id"],
                blueprint_revision=blueprint["revision"],
            )
            self._write_adventure(ruleset_id, adventure)
            self._active_analysis_stages.add(key)
            self._active_generation_jobs.add(job_id)
        try:
            Thread(
                target=self._run_scene_draft_job,
                args=(ruleset_id, adventure_id, job_id, location["id"], blueprint["revision"]),
                daemon=True,
            ).start()
        except RuntimeError:
            with self._journey_lock:
                current = self._find_adventure(ruleset_id, adventure_id)
                state = current["scene_generation"]
                if state.get("job_id") == job_id:
                    state.update(status="failed", error="Unable to start scene generation")
                    self._write_adventure(ruleset_id, current)
                self._active_analysis_stages.discard(key)
                self._active_generation_jobs.discard(job_id)
            raise
        return {"job_id": job_id, "status": "running"}

    def _run_scene_draft_job(
        self, ruleset_id: str, adventure_id: str, job_id: str,
        location_id: str, blueprint_revision: str,
    ) -> None:
        key = (ruleset_id, adventure_id)
        try:
            if self.text_analysis is None:
                raise SceneGenerationUnavailable("Local text model is not configured")
            adventure = self._find_adventure(ruleset_id, adventure_id)
            blueprint = adventure["analysis_stages"]["blueprint"]["result"]
            location = next(item for item in blueprint["locations"] if item["id"] == location_id)
            geometry = generate_location_scene_draft(location, blueprint, self.text_analysis)
            assets = self._check_scene_readiness(adventure, blueprint, location_id)
            if not assets["ready"]:
                raise SceneGenerationBlocked("Scene assets changed during generation; check readiness again")
            with self._journey_lock:
                current = self._find_adventure(ruleset_id, adventure_id)
                state = current.get("scene_generation", {})
                current_blueprint = current.get("analysis_stages", {}).get("blueprint", {}).get("result", {})
                if (state.get("job_id") != job_id or
                    current_blueprint.get("revision") != blueprint_revision):
                    raise ValueError("Blueprint changed during scene generation; request a new draft")
                draft = {
                    "draft_id": uuid.uuid4().hex,
                    "location_id": location_id,
                    "blueprint_revision": blueprint_revision,
                    "input_revisions": blueprint.get("inputs", {}),
                    **geometry,
                    "assets": assets["matches"],
                    "status": "pending_review",
                }
                state.setdefault("drafts", []).append(draft)
                state.update(
                    status="complete",
                    error=None,
                    warnings=(
                        [geometry["fallback_reason"]]
                        if geometry.get("fallback_reason") else []
                    ),
                )
                self._write_adventure(ruleset_id, current)
        except Exception as error:
            with self._journey_lock:
                try:
                    adventure = self._find_adventure(ruleset_id, adventure_id)
                    state = adventure.get("scene_generation", {})
                    if state.get("job_id") == job_id:
                        state.update(status="failed", error=str(error) or "Scene generation failed")
                        self._write_adventure(ruleset_id, adventure)
                except FileNotFoundError:
                    _LOGGER.warning("Journey deleted during scene generation: %s", adventure_id)
        finally:
            with self._journey_lock:
                self._active_analysis_stages.discard(key)
                self._active_generation_jobs.discard(job_id)

    def _scene_draft_job(self, ruleset_id: str, adventure_id: str, job_id: str) -> dict[str, Any]:
        self.store._validate_record_id(job_id)
        with self._journey_lock:
            adventure = self._find_adventure(ruleset_id, adventure_id)
            state = adventure.get("scene_generation", {})
            if state.get("job_id") != job_id:
                raise FileNotFoundError(job_id)
            return {
                "job_id": job_id, "status": state.get("status"), "error": state.get("error"),
                "warnings": state.get("warnings", []),
                "drafts": state.get("drafts", []),
            }

    def _review_scene_draft(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        decision = body.get("decision")
        if decision == "reject" and set(body) == {"draft_id", "decision"}:
            pass
        elif decision == "accept" and set(body) == {
            "draft_id", "decision", "grid", "entry_anchor", "placements",
        }:
            pass
        else:
            raise ValueError("Provide a scene draft review decision and required geometry")
        if not isinstance(body["draft_id"], str) or not body["draft_id"]:
            raise ValueError("Scene draft ID must be a nonempty string")
        with self._journey_lock:
            key = (ruleset_id, adventure_id)
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            adventure = self._find_adventure(ruleset_id, adventure_id)
            state = adventure.get("scene_generation", {})
            draft = next(
                (item for item in state.get("drafts", []) if item.get("draft_id") == body["draft_id"]),
                None,
            )
            if draft is None or draft.get("status") != "pending_review":
                raise ValueError("Pending scene draft was not found")
            blueprint_stage = adventure.get("analysis_stages", {}).get("blueprint", {})
            blueprint = blueprint_stage.get("result", {})
            if (blueprint_stage.get("status") != "complete" or
                draft.get("blueprint_revision") != blueprint.get("revision")):
                raise SceneGenerationBlocked("Scene draft is stale; generate a new draft")
            if decision == "reject":
                draft["status"] = "rejected"
                self._write_adventure(ruleset_id, adventure)
                return {"adventure": adventure}
            if adventure.get("generated_scene", {}).get("review_status") == "accepted":
                raise SceneGenerationBlocked("An accepted scene cannot be overwritten")
            location_id = draft["location_id"]
            readiness = self._check_scene_readiness(adventure, blueprint, location_id)
            if not readiness["ready"]:
                raise SceneGenerationBlocked("Scene assets changed before acceptance; check readiness again")
            location = next(item for item in blueprint["locations"] if item["id"] == location_id)
            geometry = validate_scene_geometry(
                body["grid"], body["entry_anchor"], body["placements"], location,
            )
            geometry["grid"]["status"] = "accepted"
            draft.update(geometry, status="accepted", review_status="accepted")
            generated_scene = {
                "draft_id": draft["draft_id"], "location_id": location_id,
                "blueprint_revision": draft["blueprint_revision"],
                "input_revisions": draft.get("input_revisions", {}),
                **geometry, "assets": readiness["matches"],
                "provenance": draft["provenance"], "geometry_certainty": "inferred",
                "review_status": "accepted",
            }
            adventure["generated_scene"] = generated_scene
            self._write_adventure(ruleset_id, adventure)
            return {"adventure": adventure}
    def _start_scene_asset_job(self, ruleset_id: str, adventure_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if set(body) - {"location_id", "component_ids"} or "location_id" not in body:
            raise ValueError("Provide a location ID and optional missing component IDs")
        location_id = body["location_id"]
        component_ids = body.get("component_ids")
        if not isinstance(location_id, str) or not location_id:
            raise ValueError("Location ID must be a nonempty string")
        if component_ids is not None and (
            not isinstance(component_ids, list) or not component_ids or
            len(component_ids) > MAX_PROPOSALS or
            any(not isinstance(item, str) or not item for item in component_ids) or
            len(set(component_ids)) != len(component_ids)
        ):
            raise ValueError(f"Component IDs must be a unique list of 1 to {MAX_PROPOSALS} values")
        if self.asset_generator is None:
            raise SceneAssetGenerationUnavailable("Configure the local procedural-asset model and acknowledge local-only use")

        key = (ruleset_id, adventure_id)
        with self._journey_lock:
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            if len(self._active_generation_jobs) >= 4:
                raise ValueError("Too many scene and asset generation requests are running")
            adventure = self._find_adventure(ruleset_id, adventure_id)
            blueprint_stage = adventure.get("analysis_stages", {}).get("blueprint", {})
            blueprint = blueprint_stage.get("result")
            if not isinstance(blueprint, dict):
                raise ValueError("A blueprint result is required before requesting missing assets")
            blueprint = {
                **blueprint,
                "partial": blueprint.get("partial", True) or blueprint_stage.get("status") != "complete",
            }
            readiness = self._check_scene_readiness(adventure, blueprint, location_id)
            if blueprint.get("partial", True):
                raise ValueError("Complete the source analysis before requesting asset proposals")
            unresolved = {item["component_id"]: item for item in readiness["unresolved"]}
            previous = adventure.get("asset_generation", {}).get("proposals", [])
            drafted = {
                item.get("component_id") for item in previous
                if item.get("status") == "draft" and item.get("location_id") == location_id
                and item.get("blueprint_revision") == blueprint.get("revision")
            }
            unresolved = {key: value for key, value in unresolved.items() if key not in drafted}
            requested_ids = component_ids if component_ids is not None else list(unresolved)[:MAX_PROPOSALS]
            if not requested_ids:
                raise ValueError("The selected location has no missing visual assets without a draft")
            if any(item not in unresolved for item in requested_ids):
                raise ValueError("Asset proposals can only be requested for unresolved components")
            if component_ids is None and len(unresolved) > MAX_PROPOSALS:
                requested_ids = list(unresolved)[:MAX_PROPOSALS]
            requested = [
                {"component_id": item, "kind": unresolved[item]["kind"],
                 "description": unresolved[item]["description"]}
                for item in requested_ids
            ]
            job_id = uuid.uuid4().hex
            state = adventure.setdefault("asset_generation", {"proposals": []})
            if len(previous) + len(requested_ids) > 128:
                raise ValueError("This journey has reached its stored asset proposal limit")
            state.update(
                status="running", error=None, job_id=job_id, location_id=location_id,
                blueprint_revision=blueprint["revision"], requested_component_ids=requested_ids,
                failures=[],
            )
            self._write_adventure(ruleset_id, adventure)
            self._active_analysis_stages.add(key)
            self._active_generation_jobs.add(job_id)
        try:
            Thread(
                target=self._run_scene_asset_job,
                args=(ruleset_id, adventure_id, job_id, location_id, blueprint["revision"], requested),
                daemon=True,
            ).start()
        except RuntimeError:
            with self._journey_lock:
                current = self._find_adventure(ruleset_id, adventure_id)
                state = current["asset_generation"]
                if state.get("job_id") == job_id:
                    state.update(status="failed", error="Unable to start asset generation")
                    self._write_adventure(ruleset_id, current)
                self._active_analysis_stages.discard(key)
                self._active_generation_jobs.discard(job_id)
            raise
        return {"job_id": job_id, "status": "running"}

    def _run_scene_asset_job(
        self, ruleset_id: str, adventure_id: str, job_id: str, location_id: str,
        blueprint_revision: str, requested: list[dict[str, str]],
    ) -> None:
        key = (ruleset_id, adventure_id)
        try:
            if self.asset_generator is None:
                raise SceneAssetGenerationUnavailable("Local asset model is not configured")
            failures = []
            for component in requested:
                try:
                    response = self.asset_generator.generate([component])
                    validated = validate_proposals(response.output, {component["component_id"]})
                except (MapVisionError, ValueError) as error:
                    failures.append({
                        "component_id": component["component_id"],
                        "error": str(error) or "Asset generation failed",
                    })
                    continue
                with self._journey_lock:
                    adventure = self._find_adventure(ruleset_id, adventure_id)
                    state = adventure.get("asset_generation", {})
                    stage = adventure.get("analysis_stages", {}).get("blueprint", {})
                    blueprint = stage.get("result") or {}
                    if (state.get("job_id") != job_id or blueprint.get("revision") != blueprint_revision
                        or stage.get("status") != "complete" or blueprint.get("partial", True)):
                        raise ValueError("Blueprint changed during asset generation; request proposals again")
                    proposal = validated[0]
                    proposal_id = uuid.uuid4().hex
                    proposal.update({
                        "proposal_id": proposal_id, "asset_id": f"generated.{proposal_id}",
                        "revision": 1, "location_id": location_id,
                        "blueprint_revision": blueprint_revision, "status": "draft",
                        "provider": response.provider, "model": response.model,
                    })
                    state.setdefault("proposals", []).append(proposal)
                    self._write_adventure(ruleset_id, adventure)
            with self._journey_lock:
                adventure = self._find_adventure(ruleset_id, adventure_id)
                state = adventure.get("asset_generation", {})
                stage = adventure.get("analysis_stages", {}).get("blueprint", {})
                blueprint = stage.get("result") or {}
                if (state.get("job_id") != job_id or blueprint.get("revision") != blueprint_revision
                    or stage.get("status") != "complete" or blueprint.get("partial", True)):
                    raise ValueError("Blueprint changed during asset generation; request proposals again")
                state.update(status="failed" if failures else "complete",
                             error="; ".join(f"{item['component_id']}: {item['error']}" for item in failures) or None,
                             failures=failures)
                self._write_adventure(ruleset_id, adventure)
        except Exception as error:
            with self._journey_lock:
                try:
                    adventure = self._find_adventure(ruleset_id, adventure_id)
                    state = adventure.get("asset_generation", {})
                    if state.get("job_id") == job_id:
                        message = str(error) or "Asset generation failed"
                        state.update(status="failed", error=message)
                        self._write_adventure(ruleset_id, adventure)
                except FileNotFoundError:
                    _LOGGER.warning("Journey deleted during asset generation: %s", adventure_id)
        finally:
            with self._journey_lock:
                self._active_analysis_stages.discard(key)
                self._active_generation_jobs.discard(job_id)

    def _scene_asset_job(self, ruleset_id: str, adventure_id: str, job_id: str) -> dict[str, Any]:
        self.store._validate_record_id(job_id)
        with self._journey_lock:
            adventure = self._find_adventure(ruleset_id, adventure_id)
            state = adventure.get("asset_generation", {})
            if state.get("job_id") != job_id:
                raise FileNotFoundError(job_id)
            return {
                "job_id": job_id, "status": state.get("status"),
                "error": state.get("error"), "proposals": state.get("proposals", []),
                "failures": state.get("failures", []),
            }

    def _accept_scene_asset_proposals(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        if set(body) != {"proposal_ids"}:
            raise ValueError("Provide the proposal IDs to accept")
        return self._review_scene_asset_proposals(
            ruleset_id, adventure_id, {"proposal_ids": body["proposal_ids"], "decision": "accept"},
        )

    def _review_scene_asset_proposals(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        if set(body) != {"proposal_ids", "decision"} or body["decision"] not in ("accept", "reject"):
            raise ValueError("Provide proposal IDs and an accept or reject decision")
        proposal_ids = body["proposal_ids"]
        if (not isinstance(proposal_ids, list) or not proposal_ids or len(proposal_ids) > MAX_PROPOSALS or
            any(not isinstance(item, str) or not item for item in proposal_ids) or
            len(set(proposal_ids)) != len(proposal_ids)):
            raise ValueError("Proposal IDs must be a unique, nonempty list")
        with self._journey_lock, library_lock(self.store.path) as library:
            key = (ruleset_id, adventure_id)
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            adventure = self._find_adventure(ruleset_id, adventure_id)
            blueprint_stage = adventure.get("analysis_stages", {}).get("blueprint", {})
            blueprint = blueprint_stage.get("result") or {}
            state = adventure.get("asset_generation", {})
            by_id = {item.get("proposal_id"): item for item in state.get("proposals", [])}
            selected = [by_id.get(item) for item in proposal_ids]
            if any(item is None for item in selected):
                raise ValueError("One or more asset proposals were not found")
            publications = []
            for proposal in selected:
                valid_status = proposal.get("status") == "draft" or (
                    body["decision"] == "accept" and proposal.get("status") == "accepted"
                    and proposal.get("shared_asset_id") == proposal.get("asset_id")
                )
                if (not valid_status or blueprint_stage.get("status") != "complete"
                    or blueprint.get("partial", True) or
                    proposal["blueprint_revision"] != blueprint.get("revision") or
                    not any(location.get("id") == proposal["location_id"] for location in blueprint.get("locations", []))):
                    raise ValueError("Asset proposal is stale or already reviewed")
                if body["decision"] == "accept":
                    location = next(item for item in blueprint["locations"] if item["id"] == proposal["location_id"])
                    component = next((item for item in location["components"]
                                      if item["id"] == proposal["component_id"]), None)
                    if component is None:
                        raise ValueError("Asset proposal component is no longer in the blueprint")
                    material, style = source_attributes(component["description"])
                    publications.append({
                        "asset_id": proposal["asset_id"], "revision": proposal["revision"],
                        "name": proposal["name"], "kind": component["kind"],
                        "material": material, "style": style,
                        "renderers": sorted(REQUIRED_RENDERERS),
                        "mesh": validate_mesh(proposal.get("mesh")),
                        "provenance": {"provider": proposal["provider"], "model": proposal["model"]},
                        "source": {"ruleset_id": ruleset_id, "adventure_id": adventure_id,
                                   "location_id": proposal["location_id"],
                                   "blueprint_revision": proposal["blueprint_revision"],
                                   "component_id": component["id"], "description": component["description"],
                                   "proposal_id": proposal["proposal_id"]},
                    })
            for record in publications:
                prepare_asset(library, record)
            for proposal in selected:
                if body["decision"] == "accept":
                    proposal["mesh"] = validate_mesh(proposal.get("mesh"))
                    proposal["shared_asset_id"] = proposal["asset_id"]
                proposal["status"] = "accepted" if body["decision"] == "accept" else "rejected"
            self._write_adventure(ruleset_id, adventure)
            for record in publications:
                publish_asset(library, record)
            return {"adventure": adventure}

    def _review_adventure(self, ruleset_id: str, adventure_id: str, body: dict[str, Any]) -> dict[str, Any]:
        self._resolve_ruleset(ruleset_id)
        adventure = self._find_adventure(ruleset_id, adventure_id)
        originals = adventure.get("locations", [])
        submitted = body.get("locations")
        if set(body) not in ({"locations", "starting_location"}, {"locations", "starting_location", "fallback"}) or not isinstance(originals, list) or not isinstance(submitted, list):
            raise ValueError("Review must include all locations and a starting location")
        original_by_id = {location["id"]: location for location in originals}
        if len(original_by_id) != len(originals) or len(submitted) != len(originals):
            raise ValueError("Review must include each location exactly once")
        reviewed = {}
        grids = {}
        walkable_tiles = {}
        for update in submitted:
            if not isinstance(update, dict) or set(update) != {"id", "status", "has_grid", "grid", "has_entry", "entry_anchor", "links"}:
                raise ValueError("Invalid location review")
            location_id = update["id"]
            if not isinstance(location_id, str) or location_id not in original_by_id or location_id in reviewed:
                raise ValueError("Unknown or duplicate location")
            status = update["status"]
            if status not in ("pending_review", "accepted", "rejected") or not isinstance(update["links"], list):
                raise ValueError("Invalid location status or links")
            if len(update["links"]) > MAX_GRID_CELLS:
                raise ValueError("Too many transitions")
            if type(update["has_grid"]) is not bool or type(update["has_entry"]) is not bool:
                raise ValueError("Invalid map or entry selection")
            location = deepcopy(original_by_id[location_id])
            grid = update["grid"] if update["has_grid"] else None
            if grid is not None:
                source = location["source"]
                parsed = validate_map_grid(grid, source["width"], source["height"])
                grids[location_id] = parsed
                walkable_tiles[location_id] = {
                    (cell.x, cell.y) for cell in parsed.cells if cell.kind in ("floor", "door")
                }
                grid = parsed.to_dict()
            if status == "accepted" and grid is None:
                raise ValueError("Accepted locations require a complete valid grid")
            location.update(
                status=status, grid=grid,
                entry_anchor=deepcopy(update["entry_anchor"]) if update["has_entry"] else None,
                links=deepcopy(update["links"]),
            )
            reviewed[location_id] = location

        fallback = body.get("fallback", {
            "has_entry": adventure.get("narrative_fallback", {}).get("entry_anchor") is not None,
            "entry_anchor": adventure.get("narrative_fallback", {}).get("entry_anchor"),
            "links": adventure.get("narrative_fallback", {}).get("links", []),
        })
        if (
            not isinstance(fallback, dict)
            or set(fallback) != {"has_entry", "entry_anchor", "links"}
            or type(fallback["has_entry"]) is not bool
            or not isinstance(fallback["links"], list)
            or len(fallback["links"]) > MAX_GRID_CELLS
        ):
            raise ValueError("Invalid narrative fallback review")
        board = self._narrative_board(adventure)
        fallback_id = "narrative"
        walkable_tiles[fallback_id] = {
            (tile.x, tile.y) for tile in board.tiles.values() if tile.walkable
        }
        reviewed[fallback_id] = {
            "status": "accepted",
            "entry_anchor": deepcopy(fallback["entry_anchor"]) if fallback["has_entry"] else None,
            "links": deepcopy(fallback["links"]),
        }

        def walkable(location_id: str, point: Any) -> bool:
            if location_id not in walkable_tiles or not isinstance(point, dict) or set(point) != {"x", "y"}:
                return False
            x, y = point["x"], point["y"]
            return type(x) is int and type(y) is int and (x, y) in walkable_tiles[location_id]

        for location_id, location in reviewed.items():
            anchor = location["entry_anchor"]
            if anchor is not None and not walkable(location_id, anchor):
                raise ValueError("Location entry anchor must be a walkable grid tile")
            for link in location["links"]:
                if (
                    not isinstance(link, dict)
                    or set(link) != {"source", "destination_location", "destination_entry"}
                    or location["status"] != "accepted"
                    or not isinstance(link["destination_location"], str)
                    or link["destination_location"] not in reviewed
                    or reviewed[link["destination_location"]]["status"] != "accepted"
                    or not walkable(location_id, link["source"])
                    or not walkable(link["destination_location"], link["destination_entry"])
                ):
                    raise ValueError("Transitions require accepted locations and walkable source and destination tiles")
        starting = body["starting_location"]
        if starting == "":
            starting = None
        if starting is not None and (
            not isinstance(starting, str)
            or starting not in reviewed
            or reviewed[starting]["status"] != "accepted"
            or reviewed[starting]["entry_anchor"] is None
        ):
            raise ValueError("Starting location requires an accepted location and walkable entry anchor")
        adventure["locations"] = [reviewed[item["id"]] for item in originals]
        adventure["narrative_fallback"] = {
            "entry_anchor": reviewed[fallback_id]["entry_anchor"],
            "links": reviewed[fallback_id]["links"],
        }
        adventure["starting_location"] = starting
        self._write_adventure(ruleset_id, adventure)
        return {"adventure": adventure}

    def _decode_adventure_pdf(self, encoded_pdf: Any) -> bytes:
        if not isinstance(encoded_pdf, str):
            raise ValueError("PDF data must be base64 text")
        max_encoded_size = 4 * ((_MAX_ADVENTURE_PDF_BYTES + 2) // 3)
        if len(encoded_pdf) > max_encoded_size:
            raise ValueError("Adventure PDFs must be 8 MiB or smaller")
        try:
            pdf_data = base64.b64decode(encoded_pdf, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError("PDF data must be valid base64") from error
        if len(pdf_data) > _MAX_ADVENTURE_PDF_BYTES:
            raise ValueError("Adventure PDFs must be 8 MiB or smaller")
        return pdf_data

    @staticmethod
    def _validate_adventure_pdf(pdf_data: bytes) -> None:
        try:
            reader = PdfReader(BytesIO(pdf_data))
            if reader.is_encrypted:
                raise ValueError("Encrypted adventure PDFs are not supported")
            if not reader.pages:
                raise ValueError("Adventure PDF has no pages")
        except PdfReadError as error:
            raise ValueError("Unable to read adventure PDF") from error

    def _analyze_pdf_maps(self, pdf_data: bytes) -> tuple[list, list[str]]:
        if self.map_vision is None:
            candidates, warnings = [], ["Local map analysis is not configured"]
        else:
            try:
                candidates, warnings = extract_map_candidates(pdf_data, self.map_vision)
            except ValueError as error:
                candidates, warnings = [], [f"PDF map rendering failed: {error}"]
        if not candidates and not warnings:
            warnings = ["No candidate maps were detected"]
        return candidates, [
            f"{warning}; use the shared narrative fallback or review a candidate map"
            for warning in warnings
        ]

    @staticmethod
    def _candidate_location(adventure_id: str, location_id: str, candidate: Any) -> dict[str, Any]:
        return {
            "id": location_id,
            "name": candidate.name,
            "source": {
                "page": candidate.page_number,
                "page_bounds": list(candidate.page_bounds),
                "image": f"{adventure_id}/{location_id}.png",
                "width": candidate.width,
                "height": candidate.height,
            },
            "grid_hint": candidate.grid_hint,
            "grid": candidate.grid,
            "status": "pending_review",
            "issue": candidate.issue,
            "provenance": {"provider": candidate.provider, "model": candidate.model},
            "entry_anchor": None,
            "links": [],
        }

    def _equipment_inventory(self, ruleset_id: str) -> list[dict[str, Any]]:
        path = (
            self.project_root
            / "content"
            / ruleset_id
            / "srd-equipment-inventory.json"
        )
        if path.is_symlink():
            raise OSError("Ruleset equipment inventory cannot be a symbolic link")
        if not path.exists():
            return []
        inventory = json.loads(path.read_text(encoding="utf-8")).get("entries")
        if not isinstance(inventory, list) or not all(
            isinstance(entry, dict) for entry in inventory
        ):
            raise ValueError("Ruleset equipment inventory is invalid")
        return inventory

    def _ingest_adventure(
        self,
        ruleset_id: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        ruleset, _, _ = self._resolve_ruleset(ruleset_id)
        pdf_data = None
        if set(body) == {"text"}:
            source_text = body["text"]
            if not isinstance(source_text, str):
                raise ValueError("Adventure text must be a string")
        elif set(body) == {"pdf_base64"}:
            pdf_data = self._decode_adventure_pdf(body["pdf_base64"])
            self._validate_adventure_pdf(pdf_data)
            source_text = ""
        else:
            raise ValueError("Provide exactly one of text or pdf_base64")
        if pdf_data is None and not source_text.strip():
            raise ValueError("Adventure document contains no text")
        if pdf_data is None and len(source_text.encode("utf-8")) > _MAX_ADVENTURE_PDF_BYTES:
            raise ValueError("Adventure source must be 8 MiB or smaller")

        parsed = parse_quest_text(
            source_text,
            ruleset.get("system_hint", ruleset_id.removesuffix("-core")),
            self._equipment_inventory(ruleset_id),
        )
        adventure = {
            "id": uuid.uuid4().hex,
            "ruleset_id": ruleset_id,
            "has_text_source": pdf_data is None,
            **parsed.to_dict(),
            "presentation": _adventure_presentation(source_text),
        }
        if pdf_data is not None:
            adventure["map_analysis"] = {"warnings": [], "has_pdf_source": True}
            adventure["source_revision"] = hashlib.sha256(pdf_data).hexdigest()
            adventure["analysis_stage_version"] = _ANALYSIS_STAGE_VERSION
            adventure["analysis_stages"] = _new_analysis_stages(
                adventure["source_revision"], has_pdf=True
            )
        else:
            adventure["source_revision"] = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
            adventure["analysis_stage_version"] = _ANALYSIS_STAGE_VERSION
            adventure["analysis_stages"] = _new_analysis_stages(
                adventure["source_revision"], has_pdf=False
            )
            adventure["analysis_stages"]["extraction"].update(
                status="complete",
                result=[{"page": 0, "method": "text", "text": source_text, "error": ""}],
                source_revision=adventure["source_revision"],
            )
            adventure["analysis_stages"]["image_analysis"]["status"] = "not_applicable"
        directory = self._adventure_directory(ruleset_id, create=True)
        record_path = directory / f"{adventure['id']}.json"
        asset_directory = directory / adventure["id"]
        written_assets: list[Path] = []
        created_asset_directory = False
        created_record = False
        complete = False
        try:
            asset_directory.mkdir()
            created_asset_directory = True
            if pdf_data is None:
                text_path = asset_directory / "source.txt"
                with text_path.open("x", encoding="utf-8", newline="") as source:
                    written_assets.append(text_path)
                    source.write(source_text)
            if pdf_data is not None:
                pdf_path = asset_directory / "source.pdf"
                with pdf_path.open("xb") as source:
                    written_assets.append(pdf_path)
                    source.write(pdf_data)
                    source.flush()
                    os.fsync(source.fileno())
            self._write_adventure(ruleset_id, adventure)
            created_record = True
            complete = True
        finally:
            if not complete:
                if created_record:
                    record_path.unlink(missing_ok=True)
                for path in written_assets:
                    path.unlink(missing_ok=True)
                if created_asset_directory:
                    asset_directory.rmdir()
        if pdf_data is not None:
            try:
                self._extract_adventure_pages(ruleset_id, adventure["id"])
            except (ValueError, OSError):
                _LOGGER.exception("PDF text extraction failed for journey %s", adventure["id"])
            return {"adventure": self._find_adventure(ruleset_id, adventure["id"])}
        return {"adventure": adventure}

    def _reanalyze_adventure_maps(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any], *, initial: bool = False
    ) -> dict[str, Any]:
        key = (ruleset_id, adventure_id)
        with self._journey_lock:
            if key in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            self._active_analysis_stages.add(key)
        try:
            return self._reanalyze_adventure_maps_impl(ruleset_id, adventure_id, body, initial=initial)
        finally:
            with self._journey_lock:
                self._active_analysis_stages.discard(key)

    def _reanalyze_adventure_maps_impl(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any], *, initial: bool = False
    ) -> dict[str, Any]:
        if set(body) not in (set(), {"pdf_base64"}):
            raise ValueError("Provide only an optional source PDF")
        self._resolve_ruleset(ruleset_id)
        with self._journey_lock:
            original = self._find_adventure(ruleset_id, adventure_id)
            analysis = original.get("map_analysis")
            if not isinstance(analysis, dict):
                raise ValueError("Map analysis is only available for PDF journeys")
            asset_directory = self._adventure_directory(ruleset_id) / adventure_id
            source_path = asset_directory / "source.pdf"
            if asset_directory.is_symlink() or source_path.is_symlink():
                raise OSError("Adventure assets cannot be symbolic links")
            if analysis.get("has_pdf_source"):
                if body:
                    raise ValueError("A source PDF is already saved for this journey")
                if not source_path.is_file():
                    raise ValueError("The saved journey PDF is missing; re-import the journey")
                with source_path.open("rb") as source:
                    pdf_data = source.read(_MAX_ADVENTURE_PDF_BYTES + 1)
                if len(pdf_data) > _MAX_ADVENTURE_PDF_BYTES:
                    raise ValueError("Adventure PDFs must be 8 MiB or smaller")
            else:
                if not body:
                    raise ValueError("Select the original journey PDF to retry analysis")
                pdf_data = self._decode_adventure_pdf(body["pdf_base64"])
                self._validate_adventure_pdf(pdf_data)
                asset_directory.mkdir(exist_ok=True)
                with source_path.open("xb") as source:
                    source.write(pdf_data)
                    source.flush()
                    os.fsync(source.fileno())
                original["map_analysis"]["has_pdf_source"] = True
                original["source_revision"] = hashlib.sha256(pdf_data).hexdigest()
                original["analysis_stage_version"] = _ANALYSIS_STAGE_VERSION
                original["analysis_stages"] = _new_analysis_stages(
                    original["source_revision"], has_pdf=True
                )
                try:
                    self._write_adventure(ruleset_id, original)
                except Exception:
                    source_path.unlink()
                    raise
                analysis = original["map_analysis"]

        candidates, warnings = self._analyze_pdf_maps(pdf_data)
        with self._journey_lock:
            if self._find_adventure(ruleset_id, adventure_id) != original:
                raise ValueError("Journey changed during analysis; reload and retry")
            adventure = deepcopy(original)
            locations = adventure.setdefault("locations", [])
            if not isinstance(locations, list):
                raise ValueError("Adventure locations are invalid")
            if asset_directory.is_symlink() or source_path.is_symlink():
                raise OSError("Adventure assets cannot be symbolic links")
            created_directory = False
            written: list[Path] = []
            complete = False
            try:
                if not asset_directory.exists():
                    asset_directory.mkdir()
                    created_directory = True
                if not asset_directory.is_dir():
                    raise OSError("Adventure asset path is not a directory")
                if not analysis.get("has_pdf_source"):
                    with source_path.open("xb") as source:
                        written.append(source_path)
                        source.write(pdf_data)
                for candidate in candidates:
                    same_region = [
                        location for location in locations
                        if location.get("source", {}).get("page") == candidate.page_number
                        and location.get("source", {}).get("page_bounds") == list(candidate.page_bounds)
                    ]
                    if not initial and same_region and (
                        candidate.grid is None or any(location.get("grid") is not None for location in same_region)
                    ):
                        continue
                    if len(locations) >= MAX_LOCATIONS:
                        warnings.append("Additional map candidates exceed the location limit")
                        break
                    location_id = uuid.uuid4().hex
                    path = asset_directory / f"{location_id}.png"
                    with path.open("xb") as image:
                        written.append(path)
                        image.write(candidate.image)
                    locations.append(self._candidate_location(adventure_id, location_id, candidate))
                if initial and locations:
                    adventure["starting_location"] = None
                adventure["map_analysis"] = {"warnings": warnings, "has_pdf_source": True}
                self._write_adventure(ruleset_id, adventure)
                complete = True
            finally:
                if not complete:
                    for path in written:
                        path.unlink(missing_ok=True)
                    if created_directory:
                        asset_directory.rmdir()
        return {"adventure": adventure}

    def _start_map_analysis_job(
        self, ruleset_id: str, adventure_id: str, body: dict[str, Any]
    ) -> dict[str, str]:
        if set(body) not in (set(), {"pdf_base64"}):
            raise ValueError("Provide only an optional source PDF")
        self._resolve_ruleset(ruleset_id)
        with self._journey_lock:
            adventure = self._find_adventure(ruleset_id, adventure_id)
            if (ruleset_id, adventure_id) in self._active_analysis_stages:
                raise ValueError("Analysis is already running for this journey")
            analysis = adventure.get("map_analysis")
            if not isinstance(analysis, dict):
                raise ValueError("Map analysis is only available for PDF journeys")
            if bool(body) == bool(analysis.get("has_pdf_source")):
                raise ValueError(
                    "Use the saved PDF" if body else "Select the original journey PDF to retry analysis"
                )
            if body:
                self._decode_adventure_pdf(body["pdf_base64"])
            for job in self._map_analysis_jobs.values():
                if job["status"] == "running" and (
                    job["ruleset_id"], job["adventure_id"]
                ) == (ruleset_id, adventure_id):
                    raise ValueError("Map analysis is already running for this journey")
            return self._launch_map_analysis_job(ruleset_id, adventure_id, body)

    def _launch_map_analysis_job(
        self, ruleset_id: str, adventure_id: str | None, body: dict[str, Any]
    ) -> dict[str, str]:
        if sum(job["status"] == "running" for job in self._map_analysis_jobs.values()) >= 4:
            raise ValueError("Too many map analyses are running; try again later")
        while len(self._map_analysis_jobs) >= 32:
            completed = next(
                (key for key, job in self._map_analysis_jobs.items() if job["status"] != "running"),
                None,
            )
            if completed is None:
                raise ValueError("Too many map analyses are running; try again later")
            del self._map_analysis_jobs[completed]
        job_id = uuid.uuid4().hex
        self._map_analysis_jobs[job_id] = {
            "ruleset_id": ruleset_id, "adventure_id": adventure_id, "status": "running",
        }
        try:
            Thread(
                target=self._run_map_analysis_job,
                args=(job_id, ruleset_id, adventure_id, body),
                daemon=True,
            ).start()
        except RuntimeError:
            with self._journey_lock:
                del self._map_analysis_jobs[job_id]
            raise
        return {"job_id": job_id}

    def _run_map_analysis_job(
        self, job_id: str, ruleset_id: str, adventure_id: str | None, body: dict[str, Any]
    ) -> None:
        try:
            result = (
                self._ingest_adventure(ruleset_id, body) if adventure_id is None
                else self._reanalyze_adventure_maps(ruleset_id, adventure_id, body)
            )
        except (ValueError, OSError, FileNotFoundError) as error:
            with self._journey_lock:
                self._map_analysis_jobs[job_id].update(status="failed", message=str(error))
        except Exception:
            _LOGGER.exception("Unexpected map analysis job failure")
            with self._journey_lock:
                self._map_analysis_jobs[job_id].update(
                    status="failed", message="Map analysis failed unexpectedly; check the service log"
                )
        else:
            with self._journey_lock:
                self._map_analysis_jobs[job_id].update(status="complete", adventure=result["adventure"])

    def _map_analysis_job(self, ruleset_id: str, adventure_id: str | None, job_id: str) -> dict[str, Any]:
        self.store._validate_record_id(job_id)
        with self._journey_lock:
            job = self._map_analysis_jobs.get(job_id)
            if job is None or (job["ruleset_id"], job["adventure_id"]) != (ruleset_id, adventure_id):
                raise FileNotFoundError(job_id)
            return deepcopy({key: value for key, value in job.items() if key not in ("ruleset_id", "adventure_id")})

    def _assemble_adventure_party(
        self,
        ruleset_id: str,
        adventure_id: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        if not {"character_id"} <= set(body) <= {"character_id", "party_size"} or not isinstance(
            body.get("character_id"), str
        ):
            raise ValueError("Provide a character_id and optional party_size")
        if "party_size" in body and (
            isinstance(body["party_size"], bool)
            or not isinstance(body["party_size"], int)
        ):
            raise ValueError("Party size must be a positive integer")
        character_id = body["character_id"]
        record = self.store.load_character_record(character_id)
        if record.get("ruleset_id") != ruleset_id:
            raise ValueError("Primary character and adventure must use the same ruleset")
        package_versions = record.get("package_versions")
        if not isinstance(package_versions, dict):
            raise ValueError("Stored character package versions are invalid")
        manifest, available_versions, _ = self._resolve_ruleset(
            ruleset_id,
            pinned_versions=package_versions,
        )
        character = self.store.load_character(
            character_id,
            available_package_versions=available_versions,
        )
        adventure = next(
            (
                candidate
                for candidate in self._list_adventures(ruleset_id)
                if candidate.get("id") == adventure_id
            ),
            None,
        )
        if adventure is None:
            raise FileNotFoundError(adventure_id)

        campaign_id = "character-" + uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"character-campaign:{character_id}",
        ).hex
        incarnation = CharacterIncarnation(
            incarnation_id=uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"character-incarnation:{character_id}",
            ).hex,
            character_id=character_id,
            campaign_id=campaign_id,
        )
        party = assemble_party(
            character,
            incarnation,
            adventure,
            templates_from_package(manifest, ruleset_id=ruleset_id),
            CampaignNPCStore(self.store.path),
            selected_party_size=body.get("party_size"),
        )
        record = party.to_record()
        with self._journey_lock:
            self._journey_parties[(ruleset_id, adventure_id, character_id)] = deepcopy(record)
        return {"party": record}

    def _start_journey(self, ruleset_id: str, adventure_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if set(body) != {"character_id"} or not isinstance(body["character_id"], str):
            raise ValueError("Provide exactly one character_id")
        character_id = body["character_id"]
        with self._journey_lock:
            party = deepcopy(self._journey_parties.get((ruleset_id, adventure_id, character_id)))
        if party is None:
            raise ValueError("Assemble the journey party before starting")
        adventure = self._find_adventure(ruleset_id, adventure_id)
        character_record = self.store.load_character_record(character_id)
        versions = character_record.get("package_versions", {})
        _, available, _ = self._resolve_ruleset(ruleset_id, pinned_versions=versions)
        character = self.store.load_character(character_id, available_package_versions=available)
        if character.ruleset_id != ruleset_id:
            raise ValueError("Primary character and adventure must use the same ruleset")
        derived = character.derived.get("hit_points", character.derived.get("wounds", {}))
        members = [{
            "id": character_id, "kind": "character", "name": character.name,
            "hit_points": derived.get("value", 1), "presentation": deepcopy(character.presentation),
            "character_record": character.to_record(),
        }]
        store = CampaignNPCStore(self.store.path)
        for npc in party["npcs"]:
            saved = store.load_npc(party["campaign_id"], npc["id"])
            if not saved.alive or saved.ruleset_id != ruleset_id:
                raise ValueError("A selected party member is unavailable")
            record = saved.character_record or {}
            stats = record.get("derived", {})
            hp = stats.get("hit_points", stats.get("wounds", {}))
            members.append({
                "id": saved.npc_id, "kind": "npc", "name": saved.name,
                "hit_points": hp.get("value", 1), "presentation": record.get("presentation"),
                "campaign_npc": saved.to_record(),
            })
        manifest = self.manifests.get((ruleset_id, versions.get(ruleset_id, "")))
        theme = self._theme_payload(resolve_theme_profile(
            manifest.get("theme") if manifest else None, self.asset_registry
        ))
        source = deepcopy(adventure)

        def board_for_location(location_id: str):
            location = JourneySession.location(source, location_id)
            if location_id == "narrative":
                return self._narrative_board(source)
            location = JourneySession.board_location(location)
            board = synthesize_board(
                IntermediateSceneManifest(quest_id=source["quest_id"], title=source["title"]),
                location=location,
            )
            if board.fallback_reason:
                raise ValueError(board.fallback_reason)
            return board

        session_id = uuid.uuid4().hex
        session = JourneySession.start(session_id, source, members, theme, board_for_location)
        with self._journey_lock:
            self._journey_sessions[session_id] = session
        return session.envelope()

    def _journey_action(self, session_id: str, action: str | None, body: dict[str, Any]) -> dict[str, Any]:
        self.store._validate_record_id(session_id)
        with self._journey_lock:
            session = self._journey_sessions.get(session_id)
        if session is None:
            raise FileNotFoundError(session_id)
        with session.lock:
            if action == "move":
                if set(body) != {"position"}:
                    raise ValueError("Provide a destination position")
                session.move(body["position"])
            elif action == "transition":
                if set(body) != {"index"}:
                    raise ValueError("Provide a transition index")
                session.transition(body["index"])
            return session.envelope()

    def list_rulesets(self) -> list[dict[str, Any]]:
        latest: dict[str, dict[str, Any]] = {}
        for (package_id, version), manifest in self.manifests.items():
            current = latest.get(package_id)
            if current is None or self._version_key(version) > self._version_key(
                current["version"]
            ):
                latest[package_id] = manifest
        available = []
        for package_id, manifest in sorted(latest.items()):
            flow = manifest.get("creation_flow")
            if flow is None:
                continue
            resolved_flow = self._flow_payload_for_manifest(manifest)
            available.append(
                {
                    "id": package_id,
                    "version": manifest["version"],
                    "name": manifest.get("name", package_id),
                    "theme": resolved_flow["theme"],
                    "templates": resolved_flow["templates"],
                }
            )
        return available

    def _flow_payload_for_manifest(self, manifest: dict[str, Any]) -> dict[str, Any]:
        package_id = manifest.get("id", manifest.get("package_id"))
        resolved_manifest, versions, definitions = self._resolve_ruleset(package_id)
        return self._flow_payload(resolved_manifest, versions, definitions)

    def _resolved_creation_flow(
        self,
        manifest: dict[str, Any],
        definitions: dict[str, dict[str, Any]],
        *,
        require_gender_presentation: bool = True,
    ) -> dict[str, Any]:
        flow = deepcopy(manifest["creation_flow"])
        system_step = deepcopy(_SYSTEM_PRESENTATION_STEP)
        system_step["fields"][0]["required"] = require_gender_presentation
        validate_creation_flow({"steps": [system_step]}, definitions)
        if any(step["id"] == system_step["id"] for step in flow["steps"]):
            raise DefinitionValidationError(
                f"Package creation flow uses reserved step id: {system_step['id']}"
            )
        system_field_ids = {field["id"] for field in system_step["fields"]}
        if any(
            field["id"] in system_field_ids
            for step in flow["steps"]
            for field in step["fields"]
        ):
            raise DefinitionValidationError(
                "Package creation flow uses a reserved system field id"
            )
        flow["steps"].insert(0, system_step)
        return flow

    def _flow_payload(
        self,
        manifest: dict[str, Any],
        versions: dict[str, str],
        definitions: dict[str, dict[str, Any]],
        *,
        require_gender_presentation: bool = True,
    ) -> dict[str, Any]:
        flow = self._resolved_creation_flow(
            manifest,
            definitions,
            require_gender_presentation=require_gender_presentation,
        )
        feat_descriptions = manifest.get("feat_descriptions", {})
        for step in flow["steps"]:
            for field_data in step["fields"]:
                if field_data["type"] != "choice":
                    continue
                definition_type = field_data["definition_type"]
                field_data["options"] = [
                    {
                        "id": definition_id,
                        "label": definition.get("name", definition_id),
                        "parent_id": definition.get(
                            "parent_race",
                            definition.get("parent_class", ""),
                        ),
                        "detail": self._skill_option_detail(definition)
                        if definition_type == "skill"
                        else "",
                        "description": feat_descriptions.get(definition_id, "")
                        if definition_type == "feat"
                        else "",
                        "trained_only": definition.get("trained_only", False),
                        "prerequisites": deepcopy(
                            definition.get("prerequisites", [])
                        ),
                    }
                    for definition_id, definition in sorted(definitions.items())
                    if definition.get("type") == definition_type
                    and not definition.get("_disabled", False)
                ]
        templates = [
            {
                "id": definition_id,
                "name": definition.get("name", definition_id),
            }
            for definition_id, definition in sorted(definitions.items())
            if definition.get("type") == "template"
        ]
        theme = resolve_theme_profile(
            manifest.get("theme"),
            self.asset_registry,
        )
        return {
            "ruleset_id": manifest.get("id", manifest.get("package_id")),
            "package_versions": versions,
            "creation_flow": flow,
            "templates": templates,
            "theme": self._theme_payload(theme),
        }

    def _create_draft(self, body: dict[str, Any]) -> CreationWorkflow:
        package_id = body.get("ruleset_id")
        name = body.get("name")
        policy = body.get("policy", "guided")
        if not isinstance(package_id, str) or not isinstance(name, str) or not name.strip():
            raise ValueError("ruleset_id and a non-empty name are required")
        if len(name) > 80:
            raise ValueError("Character name must contain at most 80 characters")
        if policy not in {"guided", "strict", "homebrew"}:
            raise ValueError("policy must be guided, strict, or homebrew")
        manifest, versions, definitions = self._resolve_ruleset(package_id)
        creation_flow = self._resolved_creation_flow(manifest, definitions)
        draft_id = uuid.uuid4().hex
        template_id = body.get("template_id") or None
        if template_id is None:
            return CreationWorkflow(
                draft_id,
                name,
                package_id,
                definitions,
                policy,
                creation_flow=creation_flow,
                package_versions=versions,
                equipment_shop=manifest.get("equipment_shop"),
            )
        template_definition = definitions.get(template_id)
        if (
            template_definition is None
            or template_definition.get("type") != "template"
            or template_definition.get("_disabled", False)
        ):
            raise ValueError(f"Unavailable character template: {template_id}")
        template = CharacterTemplate(
            template_id=template_id,
            name=template_definition.get("name", template_id),
            package_versions=versions,
            defaults=deepcopy(template_definition.get("creation_defaults", {})),
            recommendations=deepcopy(
                template_definition.get("recommendations", {})
            ),
            ruleset_id=package_id,
        )
        return CreationWorkflow.from_template(
            draft_id,
            name,
            package_id,
            template,
            definitions,
            creation_flow,
            policy,
            equipment_shop=manifest.get("equipment_shop"),
        )

    def _load_workflow(self, draft_id: str) -> CreationWorkflow:
        record = self.store.load_draft_record(draft_id)
        requested_versions = record.get("package_versions", {})
        self.store.ensure_package_versions(
            requested_versions,
            self._available_versions(requested_versions),
        )
        manifest, versions, definitions = self._resolve_ruleset(
            record["ruleset_id"],
            pinned_versions=requested_versions,
        )
        if versions != record["package_versions"]:
            raise PackageVersionUnavailableError(
                "Draft package versions do not match the installed ruleset packages"
            )
        return CreationWorkflow.from_draft_record(
            record,
            ruleset_definitions=definitions,
            creation_flow=self._resolved_creation_flow(
                manifest,
                definitions,
                require_gender_presentation=record.get(
                    "requires_gender_presentation",
                    "current_step_id" in record,
                ),
            ),
            package_versions=versions,
            equipment_shop=manifest.get("equipment_shop"),
        )

    def _available_versions(self, requested: dict[str, str]) -> dict[str, str]:
        available: dict[str, str] = {}
        for package_id, version in requested.items():
            if (package_id, version) in self.manifests:
                available[package_id] = version
        return available

    @staticmethod
    def _migrate_legacy_race_tints(workflow: CreationWorkflow) -> None:
        recipe = generate_model_recipe(workflow)
        race_choice_id = recipe.race_choice_id
        race_profile = recipe.race_profile
        race_color_options = recipe.appearance_color_options
        material_tints = workflow.presentation.material_tints
        material_tints_by_race = workflow.presentation.material_tints_by_race

        legacy_profile_tints = material_tints_by_race.pop(race_profile, {})
        if not isinstance(legacy_profile_tints, dict):
            legacy_profile_tints = {}

        legacy_shared_tints = {
            tint_name: material_tints.pop(tint_name)
            for tint_name in ("skin", "hair", "iris")
            if tint_name in material_tints
        }
        if not legacy_profile_tints and not legacy_shared_tints:
            return

        race_tints = material_tints_by_race.setdefault(race_choice_id, {})
        for tint_name in ("skin", "hair", "iris"):
            for legacy_tints in (legacy_profile_tints, legacy_shared_tints):
                color = legacy_tints.get(tint_name)
                if (
                    tint_name not in race_tints
                    and isinstance(color, str)
                    and color.upper() in race_color_options.get(tint_name, [])
                ):
                    race_tints[tint_name] = color.upper()
                    break
        if not race_tints:
            material_tints_by_race.pop(race_choice_id, None)

    def _resolve_ruleset(
        self,
        package_id: str,
        *,
        pinned_versions: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], dict[str, str], dict[str, dict[str, Any]]]:
        if pinned_versions is None:
            candidates = [
                (version, manifest)
                for (candidate_id, version), manifest in self.manifests.items()
                if candidate_id == package_id
            ]
            if not candidates:
                raise ValueError(f"Ruleset package is not installed: {package_id}")
            version, manifest = max(
                candidates,
                key=lambda item: self._version_key(item[0]),
            )
            requested = [(package_id, version)]
        else:
            version = pinned_versions.get(package_id, "")
            manifest = self.manifests.get((package_id, version))
            if manifest is None:
                raise PackageVersionUnavailableError(
                    f"Required package version unavailable: {package_id}@{version}"
                )
            requested = list(pinned_versions.items())
        try:
            definitions, versions = self.resolver.resolve_with_versions(requested)
        except PackageResolutionError as error:
            if pinned_versions is not None:
                raise PackageVersionUnavailableError(str(error)) from error
            raise
        if manifest.get("creation_flow") is None:
            raise ValueError(f"Ruleset package does not provide character creation: {package_id}")
        validate_creation_flow_references(manifest["creation_flow"], definitions)
        return manifest, versions, definitions

    def _draft_payload(self, workflow: CreationWorkflow) -> dict[str, Any]:
        record = workflow.to_draft_record()
        manifest, versions, definitions = self._resolve_ruleset(
            workflow.ruleset_id
        )
        flow_payload = self._flow_payload(
            manifest,
            versions,
            definitions,
            require_gender_presentation=workflow.requires_gender_presentation,
        )
        field_values: list[dict[str, Any]] = []
        character = workflow.builder.character
        presentation = workflow.presentation.to_record()
        for step in flow_payload["creation_flow"]["steps"]:
            for field_data in step["fields"]:
                value: dict[str, Any] = {"field_id": field_data["id"]}
                if field_data["type"] == "number":
                    value["number_value"] = character.abilities.get(
                        field_data["attribute"], 0
                    )
                    value["is_number"] = field_data["attribute"] in character.abilities
                    history = workflow.ability_rolls.get(field_data["id"], [])
                    if history:
                        value["roll_dice"] = history[-1]["dice"]
                        value["roll_dropped"] = history[-1]["dropped"]
                        value["roll_score"] = history[-1]["score"]
                        value["roll_count"] = len(history)
                elif field_data["type"] == "choice":
                    value["selected_values"] = character.choices.get(
                        field_data["category"], []
                    )
                    if field_data.get("skill_selection") == "ranks":
                        value["skill_allocation"] = workflow.skill_allocation(
                            field_data
                        )
                elif field_data["type"] == "text":
                    value["text_value"] = character.name
                elif field_data["type"] == "presentation":
                    value["text_value"] = presentation.get(field_data["slot"])
                    if field_data["slot"] == "scale":
                        value["number_value"] = presentation.get("scale", 1.0)
                        value["is_number"] = True
                field_values.append(value)
        catalog: list[dict[str, Any]] = []
        if workflow.equipment_shop is not None:
            for def_id, item_def in sorted(definitions.items()):
                if item_def.get("type") == "item":
                    catalog.append(
                        {
                            "id": def_id,
                            "name": item_def.get("name", def_id),
                            "cost": item_def.get("cost", 0),
                            "description": item_def.get("description", ""),
                            "equipment_slots": list(item_def.get("equipment_slots", [])),
                            "image_asset": item_def.get("image_asset", ""),
                            "source_reference": item_def.get("source_reference", ""),
                            "details": deepcopy(item_def.get("details", [])),
                        }
                    )
        portrait_generation = (
            self.portrait_generation.configuration_payload()
            if self.portrait_generation is not None
            else {
                "comfyui_configured": False,
                "comfyui_destination": "",
                "comfyui_workflow": "",
                "comfyui_model": "",
                "comfyui_terms": "not supplied",
                "ollama_enabled": False,
                "ollama_destination": "",
                "ollama_model": "",
                "ollama_terms": "not supplied",
            }
        )
        candidates = self.portrait_storage.list_candidates(workflow.character_id)
        candidate = None
        if candidates:
            candidate = deepcopy(candidates[-1])
            candidate["image_url"] = (
                f"/api/drafts/{workflow.character_id}/portrait-candidates/"
                f"{candidate['candidate_id']}/image"
            )
        generated_portraits = self.portrait_storage.list_library()
        for portrait in generated_portraits:
            portrait["image_url"] = (
                f"/api/portraits/generated/{portrait['portrait_id']}/image"
            )
        applied = None
        if isinstance(presentation.get("portrait"), str) and presentation["portrait"].startswith(
            "generated-portrait:"
        ):
            applied = self.portrait_storage.library_record(
                presentation["portrait"]
            )
            applied_in_library = applied is not None
            if applied is None:
                applied = self.portrait_storage.applied_record(
                    workflow.character_id,
                    presentation["portrait"],
                )
            if applied is not None:
                if applied_in_library:
                    applied["image_url"] = (
                        f"/api/portraits/generated/{applied['portrait_id']}/image"
                    )
                else:
                    applied["image_url"] = (
                        f"/api/drafts/{workflow.character_id}/portraits/"
                        f"{applied['portrait_id']}/image"
                    )
        return {
            "draft": record,
            "model_recipe": record.get("model_recipe"),
            "current_step": workflow.current_step,
            "requires_gender_presentation": workflow.requires_gender_presentation,
            "field_values": field_values,
            "review": workflow.review(),
            "portrait_packs": self._portrait_packs_payload(workflow.ruleset_id),
            "generated_portraits": generated_portraits,
            "equipment_shop": (
                {
                    **deepcopy(workflow.equipment_shop),
                    "catalog": catalog,
                    "state": deepcopy(workflow.equipment_state),
                }
                if workflow.equipment_shop is not None
                else None
            ),
            "theme": flow_payload["theme"],
            "portrait_generation": {
                "configuration": portrait_generation,
                "candidate": candidate,
                "applied": applied,
            },
        }

    def _portrait_packs_payload(self, ruleset_id: str) -> list[dict[str, Any]]:
        packs = portrait_packs_for_ruleset(self.portrait_packs, ruleset_id)
        for pack in packs:
            for portrait in pack["portraits"]:
                portrait["asset_reference"] = (
                    f'{portrait["id"]}@{portrait["revision"]}'
                )
        return packs

    def _start_character(self, character_id: str) -> dict[str, Any]:
        record = self.store.load_character_record(character_id)
        required_versions = record.get("package_versions", {})
        available_versions = self._available_versions(required_versions)
        self.store.ensure_package_versions(required_versions, available_versions)
        character = self.store.load_character(
            character_id,
            available_package_versions=available_versions,
        )

        fixture_path = (
            self.project_root
            / "UnityClient"
            / "Assets"
            / "StreamingAssets"
            / "session-fixture.json"
        )
        fixture = json.loads(fixture_path.read_text())
        starter_snapshot = fixture.get("snapshot", {})
        starter_entities = starter_snapshot.get("entities", [])
        player = next(
            (entity for entity in starter_entities if entity.get("kind") == "character"),
            None,
        )
        if player is None:
            raise ValueError("Starter session has no player spawn entity")
        position = deepcopy(player.get("position", {"x": 0, "y": 0, "z": 0}))
        entities = {
            entity["id"]: deepcopy(entity)
            for entity in starter_entities
            if entity.get("id") != player.get("id")
        }
        hit_points = character.derived.get(
            "hit_points", character.derived.get("wounds", {})
        ).get("value", player.get("hit_points", 1))
        entities[character.character_id] = {
            "id": character.character_id,
            "kind": "character",
            "name": character.name,
            "position": position,
            "hit_points": hit_points,
            "presentation": deepcopy(character.presentation),
        }
        session_id = f"solo-{uuid.uuid4().hex}"
        session = Session(
            session_id,
            entities,
            events=deepcopy(fixture.get("events", [])),
            tiles=deepcopy(starter_snapshot.get("tiles", {})),
        )
        controller_id = "local-human"
        session.assign(Controller(controller_id, "human", {character.character_id}))
        snapshot = session.get_client_snapshot(controller_id)
        package_id = character.ruleset_id or next(
            (
                candidate_id
                for candidate_id in character.package_versions
                if self.manifests.get(
                    (
                        candidate_id,
                        character.package_versions[candidate_id],
                    ),
                    {},
                ).get("theme")
            ),
            next(iter(character.package_versions), ""),
        )
        manifest = self.manifests.get(
            (package_id, character.package_versions.get(package_id, ""))
        )
        theme = resolve_theme_profile(
            manifest.get("theme") if manifest else None,
            self.asset_registry,
        )
        serialized_snapshot = {
            "session_id": snapshot["session_id"],
            "entities": list(snapshot["entities"].values()),
            "tilemap": deepcopy(starter_snapshot.get("tilemap")),
            "controller_id": controller_id,
            "role": snapshot["role"],
        }
        return {
            "snapshot": serialized_snapshot,
            "events": deepcopy(fixture.get("events", [])),
            "theme": self._theme_payload(theme),
        }

    @staticmethod
    def _skill_option_detail(definition: dict[str, Any]) -> str:
        ability = definition.get("ability")
        if ability:
            detail = ability.replace("_", " ").title()
        else:
            characteristic = definition.get("characteristic", "")
            detail = (
                characteristic.removeprefix("characteristic_")
                .removeprefix("characteristic.")
                .replace("_", " ")
                .title()
                if characteristic
                else "Specialty"
            )
        if definition.get("language_skill"):
            detail = "One point per language"
        elif definition.get("trained_only"):
            detail += " · Trained only"
        return detail

    @staticmethod
    def _theme_payload(theme: dict[str, Any]) -> dict[str, Any]:
        return {
            "tokens": dict(theme.get("tokens", {})),
            "assets": [
                {"slot": slot, "asset": asset}
                for slot, asset in sorted(theme.get("assets", {}).items())
            ],
            "diagnostics": list(theme.get("diagnostics", [])),
        }

    @staticmethod
    def _version_key(version: str) -> tuple[int, ...]:
        try:
            return tuple(int(part) for part in version.split("."))
        except ValueError as error:
            raise ValueError(f"Invalid package version: {version}") from error

    @staticmethod
    def _error(status: int, code: str, message: str) -> tuple[int, dict[str, Any]]:
        return status, {"error": {"code": code, "message": message}}
