# Spec Delta

## MODIFIED Requirements

### Requirement: Narrative quest parsing and scene synthesis
The system SHALL ingest text quest content and produce normalized, source-grounded location records containing rooms, biomes, atmospheric descriptors, tactical encounters, referenced components, and interaction context. It SHALL preserve the distinction between source-supported observations and inferred relationships or geometry. Blueprint and scene outputs SHALL be derived from normalized records rather than requiring one model response to describe the entire adventure and its playable layout.

#### Scenario: Ingesting a structured text dungeon quest
- **WHEN** a user uploads a text quest describing a multi-room ruin with encounters and traps
- **THEN** the system produces normalized location records and a separately generated overview, with each record retaining its supporting evidence, interaction context, and incomplete downstream stage status.

#### Scenario: Handling ambiguous text in quest ingestion
- **WHEN** a narrative description lacks explicit coordinate dimensions
- **THEN** the system preserves the location and evidence, labels synthesized relationships or geometry as inferred, and does not present them as source fact.

#### Scenario: Preserving contextual scene details
- **WHEN** a location description specifies relative placement such as left, opposite, or in front of
- **THEN** the normalized record SHALL retain that placement as context without requiring it to be a location identifier.

## ADDED Requirements

### Requirement: Deterministic Scene Draft Recovery
The system SHALL produce a bounded, connected, reviewable scene draft when a location has sufficient normalized evidence but explicit geometry is absent or local model geometry is invalid. The deterministic draft SHALL provide a valid entry anchor, connected walkable tiles, inferred geometry labeling, and placements only for known components. Model-proposed geometry SHALL remain subject to deterministic validation and SHALL NOT activate a playable scene before review and asset readiness.

#### Scenario: Missing dimensions
- **WHEN** a normalized room has no explicit dimensions but has an entry context and visual components
- **THEN** the system SHALL generate a bounded connected baseline grid with an inferred geometry label and place known components using their supported relative placement.

#### Scenario: Invalid model grid
- **WHEN** a local model returns incomplete cells, an invalid anchor, disconnected walkable tiles, or unknown component IDs
- **THEN** the system SHALL reject that model result, retain the validation reason, and provide a deterministic reviewable draft or a targeted retry without activating playable geometry.

#### Scenario: Scene review and readiness gate
- **WHEN** a deterministic or model-refined scene draft is generated
- **THEN** the scene SHALL remain pending review until geometry validation succeeds and required assets are ready.
