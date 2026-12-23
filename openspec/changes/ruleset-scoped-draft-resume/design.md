# Design

## Context

See proposal.md and the saved-draft requirements. The client lists drafts through the Python service. Draft records and finalized characters are stored separately; pending generated portrait candidates are scoped by draft, while applied generated portraits are stored in a shared library.

## Goals / Non-Goals

**Goals:**
- Confirm deletion of one selected draft and remove only its pending candidates.
- Keep deletion available even if the draft's package version cannot be loaded.

**Non-Goals:**
- Delete finalized character records or shared-library portraits.
- Change draft formats or package metadata.

## Decisions

- Add a red X beside each draft row and use the shared centered deletion-confirmation dialog. Keep the row visible until the user confirms; Cancel sends no request. Either choice closes the dialog. On success remove the row, and on failure retain it and display the service error.
- Add `DELETE /api/drafts/{draft_id}` to the WebGL HTTP handler and creation service. Handle this route before workflow loading so package-version validation cannot block deletion. Validate the ID and delete only from the drafts collection.
- Verify the draft exists, remove its pending candidate files using the portrait store's validated draft-area path, then remove the draft record. Return an explicit success response. Do not remove finalized records or `generated_portraits/library` assets.

## Risks / Trade-offs

- [Candidate cleanup or record removal fails] -> Keep the draft record available, report an error, and make cleanup retryable; cleanup affects only pending candidate data.
- [A draft ID is malformed or points outside storage] -> Reuse the store and portrait-storage ID/path validation; never follow a symlink outside their data roots.

## Migration Plan

No migration is required. Existing draft records can be deleted without loading their ruleset package.
