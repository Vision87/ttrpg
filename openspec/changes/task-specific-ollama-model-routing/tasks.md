# Tasks

## 1. Model role defaults

- [x] 1.1 Update `quest/pdf_text_analysis.py` and `tools/serve_webgl.py` so narrative stages, relationships, scene drafts, and blueprint/layout analysis default to `qwen3:14b` while preserving independent role overrides; verify with `python3 -m pytest -q tests/narrative_validation_test.py tests/quest_map_ingestion_test.py`.
- [x] 1.2 Preserve specialized vision and asset defaults and keep portrait prompt refinement on its existing smaller text role; verify with `python3 -m pytest -q tests/webgl_service_server_test.py`.

## 2. Platform startup and provenance

- [x] 2.1 Update `tools/run_platform.py` readiness checks and startup arguments to include `qwen3:14b` and route it to the selected complex text operations; verify with `python3 -m pytest -q tests/webgl_service_server_test.py`.
- [x] 2.2 Verify model-role selections remain present in successful results, failures, regeneration jobs, and accepted asset provenance without silent fallback; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py`.

## 3. Compatibility and documentation

- [x] 3.1 Update model configuration documentation and startup examples in `README.md` to describe the task-specific defaults, local-only acknowledgments, and CPU performance trade-off; verify with `git diff --check -- README.md`.
- [x] 3.2 Add or update focused contract tests for default model names, independent overrides, missing-model startup failure, and local-only enforcement; verify with `python3 -m pytest -q tests/webgl_service_server_test.py tests/narrative_validation_test.py`.

## 4. Integration verification

- [x] 4.1 Run the complete relevant Python integration suite and validate the OpenSpec change artifacts before deployment; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py tests/webgl_service_server_test.py && openspec validate task-specific-ollama-model-routing --type change --strict --no-interactive`.
