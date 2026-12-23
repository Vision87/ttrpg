# Design

## Context

See proposal.md for motivation and specs/quest-and-scene-ingestion/spec.md for behavior. The PDF path persists parsed JSON; room-based synthesis has no application call site. The journey flow ends at party assembly, while the starter session renders entities rather than map geometry. Existing portrait Ollama integration permits remote hosts and is not suitable unchanged for this feature.

## Goals / Non-Goals

**Goals:**
- Keep native text extraction and current text-only imports intact.
- Convert map imagery into validated tile data, retain the relevant source crop, and expose all results for review.
- Restrict application requests to a loopback service configured by its operator for local-only inference.
- Launch an authoritative solo journey session and navigate reviewed linked locations with the assembled party.

**Non-Goals:**
- Hosted inference, deriving NPC identities and game rules from map symbols, or automatic map acceptance.

## Decisions

- Use a bounded PDF page renderer in addition to pypdf. Render only within page-count and pixel budgets; retain the uploaded PDF and identified map crops locally for later review and retry.
- Send candidate map images to an independently managed Ollama server using a configured local multimodal model. Require a loopback endpoint, a configured model ID, disabled request proxies and redirects, and explicit operator acknowledgment that Ollama cloud features are disabled and the model is local. Ollama can otherwise forward loopback requests to its cloud; the application cannot verify the server's outbound behavior. Document how to disable cloud features. Do not reuse the existing generic Ollama endpoint validation unchanged. If configuration is not acknowledged or the service or model is unavailable, report it and continue through the text-only path.
- Add optional map data to the adventure manifest: source page/crop bounds, grid dimensions, tile properties, and per-cell or per-feature confidence. Validate dimensions, coordinates, and tile values before board synthesis. Prefer accepted explicit tile data; retain room-based synthesis when map data is absent or rejected.
- Use deterministic grid-line detection alongside local model proposals to suggest grid alignment and dimensions; neither detector output nor model confidence bypasses review. Retain identified candidate images even when their geometry is unusable, so users can define or correct bounds, dimensions, and tile kinds against the source. Revalidate the complete edited grid before explicit acceptance, and never apply partial geometry.
- Store source crops as adventure assets and reference them from the manifest, keeping the image-to-grid transform for a Unity preview. Present every valid extraction as an overlay and require accept/reject before activation; model-reported confidence is informative, not calibrated evidence. Automatic acceptance requires separately established model-specific calibration against labeled maps and is outside this change.
- Run initial PDF import and user-requested re-analysis in background jobs with short status polling, avoiding a long-lived browser request. Configure the per-model-request timeout with a 600-second default. Retry uses the saved PDF or requests the original for legacy imports; append nonduplicate candidates without overwriting existing review state and reject concurrent manifest changes.
- Treat a journey as an ordered set of identified accepted map locations plus one shared adventure-wide narrative fallback board. The fallback can include multiple parsed areas and is not split into floors or assigned to individual maps. Allow it to be selected as the starting location or as a reviewed transition source or destination, using validated walkable tiles. Persist the confirmed starting location, walkable entry tile and user-reviewed transition records containing source location/tile and destination location/entry tile. Allow users to create or correct candidate links and entry points; do not activate unconfirmed or invalid destinations. If narrative synthesis provides no valid entry tile, report the limitation rather than starting an invalid session.
- Start the selected journey from the assembled-party screen through the authoritative service, rather than the unrelated starter board. Place the party at valid entry tiles; on an authorized transition, load the destination board and update both Unity projections while preserving party identity and state. Invalid transitions leave the current session unchanged. Existing starter sessions remain unaffected.
- Evaluate extraction on the locally downloaded examples without committing third-party content. A single full-page request may fail on large or multi-floor maps; use bounded candidate regions and incremental extraction where needed, and report unprocessable regions rather than inventing geometry.

## Risks / Trade-offs

- [Vision may misread symbols, scale, or boundaries] -> Use deterministic grid detection where possible, validate the output, and require review with manual correction for every proposed map.
- [Rendering or local inference may consume excessive time or memory] -> Bound page count, raster dimensions, and request time; report when a map cannot be analyzed.
- [Local model availability varies] -> Keep the existing narrative-generated board as the explicit fallback; the application never sends content to a remote endpoint.
- [An independently managed Ollama server may forward content despite a loopback endpoint] -> Require explicit acknowledgment and document that the operator must disable cloud features and use a local model; this is not independently verified by the application.
- [Renderer and model terms vary] -> Select a license-compatible renderer and record model provenance; do not bundle model weights.
- [Multi-location journeys may contain unclear links] -> Require explicit review and validation of starting anchors and transitions, preserving the current session on failure.

## Migration Plan

Map fields and asset references are optional, so existing adventure JSON remains readable. Legacy imports without a saved PDF require the user to select the original when retrying. Disabling local map analysis leaves text extraction and room-based board synthesis unchanged.
