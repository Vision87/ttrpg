# Design

## Context

See `proposal.md` and the spec deltas. PDF records already persist separate extraction, image-analysis, text-analysis and blueprint stages. Upload currently runs every stage automatically. Llama performs text analysis and potential-conflict checks; Qwen3 is configured separately for blueprint layout; Qwen2.5VL analyzes PDF images.

## Goals / Non-Goals

**Goals:** Make the text blueprint the first explicit generation action, let visual analysis enrich it later, and keep stage/model provenance clear.

**Non-Goals:** Change tactical-scene readiness, playable-map review, model assignments for image analysis or text extraction, or the underlying extraction/OCR behavior.

## Decisions

- **Stage upload and generation separately.** Upload persists the PDF, extracts and saves page text, then runs Llama text analysis. It leaves image analysis and blueprint assembly pending. Separate user actions start text blueprint generation and image analysis. Image analysis remains usable without a text blueprint.
- **Keep source results; rebuild the derived blueprint.** Text and image stage results remain independently committed. Each requested generation assembles a new blueprint revision from the available results rather than mutating or deleting prior evidence. Existing accepted maps and links remain outside this derived revision.
- **Give visual evidence bounded precedence.** A visual observation can replace an overlapping inferred detail only when the image supports it. Text-only details remain. Contradictory source-supported evidence is retained and marked for review, not resolved by silent precedence.
- **Report provenance by stage.** Extraction, Llama text analysis, Qwen2.5VL image analysis, and Qwen3 layout generation retain distinct model/provider provenance. The layout provenance identifies the model that generated coordinates and connections; image-analysis provenance does not imply it generated the layout.

## Risks / Trade-offs

- [Reassembly can change inferred coordinates] -> Retain source-stage results and revisions; do not overwrite reviewed maps or links.
- [Visual and textual claims may not align] -> Preserve both source references and expose conflicts for review.
- [A stage can fail after upload] -> Keep the saved PDF and completed independent stage results retryable.

## Migration Plan

Existing journeys retain their stored stages and blueprints. Apply the new on-demand ordering to new uploads; existing journeys continue to expose stage-specific retries and provenance. Rollback leaves persisted source and stage results intact.
