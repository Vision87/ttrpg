# Proposal

## Why

The repository has OpenSpec planning and implementation prompts, but implementation review is still largely single-agent and lacks a durable handoff model. A coordinator-led review swarm can catch correctness, contract, architecture, test, and security issues earlier while keeping fixes auditable.

## What Changes

- Add a coordinator workflow that dispatches bounded implementation and review work from OpenSpec tasks.
- Run independent read-only review agents in parallel, with security review selected for changes that cross trust boundaries.
- Record every finding with its reviewer, evidence, severity, disposition, and verification result.
- Require every reviewer suggestion to be fixed or explicitly rejected with a documented rationale.
- Route accepted fixes through a coordinator-owned implementation queue, then rerun affected reviewers until a clean full pass.
- Escalate unresolved findings after a safety limit instead of declaring false convergence.

## Capabilities

### New Capabilities

- `multi-agent-review-orchestration`: Coordinates implementation, parallel review, finding disposition, repair loops, and convergence evidence.

### Modified Capabilities

- `agent-configuration-standards`: Extend workspace agent standards with coordinator ownership, reviewer boundaries, handoff packets, and blocking review dispositions.

## Impact

The change affects `.github/agents/`, `.github/prompts/`, `AGENTS.md`, OpenSpec workflow guidance, and review-oriented tests or validation checks. It does not change product runtime AI behavior, public game data contracts, or local Ollama model routing.
