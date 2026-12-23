# Design

## Context

The existing pipeline validates narrow model responses, normalizes locations and entities, and requires deterministic scene geometry validation. Metadata extraction still treats unsupported placeholders as fatal, entity extraction runs without normalized location candidates, and scene generation asks the model to emit every grid cell.

## Goals / Non-Goals

**Goals:**

- Keep unsupported facts absent without failing independent narrative stages.
- Link entities conservatively while preserving placement and dialogue evidence.
- Guarantee a bounded reviewable scene draft when model geometry is unusable.
- Preserve stage provenance, targeted retry, asset readiness, and review gates.

**Non-Goals:**

- Automatic acceptance of scene geometry or assets.
- Replacing PDF extraction, map review, or ruleset asset matching.
- Inferring dialogue, locations, or dimensions that lack source support.

## Decisions

Use a tolerant stage boundary followed by strict normalization:

```text
source
  |
  +--> deterministic metadata ------+
  +--> model enrichment ------------+--> validated manifest
  +--> locations --> entity linker -+
                                  |
                                  v
                         overview + scene draft
```

Metadata passes return an empty collection when no supported item exists. Placeholder values are omitted and recorded as warnings; malformed evidence-backed items remain retryable failures. Deterministic parser values are the baseline, and model enrichment cannot overwrite them without source evidence.

Entity extraction receives normalized location candidates when available. Normalization first applies exact names and aliases, then a unique evidence-context match; ambiguous references remain unresolved. Placement phrases stay in a separate field. NPC interactions become bounded response records with trigger, response, and evidence.

Scene generation builds a deterministic rectangular baseline from explicit dimensions or a bounded default. The baseline always includes a connected walkable area, perimeter boundaries, an entry anchor, and placements derived from supported relative phrases. The model may refine placements or geometry once, but every result passes the existing validator. Invalid output falls back to the baseline and remains inferred and pending review.

Persist warnings and fallback provenance alongside stage results. Existing journeys retain their current results; missing new fields receive additive defaults.

## Risks / Trade-offs

- [Deterministic scenes are less visually expressive] -> Prefer model refinement when valid, but never require it for a reviewable draft.
- [Contextual linking may attach an entity incorrectly] -> Auto-link only unique matches and expose unresolved references.
- [Dialogue increases manifest size] -> Bound response text and retain only source-grounded interactions.
- [Fallback drafts may lack assets] -> Keep asset readiness as a separate activation gate.

## Migration Plan

Additive migration supplies empty warnings, interaction collections, and fallback metadata for existing records. No accepted map, blueprint, or playable scene is rewritten. New retries update only the affected stage and its dependent derived results.
