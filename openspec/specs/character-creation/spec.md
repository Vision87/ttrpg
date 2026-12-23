# Character Creation Specification

## Purpose

Provides a rules-aware character creation experience for D&D 3.5 that serves beginners through templates while preserving complete control for expert and homebrew-oriented users.

## Requirements

### Requirement: Guided character creation
The system SHALL guide a user through race, class levels, ability scores, skills, feats, spells, equipment, appearance, and presentation choices while recalculating dependent options and derived statistics after each change.

#### Scenario: Beginner creates a character from a ruleset template
- **WHEN** a user selects a package-provided character template
- **THEN** the system SHALL create an editable draft with the template's choices and recommendations, identify template-derived values, and validate the resulting character against the active campaign policy.

#### Scenario: Expert starts from scratch
- **WHEN** a user chooses expert creation
- **THEN** the system SHALL expose the full available choice set without requiring a template, while still showing prerequisites, warnings, and derived-statistic explanations.

### Requirement: Rules-aware choice validation
The system SHALL show available, unavailable, and homebrew-overridden choices with the prerequisite or compatibility reason for each choice.

#### Scenario: A feat prerequisite is not met
- **WHEN** a user views a feat whose prerequisites the current character does not satisfy
- **THEN** the system SHALL show the unmet prerequisites and SHALL prevent finalization unless the campaign policy explicitly allows the user to record a homebrew override.

#### Scenario: Homebrew override is enabled
- **WHEN** a user selects a choice that violates a standard prerequisite under a homebrew-friendly policy
- **THEN** the system SHALL preserve the choice, mark the violation as a warning, and include the override in the character's dependency and validation records.

### Requirement: Ruleset-specific skill allocation
The system SHALL represent and validate skill choices according to the active ruleset's skill model rather than applying one game's ranks or costs to another game.

#### Scenario: Allocating level-one D&D 3.5 skill ranks
- **WHEN** a user allocates skills for a level-one D&D 3.5 character
- **THEN** the system calculates the skill-point budget from class, Intelligence, and the human bonus, charges one point per class-skill rank and two per cross-class rank, allows half-ranks only where permitted, enforces the applicable rank caps, and requires the full budget to be allocated before finalization

#### Scenario: Selecting Dark Heresy trained skills
- **WHEN** a user selects skills for a Dark Heresy 1st-edition character
- **THEN** the system records trained skills as selections without assigning D&D-style numeric ranks and identifies skills that require training

### Requirement: Searchable rules-aware feat selection
The system SHALL provide named feats from the D&D 3.5 core SRD catalog and explain prerequisite failures while allowing the user to switch between viewing the full catalog and only currently eligible choices. The feat field SHALL enforce the active ruleset's level-appropriate maximum selection count, and the client SHALL display the number of remaining feat selections.

#### Scenario: Viewing the complete feat catalog
- **WHEN** a user opens the D&D 3.5 feat step
- **THEN** the system presents the named feats in the supported core SRD catalog and allows the user to search the list by feat name

#### Scenario: Showing unavailable feats and their requirements
- **WHEN** the user views all feats and the character does not meet one or more prerequisites
- **THEN** the system keeps the feat visible, identifies it as unavailable, and explains each unmet or unsupported prerequisite

#### Scenario: Filtering to eligible feats
- **WHEN** a user switches the feat list to eligible-only mode
- **THEN** the system hides feats whose prerequisites are unmet or unsupported while retaining any already selected feat so it can be reviewed or removed

#### Scenario: Selecting the level-one feat allowance
- **WHEN** a user creates a new D&D 3.5 character at level 1
- **THEN** the system allows one feat selection, displays the selected and remaining count, and prevents adding another feat after the allowance reaches zero

### Requirement: Character and template provenance
The system SHALL distinguish explicit user choices, template recommendations, calculated values, and homebrew overrides in the character draft and final review.

#### Scenario: User changes a template recommendation
- **WHEN** a user edits a value supplied by a template
- **THEN** the system SHALL mark the value as user-selected and SHALL allow the user to restore the template recommendation without resetting unrelated choices.

