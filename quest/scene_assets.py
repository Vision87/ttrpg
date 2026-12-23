"""Conservative readiness checks for bundled scene assets."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from quest.procedural_assets import validate_mesh

REQUIRED_RENDERERS = frozenset({"2d-tactical", "3d-immersive"})
NONVISUAL_KINDS = frozenset({"metadata", "title", "objective", "quest", "narrative", "layout", "map"})
STOPWORDS = frozenset({"a", "an", "and", "are", "at", "by", "for", "in", "is", "of", "on", "the", "with"})


def _words(value: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", value.casefold()) if word not in STOPWORDS}


def load_scene_assets(project_root: Path) -> list[dict[str, Any]]:
    path = project_root / "content" / "scene-assets.json"
    if path.is_symlink():
        raise OSError("Scene asset catalog cannot be a symbolic link")
    catalog = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict) or catalog.get("version") != 1 or not isinstance(catalog.get("assets"), list):
        raise ValueError("Invalid scene asset catalog")
    resources = project_root / "UnityClient" / "Assets" / "Resources"
    assets = []
    seen = set()
    for asset in catalog["assets"]:
        if not isinstance(asset, dict) or set(asset) != {"id", "revision", "kind", "tags", "renderers", "resource", "source"}:
            raise ValueError("Invalid scene asset entry")
        if (not isinstance(asset["id"], str) or not asset["id"].strip() or
            type(asset["revision"]) is not int or asset["revision"] < 1 or
            not isinstance(asset["kind"], str) or not asset["kind"].strip() or
            not isinstance(asset["source"], str) or not asset["source"].strip() or
            not isinstance(asset["tags"], list) or not asset["tags"] or
            any(not isinstance(tag, str) or not tag.strip() for tag in asset["tags"]) or
            not isinstance(asset["renderers"], list) or
            any(not isinstance(renderer, str) for renderer in asset["renderers"])):
            raise ValueError("Invalid scene asset metadata")
        key = (asset["id"], asset["revision"])
        if key in seen:
            raise ValueError("Duplicate scene asset revision")
        seen.add(key)
        resource = asset["resource"]
        if (not isinstance(resource, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", resource)):
            raise ValueError("Invalid scene asset resource path")
        prefab = resources / (resource + ".prefab")
        if any(part.is_symlink() for part in [prefab, *prefab.parents] if part != project_root.parent):
            raise OSError("Scene asset paths cannot use symbolic links")
        if REQUIRED_RENDERERS.issubset(asset["renderers"]) and prefab.is_file():
            assets.append(asset)
    return assets


def scene_readiness(
    blueprint: dict[str, Any], assets: list[dict[str, Any]], *,
    location_id: str | None = None, supported_renderers: frozenset[str] = frozenset(),
    accepted_generated_assets: list[dict[str, Any]] | None = None,
    shared_assets: list[dict[str, Any]] | None = None,
    pinned_assets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    from quest.shared_scene_assets import match_shared_asset

    locations = blueprint.get("locations", [])
    supported = [item["location_id"] for item in blueprint.get("starting_locations", []) if item["source_supported"]]
    if location_id is None and len(set(supported)) == 1:
        location_id = supported[0]
    location = next((item for item in locations if item["id"] == location_id), None)
    if location_id is not None and location is None:
        raise ValueError("Selected starting location is not in the blueprint")
    blockers: list[str] = []
    if blueprint.get("partial", True):
        blockers.append("Analysis is incomplete")
    if location is None:
        blockers.append("Choose a starting location")
    if not REQUIRED_RENDERERS.issubset(supported_renderers):
        blockers.append("Both scene renderers must support bundled assets")
    if any(item["kind"].casefold() not in NONVISUAL_KINDS for item in blueprint.get("unassigned", [])):
        blockers.append("Some visual observations have no assigned location")
    unresolved = []
    matches = []
    if location is not None:
        if location.get("conflicts"):
            blockers.append("Potential conflicts require review")
        components = [item for item in location["components"] if item["kind"].casefold() not in NONVISUAL_KINDS]
        if not components:
            blockers.append("No visual scene components are known")
        for component in components:
            pinned = [
                asset for asset in pinned_assets or []
                if isinstance(asset, dict) and asset.get("component_id") == component["id"]
            ]
            if pinned:
                asset = pinned[0]
                matches.append({
                    "component_id": component["id"],
                    "asset_id": asset["asset_id"],
                    "revision": asset.get("revision", 1),
                    "name": asset.get("name", component["id"]),
                    "mesh": validate_mesh(asset["mesh"]) if asset.get("mesh") else None,
                    "resource": asset.get("resource"),
                    "source": asset.get("source", "pinned"),
                })
                continue

            generated = []
            for asset in accepted_generated_assets or []:
                if (asset.get("location_id") == location_id
                    and asset.get("blueprint_revision") == blueprint.get("revision")
                    and asset.get("component_id") == component["id"]
                    and asset.get("status") == "accepted"):
                    generated.append(asset)
            if generated:
                asset = generated[-1]
                matches.append({
                    "component_id": component["id"], "asset_id": asset["asset_id"],
                    "revision": asset["revision"], "name": asset["name"],
                    "mesh": validate_mesh(asset["mesh"]), "source": "generated",
                })
                continue

            words = _words(component["kind"] + " " + component["description"])
            compatible = [
                asset for asset in assets
                if asset["kind"].casefold() == component["kind"].casefold()
                and {word for tag in asset["tags"] for word in _words(tag)}.issubset(words)
            ]
            if compatible:
                asset = sorted(compatible, key=lambda item: (-item["revision"], item["id"]))[0]
                matches.append({"component_id": component["id"], "asset_id": asset["id"],
                                "revision": asset["revision"], "resource": asset["resource"],
                                "source": "bundled"})
                continue

            shared_match = match_shared_asset(component, shared_assets or [], supported_renderers)
            if shared_match is not None:
                matches.append(shared_match)
                continue

            unresolved.append({"component_id": component["id"], "kind": component["kind"],
                               "description": component["description"], "evidence": component["evidence"]})
    return {
        "ready": not blockers and not unresolved, "location_id": location_id,
        "blockers": blockers, "unresolved": unresolved, "matches": matches,
    }
