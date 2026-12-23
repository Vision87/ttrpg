# Tasks

## 1. PDF Upload and Text Analysis

- [x] 1.1 Change PDF ingestion to persist the source and extracted text, run Llama text analysis, and leave image analysis and blueprint assembly pending; verify with `python3 -m pytest -q tests/creation_service_test.py`
- [x] 1.2 Add regression coverage proving upload does not invoke image analysis or Qwen3 layout generation, while retaining extraction, Llama results, and retry behavior; verify with `python3 -m pytest -q tests/creation_service_test.py`

## 2. On-Demand Blueprint Generation

- [x] 2.1 Implement distinct user-triggered text-blueprint and image-analysis actions, preserving stage status and per-model provenance; verify with `python3 -m pytest -q tests/creation_service_test.py tests/webgl_service_server_test.py`
- [x] 2.2 Reassemble the shared blueprint from retained text and image results, allowing supported visual evidence to replace overlapping inferred details while retaining text-only claims and exposing conflicts; verify with `python3 -m pytest -q tests/quest_map_ingestion_test.py`

## 3. Journey Review Controls

- [x] 3.1 Add separate text-generation and image-analysis controls with clear progress, errors, and model provenance, keeping image analysis available without a text blueprint; verify with `python3 -m pytest -q tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py`

## 4. Documentation and Integration

- [x] 4.1 Document upload-time Llama analysis and the separate Qwen3 and image-analysis actions; verify with `git diff --check -- README.md`
- [x] 4.2 Run focused service and blueprint tests plus the Unity WebGL build to validate the complete progressive workflow; verify with `python3 -m pytest -q tests/creation_service_test.py tests/quest_map_ingestion_test.py tests/webgl_service_server_test.py tests/journey_pipeline_ui_contract_test.py tests/unity_client_contract_test.py && unity build UnityClient --target WebGL --execute-method WebGLBuild.Build --output-path UnityClient/Build/WebGL`