### Requirement: Appearance and presentation configuration
The system SHALL allow a character creator to configure identity, portrait, 2D token, 3D appearance, equipment visuals, animation style, sounds, and effects independently from the character's mechanical rules. Portrait selection SHALL use a full-screen, vertically scrollable image grid of portraits compatible with the active game. The number of grid columns SHALL adapt to the available screen width. Selecting an image SHALL immediately apply its stable asset reference and close the picker. Source and license details SHALL remain inspectable for the selected portrait.

#### Scenario: User previews a configured character
- **WHEN** a user changes an appearance or presentation choice
- **THEN** the system SHALL update the character preview and SHALL leave mechanical choices unchanged unless the user explicitly edits equipment or another rules field.

#### Scenario: Browsing portraits for the active game
- **WHEN** a user opens the portrait picker during character creation
- **THEN** the system SHALL fill the available screen with an image-only grid of portraits from the base collection and compatible bundled expansion collections, provide vertical scrolling when needed, adapt the column count to the screen width, and support pointer or touch selection.

#### Scenario: Selecting a portrait
- **WHEN** a user selects a portrait image
- **THEN** the system SHALL immediately save its stable asset reference to the character presentation and close the picker.

#### Scenario: Closing without selecting a portrait
- **WHEN** a user closes the picker without selecting an image
- **THEN** the system SHALL retain the previously saved portrait.

#### Scenario: Inspecting the selected portrait
- **WHEN** a user views the selected portrait's details in appearance configuration
- **THEN** the system SHALL expose its collection, source, attribution, and license information.

#### Scenario: Resuming a portrait selection
- **WHEN** a user resumes a draft with a selected portrait
- **THEN** the system SHALL restore the same versioned portrait reference and SHALL NOT alter mechanical choices.

### Requirement: Male/female visual presentation step
The system SHALL provide a system-owned visual gender-presentation step as the first step for every supported character-creation flow, before the active ruleset package's declared steps. New drafts SHALL require one of two values, `male` or `female`, as visual presentation data separate from mechanical character choices. The client SHALL show two large, square buttons with the corresponding symbols and accessible text labels. The service SHALL persist and validate the selection with the draft.

#### Scenario: New draft requires a visual presentation choice
- **WHEN** a user starts a new character draft
- **THEN** the first step shows the male and female symbol buttons before the package-defined steps, and the user cannot continue until selecting one.

#### Scenario: Selection affects presentation but not mechanics
- **WHEN** a user selects or changes the visual gender presentation
- **THEN** the draft stores the selection as presentation data and updates the avatar preview without changing mechanical choices or derived statistics.

#### Scenario: Rejecting an unsupported presentation value
- **WHEN** a client submits a visual gender-presentation value other than `male` or `female`
- **THEN** the service rejects the update and does not persist the unsupported value.

### Requirement: Independent appearance color regions
The character creator SHALL let users choose colors independently for upper clothing, trousers, clothing accents, and eye irises in addition to the existing skin and hair colors. Changing one region's color SHALL update only that region in the preview. Eye whites and pupils SHALL remain fixed. The service SHALL validate and persist selected colors with the draft and restore them when the draft is resumed.

#### Scenario: Upper clothing and trousers use separate colors
- **WHEN** a user selects different colors for upper clothing and trousers
- **THEN** the preview shows each selected color on its corresponding clothing region without changing the other region, skin, hair, or accents.

#### Scenario: Clothing accents are independently colored
- **WHEN** a user selects a color for clothing accents
- **THEN** the preview applies it to clothing accents without recoloring upper clothing, trousers, or unrelated props.

#### Scenario: Eye iris color is customized
- **WHEN** a user selects an eye color
- **THEN** the preview applies it to the irises while eye whites and pupils retain their fixed colors.

#### Scenario: Color selections persist across draft resumption
- **WHEN** a user saves or resumes a draft with customized color regions
- **THEN** the service preserves and restores each region's selected color independently.

#### Scenario: Draft predates independent clothing and eye colors
- **WHEN** a user resumes a draft that has no saved trouser or iris color
- **THEN** the preview uses the existing saved skin, hair, clothing, and accent colors and uses palette defaults for the unconfigured trouser and iris regions.

