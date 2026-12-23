# Tasks

## 1. Reviewable Evidence

- [x] 1.1 Persist bounded rejected observations, passages, reasons and revisions; support manual discard or corrected-quote validation, preserve unrelated errors, reassemble the blueprint and handle legacy retries and stale reviews; verify with `set -o pipefail; python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py 2>&1 | tail -n 10`.
- [x] 1.2 Add journey review controls to inspect rejected evidence, correct quotes or discard claims, report remaining blockers and support legacy retries; verify with `set -o pipefail; python3 -m pytest -q tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py 2>&1 | tail -n 10`.

## 2. Procedural Assets and Reuse

- [x] 2.1 Replace raw mesh proposals with bounded local model part recipes, deterministic mesh assembly and validation, per-component failures and retry while preserving completed proposals and the complete-blueprint gate; verify with `set -o pipefail; python3 -m pytest -q tests/quest_map_ingestion_test.py tests/creation_service_test.py 2>&1 | tail -n 10`.
- [x] 2.2 Persist accepted shared asset revisions with provenance and renderer metadata using concurrency-safe, idempotent publication; retain existing journey-owned assets and reviewed scenes; verify with `set -o pipefail; python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py 2>&1 | tail -n 10`.
- [x] 2.3 Implement deterministic conservative type, material and style matching across journeys, expose selected asset identity and revision and revalidate pinned assets without replacing existing reviewed scenes; verify with `set -o pipefail; python3 -m pytest -q tests/quest_map_ingestion_test.py tests/creation_service_test.py 2>&1 | tail -n 10`.
- [x] 2.4 Add rotatable validated-mesh previews and explicit draft acceptance or rejection in Unity, with preview resource cleanup and actionable generation failures; verify with `set -o pipefail; python3 -m pytest -q tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py 2>&1 | tail -n 10`.

## 3. Integration

- [x] 3.1 Document evidence resolution, asset review, local generation and conservative shared reuse, including legacy behavior; verify with `git diff --check -- README.md`.
- [x] 3.2 Cover the text-to-complete-blueprint, generation, preview acceptance, restart, cross-journey reuse and incompatible-match paths and build WebGL; verify with `set -o pipefail; python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py tests/webgl_service_server_test.py tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py tests/platform_e2e_integration_test.py 2>&1 | tail -n 10 && unity build UnityClient --target WebGL --execute-method WebGLBuild.Build --output-path UnityClient/Build/WebGL 2>&1 | tail -n 10`.
