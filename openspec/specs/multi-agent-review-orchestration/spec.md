# multi-agent-review-orchestration Specification

## Purpose

Coordinates bounded implementation work with independent review agents so changes converge through auditable fixes, explicit dispositions, and verified evidence.

## Requirements

### Requirement: Coordinator owns the development loop
The workflow SHALL assign one coordinator responsibility for scope, task dispatch, finding triage, fix assignment, and final convergence state.

#### Scenario: Starting an implementation change
- **WHEN** an OpenSpec change enters implementation
- **THEN** the coordinator creates a bounded work packet from the approved tasks and assigns implementation and review work without expanding the approved scope.

### Requirement: Reviews run independently with explicit evidence
The workflow SHALL run applicable read-only reviewers independently and SHALL require each finding to identify affected scope, evidence, and a concrete recommendation.

#### Scenario: Reviewing a completed task
- **WHEN** implementation work is ready for review
- **THEN** applicable correctness, architecture, contract/test, and security reviewers inspect the same change state and return independently attributable findings.

### Requirement: Every reviewer suggestion blocks convergence
The workflow SHALL keep every reviewer suggestion open until it is fixed and verified or explicitly rejected with a documented rationale and coordinator disposition.

#### Scenario: Reviewer reports a defect
- **WHEN** a reviewer reports an actionable or optional suggestion
- **THEN** the coordinator records the finding, assigns a fix or disposition, and SHALL NOT mark the review cycle clean while the finding remains unresolved.

### Requirement: Review loops terminate only on clean evidence
The workflow SHALL rerun affected reviewers after fixes and SHALL declare success only after a full applicable review pass produces no open findings; if a safety limit is reached, it SHALL escalate rather than claim success.

#### Scenario: Fix changes an adjacent contract
- **WHEN** an implementation fix affects files or behavior covered by another reviewer
- **THEN** the coordinator reruns that reviewer and the final pass includes all applicable reviewers before completion is reported.
