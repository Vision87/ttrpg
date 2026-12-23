# Design

## Context

The repository already has OpenSpec artifacts, an OpenSpec agent, and phase prompts for exploration, proposal, application, verification, and archiving. It lacks a shared review ledger and a coordinator contract for parallel review and repair.

## Goals / Non-Goals

**Goals:**

- Make coordinator, implementer, and reviewer boundaries explicit.
- Preserve OpenSpec as the scope and task source of truth.
- Make every finding traceable from evidence through fix or rejection.
- Support parallel read-only reviews and targeted reruns.

**Non-Goals:**

- No product runtime agent changes, remote inference, or new model provider.
- No automatic merge or bypass of repository tests.
- No requirement that every change use every reviewer role.

## Decisions

Use a coordinator-owned loop with immutable work packets and a review ledger:

```text
[OpenSpec tasks]
       |
       v
[coordinator packet] --> [single implementation owner]
       |                         |
       +--> [parallel read-only reviewers]
                                  |
                                  v
                         [deduplicated ledger]
                                  |
                 +----------------+----------------+
                 v                                 v
          [fix queue]                       [explicit rejection]
                 |                                 |
                 +---------------> [targeted rerun]
                                      |
                                      v
                              [clean full pass]
```

Each packet carries change identity, task scope, allowed files, relevant artifacts, validation commands, and exclusions. Each finding carries reviewer role, evidence, affected scope, recommendation, status, disposition rationale, and verification evidence. The coordinator assigns fixes; reviewers never edit.

Review roles are selected by affected area: correctness and regression review are baseline; architecture and contract/test review apply to structural or interface changes; security review applies to trust boundaries, credentials, permissions, uploads, or external services. A fix reruns impacted roles first, followed by a full applicable pass.

## Risks / Trade-offs

- [Reviewers produce conflicting preferences] -> Preserve each suggestion and require coordinator disposition rather than silent merging.
- [The loop never converges] -> Use a safety limit for escalation only; never treat the limit as success.
- [Parallel reviewers duplicate findings] -> Deduplicate by affected behavior and evidence while retaining reviewer attribution.
- [Coordinator context grows] -> Pass bounded packets and ledger summaries, not full repository history.

## Migration Plan

Add workflow guidance and prompt/agent definitions without changing existing product code. Adopt the coordinator loop for new changes first. Existing OpenSpec changes remain valid and can be reviewed using the new ledger when revisited. Rollback is removal of the new workflow guidance; OpenSpec artifacts and source changes remain unaffected.
