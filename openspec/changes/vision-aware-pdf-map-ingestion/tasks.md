# Tasks

## 1. PDF Rendering and Local Vision

- [x] 1.1 Add a license-compatible bounded PDF page renderer that produces candidate map images within page and pixel limits; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`.
- [x] 1.2 Add configurable Ollama multimodal map analysis with loopback-only endpoint validation, disabled proxies and redirects, explicit acknowledgment of the server's local-only configuration, and model provenance; document the operator prerequisite and verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`.
- [x] 1.3 Define structured grid output with per-feature confidence and deterministic validation; require review regardless of confidence and verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`.

## 2. Manifest and Board Integration

- [x] 2.1 Extract bounded candidate regions, detect grid lines deterministically where possible, and persist multiple optional locations, including candidate images with unusable geometry, confidence/status fields, starting anchors, and links while keeping existing JSON and text-only imports compatible; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py tests/webgl_service_server_test.py`.
- [x] 2.2 Make board synthesis use an accepted location's map tiles or its narrative fallback; verify with `python3 -m pytest -q tests/quest_test.py tests/quest_map_ingestion_test.py`.

## 3. Confidence Review and Fallback

- [x] 3.1 Expose each candidate map as a source-aligned preview, allow users to define or correct grid bounds, dimensions and tile kinds, validate complete edited geometry before accept/reject, and allow the user to confirm or edit starting anchors and candidate transitions, including the shared adventure-wide narrative fallback; verify with `python3 -m pytest -q tests/unity_client_contract_test.py tests/webgl_service_server_test.py`.
- [x] 3.2 Report unusable maps or unavailable local inference without applying partial topology, then confirm narrative fallback and no application requests to remote endpoints; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py tests/quest_parser_test.py tests/webgl_service_server_test.py`.

## 4. Journey Session

- [x] 4.1 Launch the selected journey with its assembled party, render the active map or shared adventure-wide narrative fallback in both projections, and load confirmed destinations on valid transitions while preserving party state; report when the fallback has no valid entry tile; verify with `python3 -m pytest -q tests/webgl_service_server_test.py tests/unity_client_contract_test.py tests/platform_e2e_integration_test.py`.

## 5. Reliable analysis and retry

- [x] 5.1 Retain the source PDF, support legacy source selection and retry without overwriting existing reviews; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`.
- [x] 5.2 Run PDF import and retry as background jobs and report failures, preserving large-upload limits; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py tests/webgl_service_server_test.py`.
- [x] 5.3 Expose the local model's per-request timeout with a 600-second default; verify with `python3 -m pytest -q tests/webgl_service_server_test.py`.
