# Design

## Context

The service already constructs separate text, vision, blueprint, asset, and
portrait integrations, but the platform runner still starts narrative work
with `llama3.1:8b` and blueprint work with `qwen3:8b`. Narrative stages share
one text client while blueprint methods select a second model within that
client. Model names are already retained in inference results and downstream
provenance.

## Goals / Non-Goals

**Goals:**

- Make model roles explicit and assign the stronger installed text model to
  context-heavy structured tasks.
- Keep vision and procedural geometry workloads on specialized, bounded models.
- Keep startup readiness, local-only acknowledgments, overrides, and provenance
  coherent.

**Non-Goals:**

- No remote provider support, model auto-selection, benchmarking service, or
  changes to JSON schemas.
- No change to deterministic validation, retry, fallback, or review behavior.

## Decisions

1. **Role defaults:** Set the narrative and blueprint roles to `qwen3:14b`;
   retain `qwen2.5vl:7b` for image input and
   `llama3.1:8b-instruct-q4_K_M` for procedural mesh output. A 14B model is
   valuable for cross-reference and evidence reasoning, while vision and mesh
   contracts have different specialization or bounded-output needs.
2. **Independent overrides:** Preserve separate CLI/configuration arguments for
   each role. Do not infer the asset or vision model from the narrative model.
3. **Single readiness set:** Add the new default to the runner's required-model
   set and keep missing-model failure behavior. This prevents a service from
   starting with a role that will fail only when a journey reaches it.
4. **Provenance boundary:** Pass the selected role model into existing response
   and job provenance; invalid output remains an explicit failure, not a
   silent fallback.

Flow:

```text
[runner defaults/overrides]
          |
          v
[role-specific clients] --> [local Ollama] --> [validated result + model]
          |                                      |
          +--> [background job/error] <----------+
```

## Risks / Trade-offs

- [Risk] `qwen3:14b` is slower on the quad-core iMac -> retain 600-second
  inference limits and background status polling.
- [Risk] Multiple model roles consume memory if requests overlap -> do not
  replace specialized models unnecessarily; Ollama can load roles on demand.
- [Risk] Existing tests and documentation encode old defaults -> update
  contract assertions and startup examples together.

## Migration Plan

Update defaults, runner readiness, focused tests, and documentation in one
change. Existing explicit model flags remain compatible. Rollback is the
previous role defaults and required-model list; persisted provenance remains
valid because it stores the actual model string.
