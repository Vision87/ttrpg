# Proposal

## Why

The staged journey pipeline correctly rejects unsupported model output, but a small narrative fragment can still fail because local models emit placeholder metadata, contextual entity locations, or malformed full-grid scene layouts. The current contracts also discard NPC interaction dialogue that is needed for playable encounters.

## What Changes

- Make unsupported metadata omission valid and use deterministic parsing before optional model enrichment.
- Resolve entity locations against extracted locations and aliases, preserving unresolved ambiguity for review.
- Preserve source-grounded NPC interaction responses and dialogue.
- Generate a deterministic, connected scene-grid baseline when dimensions are absent or model geometry is invalid; use model output only for bounded placement refinement.
- Add bounded repair/retry reporting while retaining deterministic validation and review gates.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `journey-selection-and-ingestion`: Narrative ingestion preserves unknown metadata, resolves entities against known locations, and retains interaction dialogue without fabricating facts.
- `quest-and-scene-ingestion`: Scene synthesis provides a validated deterministic fallback grid and keeps model-proposed geometry review-only.

## Impact

The Python narrative validators, local Ollama adapter, normalization pipeline, scene-grid generation, persisted stage results, journey review API, and focused parser/service tests will change. Existing legacy analysis results, map review gates, asset readiness checks, local-only model restrictions, and accepted geometry remain compatible.
