# Tasks

## 1. Persistent analysis

- [x] 1.1 Persist validated PDF sources, including scanned PDFs, and minimal journey records before analysis; establish durable stage state, result and retry infrastructure with restart interruption, concurrency protection and legacy-source handling, tested with stage test workers; verify with `set -o pipefail; python3 -m pytest -q tests/creation_service_test.py tests/webgl_service_server_test.py 2>&1 | tail -10`.
- [x] 1.2 Connect extraction and image-analysis stages to durable results and independent retry; extract page-referenced native text and apply dedicated local OCR to pages without usable native text, retaining extraction method and retryable errors; configure and document OCR dependencies, and detect relevant image or map pages within existing limits, preserving vector-map support; verify with `set -o pipefail; python3 -m pytest -q tests/quest_map_ingestion_test.py tests/quest_parser_test.py 2>&1 | tail -10`.

## 2. Source-grounded blueprint

- [x] 2.1 Add separately configured local text inference, bounded text chunks, validated structured outputs and the existing loopback, acknowledgment, timeout and no-remote-fallback protections for both model paths; connect the text-analysis stage to durable results and independent retry, document configuration and verify with `set -o pipefail; python3 -m pytest -q tests/quest_map_ingestion_test.py tests/webgl_service_server_test.py 2>&1 | tail -10`.
- [x] 2.2 Merge persisted text and visual observations into versioned per-location blueprints with component descriptions, provenance, uncertainty, conflicts and partial-result handling; connect assembly to durable results and independent retry, and verify with `set -o pipefail; python3 -m pytest -q tests/quest_map_ingestion_test.py tests/quest_parser_test.py 2>&1 | tail -10`.
- [x] 2.3 Implement compatible visual-asset inventory matching and readiness checks; expose missing components and block incomplete or unresolved map generation; configure a separate local asset model, generate validated procedural-mesh proposals on request, and persist proposals for review and acceptance; verify with `set -o pipefail; python3 -m pytest -q tests/quest_map_ingestion_test.py tests/creation_service_test.py tests/webgl_service_server_test.py 2>&1 | tail -n 10`.

## 3. Scene generation and presentation

- [x] 3.1 Generate a first-location scene draft on request with the configured local text model from spatially grounded blueprint evidence; validate connected walkable geometry, component placements, assets and entry anchors, require explicit review, and preserve accepted maps and links; verify with `set -o pipefail; python3 -m pytest -q tests/quest_map_ingestion_test.py tests/creation_service_test.py 2>&1 | tail-10`.
- [x] 3.2 Extend authoritative session data and both Unity projections to present the same accepted prefab or validated runtime-mesh components while preserving legacy sessions; verify with `set -o pipefail; python3 -m pytest -q tests/platform_e2e_integration_test.py tests/unity_client_contract_test.py 2>&1 | tail -10`.
- [x] 3.3 Add journey UI for stage status, targeted retries, on-demand blueprint inspection, asset blockers, missing-item generation requests and map generation/review; cover partial failures, restarts and the full ready-to-play flow and update user documentation; verify with `set -o pipefail; python3 -m pytest -q tests/creation_service_test.py tests/webgl_service_server_test.py tests/unity_client_contract_test.py tests/platform_e2e_integration_test.py 2>&1 | tail -10`.

## 4. Asset-independent adventure blueprint

- [x] 4.1 Prevent text-only pages and invalid map-region responses from becoming map candidates while retaining raster and vector map support; add focused ingestion tests.
- [x] 4.2 Generate a square-based 2D spatial blueprint from available text and map evidence regardless of asset readiness, with source/inference distinctions and a separate available/missing asset list; do not use missing-asset prop placeholders.
- [x] 4.3 Keep playable 3D tactical-map generation gated on complete analysis and all required assets, using the reviewed 2D blueprint as its spatial input; add tests proving the blueprint remains available while tactical generation is blocked.
