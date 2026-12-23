"""Normalize narrow narrative-analysis results for downstream generation."""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from typing import Any

from quest.map_vision import MapVisionResult
from quest.narrative_validation import validate_narrative_stage_result


_CHUNK_SIZE = 6000
_CHUNK_OVERLAP = 300
_STAGES = (
    "narrative_metadata",
    "narrative_locations",
    "narrative_entities",
    "narrative_location_evidence",
)
_PASS_METHODS = {
    "narrative_metadata": "analyze_metadata",
    "narrative_locations": "analyze_locations",
    "narrative_entities": "analyze_entities",
    "narrative_location_evidence": "analyze_location_evidence",
}
_METADATA_MARKER = re.compile(
    r"^\s*(?:#\s*quest\s*:|(?:quest\s+)?title\s*:|"
    r"(?:synopsis|summary|premise|description)\s*:|"
    r"(?:required\s+)?level\s*:|party\s+size\s*:|"
    r"(?:main|side)\s+(?:quest|objective)s?\s*:)",
    re.IGNORECASE,
)
_GENERIC_LOCATION_REFERENCES = frozenset({
    "area", "chamber", "hall", "room", "space",
})
_CONTEXT_STOPWORDS = frozenset({
    "a", "an", "and", "are", "at", "from", "in", "is", "of", "on",
    "the", "there", "this", "to", "with",
})


