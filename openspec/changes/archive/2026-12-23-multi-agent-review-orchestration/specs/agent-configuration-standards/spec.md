# Spec Delta

## ADDED Requirements

### Requirement: Agent handoffs use bounded evidence packets
Workspace agent guidance SHALL require phase handoffs to identify the approved scope, source evidence, changed files, validation performed, open findings, and next owner.

#### Scenario: Passing work from exploration to implementation
- **WHEN** exploration or planning completes
- **THEN** the next agent receives a bounded handoff containing the approved change scope, relevant artifacts, evidence locations, and explicit exclusions.

### Requirement: Reviewers remain read-only
Workspace agent guidance SHALL separate read-only review responsibilities from the coordinator or implementation owner that applies fixes.

#### Scenario: Parallel review of one implementation
- **WHEN** multiple reviewers inspect an implementation
- **THEN** reviewers SHALL report findings without editing project files, and fixes SHALL be routed through the designated coordinator-owned implementation path.
