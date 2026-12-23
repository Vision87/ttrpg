# Proposal

## Why

Local model calls currently combine extraction, entity resolution, spatial reasoning, and layout generation in a few broad prompts. A single malformed or incomplete response can block the journey pipeline or force expensive retries, reducing reliability on local hardware.

## What Changes

- Split text analysis into narrow, source-grounded passes for metadata/objectives, locations and aliases, NPCs/encounters, and per-location environmental evidence.
- Add explicit normalization and relationship stages before overview generation, using stable location and entity identifiers rather than repeated free-form references.
- Generate the 2D journey overview from normalized spaces and supported relationships, then generate tactical scene drafts per location instead of reasoning over the entire adventure at once.
- Persist each pass as an independently versioned stage with status, result, provenance, source revision, and validation errors.
- Preserve successful upstream results, but mark dependent stages blocked when prerequisites fail; allow retrying the failed stage without rerunning unrelated work.
- Keep deterministic parsing, map review gates, local-only model restrictions, accepted maps, and playable-scene validation unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `journey-selection-and-ingestion`: Change narrative ingestion to expose reliable staged analysis with dependency-aware progress and retry behavior.
- `quest-and-scene-ingestion`: Change blueprint and scene generation to consume normalized staged evidence and produce independently validated per-location drafts.

## Impact

The Python quest analysis models, local Ollama orchestration, persisted adventure analysis stages, blueprint assembly, scene-generation endpoints, and Unity journey-review status display will change. Existing journeys and accepted map reviews must remain readable, while new stage records need migration defaults for legacy imports.
