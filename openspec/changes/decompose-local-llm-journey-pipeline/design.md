# Design

## Context

The service already stores extraction, image analysis, text analysis, and blueprint stages, but text analysis still emits a broad observation set and blueprint generation reasons over all locations. Existing source evidence, accepted map reviews, local-only Ollama controls, and playable-scene validation remain authoritative.

## Goals / Non-Goals

**Goals:**
- Replace broad model contracts with bounded, versioned stage results.
- Make prerequisite blocking and targeted retry visible to the service and Unity review UI.
- Keep overview generation independent from per-location tactical scene generation.

**Non-Goals:**
- Change deterministic PDF/OCR extraction, model privacy controls, accepted-map behavior, asset catalogs, or tactical validation rules.
- Add remote inference, automatic map acceptance, or a new job service.

## Decisions

Use a persisted stage graph rather than a fixed linear pipeline:

```text
source
  |
  +--> metadata/objectives
  +--> locations/aliases
  +--> NPCs/encounters
  +--> location evidence
            |
            v
      normalized references
            |
      relationships/start
            |
      overview layout
            |
      location scene drafts
```

Each stage record contains `status`, `source_revision`, `input_revisions`, `result`, `provider`, `model`, `error`, and `updated_at`. Statuses distinguish `pending`, `running`, `complete`, `failed`, and `blocked`; blocked records identify prerequisite stage IDs. A stage result is committed only after schema and source-evidence validation.

Run narrow extraction passes per bounded text chunk, then merge them deterministically by stable location/entity IDs. Prefer deterministic metadata parsing before model calls. Use a small relationship pass over normalized records instead of asking every extraction pass to resolve aliases or connections. This is preferred over one larger prompt because malformed output is isolated, while separate calls remain cheaper to retry than rerunning the whole document.

Generate the overview from normalized locations and relationship evidence. Store its input revisions and regenerate it when those inputs change. Generate a selected location scene from that location's evidence and the reviewed overview only; unrelated locations remain untouched. Existing scene validators remain the final gate.

Expose stage status and prerequisite errors through the existing journey analysis response. Add targeted retry actions rather than a single “retry all” operation. On source revision changes, invalidate dependent derived stages while retaining source-stage results where their source revision remains valid.

## Risks / Trade-offs

- [More model calls increase latency] -> Bound each pass, allow targeted retries, and keep deterministic parsing first.
- [Partial normalized records create misleading layouts] -> Block dependent stages until their declared prerequisites are complete and label inferred geometry.
- [Alias merging can join distinct places or entities] -> Preserve source references and reject ambiguous merges for review.
- [Legacy records lack substage data] -> Treat missing substages as unavailable and retain existing completed blueprints/maps until explicitly regenerated.

## Migration Plan

Initialize missing substage records as unavailable for existing journeys. Keep legacy blueprint and accepted-map fields readable. New imports use the stage graph; regeneration is required before new staged overview or scene drafts can be produced. Rollback leaves legacy derived data usable because staged results are additive.
