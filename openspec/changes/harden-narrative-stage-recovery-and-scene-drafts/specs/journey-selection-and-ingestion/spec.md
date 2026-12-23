# Spec Delta

## MODIFIED Requirements

### Requirement: Narrative Text and PDF Adventure Ingestion
The system SHALL ingest plain text or PDF adventure documents, retain the imported source locally, and produce a narrative manifest containing supported metadata, objectives, NPCs, locations, scene evidence, and source-grounded NPC interaction responses. Deterministic parsing SHALL provide metadata when recognizable labels or introductory prose are present. Model stages SHALL omit unsupported values rather than emitting fabricated titles, null placeholders, or empty evidence. Unknown values SHALL remain unspecified, and invalid evidence-backed output SHALL be reported without being presented as fact.

WebGL PDF uploads SHALL be limited to 8 MiB; larger files SHALL be rejected with a clear error.

#### Scenario: Ingesting an adventure document
- **WHEN** a user submits adventure text or uploads an adventure PDF
- **THEN** the system SHALL parse and persist an adventure manifest containing supported metadata, objectives, NPCs, locations, interaction data, and tactical scene evidence.

#### Scenario: Adventure describes a range
- **WHEN** an adventure specifies a supported level or party-size range
- **THEN** the level range is displayed as advisory, while the user can choose a party size within its range and the service validates the choice.

#### Scenario: Ingesting a narrative fragment without adventure metadata
- **WHEN** a user submits text containing a room and NPC description but no adventure title, level, party size, or objective
- **THEN** the system SHALL retain the room and NPC evidence, complete metadata with unspecified values, and SHALL NOT use a room name as an adventure title.

#### Scenario: Preserving NPC interaction dialogue
- **WHEN** source text describes what an NPC says after a stated interaction
- **THEN** the manifest SHALL retain the response text with its trigger and supporting source evidence.

#### Scenario: Invalid unsupported model placeholders
- **WHEN** a model returns null, empty, or evidence-free values for unsupported metadata
- **THEN** the system SHALL omit those values or report a recoverable warning, and SHALL NOT treat them as sourced facts.

#### Scenario: Legacy source is unavailable
- **WHEN** an older import has no retained text or source PDF
- **THEN** the client identifies its saved description as incomplete and indicates that re-import is needed for complete text.

## ADDED Requirements

### Requirement: Contextual Narrative Entity Linking
The system SHALL resolve extracted NPCs and encounter entities against normalized location names and aliases. It SHALL preserve contextual placement phrases separately from location identity, attach an entity automatically only when the location match is exact or uniquely supported by its evidence, and retain unresolved entities for review when multiple locations are possible.

#### Scenario: Linking an entity by contextual placement
- **WHEN** an NPC is described as being “in front of the fireplace” inside a single extracted room
- **THEN** the system SHALL link the NPC to that room while preserving “in front of the fireplace” as placement context.

#### Scenario: Ambiguous entity location
- **WHEN** an entity’s evidence could belong to more than one normalized location
- **THEN** the entity SHALL remain unresolved or flagged for review rather than being assigned arbitrarily.

### Requirement: Recoverable Narrative Stage Output
The system SHALL distinguish unsupported omissions from invalid sourced claims. A stage with no supported values SHALL be allowed to complete with an empty result, while malformed evidence-backed values SHALL remain retryable and SHALL block only stages that depend on them.

#### Scenario: Empty metadata stage
- **WHEN** a metadata pass finds no supported metadata
- **THEN** it SHALL complete with an empty metadata collection and SHALL NOT block independent location, entity, or evidence stages.

#### Scenario: Retrying malformed sourced output
- **WHEN** a stage returns malformed evidence-backed output
- **THEN** the stage SHALL retain its error and support targeted retry without discarding unrelated completed stages.
