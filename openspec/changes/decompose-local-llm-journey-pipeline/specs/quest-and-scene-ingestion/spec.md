# Spec Delta

## MODIFIED Requirements

### Requirement: Narrative quest parsing and scene synthesis
The system SHALL ingest text quest content and produce normalized, source-grounded location records containing rooms, biomes, atmospheric descriptors, tactical encounters, and referenced components. It SHALL preserve the distinction between source-supported observations and inferred relationships or geometry. Blueprint and scene outputs SHALL be derived from normalized records rather than requiring one model response to describe the entire adventure and its playable layout.

#### Scenario: Ingesting a structured text dungeon quest
- **WHEN** a user uploads a text quest describing a multi-room ruin with encounters and traps
- **THEN** the system produces normalized location records and a separately generated overview, with each record retaining its supporting evidence and any incomplete downstream stage status.

#### Scenario: Handling ambiguous text in quest ingestion
- **WHEN** a narrative description lacks explicit coordinate dimensions
- **THEN** the system preserves the location and evidence, labels any synthesized relationship or geometry as inferred, and does not present it as source fact.

## ADDED Requirements

### Requirement: Dependency-Aware Blueprint and Scene Generation
The system SHALL generate the 2D journey overview from normalized locations and validated relationships, then generate tactical scene drafts independently for selected locations. Overview generation SHALL not require unrelated per-location scene drafts, and scene generation SHALL not process the entire adventure when one location is selected. Each generated result SHALL retain its input stage revisions, model provenance, validation errors, and review status.

#### Scenario: Generating an overview with incomplete scenes
- **WHEN** normalized locations and relationship evidence are complete but one or more per-location scene stages are incomplete
- **THEN** the system generates an inspectable 2D overview and reports the incomplete scene stages without blocking the overview.

#### Scenario: Generating one location scene
- **WHEN** a user requests a tactical scene for a selected normalized location whose prerequisites are complete
- **THEN** the system generates and validates only that location's draft, labels model-proposed geometry as inferred, and leaves other locations unchanged.

#### Scenario: Scene prerequisites are unavailable
- **WHEN** the selected location lacks normalized evidence, required asset readiness, or a complete reviewed overview
- **THEN** scene generation is blocked with the missing prerequisite and no playable scene is activated.
