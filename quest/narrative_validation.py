"""Validation for narrow, source-grounded narrative analysis results."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


_MAX_ITEMS = 100
_MAX_TEXT = 2000
_MAX_WARNINGS = 20
_MAX_INTERACTIONS = 20
_METADATA_KINDS = frozenset({
    "title", "description", "required_level", "party_size",
    "main_quest", "side_quest",
})
_RELATIONSHIP_KINDS = frozenset({"connected", "leads_to", "contains", "adjacent"})
_INTERACTION_TRIGGERS = frozenset({"interaction", "question", "greeting", "combat", "other"})


def _text(value: Any, field: str, *, required: bool = True) -> str:
    if not isinstance(value, str) or len(value) > _MAX_TEXT:
        raise ValueError(f"{field} must be bounded text")
    if required and not value.strip():
        raise ValueError(f"{field} must not be empty")
    return value


def _page(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("source_page must be a non-negative integer")
    return value


def _evidence(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"quote", "source_page"}:
        raise ValueError("Evidence must contain only quote and source_page")
    return {"quote": _text(value["quote"], "quote"), "source_page": _page(value["source_page"])}


def _items(result: Any, key: str) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(result, dict) or set(result) - {key, "warnings"}:
        raise ValueError(f"Narrative result must contain only {key} and optional warnings")
    values = result[key]
    if not isinstance(values, list) or len(values) > _MAX_ITEMS:
        raise ValueError(f"{key} must be a bounded list")
    if not all(isinstance(item, dict) for item in values):
        raise ValueError(f"{key} entries must be objects")
    warnings = result.get("warnings", [])
    if (
        not isinstance(warnings, list)
        or len(warnings) > _MAX_WARNINGS
        or any(not isinstance(warning, str) or not warning.strip() or len(warning) > 500 for warning in warnings)
    ):
        raise ValueError("Narrative warnings must be bounded nonempty text")
    return values, warnings


def _metadata(result: Any) -> dict[str, Any]:
    output = []
    items, warnings = _items(result, "items")
    for item in items:
        if set(item) != {"kind", "value", "evidence"}:
            raise ValueError("Invalid metadata item")
        kind = _text(item["kind"], "kind")
        if kind not in _METADATA_KINDS:
            raise ValueError("Unsupported metadata kind")
        value = item["value"]
        if kind in {"required_level", "party_size"}:
            if type(value) is not int and not (
                isinstance(value, list)
                and len(value) == 2
                and all(type(entry) is int and entry > 0 for entry in value)
                and value[0] <= value[1]
            ):
                raise ValueError("Level and party-size metadata must be positive integers or ranges")
        else:
            value = _text(value, "value")
        output.append({"kind": kind, "value": value, "evidence": _evidence(item["evidence"])})
    return {"items": output, "warnings": warnings}


def _locations(result: Any) -> dict[str, Any]:
    output = []
    items, warnings = _items(result, "locations")
    for item in items:
        if set(item) != {"name", "aliases", "evidence"}:
            raise ValueError("Invalid location item")
        aliases = item["aliases"]
        if not isinstance(aliases, list) or len(aliases) > 20:
            raise ValueError("Location aliases must be a bounded list")
        normalized_aliases = [_text(alias, "alias") for alias in aliases]
        output.append({
            "name": _text(item["name"], "name"),
            "aliases": normalized_aliases,
            "evidence": _evidence(item["evidence"]),
        })
    return {"locations": output, "warnings": warnings}


def _interactions(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > _MAX_INTERACTIONS:
        raise ValueError("Entity interactions must be a bounded list")
    output = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"trigger", "response", "evidence"}:
            raise ValueError("Invalid entity interaction")
        trigger = _text(item["trigger"], "interaction trigger")
        if trigger not in _INTERACTION_TRIGGERS:
            raise ValueError("Unsupported interaction trigger")
        output.append({
            "trigger": trigger,
            "response": _text(item["response"], "interaction response"),
            "evidence": _evidence(item["evidence"]),
        })
    return output


def _entities(result: Any) -> dict[str, Any]:
    output = []
    items, warnings = _items(result, "entities")
    for item in items:
        if set(item) - {"name", "kind", "location", "role", "evidence", "placement", "interactions"}:
            raise ValueError("Invalid entity item")
        output.append({
            "name": _text(item["name"], "name"),
            "kind": _text(item["kind"], "kind"),
            "location": _text(item.get("location", ""), "location", required=False),
            "role": _text(item.get("role", ""), "role", required=False),
            "evidence": _evidence(item["evidence"]),
            "placement": (
                _text(item["placement"], "placement")
                if item.get("placement") is not None else None
            ),
            "interactions": _interactions(item.get("interactions", [])),
        })
    return {"entities": output, "warnings": warnings}


def _location_evidence(result: Any) -> dict[str, Any]:
    output = []
    items, warnings = _items(result, "observations")
    for item in items:
        required = {"location", "kind", "description", "evidence"}
        if set(item) - required - {"quantity", "placement"} or not required <= set(item):
            raise ValueError("Invalid location observation")
        quantity = item.get("quantity")
        if quantity is not None and (type(quantity) is not int or not 1 <= quantity <= 10000):
            raise ValueError("Observation quantity must be between 1 and 10000")
        placement = item.get("placement")
        if placement is not None:
            placement = _text(placement, "placement")
        output.append({
            "location": _text(item["location"], "location"),
            "kind": _text(item["kind"], "kind"),
            "description": _text(item["description"], "description"),
            "quantity": quantity,
            "placement": placement,
            "evidence": _evidence(item["evidence"]),
        })
    return {"observations": output, "warnings": warnings}


def _relationships(result: Any) -> dict[str, Any]:
    if (
        not isinstance(result, dict)
        or set(result) - {"relationships", "starting_location", "warnings"}
        or "relationships" not in result
        or "starting_location" not in result
    ):
        raise ValueError("Invalid relationship result")
    relationships = []
    items, warnings = _items(
        {"relationships": result["relationships"], "warnings": result.get("warnings", [])},
        "relationships",
    )
    for item in items:
        if set(item) != {"from_location", "to_location", "kind", "evidence"}:
            raise ValueError("Invalid relationship item")
        kind = _text(item["kind"], "kind")
        if kind not in _RELATIONSHIP_KINDS:
            raise ValueError("Unsupported relationship kind")
        relationships.append({
            "from_location": _text(item["from_location"], "from_location"),
            "to_location": _text(item["to_location"], "to_location"),
            "kind": kind,
            "evidence": _evidence(item["evidence"]),
        })
    start = result["starting_location"]
    if start is not None:
        if not isinstance(start, dict) or set(start) != {"location", "evidence"}:
            raise ValueError("Invalid starting location")
        start = {
            "location": _text(start["location"], "location"),
            "evidence": _evidence(start["evidence"]),
        }
    return {"relationships": relationships, "starting_location": start, "warnings": warnings}


def validate_narrative_stage_result(stage_name: str, result: Any) -> dict[str, Any]:
    """Validate and normalize one narrow narrative stage result."""
    validators = {
        "narrative_metadata": _metadata,
        "narrative_locations": _locations,
        "narrative_entities": _entities,
        "narrative_location_evidence": _location_evidence,
        "narrative_relationships": _relationships,
    }
    try:
        validator = validators[stage_name]
    except KeyError as error:
        raise ValueError(f"Unknown narrative stage: {stage_name}") from error
    return deepcopy(validator(result))
