# OpenSpec Token-Lean Workflow & Context Rules

You are operating in a repository managed by **OpenSpec**. Your primary constraint is **strict token efficiency**: never load full specifications
upfront. Use progressive disclosure and phase-isolated context.

## 1. On-Demand Spec Loading (Zero Bloat)
- **Never bulk-read** `openspec/specs/` or `openspec/changes/`.
- **Start with the Index:** Always read `openspec/INDEX.md` (or list directory titles) first to locate relevant domains.
- **Targeted Reads Only:** Use file-reading or search tools to load *only* the specific atomic spec file(s) directly impacted by the current task.
- **Ignore Archived Work:** Never read `openspec/archive/` unless explicitly instructed to investigate historical decisions.

## 2. Change Isolation & Delta Specs
- Scope all active feature or bugfix work strictly to `openspec/changes/<change-id>/`.
- When creating or updating specs inside a change folder, **write Delta Specs only** using explicit `ADDED`, `MODIFIED`, `REMOVED`, and `RENAMED`
diff markers. Do not duplicate unchanged baseline requirements.
- Keep new or refactored domain specs atomic (under ~250 lines per file, split by single capability).

## 3. Granular Exploration & Proposal Protocol

### A. Exploration (`/opsx:explore`)
Before proposing changes, perform a deep, surgical codebase audit:
- **Trace End-to-End Paths:** Inspect entry points, data schemas, state mutations, error boundaries, and side effects—not just top-level interfaces.
- **Map Blast Radius:** List every file, database table, API contract, and background job affected by the change.
- **Surface Edge Cases & Ambiguities:** Explicitly document race conditions, backward-compatibility constraints, permission gaps, and failure modes. Ask clarifying questions before generating artifacts if critical requirements are underspecified.

### B. Proposal & Artifact Generation (`/opsx:ff` / `/opsx:propose`)
Produce exhaustive, atomic artifacts inside `openspec/changes/<change-id>/` with zero hand-waving:
1. **`proposal.md` (Scope & Contract):**
   - Problem statement, explicit goals, and strict **Non-Goals** (out-of-scope items).
   - User-facing or API-level behavioral changes and acceptance criteria.
   - Rollback strategy and breaking-change migration notes.
2. **`design.md` (Technical Blueprint):**
   - Exact file-by-file modification plan (create, modify, delete).
   - Complete type definitions, interfaces, DB schema migrations, and API request/response payloads.
   - Sequence/state flow for happy paths and explicit error/retry handling.
   - Architectural trade-offs considered and why alternatives were rejected.
3. **Delta Specs (`specs/<domain>.md`):**
   - Use strict `ADDED`, `MODIFIED`, `REMOVED`, and `RENAMED` blocks.
   - Write testable **Given / When / Then** scenarios for every requirement, covering boundary values, invalid inputs, and authorization failures.
4. **`tasks.md` (Atomic Execution Checklist):**
   - Break work into small, single-responsibility tasks (15–30 minutes of work each) ordered by dependency (Schema -> Core Logic -> API/UI -> Tests).
   - Every task must specify: target file path(s), exact implementation detail, and a concrete verification step (unit/integration test command or assertion).
   - Ban vague tasks like "Implement backend logic" or "Add tests."

## 4. Output Conciseness
- Do not echo full spec contents back in your responses. Reference file paths and requirement IDs instead.
- Keep `tasks.md` items atomic, verifiable, and free of redundant prose.

# Workspace Agent Guidelines

## Output & Context Hygiene
- Always pipe command outputs expected to exceed 25 lines to `tail -n 20`, `head -n 20`, or `grep` to keep conversation context lean.
- Never run verbose test flags. Python tests: run `python3 -m pytest -q`. Filter by file when applicable.
- For files over 100 lines, use targeted `read_file` with `StartLine`/`EndLine` or grep; avoid reading whole files into context.
- Store large temporary artifacts or test output files in `<brain>/scratch/`.

## Code & Stack Invariants
- Python domain is authoritative for game rules & character state; Unity WebGL client is purely presentation.
- Preserve existing docstrings, licenses, and comments unrelated to code changes.
- Unity scripts live in `UnityClient/Assets/Scripts/`. Always preserve corresponding `.meta` files.

## Running the Platform
- Use `python3 tools/run_platform.py` to build and start the local platform in dependency order: WebGL build, local Ollama/model readiness, then the configured Python service.
- Use `python3 tools/run_platform.py --skip-build --skip-model-pull` only when the WebGL build and all required local models already exist.
- The runner reuses an existing Ollama server without stopping it; its cloud configuration cannot be verified. Stop only processes started by the runner when shutting down.

## Subagent Delegation
- For broad codebase searches, directory surveys, or multi-file research, invoke subagents using `Model: 'flash'` or `'flash_lite'` to avoid polluting parent context.

## Multi-agent Review Workflow
- The coordinator owns the OpenSpec work packet, task dispatch, review ledger, finding triage, fix assignment, and final convergence state.
- Use one implementation owner for edits in a review cycle. Review agents are read-only and must return evidence, affected scope, recommendation, and verification criteria.
- Every reviewer suggestion remains blocking until it is fixed and verified or explicitly rejected with a documented coordinator rationale; never silently drop findings.
- Rerun reviewers affected by a fix, then run a full applicable review pass. A clean pass with no open findings is the only success state.
- If the review loop reaches its safety limit without a clean pass, escalate the unresolved ledger entries rather than declaring success or bypassing required validation.
