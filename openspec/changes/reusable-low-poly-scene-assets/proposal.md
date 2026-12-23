# Proposal

## Why

Missing scene assets cannot be generated when text evidence leaves the blueprint partial, and the existing raw-mesh proposals are difficult to evaluate or reuse. A reviewable evidence workflow and reliable, reusable low-poly assets will let users progress from a complete blueprint toward playable scenes.

## What Changes

- Preserve unsupported text observations for manual review and resolution; keep asset and playable-scene generation blocked until the blueprint is complete.
- Generate missing low-poly props from validated procedural parts, with explicit failure reporting and retry rather than executing model-generated code.
- Show a rotatable 3D preview before a user accepts or rejects a proposal.
- Store accepted generated assets in a shared local library with stable identity, revision and provenance; automatically reuse them across journeys only when type and relevant material/style attributes match conservatively.
- Preserve existing journey-owned accepted meshes, reviewed scenes and bundled assets.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `quest-and-scene-ingestion`: Add manual evidence resolution, validated procedural-part asset generation and visual proposal review while retaining the complete-blueprint gate.
- `global-asset-library`: Add durable shared generated scene assets and conservative automatic matching across journeys.

## Impact

Python text analysis, blueprint revisioning, readiness, asset generation and persistence require changes. Unity journey review and preview presentation, local service APIs, tests and documentation are affected; existing scene and source data require compatible migration.
