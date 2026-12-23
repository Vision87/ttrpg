"""Local model analysis of document text with page-referenced evidence."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import replace
from typing import Any

from quest.map_vision import MapVisionError, MapVisionResult, OllamaMapVision
from quest.narrative_validation import validate_narrative_stage_result
from quest.observation_validation import validate_observation


CHUNK_SIZE = 6000
CHUNK_OVERLAP = 300
DEFAULT_BLUEPRINT_LAYOUT_MODEL = "qwen3:14b"
MAX_REJECTED_OBSERVATION_BYTES = 16384


def validate_text_observation(
    observation: Any, passage: str, page_ranges: list[tuple[int, int, int]], start: int,
    *, exact: bool = False,
) -> dict[str, Any]:
    validate_observation(observation, text=True)
    quote = observation["quote"]
    if not quote.strip():
        raise ValueError("Text observation quote must occur in the passage")
    if exact:
        position = passage.find(quote)
        if position < 0:
            raise ValueError("Text observation quote must occur exactly in the passage")
        matched = quote
    else:
        words = quote.split()
        match = re.search(r"\s+".join(re.escape(word) for word in words), passage, re.IGNORECASE)
        if match is None:
            raise ValueError("Text observation quote must occur in the passage")
        position = match.start()
        matched = match.group()
    source_offset = start + position
    page = next((number for begin, end, number in page_ranges if begin <= source_offset < end), None)
    if page is None:
        raise ValueError("Text observation quote has no source page")
    return {**observation, "quote": matched, "source_page": page}


class OllamaTextAnalysis(OllamaMapVision):
    def __init__(
        self,
        endpoint: str,
        model: str,
        *,
        blueprint_layout_model: str = DEFAULT_BLUEPRINT_LAYOUT_MODEL,
        local_only_acknowledged: bool = False,
        timeout_seconds: float = 600.0,
    ) -> None:
        super().__init__(
            endpoint, model, local_only_acknowledged=local_only_acknowledged,
            timeout_seconds=timeout_seconds,
        )
        if not isinstance(blueprint_layout_model, str) or not blueprint_layout_model.strip():
            raise ValueError("Blueprint layout model must not be empty")
        self.blueprint_layout_model = blueprint_layout_model.strip()

    def _narrative_stage(
        self, stage_name: str, instruction: str, payload: str,
    ) -> MapVisionResult:
        if not payload or len(payload) > CHUNK_SIZE:
            raise ValueError(f"{stage_name} input exceeds the bounded text limit")
        response = self._generate({
            "model": self.model,
            "prompt": (
                f"{instruction}\n"
                "Every source-backed item must include evidence with an exact quote "
                "and zero-based source_page. Do not infer unsupported facts. Return "
                "JSON only.\n\n"
                f"Source passage:\n{payload}"
            ),
            "format": "json",
            "stream": True,
            "think": False,
            "options": {"num_ctx": 8192},
        })
        if stage_name == "narrative_metadata":
            response = replace(response, output=self._clean_metadata_output(response.output))
        elif stage_name == "narrative_entities":
            response = replace(response, output=self._clean_entities_output(response.output))
        elif stage_name == "narrative_location_evidence":
            response = replace(
                response, output=self._clean_location_evidence_output(response.output),
            )
        try:
            validate_narrative_stage_result(stage_name, response.output)
        except ValueError as error:
            raise ValueError(f"{stage_name} returned invalid output: {error}") from error
        return response

    @staticmethod
    def _clean_metadata_output(output: Any) -> dict[str, Any]:
        if not isinstance(output, dict) or not isinstance(output.get("items"), list):
            return output
        items = []
        warnings = list(output.get("warnings", [])) if isinstance(output.get("warnings", []), list) else []
        for item in output["items"]:
            if (
                isinstance(item, dict)
                and item.get("value") in (None, "", [])
                and item.get("evidence") in (None, {})
            ):
                warnings.append(f"Omitted unsupported metadata item: {item.get('kind', 'unknown')}")
                continue
            items.append(item)
        result = {"items": items}
        if warnings:
            result["warnings"] = warnings
        return result

    @staticmethod
    def _clean_location_evidence_output(output: Any) -> dict[str, Any]:
        if not isinstance(output, dict) or not isinstance(output.get("observations"), list):
            return output
        observations = []
        warnings = list(output.get("warnings", [])) if isinstance(output.get("warnings", []), list) else []
        for item in output["observations"]:
            evidence = item.get("evidence") if isinstance(item, dict) else None
            quote = evidence.get("quote") if isinstance(evidence, dict) else None
            if not isinstance(quote, str) or not quote.strip() or len(quote) > 2000:
                warnings.append(
                    "Omitted environmental observation with invalid or unbounded evidence quote"
                )
                continue
            observations.append(item)
        result = {"observations": observations}
        if warnings:
            result["warnings"] = warnings[:20]
        return result

    @staticmethod
    def _clean_entities_output(output: Any) -> dict[str, Any]:
        """Discard malformed optional model fields without relaxing the schema."""
        if not isinstance(output, dict) or not isinstance(output.get("entities"), list):
            return output
        entities = []
        warnings = list(output.get("warnings", [])) if isinstance(output.get("warnings", []), list) else []
        for item in output["entities"]:
            if not isinstance(item, dict):
                entities.append(item)
                continue
            cleaned = dict(item)
            for field in ("location", "role"):
                value = cleaned.get(field)
                if not isinstance(value, str) or len(value) > 2000:
                    cleaned.pop(field, None)
                    warnings.append(f"Omitted entity with invalid or unbounded {field}")
            entities.append(cleaned)
        result = {"entities": entities}
        if warnings:
            result["warnings"] = warnings[:20]
        return result

    def analyze_metadata(self, passage: str) -> MapVisionResult:
        return self._narrative_stage(
            "narrative_metadata",
            (
                "Extract only adventure title, description, required level, party size, "
                "main quests, and side quests. Return {\"items\":[{\"kind\":"
                "\"title|description|required_level|party_size|main_quest|side_quest\","
                "\"value\":string or positive integer or [min,max],\"evidence\":"
                "{\"quote\":string,\"source_page\":integer}}]}. If a supported "
                "value is not explicitly present, omit it. Never use a room, NPC, "
                "or location name as an adventure title and never emit null or empty "
                "placeholder values."
            ),
            passage,
        )

    def analyze_locations(self, passage: str) -> MapVisionResult:
        return self._narrative_stage(
            "narrative_locations",
            (
                "Extract only named adventure locations and their explicitly stated "
                "aliases. Return {\"locations\":[{\"name\":string,\"aliases\":"
                "[string],\"evidence\":{\"quote\":string,\"source_page\":integer}}]}."
            ),
            passage,
        )

    def analyze_entities(
        self, passage: str, *, locations: list[dict[str, Any]] | None = None,
    ) -> MapVisionResult:
        candidate_text = ""
        if locations:
            candidate_text = (
                "Known location names and aliases; use one of these for location "
                "when supported, otherwise leave location empty and preserve relative "
                "placement separately:\n"
                f"{json.dumps(locations, ensure_ascii=False)}\n\n"
            )
        return self._narrative_stage(
            "narrative_entities",
            (
                "Extract only named NPCs, creatures, or encounter entities. Return "
                "{\"entities\":[{\"name\":string,\"kind\":string,\"location\":string,"
                "\"role\":string,\"placement\":string or null,\"interactions\":[{"
                "\"trigger\":\"interaction|question|greeting|combat|other\","
                "\"response\":string,\"evidence\":{\"quote\":string,\"source_page\":integer}}],"
                "\"evidence\":{\"quote\":string,\"source_page\":integer}]}."
                f" {candidate_text}"
            ),
            passage,
        )

    def analyze_location_evidence(self, passage: str) -> MapVisionResult:
        return self._narrative_stage(
            "narrative_location_evidence",
            (
                "Extract only environmental, spatial, tactical, furniture, equipment, "
                "hazard, and atmosphere details tied to a named location. Return "
                "{\"observations\":[{\"location\":string,\"kind\":string,"
                "\"description\":string,\"quantity\":positive integer or null,"
                "\"placement\":string or null,\"evidence\":{\"quote\":string,"
                "\"source_page\":integer}}]}. Evidence quote must be one bounded "
                "plain string copied from the passage, never null, an array, or an object."
            ),
            passage,
        )

    def analyze_relationships(self, normalized_locations: list[dict[str, Any]]) -> MapVisionResult:
        payload = json.dumps(normalized_locations, ensure_ascii=False)
        if not payload or len(payload) > CHUNK_SIZE:
            raise ValueError("narrative_relationships input exceeds the bounded text limit")
        response = self._generate({
            "model": self.model,
            "prompt": (
                "Using only these normalized locations and their evidence, extract "
                "explicit relationships and an explicitly supported starting location. "
                "Return {\"relationships\":[{\"from_location\":string,"
                "\"to_location\":string,\"kind\":\"connected|leads_to|contains|adjacent\","
                "\"evidence\":{\"quote\":string,\"source_page\":integer}}],"
                "\"starting_location\":{\"location\":string,\"evidence\":"
                "{\"quote\":string,\"source_page\":integer}} or null}. Return JSON only.\n\n"
                f"Normalized locations:\n{payload}"
            ),
            "format": "json",
            "stream": True,
            "think": False,
            "options": {"num_ctx": 8192},
        })
        try:
            validate_narrative_stage_result("narrative_relationships", response.output)
        except ValueError as error:
            raise ValueError(f"narrative_relationships returned invalid output: {error}") from error
        return response

    def analyze_text(self, text: str) -> MapVisionResult:
        if not isinstance(text, str) or not text or len(text) > CHUNK_SIZE:
            raise ValueError("Text analysis requires a nonempty bounded chunk")
        return self._generate({
            "model": self.blueprint_layout_model,
            "prompt": (
                "Extract adventure metadata, objectives, NPCs, locations, layout, "
                "environment, furniture, weapons, armor and creatures supported by "
                "the passage. If it explicitly identifies the adventure's starting "
                "location, emit kind start_location with that location's name, "
                "certainty source_supported and an exact supporting quote. "
                "Do not infer a starting location. Do not invent details. Return JSON with an observations "
                'array of objects {"kind":"category","description":"detail",'
                '"location":"location name or empty string","quote":"exact supporting '
                'quote from the passage","quantity":number or null,"placement":'
                '"known placement or null","certainty":"source_supported, inferred, '
                'or unknown"}. Return an empty array if none.\n\n'
                f"Passage:\n{text}"
            ),
            "format": "json",
            "stream": True,
            "think": False,
            "options": {"num_ctx": 8192},
        })

    def identify_conflicts(self, observations: list[dict[str, str]]) -> MapVisionResult:
        import json

        payload = json.dumps(observations, ensure_ascii=False)
        if len(payload) > CHUNK_SIZE:
            raise ValueError("Conflict analysis input exceeds the size limit")
        return self._generate({
            "model": self.blueprint_layout_model,
            "prompt": (
                "Identify potential factual contradictions among these observations "
                "about the same location. Different objects or additional details are "
                "not necessarily contradictions. Do not invent evidence. Return JSON "
                '{"conflicts":[{"observation_ids":["id1","id2"],"reason":"short explanation"}]}. '
                "Use only supplied IDs, and return an empty array if none.\n\n"
                f"Observations:\n{payload}"
            ),
            "format": "json",
            "stream": True,
            "think": False,
            "options": {"num_ctx": 8192},
        })

    def generate_scene_layout(self, location: dict[str, Any]) -> MapVisionResult:
        import json

        payload = json.dumps({
            "location": location.get("name"),
            "adventure_layout": location.get("adventure_layout"),
            "previous_scene_error": location.get("_scene_repair"),
            "components": [
                {
                    "id": component["id"], "kind": component["kind"],
                    "description": component["description"], "evidence": component["evidence"],
                }
                for component in location.get("components", [])
            ],
        }, ensure_ascii=False)
        if len(payload) > CHUNK_SIZE:
            raise ValueError("Scene layout evidence exceeds the size limit")
        return self._generate({
            "model": self.model,
            "prompt": (
                "Propose a conservative tactical floor grid supported by the location "
                "evidence and the supplied 2D adventure-space overview. Geometry is an "
                "inferred draft requiring user review. Do not "
                "invent extra rooms or locations. Return JSON with exactly "
                '{"width":integer,"height":integer,"cells":[{"x":integer,"y":integer,'
                '"kind":"floor|wall|door|water|obstacle|void"}],"entry_anchor":'
                '{"x":integer,"y":integer},"placements":[{"component_id":"exact supplied ID",'
                '"x":integer,"y":integer}]}. Include every grid cell exactly once and '
                "place every listed visual component exactly once. Make the walkable "
                "floor/door tiles connected to the entry anchor. Use a compact grid sized "
                "to the room and components, typically 6 to 12 cells per side (between 3 "
                "and 32 cells wide and tall). Do not return code, explanations, asset data, or "
                "IDs not supplied below. If previous_scene_error is present, repair only "
                "that validation issue and return the complete layout again.\n\n"
                f"Location evidence:\n{payload}"
            ),
            "format": "json",
            "stream": True,
            "think": False,
            "options": {"num_ctx": 8192},
        })

    def generate_blueprint_layout(
        self, locations: list[dict[str, Any]], relationships: list[dict[str, Any]] | None = None,
    ) -> MapVisionResult:
        import json

        payload = json.dumps({
            "locations": [
            {
                "id": location["id"],
                "name": location["name"],
                "observations": [
                    {
                        "kind": component["kind"],
                        "description": component["description"],
                        "placement": component.get("placement"),
                        "certainty": component.get("certainty", "unknown"),
                        "evidence": component["evidence"],
                    }
                    for component in location.get("components", [])
                ],
            }
            for location in locations
            ],
            "relationships": relationships or [],
        }, ensure_ascii=False)
        if len(payload) > CHUNK_SIZE:
            raise ValueError("Adventure blueprint evidence exceeds the size limit")
        return self._generate({
            "model": self.blueprint_layout_model,
            "prompt": (
                "Create an augmented 2D overview of the described adventure spaces, "
                "following these source-grounded map rules: this is not a playable "
                "tactical map. Review all supplied spaces and their evidence together. "
                "Use exactly one square for each supplied space; never invent or omit "
                "a space. Do not depict or place houses, furniture, creatures, weapons, "
                "or other assets. Connect spaces only when source evidence supports "
                "a relationship between them; proximity in the display is not evidence "
                "of a connection. When relationships are unknown, use a compact display "
                "arrangement and leave connections empty. Coordinates and connections "
                "are proposals and will be labeled inferred. Return "
                "JSON with exactly {\"width\":integer,\"height\":integer,\"spaces\":"
                "[{\"location_id\":\"exact supplied ID\",\"x\":integer,\"y\":integer}],"
                "\"connections\":[{\"from_location_id\":\"exact ID\","
                "\"to_location_id\":\"exact ID\"}]}. Include every supplied location "
                "exactly once, no overlapping squares, grid dimensions no larger than "
                "8 by 8, and only supplied IDs. Return no objects, asset data, or code.\n\n"
                f"Source-grounded spaces:\n{payload}"
            ),
            "format": "json",
            "stream": True,
            "think": False,
            "options": {"num_ctx": 8192},
        })


def analyze_pdf_text(pages: list[dict[str, Any]], model: OllamaTextAnalysis) -> list[dict[str, Any]]:
    parts = []
    page_ranges = []
    offset = 0
    for page in pages:
        text = page["text"]
        if not text:
            continue
        if parts:
            parts.append("\n\n")
            offset += 2
        page_ranges.append((offset, offset + len(text), page["page"]))
        parts.append(text)
        offset += len(text)
    document = "".join(parts)
    chunks = []
    start = 0
    while start < len(document):
        passage = document[start:start + CHUNK_SIZE]
        page = next(number for begin, end, number in page_ranges if end > start)
        record: dict[str, Any] = {"page": page, "start": start, "end": start + len(passage)}
        try:
            response = model.analyze_text(passage)
            observations = response.output.get("observations")
            if not isinstance(observations, list) or len(observations) > 100:
                raise ValueError("Invalid text observation response")
            accepted = []
            rejected = []
            for observation in observations:
                try:
                    accepted.append(validate_text_observation(observation, passage, page_ranges, start))
                except ValueError as error:
                    encoded = json.dumps(observation, ensure_ascii=False)
                    raw = observation if len(encoded.encode("utf-8")) <= MAX_REJECTED_OBSERVATION_BYTES else None
                    rejected.append({
                        "id": uuid.uuid4().hex, "observation": raw,
                        "observation_display": encoded if raw is not None else "Observation exceeds review size limit",
                        "reason": str(error) if raw is not None else "Observation exceeds review size limit",
                        "status": "pending",
                    })
            warning = f"{len(rejected)} observation(s) had invalid or unsupported source evidence" if rejected else ""
            record.update(observations=accepted, provider=response.provider, model=response.model,
                          error=warning, rejected_observations=rejected, passage=passage,
                          page_ranges=[{"start": begin, "end": end, "page": number}
                                       for begin, end, number in page_ranges if end > start and begin < start + len(passage)])
        except (MapVisionError, ValueError) as error:
            record["error"] = str(error) or "Text analysis failed"
            if start + len(passage) < len(document):
                record["error"] += "; remaining document text was not analyzed"
            chunks.append(record)
            break
        chunks.append(record)
        if start + len(passage) == len(document):
            break
        start += CHUNK_SIZE - CHUNK_OVERLAP
    return chunks
