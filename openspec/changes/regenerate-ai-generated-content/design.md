# Design

## Context

See proposal.md and the existing journey-ingestion and asset-library specifications. The service already persists analysis stages, background asset jobs, draft proposals, accepted revisions, provenance, and review state; Unity presents these states.

## Goals / Non-Goals

**Goals:** Add consistent targeted and bulk regeneration; preserve accepted/reviewed state; make failures retryable; prevent stale jobs from overwriting newer drafts.

**Non-Goals:** Changing local-model providers, weakening validation, regenerating source extraction automatically, or replacing accepted content in place.

## Decisions

- **One regeneration contract:** Add a regeneration operation accepting journey ID, target kind (`stage`, `scene`, or `asset`), optional target ID, and the current source/dependency revisions. Return a job ID and expose status through the existing job polling pattern.
- **Dependency-aware stages:** Narrative and blueprint regeneration uses the existing stage dependency graph. A bulk request expands to eligible targets, executes in dependency order, and records independent success or failure.
- **Draft replacement:** Generate into a temporary result, validate it, compare revisions under the persistence lock, then atomically replace only the matching unaccepted draft. On failure, leave the prior draft untouched.
- **Accepted protection:** Accepted assets and reviewed scenes remain pinned. Regeneration creates a new draft revision linked to the protected result; acceptance uses the existing review/publication path.
- **Unity UX:** Add `Regenerate` beside eligible draft content and asset proposals, plus `Regenerate all drafts`. Disable duplicate requests while jobs run, show per-target status, and refresh previews only after a successful replacement.

Flow:

```text
button -> validate revision -> background job -> validate output
       -> atomic draft replacement -> refresh review/preview
```

## Risks / Trade-offs

- [Bulk regeneration is expensive] -> Make targeted regeneration the default and show an explicit confirmation for bulk work.
- [A job finishes after a newer edit] -> Recheck source and dependency revisions before commit.
- [Local output varies] -> Preserve the prior draft on failure and retain full provenance.

## Migration Plan

Existing drafts, accepted assets, and reviewed scenes remain readable without migration. New regeneration metadata is optional for legacy records; legacy records use their current revision as the stale-request baseline.
