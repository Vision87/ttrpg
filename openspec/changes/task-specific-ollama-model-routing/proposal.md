# Proposal

## Why

The platform currently assigns one small text model to several unrelated operations, including narrative extraction, cross-reference relationships, and blueprint generation. The newly installed `qwen3:14b` can improve the most context-heavy structured tasks, but vision and bounded procedural-mesh generation still need specialized model assignments.

## What Changes

- Add explicit task-to-model defaults for local Ollama operations.
- Use `qwen3:14b` for narrative stages, relationship resolution, evidence interpretation, scene drafts, and blueprint/layout analysis.
- Keep `qwen2.5vl:7b` for PDF and map image analysis.
- Keep `llama3.1:8b-instruct-q4_K_M` for bounded procedural asset proposals.
- Keep portrait prompt refinement on a smaller text model unless explicitly overridden.
- Ensure the platform runner verifies and pulls every configured model before startup.
- Preserve model names in request provenance, drafts, failures, and review results.

## Capabilities

### New Capabilities

- `task-specific-ollama-model-routing`: Assign each local AI operation to an appropriate configured model while preserving local-only transport and provenance.

### Modified Capabilities

None.

## Impact

The change affects `tools/run_platform.py`, `tools/serve_webgl.py`, Ollama model defaults in `quest/`, model-routing tests, and setup documentation. It does not change public journey data shapes, Unity presentation contracts, map geometry validation, or procedural mesh limits. The larger text model may increase CPU inference time, so existing background-job and timeout behavior remains required.
