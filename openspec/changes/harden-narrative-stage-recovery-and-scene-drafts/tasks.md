# Tasks

## 1. Narrative contracts and recovery

- [x] 1.1 Extend narrative validation and persisted stage result contracts for optional warnings, source-grounded NPC interaction records, and unresolved entity-location state; verify with `python3 -m pytest -q tests/narrative_validation_test.py tests/creation_service_test.py`
- [x] 1.2 Make deterministic metadata the baseline and update local model prompts/normalization to omit unsupported null or evidence-free values while preserving retryable errors for malformed sourced claims; verify with `python3 -m pytest -q tests/quest_parser_test.py tests/narrative_validation_test.py tests/quest_map_ingestion_test.py`

## 2. Contextual entity and dialogue normalization

- [x] 2.1 Pass normalized location candidates into entity extraction and implement exact, alias, unique-context, and ambiguous-reference resolution while keeping relative placement separate; verify with `python3 -m pytest -q tests/narrative_pipeline_test.py tests/quest_map_ingestion_test.py`
- [x] 2.2 Preserve bounded NPC interaction triggers and dialogue through the manifest, persisted adventure response, and review payload without fabricating missing responses; verify with `python3 -m pytest -q tests/creation_service_test.py tests/journey_pipeline_ui_contract_test.py`

## 3. Deterministic scene draft recovery

- [x] 3.1 Implement a bounded deterministic room-grid baseline with connected walkable tiles, a valid entry anchor, and evidence-based component placement for missing dimensions; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`
- [x] 3.2 Add one bounded model repair attempt, deterministic fallback provenance, and scene-stage status/error persistence while retaining asset readiness and review gates; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py`

## 4. Integration and compatibility

- [x] 4.1 Expose warnings, unresolved references, interaction data, fallback provenance, and targeted scene retry state through the existing journey review API and Unity contract; verify with `python3 -m pytest -q tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py`
- [x] 4.2 Add regression coverage for the supplied single-room merchant example, legacy migration, malformed metadata, contextual linking, invalid scene repair, and incomplete-scene review; update journey-analysis documentation and run the focused integration suite with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py`
