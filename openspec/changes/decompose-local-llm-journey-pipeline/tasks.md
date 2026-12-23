# Tasks

## 1. Stage Contracts and Persistence

- [x] 1.1 Add versioned narrative substage records and dependency metadata to the persisted adventure analysis model, including legacy defaults for unavailable substages; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py`
- [x] 1.2 Implement schema/source-evidence validators for narrow metadata, location, entity, environmental, and relationship results while preserving provider/model provenance; verify with `python3 -m pytest -q tests/quest_parser_test.py tests/quest_map_ingestion_test.py`

## 2. Narrow Analysis and Normalization

- [x] 2.1 Split local text analysis prompts and adapters in `quest/pdf_text_analysis.py` into bounded metadata/objective, location/alias, NPC/encounter, and per-location evidence passes with targeted invalid-output errors; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`
- [x] 2.2 Add deterministic merging of validated pass results into stable location/entity identifiers and a relationship/start-location pass in `quest/scene_blueprint.py` or a focused quest module; verify with `python3 -m pytest -q tests/quest_parser_test.py tests/quest_map_ingestion_test.py`

## 3. Dependency-Aware Orchestration

- [x] 3.1 Replace coarse text-analysis/blueprint orchestration in `clients/creation_service.py` with stage prerequisites, blocked status, source/input revisions, targeted retry, and dependent invalidation; verify with `python3 -m pytest -q tests/creation_service_test.py tests/webgl_service_server_test.py`
- [x] 3.2 Generate the overview from normalized locations and relationships, and generate selected-location scene drafts independently while retaining existing asset readiness and geometry validation in `quest/scene_blueprint.py` and `quest/scene_generation.py`; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`

## 4. Review UI and Integration

- [x] 4.1 Expose substage progress, blocked prerequisite reasons, targeted retry actions, and per-location scene status in the journey review API and Unity client; verify with `python3 -m pytest -q tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py`
- [x] 4.2 Add migration, failure, retry, overview-with-incomplete-scenes, and isolated-location-generation coverage, update journey-analysis documentation, and run the focused integration suite; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py`
