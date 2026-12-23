# Tasks

## 1. Regeneration contracts and revision guards

- [x] 1.1 Add shared regeneration request, job-status, target-status, and stale-revision data contracts in `clients/creation_service.py`; verify with `python3 -m pytest -q tests/creation_service_test.py -k regeneration`.
- [x] 1.2 Add atomic draft replacement and accepted-result protection for regeneration jobs, including failure preservation and restart-safe metadata; verify with `python3 -m pytest -q tests/creation_service_test.py -k 'regeneration or accepted_asset or stale'`.

## 2. Journey content regeneration

- [x] 2.1 Implement targeted and bulk regeneration for narrative stages, blueprints, and scene drafts using dependency order and existing background-job polling; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py -k 'regeneration or blueprint or scene'`.
- [x] 2.2 Expose per-stage progress, retryable failures, and unchanged prior drafts when content regeneration fails; verify with `python3 -m pytest -q tests/creation_service_test.py -k 'job or retry or regeneration'`.

## 3. Asset proposal regeneration

- [x] 3.1 Add targeted and bulk regeneration for unaccepted procedural asset proposals while preserving successful proposals and accepted shared revisions; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py tests/creation_service_test.py -k 'asset and (regeneration or proposal)'`.
- [x] 3.2 Revalidate regenerated procedural parts, mesh data, blueprint revisions, and provenance before draft replacement or publication; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py -k 'procedural or mesh or stale'`.

## 4. Unity review controls

- [x] 4.1 Add targeted `Regenerate` and confirmed `Regenerate all drafts` controls with disabled-running states, per-target errors, and review refresh in `UnityClient/Assets/Scripts/CharacterCreationClient.cs`; verify with `python3 -m pytest -q tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py`.
- [x] 4.2 Update DTO/projection handling for regeneration jobs, draft revisions, accepted-result protection, and asset/content preview refresh; verify with `python3 -m pytest -q tests/journey_scene_projection_test.py tests/unity_client_contract_test.py`.

## 5. Integration and documentation

- [x] 5.1 Add end-to-end coverage for targeted regeneration, bulk regeneration, stale jobs, failed replacements, accepted-result protection, and restart persistence; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py`.
- [x] 5.2 Document regeneration behavior, draft versus accepted state, provenance, and local-model retry limits; verify with `git diff --check -- README.md`.
