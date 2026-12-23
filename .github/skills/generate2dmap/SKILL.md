---
name: generate2dmap
description: Generate or review a source-grounded 2D adventure overview map from an adventure PDF or text. Use when the user asks to generate a 2D map, blueprint, or spatial overview.
---

Generate a non-playable 2D overview of the adventure's described spaces using this repository's existing PDF adventure-ingestion and blueprint pipeline.

## Workflow

1. Locate the adventure source supplied or named by the user. If no source is available, ask for the PDF, text, or existing adventure to map.
2. Follow the platform's existing ingestion and review workflow. For a PDF, use its text analysis to identify described spaces and relationships; use image analysis only for actual map or visual evidence. Do not treat a page as a map just because it has no embedded map image.
3. Generate or retrieve the adventure blueprint through the existing pipeline. Text-derived 2D layout uses the configured blueprint-layout model (`qwen3:8b` by default). Do not change the PDF text-analysis or tactical-scene model settings.
4. Review the result against the source and report the map and any pipeline errors, incomplete stages, or missing evidence. If generation fails, preserve the pipeline's unknown/fallback layout and explain the limitation; do not invent source evidence or spatial relationships.

## Map constraints

- This is an adventure overview, not a playable tactical map. Represent each identified space as exactly one square and show only supported connections.
- Coordinates and generated connections are inferred proposals, not source facts. Keep source evidence and certainty distinct from layout.
- Do not add rooms, objects, assets, creatures, furniture, or tactical grid details that were not identified by the pipeline.
- Do not claim the overview is a playable or accepted 3D scene. Tactical-scene drafting is a separate workflow with its own analysis, asset-readiness, and review requirements.
- Do not change application code, configuration, or stored adventure data unless the user separately asks for those changes.