#### Scenario: Existing client omits the new color fields
- **WHEN** a client submits the established skin, hair, clothing, and accent color fields without trouser or iris fields
- **THEN** the service accepts the request and does not erase any already-saved trouser or iris colors.

### Requirement: Race-specific skin, hair, and iris palettes
The character creator SHALL provide a dedicated set of skin, hair, and iris color options for every selectable base race and subrace. The creator SHALL show only the options for the full selected race choice, and the service SHALL reject any submitted skin, hair, or iris color that is not in that choice's palette. The service SHALL persist these colors independently by full race choice and restore them when that choice is selected again.

#### Scenario: Race choice filters appearance color options
- **WHEN** a user selects a base race or subrace
- **THEN** the creator shows only that exact choice's skin, hair, and iris options.

#### Scenario: Appearance colors are restored for a race choice
- **WHEN** a user customizes skin, hair, or iris colors for one race choice, selects another choice, and later returns
- **THEN** the first choice's saved colors are restored without affecting the second choice's colors.

#### Scenario: API rejects a color outside the active race palette
- **WHEN** a client submits a skin, hair, or iris color that is not available for the active race choice
- **THEN** the service rejects the update and does not persist the unavailable color.

#### Scenario: Legacy colors migrate to the active race choice
- **WHEN** a draft has shared or base-profile appearance colors but no values for the active full race choice
- **THEN** the service migrates only colors allowed by that choice's palette, and does not apply legacy colors that are unavailable for it.

### Requirement: Interactive 3D paper-doll turntable preview
The character-creation interface SHALL present an interactive 3D paper-doll turntable preview rendered from the draft's authoritative `model_recipe`. The preview SHALL render to an isolated off-screen texture displayed within the creation workflow layout, update in real-time as the user modifies race, class, or equipment choices, and allow the user to drag to rotate the character 360 degrees and zoom the camera.

#### Scenario: Real-time update on race selection
- **WHEN** a user selects or changes a race option in the creation flow
- **THEN** the client updates the 3D paper doll to reflect the new race's silhouette and bone scales without requiring manual page refresh or navigation.

#### Scenario: Real-time update on equipment selection
- **WHEN** a user purchases or equips an item in the equipment step
- **THEN** the client updates the 3D paper doll with the corresponding armor slice or socketed weapon prop.

#### Scenario: User rotates the 3D character
- **WHEN** a user drags horizontally across the 3D turntable preview viewport
- **THEN** the character rotates around its vertical axis to display front, side, and rear views.

#### Scenario: Presentation fallback when 3D preview is unavailable
- **WHEN** 3D WebGL rendering of the turntable fails or is unsupported
- **THEN** the character creation interface preserves all creation controls and falls back gracefully without blocking draft progression or saving.

### Requirement: User-requested portrait generation
The system SHALL let a user enter an optional portrait description and explicitly request portrait generation from the appearance configuration. The generation request SHALL combine the description with visual-only details from the active character draft, including race or species, class, selected gear, appearance choices, and the selected male or female visual gender presentation when present, and SHALL NOT include unrelated mechanical values such as ability scores or skill ranks. The local Python service SHALL send the resulting prompt to a configured ComfyUI image-generation service and MAY use a configured local Ollama model to refine the prompt. Before submission, the system SHALL identify the configured local services and disclose the character details that will be sent to each, including the selected visual gender presentation. Generation SHALL NOT occur automatically when a draft is opened, changed, or saved. Service configuration SHALL remain outside the Unity WebGL client.

#### Scenario: Generating a portrait from a character draft
- **WHEN** a user enters a description and requests portrait generation
- **THEN** the system optionally refines a prompt from the description and visual-only draft details, including the selected gender presentation when present, with Ollama, sends the resulting prompt to ComfyUI, and returns a candidate image

#### Scenario: Generating without an additional description
- **WHEN** a user requests portrait generation without entering a description
- **THEN** the system generates a candidate from the visual-only details of the current draft

#### Scenario: Ollama prompt refinement is unavailable
- **WHEN** Ollama prompt refinement is not configured or fails
- **THEN** the system uses a deterministic prompt from the description and visual-only draft details and continues the ComfyUI generation request

