# Design

## Context

See `proposal.md`. `_ingest_adventure` currently extracts text and runs map vision before saving any source; its jobs are in memory. `IntermediateSceneManifest` and board synthesis describe rooms, tiles and entities, while Unity projections render primitive geometry rather than a complete scene asset catalog. Existing map reviews, the shared fallback and local-only Ollama restrictions are established contracts.

## Goals / Non-Goals

**Goals:** Make analysis recoverable and evidence-based, and derive both projections from one reviewed scene.

**Non-Goals:** Asset acquisition UI, automatic acceptance of generated geometry, hosted inference, replacing existing playable maps or the shared fallback.

## Decisions

- **Persist first.** Validate the upload, allocate an adventure ID and durably commit its PDF and minimal record before scheduling inference. Keep extraction, image analysis, text analysis and blueprint assembly as independently recorded stages with status, error, source revision and committed result. On restart mark running work interrupted and retryable; do not silently rerun it. Compared with in-memory jobs, this preserves source and completed work on failure. Keep the existing bounded job and upload controls, one-minute client polling and configured request timeout.

- **Local OCR for scanned pages.** Preserve usable native text per page; render pages without usable native text within resource limits and transcribe them with a dedicated locally installed OCR engine before text-model analysis. Retain page number, extraction method and OCR errors, including partial results; unavailable OCR or failed transcription remains retryable and does not erase successful image or text results. Document the engine, installation and language-data requirements. OCR is fallible and is not an authoritative reconstruction of the source.

- **Separate visual and textual evidence.** Render within existing page/pixel limits and identify relevant image/map pages, including vector maps; do not assume embedded raster images are the only maps. Use the configured vision model on relevant pages or crops. Extract text per page and use bounded, overlapping sections with a separately configured text model, then validate structured outputs. Both model adapters enforce loopback, no proxies/redirects and explicit local-only acknowledgement; no remote fallback. Store page references, model provenance and stage errors. Whole-PDF prompts risk context truncation, while purely deterministic parsing cannot recover ordinary prose.

- **Versioned blueprint.** Merge validated observations into stable per-location records: component kind, description, quantity, optional layout/placement, evidence references, provenance and certainty. Preserve contradictory observations and unknowns rather than guessing; do not equate confidence with correctness. Each stage result is committed independently and assembly records its input revisions, including missing stages. A partial blueprint is inspectable and can drive a clearly labeled 2D draft, but incomplete analysis cannot drive playable 3D generation. Protect against concurrent retries and stale results using journey-level exclusion and revision checks; replace derived drafts, not reviewed maps.

- **Asset-independent 2D adventure blueprint.** Generate a 2D spatial overview from available text and visual-map observations without waiting for visual assets. Represent identified spaces as squares; use source-supported relationships where available and clearly mark inferred layout or uncertainty rather than presenting it as fact. Show required visual assets and their available or missing status separately from the space geometry. Missing assets do not become house, furniture or other prop placeholders in the blueprint.

- **Potential conflicts.** Use the configured local text model to identify possible contradictions between observations attributed to the same location. Validate its references against the supplied observations, retain both sides and label the result as potential and unverified. Report model or resource-limit failures as partial assembly rather than claiming that no conflicts exist.

- **Starting location.** Prefer a single, explicitly text-supported starting location from the blueprint. If the source does not identify one unambiguously, require the importing user to choose a blueprint location rather than guessing from document order.

- **Asset readiness gates playable 3D.** Resolve required visual components against a checked-in manifest of compatible Unity Resources prefabs actually renderable by both projections, with compatible type and provenance; a ruleset item definition alone is not a mesh. Represent unmatched components as unresolved with descriptions and source references. Recheck availability before playable tactical-map generation and before acceptance. Do not silently use generic primitives as substitutes. Existing primitive rendering remains for legacy sessions.

- **Local procedural asset proposals.** When readiness fails due to missing visual components, expose the unresolved list and allow explicit user-triggered generation requests. Use a separately configured, local-only Ollama asset model (default `llama3.1:8b-instruct-q4_K_M`, selected for the Intel i7/32GB machine) to produce bounded procedural mesh data. Validate finite bounded vertices, triangle indices, material color and component references; never execute model-produced code. Keep proposals draft-only until explicit user review and acceptance. Persist accepted mesh data with the adventure and provide the same data to both renderers; bundled prefab matches remain in the checked-in manifest.

- **On-demand playable 3D generation and review.** Use the separately configured local text model to propose bounded tile topology, component placements and an entry anchor from a reviewed 2D blueprint, only after analysis and asset readiness pass. The blueprint's spaces and relationships may be source-supported or inferred; do not generate a playable scene from a component list alone. Validate complete connected walkable geometry, placements, assets and entry anchors. Clearly label all model-proposed geometry and placements as inferred. Store drafts separately from accepted locations, retain accepted links and entry points, and project the same accepted scene in both Unity views. New generation does not remove access to the existing fallback.

## Risks / Trade-offs

- [Poor extraction or model hallucination] -> Retain evidence, show conflicts and unknowns, bound requests and require review.
- [OCR misreads small print, languages or layouts] -> Preserve page and extraction provenance, report failures and expose transcription for inspection.
- [Incomplete asset library] -> Keep the 2D space blueprint available, report blockers precisely, and keep playable 3D generation unavailable until compatible assets exist.
- [Crash or concurrent edits] -> Commit stages independently, retain revisions and prevent stale writes.
- [Spoilers] -> Keep detailed blueprint and full text behind explicit inspection; preserve existing presentation behavior.
- [Model server can forward content] -> Require the operator's local-only acknowledgment; the application cannot verify the server's outbound behavior.

## Migration Plan

Make stage and blueprint records optional for existing journeys. Legacy PDFs without a retained source require re-selection. Preserve current accepted locations and fallback behavior; new drafts are additive. Rolling back leaves old records usable while new scene data may be ignored, so do not mutate old reviewed fields during migration.
