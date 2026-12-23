"""Assemble source-referenced observations into reviewable scene blueprints."""

from __future__ import annotations

import hashlib
import json
from itertools import combinations_with_replacement
from typing import Any

from quest.map_vision import MapVisionError
from quest.blueprint_layout import unknown_blueprint_layout, validate_blueprint_layout
from quest.pdf_text_analysis import OllamaTextAnalysis


def _identifier(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:20]


def normalized_location_to_scene_location(
    location: dict[str, Any], entities_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Adapt one normalized narrative location to the legacy scene contract."""
    components = []
    for observation in location.get("observations", []):
        evidence = observation.get("evidence", {})
        if isinstance(evidence, dict):
            evidence = [evidence]
        component = {
            "id": _identifier(["observation", location["id"], observation]),
            "kind": observation["kind"],
            "description": observation["description"],
            "quantity": observation.get("quantity"),
            "placement": observation.get("placement"),
            "certainty": observation.get("certainty", "source_supported"),
            "verification": "unverified",
            "evidence": evidence,
        }
        components.append(component)
    for entity_id in location.get("entities", []):
        entity = (entities_by_id or {}).get(entity_id)
        if not entity:
            continue
        evidence = entity.get("evidence", [])
        if isinstance(evidence, dict):
            evidence = [evidence]
        components.append({
            "id": _identifier(["entity", location["id"], entity]),
            "kind": entity["kind"],
            "description": entity["name"],
            "quantity": None,
            "placement": None,
            "certainty": "source_supported",
            "verification": "unverified",
            "evidence": evidence,
        })
    return {
        "id": location["id"],
        "name": location["name"],
        "components": components,
        "conflicts": [],
    }


def _generate_blueprint_layout(
    model: OllamaTextAnalysis | None,
    locations: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, str] | None, list[str]]:
    layout = unknown_blueprint_layout(locations)
    errors: list[str] = []
    layout_generator = getattr(model, "generate_blueprint_layout", None)
    if locations and callable(layout_generator):
        try:
            try:
                response = layout_generator(locations, relationships)
            except TypeError:
                response = layout_generator(locations)
            layout = validate_blueprint_layout(response.output, locations)
            allowed = {
                (item.get("from_location_id"), item.get("to_location_id"))
                for item in relationships
            }
            if any(
                (item["from_location_id"], item["to_location_id"]) not in allowed
                for item in layout["connections"]
            ):
                raise ValueError("2D adventure layout contains an unsupported relationship")
            return layout, {"provider": response.provider, "model": response.model}, errors
        except ValueError:
            # Keep source-grounded spaces usable when the local model returns
            # geometrically invalid coordinates; the deterministic layout is
            # conservative and carries no unsupported connections.
            return layout, None, errors
        except MapVisionError as error:
            errors.append(f"2D adventure layout: {str(error) or 'Layout generation failed'}")
    return layout, None, errors


def assemble_normalized_overview(
    normalized: dict[str, Any],
    model: OllamaTextAnalysis | None,
    *,
    previous_errors: list[str] | None = None,
) -> dict[str, Any]:
    """Generate an overview using only normalized locations and relationships."""
    if not isinstance(normalized, dict) or not isinstance(normalized.get("locations"), list):
        raise ValueError("Normalized narrative locations are required for an overview")
    entities = {
        entity["id"]: entity for entity in normalized.get("entities", [])
        if isinstance(entity, dict) and isinstance(entity.get("id"), str)
    }
    locations = [
        normalized_location_to_scene_location(location, entities)
        for location in normalized["locations"]
    ]
    relationships = [
        relationship for relationship in normalized.get("relationships", [])
        if isinstance(relationship, dict)
    ]
    layout, provenance, errors = _generate_blueprint_layout(model, locations, relationships)
    errors.extend(error for error in previous_errors or [] if error not in errors)
    starting_id = normalized.get("starting_location_id")
    starting_locations = []
    if isinstance(starting_id, str):
        location = next((item for item in locations if item["id"] == starting_id), None)
        if location:
            starting_locations.append({
                "location_id": starting_id, "name": location["name"],
                "evidence": [], "source_supported": True,
            })
    blueprint = {
        "version": 2,
        "locations": locations,
        "layout": layout,
        "relationships": relationships,
        "unassigned": [],
        "starting_locations": starting_locations,
        "inputs": normalized.get("_input_revisions") or {
            "normalized": {
                "status": "complete",
                "source_revision": normalized.get("source_revision"),
                "result_revision": _identifier(normalized),
            },
        },
        "provenance": provenance,
        "partial": bool(errors),
        "errors": errors,
    }
    blueprint["revision"] = _identifier(blueprint)
    return blueprint


def _conflicts(components: list[dict[str, Any]], model: OllamaTextAnalysis | None) -> tuple[list[dict[str, Any]], list[str]]:
    if len(components) < 2:
        return [], []
    if model is None:
        return [], ["Local text model is required to identify potential conflicts"]
    groups: list[list[dict[str, str]]] = []
    for component in components:
        item = {"id": component["id"], "kind": component["kind"], "description": component["description"]}
        if len(json.dumps([item], ensure_ascii=False)) > 2900:
            return [], ["An observation is too large for conflict analysis"]
        if not groups or len(json.dumps(groups[-1] + [item], ensure_ascii=False)) > 2900:
            groups.append([])
        groups[-1].append(item)
    if len(groups) * (len(groups) + 1) // 2 > 128:
        return [], ["Too many observation groups for bounded conflict analysis"]
    conflicts: dict[tuple[str, ...], dict[str, Any]] = {}
    errors = []
    for first, second in combinations_with_replacement(range(len(groups)), 2):
        inputs = groups[first] if first == second else groups[first] + groups[second]
        if len(inputs) < 2:
            continue
        allowed = {item["id"] for item in inputs}
        try:
            response = model.identify_conflicts(inputs)
            reported = response.output.get("conflicts")
            if not isinstance(reported, list) or len(reported) > 100:
                raise ValueError("Invalid conflict analysis response")
            for conflict in reported:
                if not isinstance(conflict, dict) or set(conflict) != {"observation_ids", "reason"}:
                    raise ValueError("Invalid potential conflict")
                ids = conflict["observation_ids"]
                reason = conflict["reason"]
                if (not isinstance(ids, list) or len(ids) < 2 or
                    any(not isinstance(item, str) or item not in allowed for item in ids) or
                    len(set(ids)) != len(ids) or not isinstance(reason, str) or
                    not reason.strip() or len(reason) > 2000):
                    raise ValueError("Potential conflict references invalid evidence")
                key = tuple(sorted(ids))
                conflicts[key] = {
                    "observation_ids": list(key), "reason": reason, "status": "potential",
                    "provider": response.provider, "model": response.model,
                }
        except (MapVisionError, ValueError) as error:
            errors.append(str(error) or "Conflict analysis failed")
    return list(conflicts.values()), errors


def assemble_scene_blueprint(
    stages: dict[str, Any],
    model: OllamaTextAnalysis | None,
    *,
    include_images: bool = True,
    previous_errors: list[str] | None = None,
) -> dict[str, Any]:
    normalized_stage = stages.get("narrative_relationships", {})
    normalized_result = normalized_stage.get("result") if isinstance(normalized_stage, dict) else None
    normalized = normalized_result.get("normalized") if isinstance(normalized_result, dict) else None
    if normalized_stage.get("status") == "complete" and isinstance(normalized, dict):
        normalized = dict(normalized)
        normalized["_input_revisions"] = {
            name: {
                "status": stages[name].get("status"),
                "source_revision": stages[name].get("source_revision"),
                "result_revision": _identifier(stages[name].get("result")),
            }
            for name in (
                "narrative_metadata", "narrative_locations", "narrative_entities",
                "narrative_location_evidence", "narrative_relationships",
            )
        }
        return assemble_normalized_overview(normalized, model, previous_errors=previous_errors)
    staged_text = stages.get("text_analysis", {}).get("result", {})
    normalized = staged_text.get("normalized") if isinstance(staged_text, dict) else None
    if isinstance(normalized, dict):
        normalized = dict(normalized)
        normalized["_input_revisions"] = {
            "text_analysis": {
                "status": stages.get("text_analysis", {}).get("status"),
                "source_revision": stages.get("text_analysis", {}).get("source_revision"),
                "result_revision": _identifier(stages.get("text_analysis", {}).get("result")),
            },
        }
        return assemble_normalized_overview(normalized, model, previous_errors=previous_errors)

    groups: dict[str, dict[str, Any]] = {}
    unassigned: list[dict[str, Any]] = []
    starting_locations: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()

    def add(observation: dict[str, Any], evidence: dict[str, Any]) -> None:
        name = " ".join(observation["location"].split())
        key = name.casefold()
        if observation["kind"].casefold() == "start_location" and evidence["stage"] == "text_analysis":
            if name:
                group = groups.setdefault(key, {
                    "id": _identifier(["location", key]), "name": name, "components": [], "conflicts": [],
                })
                candidate = starting_locations.setdefault(key, {
                    "location_id": group["id"], "name": name, "evidence": [], "source_supported": False,
                })
                candidate["evidence"].append(evidence)
                candidate["source_supported"] |= observation.get("certainty") == "source_supported"
            return
        identity = _identifier([key, observation, evidence])
        if identity in seen:
            return
        seen.add(identity)
        component = {
            "id": identity, "kind": observation["kind"], "description": observation["description"],
            "quantity": observation.get("quantity"), "placement": observation.get("placement"),
            "certainty": observation.get("certainty", "unknown"), "verification": "unverified",
            "evidence": [evidence],
        }
        if not name:
            unassigned.append(component)
            return
        group = groups.setdefault(key, {
            "id": _identifier(["location", key]), "name": name, "components": [], "conflicts": [],
        })
        if evidence["stage"] == "image_analysis" and component["certainty"] == "source_supported":
            normalized_description = " ".join(component["description"].casefold().split())
            for existing in group["components"]:
                if (
                    existing["certainty"] == "inferred"
                    and existing["kind"].casefold() == component["kind"].casefold()
                    and " ".join(existing["description"].casefold().split()) == normalized_description
                ):
                    if component["quantity"] is not None:
                        existing["quantity"] = component["quantity"]
                    if component["placement"] is not None:
                        existing["placement"] = component["placement"]
                    existing["certainty"] = "source_supported"
                    existing["evidence"].extend(component["evidence"])
                    return
        group["components"].append(component)

    text_result = stages["text_analysis"].get("result") or {}
    for chunk in text_result.get("chunks", []):
        for observation in chunk.get("observations", []):
            add(observation, {
                "stage": "text_analysis", "page": observation.get("source_page", chunk["page"]),
                "quote": observation["quote"], "provider": chunk["provider"], "model": chunk["model"],
            })
    image_result = (stages["image_analysis"].get("result") or []) if include_images else []
    for page in image_result:
        for observation in page.get("observations", []):
            add(observation, {
                "stage": "image_analysis", "page": page["page"],
                "provider": page["provider"], "model": page["model"],
            })
    if not groups and not unassigned:
        raise ValueError("No visual or textual observations are available for a blueprint")
    errors = []
    for group in groups.values():
        group["conflicts"], failures = _conflicts(group["components"], model)
        errors.extend(f"{group['name']}: {failure}" for failure in failures)
    locations = list(groups.values())
    layout, provenance, layout_errors = _generate_blueprint_layout(model, locations, [])
    errors.extend(layout_errors)
    if provenance:
        layout["provenance"] = provenance
    for error in previous_errors or []:
        if error not in errors:
            errors.append(error)
    inputs = {
        name: {
            "status": stages[name]["status"],
            "source_revision": stages[name].get("source_revision"),
            "result_revision": _identifier(stages[name].get("result")),
        }
        for name in ("extraction", "image_analysis", "text_analysis")
    }
    blueprint = {
        "version": 1, "locations": locations, "layout": layout, "unassigned": unassigned,
        "starting_locations": list(starting_locations.values()),
        "inputs": inputs,
        "partial": bool(errors) or any(
            entry["status"] not in ("complete", "not_applicable") for entry in inputs.values()
        ),
        "errors": errors,
    }
    blueprint["revision"] = _identifier(blueprint)
    return blueprint