#### Scenario: Reviewing generation data disclosure
- **WHEN** a user is about to submit a portrait generation request
- **THEN** the system identifies ComfyUI and whether Ollama prompt refinement is enabled, and describes the character details that will be sent to each service, including the selected visual gender presentation when present

#### Scenario: Omitting an unset presentation from the prompt
- **WHEN** a user requests portrait generation for a draft without a selected visual gender presentation
- **THEN** the system omits a gender descriptor and continues using the other available visual details

#### Scenario: Previewing a generated portrait
- **WHEN** portrait generation succeeds
- **THEN** the system displays the candidate for preview and retains the previously selected portrait until the user explicitly chooses to use the candidate

#### Scenario: Discarding a generated portrait
- **WHEN** a user discards a generated candidate
- **THEN** the candidate is not applied to the character and the previously selected portrait remains unchanged

#### Scenario: ComfyUI is unavailable or generation fails
- **WHEN** ComfyUI is not configured or a generation request fails
- **THEN** the system displays an actionable error and preserves the previously selected portrait

### Requirement: Persisting generated portraits with provenance
The system SHALL store an applied generated portrait in local application data with a stable reference associated with its character draft. The system SHALL keep generated portraits separate from bundled portrait collections and SHALL retain available generation provenance, including the ComfyUI workflow and image model identifiers, any Ollama model used, and applicable source or usage terms. Resuming a draft SHALL restore the same generated portrait reference and image without changing mechanical character choices.

#### Scenario: Applying and resuming a generated portrait
- **WHEN** a user applies a generated portrait and later resumes the draft
- **THEN** the system restores the applied image from its stable reference and leaves the character's mechanical choices unchanged

#### Scenario: Inspecting generated portrait provenance
- **WHEN** a user views provenance for an applied generated portrait
- **THEN** the system exposes the available generation source and usage-term information without presenting the image as a bundled portrait-pack asset

### Requirement: Character finalization
The system SHALL provide a final validation report before saving a character and SHALL retain the package versions, explicit choices, derived values, overrides, and presentation references used to create it.

#### Scenario: Final validation reports a warning
- **WHEN** a character contains an allowed homebrew override
- **THEN** the system SHALL permit saving only after displaying the warning and SHALL retain that warning in the character record.

### Requirement: Interactive package-driven character creation
The system SHALL provide a browser-based character creation flow backed by the active ruleset package and an authoritative Python service. The resolved flow SHALL begin with a system-owned visual gender-presentation step, followed by the active package's ordered creation steps without changing their order. The system-owned step SHALL be available for every supported ruleset and SHALL preserve the existing distinction between mechanical choices and presentation settings. The flow SHALL support template-based and from-scratch drafts, display package-provided choices and validation feedback, and preserve the package's versions and definitions. The client SHALL provide navigation across the resolved flow, allow direct selection of any step, and save edits on the current step before changing steps. The service SHALL accept only a step declared in the resolved flow for the active draft and SHALL preserve the draft's choices when its current step changes. Navigation SHALL NOT bypass review or finalization validation.

#### Scenario: Starting creation with an installed ruleset
- **WHEN** a user selects an installed ruleset that provides valid creation-flow metadata
- **THEN** the client displays the system-owned visual gender-presentation step before that package's ordered creation steps, and the service creates a draft using the package's version and definitions

#### Scenario: Choosing a template or starting from scratch
- **WHEN** a user starts a draft
- **THEN** the user can select an available package template or begin without one, and both paths remain editable and are validated by the service

#### Scenario: Reviewing and saving a character
- **WHEN** a user requests final review
- **THEN** the service returns validation issues, derived values, selected package versions, provenance, overrides, and presentation references, and saving is rejected when blocking errors remain

#### Scenario: Navigating directly to a package-defined step
- **WHEN** a user selects any step in the active package's ordered creation flow, including a step not yet visited
- **THEN** the client saves the current step's edits, displays the selected step, and the draft retains previously saved values and choices across all steps

#### Scenario: Rejecting a step outside the active flow
- **WHEN** a request attempts to set the current step to an identifier not declared by the active draft's creation flow
- **THEN** the service rejects the request and leaves the draft's current step and choices unchanged

