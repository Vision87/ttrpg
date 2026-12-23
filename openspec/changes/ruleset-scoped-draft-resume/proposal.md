# Proposal

## Why

The global saved-draft entry appears before a user chooses a game, so it presents drafts from unrelated rulesets together. Moving resume into the selected game's creation view makes the list relevant; adding safe deletion lets users remove drafts they no longer need.

## What Changes

- Move the saved-draft entry from ruleset selection to the selected game's creation/template view.
- Show only saved drafts whose ruleset matches the selected game.
- Return from the draft list to that game's creation/template view.
- Add a per-draft delete action with explicit confirmation.
- Delete the draft and its pending portrait candidates, but preserve finalized characters and shared-library portraits.
- Allow draft deletion even when its recorded package version is unavailable.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `character-creation`: Scope saved-draft discovery and resumption to the selected ruleset, and support confirmed deletion of saved drafts.

## Impact

Update the Unity character-creation screens, Python creation service, draft store, and generated-portrait storage. Add a draft deletion API operation; no new dependencies or package changes are expected.
