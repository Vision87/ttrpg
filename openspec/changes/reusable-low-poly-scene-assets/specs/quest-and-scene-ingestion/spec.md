# Spec Delta

## ADDED Requirements

### Requirement: Manual review of unsupported text observations
The system SHALL retain each rejected text observation and its validation reason with its source passage and source revision for manual review. The user SHALL be able to discard an unsupported observation or correct its evidence using an exact source quote and resubmit it for deterministic validation. Invalid or unreviewed observations SHALL NOT be represented as source-supported. The system SHALL retain successful observations and expose unresolved observations and unrelated extraction or inference failures separately. Resolving all rejected observations SHALL clear only the corresponding evidence-review failure, reassemble the blueprint from retained validated results, and preserve other incomplete-stage errors. Previously stored failures without recoverable observations SHALL be retryable by rerunning text analysis.

#### Scenario: Correcting evidence
- **WHEN** a user replaces an unsupported quote with a quote found in the saved source passage
- **THEN** the system validates the correction, retains its source reference, and incorporates the observation in a revised blueprint

#### Scenario: Discarding an unsupported observation
- **WHEN** a user discards a rejected observation and no evidence-review items remain
- **THEN** the system rebuilds the blueprint without that observation and clears only the resolved evidence-review failure

#### Scenario: Other analysis failures persist
- **WHEN** evidence review is complete but extraction or inference remains incomplete
- **THEN** the blueprint remains partial and asset and playable-scene generation remain blocked

### Requirement: Reviewed low-poly asset proposals
The system SHALL allow users to request missing assets only for a complete blueprint. It SHALL generate proposals using bounded, validated procedural parts assembled into low-poly scene props, with no execution of model-generated code. It SHALL report failed or unsupported requests and allow retry without losing successful proposals. Draft proposals SHALL provide an inspection popup displaying a rotatable 3D turntable preview alongside component metadata, allow sequential browsing across generated proposals, and require explicit acceptance or rejection; only accepted proposals SHALL satisfy asset readiness.

#### Scenario: Complete blueprint has missing furniture
- **WHEN** a user requests missing visual assets for a complete blueprint containing unresolved furniture
- **THEN** the system produces validated draft low-poly proposals for requested components and presents their previews for review

#### Scenario: Previewing and accepting asset proposal in popup
- **WHEN** a user opens the asset preview popup for a generated proposal
- **THEN** the client presents a rotatable 3D view and component metadata, provides sequential navigation across generated proposals, and allows immediate acceptance or rejection

#### Scenario: Partial blueprint
- **WHEN** the blueprint is partial or source analysis has unresolved failures
- **THEN** asset generation and playable-scene generation remain blocked with an explanation

#### Scenario: Invalid proposal
- **WHEN** generated parts or resulting mesh fail validation
- **THEN** the system reports a retryable failure and does not accept or reuse the invalid asset