### Requirement: Resumable character drafts
The system SHALL allow a user to save and resume a local character draft without losing its selected ruleset package versions, choices, provenance, validation-relevant values, presentation settings, or current position in the resolved creation flow.

#### Scenario: Resuming a saved draft
- **WHEN** a user reopens a saved draft
- **THEN** the system restores the draft state and continues at the same step in the resolved creation flow

#### Scenario: Resuming a draft created before the visual presentation step
- **WHEN** a user resumes a draft created before the system-owned visual gender-presentation step was added
- **THEN** the system preserves the draft's existing package-defined step, leaves its presentation unset without inferring a value, and lets the user choose a presentation later

#### Scenario: Draft references an unavailable package version
- **WHEN** a user resumes a draft whose recorded package version is unavailable
- **THEN** the system reports the unavailable dependency and does not silently substitute another version or reinterpret the character

### Requirement: Package-declared ability score rolling
The system SHALL offer individual and full-set ability score rolling only when the active game's creation configuration explicitly declares supported dice methods, score groups, and applicable reroll policies. An individual field roll control SHALL be available only when the field both declares a supported roll method and belongs to a declared score group. The client SHALL omit each undeclared roll or reroll control rather than displaying an unavailable or disabled control. The authoritative service SHALL generate the scores and retain the dice, discarded results, final scores, roll scope, and complete roll history in the draft and finalized character provenance.

#### Scenario: Rolling D&D 3.5 ability scores
- **WHEN** a user rolls an ability score in the D&D 3.5 creation flow
- **THEN** the service rolls four six-sided dice, drops the lowest die, assigns the sum to that ability, and reports the dice and resulting score

#### Scenario: Rerolling one ability score
- **WHEN** a user rerolls an ability score for which the package permits individual rerolls
- **THEN** only that ability is replaced, its new dice result is displayed, and the previous and replacement rolls remain in the saved history

#### Scenario: Rolling the complete ability score set
- **WHEN** a user rolls a package-declared ability score group
- **THEN** the service independently generates a score for every member, associates each result with its named ability, applies the complete set together, and reports every dice result

#### Scenario: Rerolling the complete ability score set
- **WHEN** a user rerolls a complete score group whose package policy permits full-set rerolls
- **THEN** the service replaces all scores in that group as one operation, displays all new results, and retains both complete sets in roll history

#### Scenario: A ruleset does not declare ability score rolling
- **WHEN** a user creates a character under a game configuration without rolling metadata for a score or score group
- **THEN** the client omits the corresponding roll controls entirely and the service rejects requests to roll undeclared fields or groups

#### Scenario: Numeric field declares dice but is not in an enabled score group
- **WHEN** a game configuration declares a numeric field's dice method but does not include that field in a score group
- **THEN** the client omits the field's individual roll and reroll controls and the field cannot participate in group rolling

#### Scenario: Resuming a rolled draft
- **WHEN** a user resumes a draft containing rolled ability scores
- **THEN** the current scores, latest dice results, and individual and group roll history are restored without rolling again

### Requirement: Mobile-first responsive creation chrome
The character-creation client SHALL present a mobile-first layout that adapts across named viewport breakpoints. At the narrowest breakpoints the interface SHALL use a single-column composition with compact progress, readable type, and tap-friendly controls. Wider breakpoints MAY enrich the same chrome (for example longer step labels or side-by-side editors) without requiring a separate creation flow. Layout adaptation SHALL NOT change package-declared step order, field semantics, or server validation rules.

#### Scenario: Narrow viewport uses compact single-column chrome
- **WHEN** the character-creation client is shown at a narrow mobile viewport while editing a draft
- **THEN** the client displays a single-column layout with compact step progress and does not rely on a multi-column editor layout to complete the step

#### Scenario: Wider viewport enhances without changing flow semantics
- **WHEN** the same draft is shown at a wider breakpoint that supports enhanced layout
- **THEN** the client may show richer progress labeling or side-by-side editor panes while keeping the same package-declared steps, choices, and save-before-navigate behavior

#### Scenario: Breakpoint change preserves draft state
- **WHEN** the viewport crosses a layout breakpoint during an editing session
- **THEN** the draft's current step, unsaved field edits still on screen, and previously saved choices remain available without restarting creation