def _stable_id(kind: str, *values: str) -> str:
    payload = json.dumps([kind, *values], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _result(stage_name: str, value: Any) -> dict[str, Any]:
    if isinstance(value, dict) and "result" in value:
        value = value["result"]
    return validate_narrative_stage_result(stage_name, value)


def _has_explicit_metadata(pages: list[dict[str, Any]]) -> bool:
    return any(
        _METADATA_MARKER.search(line)
        for page in pages
        if isinstance(page, dict) and isinstance(page.get("text"), str)
        for line in page["text"].splitlines()
    )


def analyze_narrative_stage(
    pages: list[dict[str, Any]], model: Any, stage_name: str,
    *, location_candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one narrow extraction pass over bounded, page-labelled passages."""
    if stage_name == "narrative_metadata" and not _has_explicit_metadata(pages):
        return {
            "result": {"items": [], "warnings": []},
            "provider": "deterministic",
            "model": None,
        }
    try:
        method = getattr(model, _PASS_METHODS[stage_name])
    except (KeyError, AttributeError) as error:
        raise ValueError(f"Local model does not support {stage_name}") from error
    result_key = {
        "narrative_metadata": "items",
        "narrative_locations": "locations",
        "narrative_entities": "entities",
        "narrative_location_evidence": "observations",
    }[stage_name]
    values = []
    providers = set()
    models = set()
    for page in pages:
        text = page.get("text", "")
        if not isinstance(text, str) or not text:
            continue
        start = 0
        while start < len(text):
            passage = text[start:start + _CHUNK_SIZE]
            source_passage = f"Source page {page['page']}:\n{passage}"
            if stage_name == "narrative_entities" and location_candidates:
                try:
                    response = method(source_passage, locations=location_candidates)
                except TypeError as error:
                    if "locations" not in str(error):
                        raise
                    response = method(source_passage)
            else:
                response = method(source_passage)
            validated = validate_narrative_stage_result(stage_name, response.output)
            values.extend(validated[result_key])
            providers.add(response.provider)
            models.add(response.model)
            if start + len(passage) == len(text):
                break
            start += _CHUNK_SIZE - _CHUNK_OVERLAP
    return {
        "result": {result_key: values},
        "provider": next(iter(providers)) if len(providers) == 1 else "multiple",
        "model": next(iter(models)) if len(models) == 1 else "multiple",
    }


def merge_narrative_results(results: dict[str, Any]) -> dict[str, Any]:
    """Merge validated extraction passes into stable location/entity records."""
    for stage_name in _STAGES:
        if stage_name not in results:
            raise ValueError(f"Missing narrative stage result: {stage_name}")

    metadata = _result("narrative_metadata", results["narrative_metadata"])["items"]
    location_result = _result("narrative_locations", results["narrative_locations"])
    entity_result = _result("narrative_entities", results["narrative_entities"])
    evidence_result = _result(
        "narrative_location_evidence", results["narrative_location_evidence"]
    )

    locations: dict[str, dict[str, Any]] = {}
    aliases: dict[str, str] = {}
    for item in location_result["locations"]:
        key = _normalize(item["name"])
        if not key:
            continue
        linked_keys = [
            candidate for candidate, location in locations.items()
            if key == candidate
            or key in {_normalize(alias) for alias in location["aliases"]}
            or any(
                aliases.get(_normalize(alias), _normalize(alias)) == candidate
                for alias in item["aliases"]
            )
        ]
        canonical_key = linked_keys[0] if linked_keys else key
        location = locations.setdefault(canonical_key, {
            "id": _stable_id("location", canonical_key),
            "name": item["name"],
            "aliases": [],
            "evidence": [],
            "entities": [],
            "observations": [],
        })
        if canonical_key != key:
            aliases[key] = canonical_key
        elif key in aliases:
            canonical_key = aliases[key]
            location = locations[canonical_key]
        for alias in item["aliases"]:
            alias_key = _normalize(alias)
            if alias_key and alias_key != canonical_key and alias not in location["aliases"]:
                location["aliases"].append(alias)
                aliases[alias_key] = canonical_key
        location["evidence"].append(deepcopy(item["evidence"]))

    def location_key(name: str) -> str:
        key = _normalize(name)
        if key in locations:
            return key
        if key in aliases:
            return aliases[key]
        unprefixed = re.sub(r"^(?:the|a|an)\s+", "", key)
        if unprefixed in locations:
            return unprefixed
        if unprefixed in aliases:
            return aliases[unprefixed]
        return key

    def resolve_observation_location(
        item: dict[str, Any], context: list[tuple[set[str], str]],
    ) -> str | None:
        key = location_key(item["location"])
        if key in locations:
            return key
        evidence = _normalize(item["evidence"]["quote"])
        matches = [
            candidate for candidate, location in locations.items()
            if candidate in evidence
            or any(_normalize(alias) in evidence for alias in location["aliases"])
        ]
        if len(matches) == 1:
            return matches[0]
        observation_tokens = {
            token for token in re.findall(r"[a-z0-9]+", evidence)
            if token not in _CONTEXT_STOPWORDS
        }
        scored = []
        for candidate, location in locations.items():
            location_tokens = set()
            for evidence_item in location["evidence"]:
                location_tokens.update(
                    token for token in re.findall(
                        r"[a-z0-9]+", _normalize(evidence_item["quote"]),
                    )
                    if token not in _CONTEXT_STOPWORDS
                )
            overlap = len(observation_tokens & location_tokens)
            if overlap:
                scored.append((overlap, candidate))
        if scored:
            best_score = max(score for score, _ in scored)
            best = [candidate for score, candidate in scored if score == best_score]
            if len(best) == 1:
                return best[0]
        reference = re.sub(
            r"^(?:the|a|an)\s+", "", _normalize(item["location"]),
        )
        room_candidates = [
            candidate for candidate, location in locations.items()
            if candidate in _GENERIC_LOCATION_REFERENCES
            or any(
                re.sub(r"^(?:the|a|an)\s+", "", _normalize(alias)).endswith(
                    tuple(_GENERIC_LOCATION_REFERENCES)
                )
                for alias in [location["name"], *location["aliases"]]
            )
        ]
        if reference in _GENERIC_LOCATION_REFERENCES and len(room_candidates) == 1:
            return room_candidates[0]
        reference_tokens = {
            token for token in re.findall(r"[a-z0-9]+", reference)
            if token not in _CONTEXT_STOPWORDS
        }
        contextual_matches = [
            location_key for terms, location_key in context
            if reference_tokens & terms
        ]
        if len(set(contextual_matches)) == 1:
            return contextual_matches[0]
        return None

    entities: dict[str, dict[str, Any]] = {}

    def resolve_entity_location(
        item: dict[str, Any],
    ) -> tuple[str, str, str | None]:
        reference = _normalize(item["location"])
        if reference in locations:
            return reference, "exact", None
        if reference in aliases:
            return aliases[reference], "alias", None
        evidence = _normalize(item["evidence"]["quote"])
        matches = [
            key for key, location in locations.items()
            if _normalize(location["name"]) in evidence
            or any(_normalize(alias) in evidence for alias in location["aliases"])
        ]
        if len(matches) == 1:
            return matches[0], "evidence", None
        if not reference and len(locations) == 1:
            return next(iter(locations)), "unique_context", None
        if len(locations) == 1:
            return next(iter(locations)), "unique_context", reference or None
        return "", "unresolved", reference or None

    for item in entity_result["entities"]:
        resolved_key, resolution, unresolved_reference = resolve_entity_location(item)
        placement = item.get("placement")
        if placement is None and unresolved_reference:
            placement = item["location"]
        key = (
            _normalize(item["kind"]),
            _normalize(item["name"]),
            resolved_key,
        )
        entity_id = _stable_id("entity", *key)
        entity = entities.setdefault(entity_id, {
            "id": entity_id,
            "name": item["name"],
            "kind": item["kind"],
            "location_id": locations.get(resolved_key, {}).get("id"),
            "role": item["role"],
            "placement": placement,
            "location_resolution": resolution,
            "unresolved_location": unresolved_reference,
            "interactions": deepcopy(item.get("interactions", [])),
            "evidence": [],
        })
        entity["evidence"].append(deepcopy(item["evidence"]))
        if entity["location_id"] is not None:
            locations[resolved_key]["entities"].append(entity_id)

    unresolved_observations = list(evidence_result["observations"])
    resolved_context: list[tuple[set[str], str]] = []
    while unresolved_observations:
        progress = False
        remaining = []
        for item in unresolved_observations:
            key = resolve_observation_location(item, resolved_context)
            location = locations.get(key)
            if location is None:
                remaining.append(item)
                continue
            observation = deepcopy(item)
            observation["location_id"] = location["id"]
            observation.pop("location", None)
            location["observations"].append(observation)
            terms = {
                token for token in re.findall(
                    r"[a-z0-9]+",
                    _normalize(" ".join([
                        item["location"], item["description"],
                        item["evidence"]["quote"], item.get("placement") or "",
                    ])),
                )
                if token not in _CONTEXT_STOPWORDS
            }
            resolved_context.append((terms, key))
            progress = True
        if not progress:
            item = remaining[0]
            key = None
            location = None
            break
        unresolved_observations = remaining
    if unresolved_observations:
        item = unresolved_observations[0]
        raise ValueError(f"Location evidence references unknown location: {item['location']}")

    return {
        "version": 1,
        "metadata": deepcopy(metadata),
        "locations": list(locations.values()),
        "entities": list(entities.values()),
        "relationships": [],
        "starting_location_id": None,
    }


def resolve_narrative_relationships(
    normalized: dict[str, Any],
    model: Any,
) -> dict[str, Any]:
    """Resolve explicit location relationships using normalized location IDs."""
    if model is None or not callable(getattr(model, "analyze_relationships", None)):
        raise ValueError("A local text model is required for narrative relationships")
    locations = [
        {
            "id": location["id"],
            "name": location["name"],
            "aliases": location["aliases"],
            "evidence": location["evidence"],
        }
        for location in normalized.get("locations", [])
    ]
    response: MapVisionResult = model.analyze_relationships(locations)
    result = validate_narrative_stage_result("narrative_relationships", response.output)
    by_name = {}
    for location in locations:
        by_name[_normalize(location["name"])] = location["id"]
        by_name.update({_normalize(alias): location["id"] for alias in location["aliases"]})

    def relationship_location_id(reference: str) -> str | None:
        key = _normalize(reference)
        location_id = by_name.get(key)
        if location_id is not None:
            return location_id
        unprefixed = re.sub(r"^(?:the|a|an)\s+", "", key)
        location_id = by_name.get(unprefixed)
        if location_id is not None:
            return location_id
        if len(locations) == 1 and unprefixed in _GENERIC_LOCATION_REFERENCES:
            return locations[0]["id"]
        return None

    relationships = []
    for item in result["relationships"]:
        source_id = relationship_location_id(item["from_location"])
        destination_id = relationship_location_id(item["to_location"])
        if source_id is None or destination_id is None:
            raise ValueError("Narrative relationship references an unknown location")
        relationships.append({
            "from_location_id": source_id,
            "to_location_id": destination_id,
            "kind": item["kind"],
            "evidence": item["evidence"],
        })
    starting = result["starting_location"]
    start_id = None
    if starting is not None:
        start_id = relationship_location_id(starting["location"])
        if start_id is None:
            raise ValueError("Starting location references an unknown location")
    output = deepcopy(normalized)
    output["relationships"] = relationships
    output["starting_location_id"] = start_id
    return output
