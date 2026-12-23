# Proposal

## Why

Adventure PDF import currently extracts only machine-readable text, so embedded maps are ignored and the board is synthesized from narrative descriptions. Vision-aware map extraction would let users turn those maps into playable layouts while preserving the existing text-based import path.

## What Changes

- Add multimodal PDF map analysis alongside, not in place of, native text extraction.
- Produce structured playable grid data with source-image alignment and per-feature confidence, retaining the relevant map page or crop for comparison.
- Combine deterministic grid detection with local model proposals, and let users correct grid alignment, dimensions, and tile types before acceptance.
- Require user review of extracted geometry until automatic acceptance is supported by a separate model-specific calibration against labeled maps.
- Let users establish a journey's starting location and review or create links between maps, including destination entry points.
- Start the selected journey with its assembled party on the starting map, and load linked locations when the party uses a transition.
- Use a configured local multimodal model only; do not send PDF content to hosted services or fall back to cloud inference.
- For unusable or ungridded maps, explain the limitation and provide one shared adventure-wide narrative-generated fallback board, selectable as a starting point or transition destination.
- Retain the source PDF locally for user-requested retries, preserve existing reviews, run initial analysis and retries as background jobs, and allow the operator to configure model request timeouts.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `quest-and-scene-ingestion`: Add playable board geometry derived from PDF map imagery, user review, linked locations, journey launch, and a narrative-layout fallback.

## Impact

Changes affect PDF ingestion, adventure persistence, scene-manifest and board synthesis models, authoritative session state, and Unity import, review, and board projections. A PDF rendering and local multimodal inference integration will be needed.
