# Spec Delta

## ADDED Requirements

### Requirement: Shared generated scene asset revisions
The system SHALL save explicitly accepted generated scene assets in a durable local shared library, with stable identity, immutable revision, asset type, material and style attributes when known, renderer support, generation provenance and source metadata. Draft and rejected proposals SHALL NOT enter the reusable library. Existing accepted journey-owned meshes and reviewed scenes SHALL remain usable and SHALL NOT be silently replaced or modified.

#### Scenario: Accepting a generated scene asset
- **WHEN** a user accepts a valid previewed asset
- **THEN** its revision and provenance are persisted in the shared library and remain available after service restart

#### Scenario: Previously accepted journey asset
- **WHEN** an existing journey uses an accepted journey-owned mesh
- **THEN** the mesh and reviewed scene remain usable without requiring reacceptance or replacing their references

### Requirement: Conservative automatic reuse of generated scene assets
The system SHALL automatically reuse a compatible accepted shared asset for a missing scene component only when its specific asset type and relevant material and style attributes are established and compatible, and both scene renderers support it. If required attributes are unknown, ambiguous or conflicting, the system SHALL leave the component unresolved rather than guessing. The system SHALL expose the matched asset identity and revision and preserve them for accepted scenes.

#### Scenario: Compatible asset in another journey
- **WHEN** a component has a compatible accepted shared asset with matching type and relevant material and style attributes
- **THEN** readiness automatically selects and reports that asset without requiring another approval

#### Scenario: Ambiguous or conflicting attributes
- **WHEN** a candidate has a different type, conflicting material or style, or insufficient attributes to establish compatibility
- **THEN** it is not automatically reused and the component remains unresolved for generation
