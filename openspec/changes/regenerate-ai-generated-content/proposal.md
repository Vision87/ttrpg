# Proposal

## Why

AI-generated assets and journey content can be incomplete or visually unsuitable, but the current review flow has no clear way to regenerate a draft without restarting broader analysis. Users need targeted recovery while preserving accepted assets and reviewed content.

## What Changes

- Add regeneration actions for individual AI-generated asset proposals and generated journey-content stages.
- Replace only unaccepted drafts immediately; preserve accepted assets, reviewed scenes, and accepted content revisions.
- Reuse existing background jobs, stage dependencies, validation, provenance, and revision checks for regeneration.
- Expose progress, failures, and retryable results in the Unity review UI.
- Support targeted regeneration and an explicit regenerate-all-drafts action without fabricating source evidence or silently changing approved results.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `quest-and-scene-ingestion`: Regenerate draft narrative, blueprint, scene, and asset outputs with dependency-aware validation and review.
- `global-asset-library`: Regenerate unaccepted generated asset drafts while preserving accepted, versioned shared assets.

## Impact

The Python service gains regeneration endpoints, draft revision handling, dependency invalidation, and job status reporting. Unity gains regeneration controls and status/error presentation. Tests and documentation must cover targeted regeneration, regenerate-all behavior, stale requests, accepted-result protection, provenance, and restart persistence.
