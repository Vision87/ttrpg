# Design

## Context

See `proposal.md`. Text analysis drops invalid observations while recording a count; assembly marks the blueprint partial. Scene readiness matches bundled resources or journey-specific accepted meshes. Python owns journey and mesh data; Unity presents it.

## Goals / Non-Goals

**Goals:** Preserve provenance and reviewed scenes across revisions; make review decisions durable and asset matching deterministic.

**Non-Goals:** Remote inference, model-generated executable code, relaxing the complete-blueprint gate, or replacing bundled assets.

## Decisions

- **Evidence review records:** Persist each rejected observation with bounded raw data, reason, offsets, page references and source revision. An API accepts discard or corrected exact quote; revalidate both against stored passages. Atomically update the text result and reassemble the blueprint with revision checks. Keep unresolved reviews and unrelated errors distinct; no fabricated review items. Historical records with only a rejection count require an explicit text-analysis retry.
- **Procedural representation:** Have the local asset model propose bounded declarative part recipes (primitive type, transform, material) for unresolved components. Validate types, count, finite bounds and requested IDs, then deterministically assemble and validate the mesh. Process failures per component and retain successful drafts without raw vertex scripts or placeholders.
- **Preview and acceptance:** Unity presents proposals in an inspection modal: an isolated 3D turntable on the left and metadata plus [Accept]/[Reject] on the right. Carousel navigation ([< Previous], [Next >]) enables sequential review of all proposals in the location. An offscreen camera renders to a RenderTexture with auto-framed bounds, disposing of textures and objects on modal close to bound WebGL memory. Acceptance revalidates against current blueprint revisions, saves the shared asset, and syncs via API; rejection marks the draft rejected without publishing.
- **Library and matching:** Persist immutable, revisioned generated asset records under the local data root using atomic writes and stable IDs. Retain mesh, renderers, type, conservative material/style attributes and provenance. Acceptance publishes an idempotent revision associated with the journey. Readiness checks bundled assets, valid legacy meshes and accepted shared records. Auto-match only exact type and compatible attributes; ambiguous items remain unresolved. Pin accepted-scene references to protect resolved meshes from external library changes.
- **Scope and safety:** Recheck blueprint revisions, asset existence and mesh validity at generation, acceptance and scene use. Journey exclusion rejects stale operations; shared-library writes require concurrency locks. Shared library updates never overwrite reviewed scenes.

## Risks / Trade-offs

- [Evidence failures recur] -> Keep failed items reviewable; validation cannot establish semantic truth from a quote alone.
- [Primitive recipes have limited fidelity] -> Preview before acceptance and leave unsupported requests retryable.
- [Conservative matching reduces reuse] -> Prefer unresolved assets to an incorrect automatic match.
- [Interrupted publication or stale review] -> Use atomic publication and revision checks; preserve prior accepted data.

## Migration Plan

Read existing accepted journey meshes and scenes without modification. New approvals publish shared revisions without silently promoting legacy assets. Missing observation records require a user analysis retry. Rollback retains journey-owned data.
