# Spec Delta

## ADDED Requirements

### Requirement: Regenerating draft asset proposals
The system SHALL provide targeted regeneration for an unaccepted AI-generated asset proposal or component. A successful regeneration SHALL replace only that draft proposal, preserve its source and generation provenance, and remain unavailable for shared reuse until explicitly accepted.

#### Scenario: Regenerating an unsuitable draft asset
- **WHEN** a user requests regeneration for an unaccepted asset proposal
- **THEN** the system starts a background generation job and presents the validated replacement proposal with its metadata and preview state

#### Scenario: Regenerating all draft assets
- **WHEN** a user requests regeneration of all eligible draft asset proposals
- **THEN** the system processes each proposal independently, preserves successful existing drafts when another proposal fails, and reports per-proposal status

### Requirement: Protecting accepted generated assets
The system SHALL NOT silently replace an accepted shared asset revision, accepted journey asset, or reviewed scene reference. Regeneration of such an asset SHALL create a separate draft revision that requires explicit acceptance.

#### Scenario: Regenerating an accepted asset
- **WHEN** a user requests regeneration for an accepted generated asset
- **THEN** the system preserves the accepted revision and creates a separately reviewable draft with distinct identity or revision metadata

### Requirement: Safe asset regeneration
The system SHALL reject stale asset regeneration requests and SHALL retain the existing draft when generation, mesh validation, preview preparation, or persistence fails.

#### Scenario: Stale asset proposal
- **WHEN** the blueprint or component revision has changed since the proposal was created
- **THEN** the system rejects regeneration with a stale-revision diagnostic and does not overwrite the current proposal

#### Scenario: Invalid regenerated mesh
- **WHEN** regenerated procedural parts or the assembled mesh fail deterministic validation
- **THEN** the system reports a retryable failure and does not publish or reuse the invalid result
