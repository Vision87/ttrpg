# Spec Delta

## ADDED Requirements

### Requirement: Ruleset-scoped saved draft discovery
The system SHALL offer saved-draft resumption from the selected game's creation-options view rather than the unfiltered ruleset-selection view. The saved-draft list SHALL contain only drafts associated with the selected ruleset, and returning from the list SHALL restore that game's creation options.

#### Scenario: Resume entry follows game selection
- **WHEN** a user selects a ruleset and reaches its creation-options view
- **THEN** the user can open saved drafts from that view, and the ruleset-selection view does not offer a global saved-draft list.

#### Scenario: Filter drafts by the selected ruleset
- **WHEN** a user opens saved drafts from a ruleset's creation-options view
- **THEN** the list contains only saved drafts associated with that ruleset.

#### Scenario: No saved drafts match the selected ruleset
- **WHEN** a user opens saved drafts for a ruleset with no saved drafts
- **THEN** the list displays an empty state for that ruleset and provides navigation back to its creation options.

#### Scenario: Return to the selected game's creation options
- **WHEN** a user leaves the saved-draft list
- **THEN** the system returns to the creation-options view for the same selected ruleset.

### Requirement: Confirmed saved-draft deletion
The system SHALL provide a red X delete action at the right side of each saved-draft row and SHALL require explicit confirmation in a centered dialog before requesting deletion. A confirmed deletion SHALL remove the saved draft and its pending portrait candidates, but SHALL NOT delete finalized character records or portraits in the shared generated-portrait library. Deletion SHALL remain available when the draft's referenced package version is unavailable. On success, the client SHALL remove the draft from the list; on failure, it SHALL keep the draft visible and report the error.

#### Scenario: Confirming draft deletion
- **WHEN** a user selects the delete action for a saved draft
- **THEN** the client identifies that draft in a centered dialog and offers Delete and Cancel without changing saved data before confirmation; either choice closes the dialog.

#### Scenario: Canceling draft deletion
- **WHEN** a user cancels the deletion confirmation
- **THEN** the draft remains available and no deletion is requested.

#### Scenario: Deleting a saved draft
- **WHEN** a user confirms deletion for a saved draft
- **THEN** the service removes that draft and its pending portrait candidates, preserves finalized characters and shared-library portraits, and the client removes the draft row.

#### Scenario: Deleting a draft with an unavailable package version
- **WHEN** a user confirms deletion for a draft whose recorded package version is unavailable
- **THEN** the service deletes the draft without requiring that package version to load.

#### Scenario: Reporting a draft deletion failure
- **WHEN** the service cannot delete a draft or its pending portrait candidates
- **THEN** the client keeps the draft visible and reports the failure.
