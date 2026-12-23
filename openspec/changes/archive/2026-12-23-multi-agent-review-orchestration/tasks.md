# Tasks

## 1. Coordinator and handoff contract

- [x] 1.1 Define the coordinator work packet and review-ledger fields in `.github/agents/` guidance, including scope, allowed files, evidence, owner, finding status, disposition, and verification; verify the required fields are present with `rg -n "work packet|review ledger|disposition|verification" .github/agents AGENTS.md`.
- [x] 1.2 Document coordinator ownership, single implementation path, reviewer read-only boundaries, and escalation behavior in `AGENTS.md`; verify formatting with `git diff --check -- AGENTS.md`.

## 2. Review-agent workflow

- [x] 2.1 Add or update prompts under `.github/prompts/` for parallel correctness, architecture, contract/test, and conditional security reviews with structured findings; verify each prompt contains scope, evidence, recommendation, and read-only constraints with `rg -n "evidence|recommendation|read-only|scope" .github/prompts`.
- [x] 2.2 Add the coordinator workflow instructions under `.github/agents/` so it dispatches reviewers, deduplicates findings, assigns fixes, and reruns impacted reviewers before a full clean pass; verify the workflow documents the clean-pass and escalation states with `rg -n "clean|rerun|escalat|open finding" .github/agents`.

## 3. OpenSpec integration and validation

- [x] 3.1 Connect the coordinator workflow to OpenSpec task status and require review evidence before marking implementation tasks complete; verify references to `openspec status`, task checkboxes, and validation are present with `rg -n "openspec status|tasks\\.md|validate" .github/agents .github/prompts`.
- [x] 3.2 Add focused contract checks for the review packet, finding dispositions, reviewer selection, and convergence rule without changing product runtime behavior; verify with `python3 -m pytest -q tests/agent_workflow_test.py`.

## 4. Integration verification

- [x] 4.1 Validate the complete change artifacts and confirm no unrelated files are modified by the workflow configuration; verify with `openspec validate multi-agent-review-orchestration --type change --strict --no-interactive && git diff --check`.
