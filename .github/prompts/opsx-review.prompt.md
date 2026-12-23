---
description: "Run parallel read-only implementation reviews for an OpenSpec change"
---

Run the applicable implementation reviews for the selected OpenSpec change.

## Review boundary

Review the current worktree and approved change artifacts only. Do not edit,
stage, revert, or generate project files. Return findings to the coordinator.

Start every review with:

- **Change**: selected OpenSpec change and schema.
- **Scope**: task IDs and affected files under review.
- **Evidence**: exact source, test, artifact, or command output locations.
- **Recommendation**: one concrete correction or explicit statement that no issue was found.

## Parallel reviewer roles

Run these independent reviews against the same implementation state:

1. **Correctness and regression**: trace the changed behavior, error paths, state transitions, and backward compatibility.
2. **Architecture and scope**: compare boundaries, ownership, dependencies, and changed files with the design and non-goals.
3. **Contract and tests**: check public contracts, focused test coverage, validation commands, and task completion evidence.
4. **Security**: run when the change touches trust boundaries, credentials, permissions, uploads, external services, or untrusted input.

## Finding format

For each suggestion return:

```text
Finding: <stable id>
Reviewer: <role>
Status: open
Affected scope: <file, task, contract, or behavior>
Evidence: <specific location or command result>
Recommendation: <concrete correction>
Verification: <command or assertion that proves the correction>
```

Do not classify a suggestion as resolved. The coordinator records disposition,
assigns fixes to the single implementation owner, and decides when to rerun
affected reviewers and the final full review pass.
