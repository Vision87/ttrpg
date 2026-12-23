# Spec Delta

## MODIFIED Requirements

### Requirement: Narrative Text and PDF Adventure Ingestion
The system SHALL ingest plain text or PDF adventure documents, retain the imported source locally, and produce a narrative manifest containing supported metadata, objectives, NPCs, locations, and scene evidence. Deterministic evidence SHALL be extracted without model inference where possible. Model-derived analysis SHALL run as bounded, source-grounded stages whose outputs use stable identifiers and retain source references. Unknown values SHALL remain unspecified, and invalid model output SHALL be reported without being presented as fact.

WebGL PDF uploads SHALL be limited to 8 MiB; larger files SHALL be rejected with a clear error.

#### Scenario: Ingesting an adventure document
- **WHEN** a user submits adventure text or uploads an adventure PDF
- **THEN** the system persists the source and produces a manifest from deterministic parsing and completed analysis stages, identifying any incomplete stages instead of fabricating missing values.

#### Scenario: A narrow analysis stage fails
- **WHEN** one model analysis stage returns invalid output or cannot complete
- **THEN** successful independent stages remain available, the failed stage reports a retryable error, and dependent stages are not presented as complete.

#### Scenario: Adventure describes a range
- **WHEN** an adventure specifies a supported level or party-size range
- **THEN** the level range is displayed as advisory, while the user can choose a party size within its range and the service validates the choice.

#### Scenario: Legacy source is unavailable
- **WHEN** an older import has no retained text or source PDF
- **THEN** the client identifies its saved description as incomplete and indicates that re-import is needed for complete text.

## ADDED Requirements

### Requirement: Dependency-Aware Narrative Analysis
The system SHALL expose progress for separate analysis stages covering metadata and objectives, locations and aliases, NPCs and encounters, per-location environmental evidence, and cross-reference relationships. Each stage SHALL retain its status, source revision, model provenance when applicable, validated result, and error. A stage SHALL be eligible to run only when its declared prerequisites are complete.

#### Scenario: Retrying one failed stage
- **WHEN** a user retries a failed narrative-analysis stage whose prerequisites are complete
- **THEN** the system reruns only that stage, preserves unrelated completed results, and invalidates only dependent results if the new output changes.

#### Scenario: Dependent stage is blocked
- **WHEN** a prerequisite stage is incomplete or failed
- **THEN** the dependent stage is reported as blocked with the prerequisite reason and cannot be reported as complete.
