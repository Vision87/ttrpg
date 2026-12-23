# Proposal

## Why

PDF upload currently starts image analysis, text analysis and blueprint assembly automatically, which makes the model activity difficult to understand and prevents users from choosing which evidence to process. The workflow should make text-derived generation available first, then let users explicitly enrich that result with map and image evidence.

## What Changes

- On PDF upload, persist the source and extracted text and run the configured Llama text-analysis stage; do not automatically run image analysis, Qwen3 layout generation or blueprint assembly.
- Add an explicit action to generate the initial text-based 2D blueprint with Qwen3 from the saved text-analysis results.
- Add a separate, explicit action to analyze PDF images and maps. When a text blueprint exists, enrich it with visual evidence; otherwise, retain the image results independently without claiming that a text blueprint was updated.
- Let supported visual evidence supersede only overlapping inferred details. Preserve text-only information and identify unresolved conflicts.
- Expose stage progress and model provenance so each result identifies which analysis or generation action produced it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `quest-and-scene-ingestion`: Separate text and visual generation actions and define progressive, evidence-aware blueprint enrichment.
- `journey-selection-and-ingestion`: Save PDF and extracted text, run Llama text analysis on upload, and defer visual analysis and Qwen3 blueprint generation until requested.

## Impact

Changes affect Python PDF ingestion and analysis-stage orchestration, blueprint merging and provenance, service endpoints, and Unity journey-review controls. Existing saved PDFs and successful analysis results must remain available for retry; playable-scene readiness and review remain separate.
