# Spec Delta

## ADDED Requirements

### Requirement: Regenerating draft journey content
The system SHALL provide targeted regeneration for AI-generated narrative stages, blueprints, and scene drafts. Regeneration SHALL create a new draft from the current source and dependency revisions, replace only the unaccepted draft result, and retain provider, model, source, and revision provenance.

#### Scenario: Regenerating one failed content stage
- **WHEN** a user requests regeneration for a failed or unsuitable narrative, blueprint, or scene draft
- **THEN** the system starts a background job for that stage, reports progress and errors, and exposes the replacement draft when validation succeeds

#### Scenario: Regenerating all draft content
- **WHEN** a user requests regeneration of all eligible draft content
- **THEN** the system processes stages in dependency order, skips stages blocked by unresolved prerequisites, and reports each stage independently

#### Scenario: Reviewed content is protected
- **WHEN** a journey has accepted content or a reviewed scene
- **THEN** regeneration SHALL NOT replace it implicitly and SHALL either create a separate draft or report that explicit review is required

### Requirement: Safe content regeneration requests
The system SHALL reject regeneration requests whose source or prerequisite revisions no longer match the draft being regenerated. It SHALL preserve the current valid draft when a regeneration job fails, is cancelled, or returns invalid output.

#### Scenario: Stale regeneration request
- **WHEN** a regeneration request references an obsolete source or dependency revision
- **THEN** the system rejects it with a retryable stale-revision diagnostic and leaves the current draft unchanged

#### Scenario: Failed replacement
- **WHEN** regenerated content fails deterministic validation or local-model execution
- **THEN** the system records the failure and keeps the previous valid draft available