### Requirement: Primary step actions above the step body
While editing a package-declared creation step, the client SHALL place the primary continue action (save-and-continue or proceed-to-review) above the scrollable step body so the user can advance without scrolling to the end of the step content. Secondary actions such as save-draft-and-exit SHALL remain available without competing visually with the primary action. Placing actions above the body SHALL NOT bypass save-before-navigate, review, or finalization validation.

#### Scenario: Continue is reachable without scrolling the step body
- **WHEN** a user opens a creation step whose body content exceeds the visible viewport height
- **THEN** the primary continue action is visible above that body without requiring the user to scroll to the end of the step content

#### Scenario: Advancing still saves the current step
- **WHEN** a user activates the primary continue action
- **THEN** the client saves the current step's edits before moving to the next step or review, consistent with existing navigation rules

#### Scenario: Secondary exit remains available
- **WHEN** a user is editing a creation step
- **THEN** a secondary save-draft-and-exit action remains available in the step action area without replacing or hiding the primary continue action

### Requirement: Compact step progress on narrow viewports
The client SHALL show ordered creation-step progress derived from the active package's creation flow. On narrow viewports the progress control SHALL use a compact presentation that identifies the current step and overall position without stacking full summary cards for every step into the first screenful. Users SHALL still be able to select any package-declared step from progress navigation, subject to save-before-navigate rules. Wider viewports MAY show additional summary text for past steps.

#### Scenario: Narrow progress stays compact
- **WHEN** the character-creation client shows step progress at a narrow viewport with multiple package-declared steps
- **THEN** the progress control remains compact and does not occupy the majority of the first screenful with full per-step summary cards

#### Scenario: Selecting a step from compact progress
- **WHEN** a user selects another package-declared step from the progress control
- **THEN** the client saves the current step's edits and navigates to the selected step

#### Scenario: Current step remains identifiable
- **WHEN** step progress is shown in compact form
- **THEN** the current step and the user's position in the ordered flow are clearly identifiable

### Requirement: Density-aware creation controls
The character-creation client SHALL size typography and interactive controls according to the active density for the current breakpoint. Primary actions SHALL use a larger hit target and more prominent type than secondary or tertiary actions. The client SHALL NOT present primary full-width actions as large thin bars with disproportionately small label text relative to the control height.

#### Scenario: Primary action meets density expectations on mobile
- **WHEN** a user views the primary continue action at a narrow mobile breakpoint
- **THEN** the control uses the mobile density type scale and a tap-friendly height so the label remains readable within the control

#### Scenario: Control roles remain distinct
- **WHEN** primary, secondary, and tertiary or icon actions appear on the same step
- **THEN** their relative prominence and size follow the active density roles rather than sharing one full-bleed oversized style

### Requirement: Compact ability score rolling controls
The character-creation interface SHALL present package-declared individual score-roll controls as dice-icon-only buttons beside their associated numeric inputs. Each icon-only control SHALL have an accessible label or tooltip that identifies the score and whether the action rolls or rerolls it. Package-declared full-score-group roll or reroll controls SHALL appear directly below the save-draft-and-exit action and above the scrollable score fields. The interface SHALL retain existing package permissions and authoritative roll behavior, and SHALL omit controls that are not enabled by package metadata.

#### Scenario: Rolling an individual score
- **WHEN** a user views an individually rollable score field
- **THEN** the input and a dice-icon-only roll or reroll button appear together on the same row, and the button's accessible label identifies its action and score

#### Scenario: Rolling a complete score group
- **WHEN** a user views a step with a package-declared full-score-group roll or reroll action
- **THEN** the group action appears immediately below “Save draft and exit” and before the scrollable score fields

#### Scenario: Package does not permit a roll
- **WHEN** the package does not declare an individual or group roll action, or its reroll policy does not permit that action
- **THEN** the corresponding control is omitted while all other permitted roll controls remain available

#### Scenario: Completing a score roll
- **WHEN** a user activates an individual or group roll control
- **THEN** the authoritative service continues to generate the score values and roll history according to the active package, and the client presents the resulting values and dice details as before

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
