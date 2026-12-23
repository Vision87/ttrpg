# Proposal

## Why

PDF import can mistake an ordinary text page for a map, and narrative descriptions do not reliably become a spatial overview of the adventure. The adventure blueprint and the playable tactical map also have different readiness needs: an early spatial overview helps identify missing assets, while a playable 3D scene requires those assets.

## What Changes

- Save the PDF and an import record before analysis, extract native text or use dedicated local OCR on scanned pages, then independently analyze relevant image or map pages and extracted text using separately configured local models.
- Merge structured, source-referenced results into a per-location scene blueprint covering layout, floors, walls, furniture, equipment, creatures, NPCs and environmental features; expose missing or uncertain information.
- Generate an augmented 2D adventure blueprint from available text and map evidence regardless of asset readiness. Represent spaces with squares rather than missing-asset prop placeholders, distinguish source-supported details from inferred layout, and list which required assets are available or missing.
- Avoid treating ordinary text pages or malformed map-detection output as map candidates, while retaining support for genuine raster and vector maps.
- Persist stage progress and successful results, allow failed stages to be retried, and produce a clearly identified partial blueprint when possible.
- Match required visual components to available assets and report unresolved items; block playable 3D tactical-map generation until analysis is complete and all required assets resolve. Asset acquisition and selection workflows are outside this change.
- Expose missing visual components from the blueprint and allow the user to request local procedural mesh proposals for those missing items using a dedicated asset-generation model, with explicit review before any generated asset can be used.
- Let the user request generation of the first playable 3D tactical map from the reviewed blueprint after readiness passes. Require review and validation before activation, and use the accepted scene consistently in tactical and immersive views.
- Preserve existing journeys, accepted maps, links, text imports, local-only privacy restrictions and existing fallback behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `quest-and-scene-ingestion`: Add staged PDF analysis, source-grounded blueprints, asset readiness and on-demand reviewed scene generation.
- `journey-selection-and-ingestion`: Persist PDF imports before analysis and expose progress, partial results and stage-specific retry.

## Impact

Python PDF ingestion, persistence, local OCR dependencies, model adapters, scene synthesis, asset resolution and journey session data will change. Unity journey review and both session projections need blueprint, generation and validated runtime-mesh support. Existing local Ollama configuration and documentation must cover the separate text model, local asset-generation model and OCR setup.
