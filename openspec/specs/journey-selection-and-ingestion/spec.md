# journey-selection-and-ingestion Specification

## Purpose

Enables ruleset-scoped adventure discovery, narrative text/PDF module ingestion, tiered shop integration, and automated companion party assembly.

## Requirements

### Requirement: Ruleset-Scoped Journey Exploration and Discovery
The system SHALL provide a "Choose the journey" navigation control in the character creation template view that transitions to a dedicated journey view displaying only adventures matching the active ruleset. Each item SHALL display a short extract rather than the full story and SHALL offer access to the retained text on request.

#### Scenario: Browsing game-scoped adventures
- **WHEN** user clicks "Choose the journey" while a ruleset is selected
- **THEN** system SHALL display only adventures associated with that ruleset, showing title, required level, party size, and synopsis.

#### Scenario: Reading the full journey
- **WHEN** a user requests the journey text from the journey list or map review
- **THEN** the client displays the retained text in navigable portions, or identifies a legacy description as incomplete if the original source is unavailable.

#### Scenario: Deleting a journey
- **WHEN** a user confirms deletion using the red X and centered confirmation dialog
- **THEN** the system removes the selected journey and its source and map assets, clears its selected party state, and leaves other journeys and campaign records intact; it reports failure and keeps the item if deletion fails or a session is active.

### Requirement: Narrative Text and PDF Adventure Ingestion
The system SHALL ingest plain text or PDF adventure documents, extracting adventure metadata, main and side quest objectives, NPCs, and scene manifests. It SHALL retain the full imported text locally and extract a short presentation without claiming to generate a summary. Supported metadata includes explicit labels and recognizable introductory prose; unknown values SHALL remain unspecified.

WebGL PDF uploads SHALL be limited to 8 MiB; larger files SHALL be rejected with a clear error.

#### Scenario: Ingesting an adventure document
- **WHEN** user submits adventure text or uploads an adventure PDF
- **THEN** system SHALL parse and persist an adventure manifest containing required level, party size, main quests, side quests, and tactical rooms.

#### Scenario: Adventure describes a range
- **WHEN** an adventure specifies a supported level or party-size range
- **THEN** the level range is displayed as advisory, while the user can choose a party size within its range and the service validates the choice.

#### Scenario: Legacy source is unavailable
- **WHEN** an older import has no retained text or source PDF
- **THEN** the client identifies its saved description as incomplete and indicates that re-import is needed for complete text.

### Requirement: Dynamic Shop Tiering from Shared Equipment Catalog
The system SHALL filter the active ruleset's equipment catalog into basic or epic shop inventories based on narrative descriptors in the adventure text.

#### Scenario: Basic outpost merchant
- **WHEN** an adventure describes a basic village, outpost, or frontier trading post
- **THEN** system SHALL populate the shop inventory with mundane weapons, light armor, and basic adventuring gear.

#### Scenario: Epic arcane merchant
- **WHEN** an adventure describes a citadel armory, archmage vault, or legendary treasury
- **THEN** system SHALL unlock masterwork, wondrous, and high-tier enchanted equipment from the equipment catalog.

### Requirement: Adventure NPC Party Assembly
The system SHALL validate the user's primary character against the adventure's required level and assemble the journey party by selecting NPCs from the current adventure and living NPCs carried forward from prior adventures in the same campaign. The system SHALL persist each campaign NPC's stable identity and alive status, and SHALL select NPCs based on their story role and relevance to the adventure. If the available NPCs do not satisfy the required party size, the system SHALL create additional system-controlled NPCs using active-ruleset templates for mechanics and assign them adventure-relevant roles. NPCs SHALL retain their story identity and SHALL NOT be directly controlled by the user. Animal companions, familiars, and multiplayer player characters are outside this requirement.

#### Scenario: Selecting living NPCs for the party
- **WHEN** user selects a compatible primary character for an adventure requiring multiple party members
- **THEN** system SHALL select story-relevant NPCs from the adventure and living NPCs from the same campaign, preferring NPC roles relevant to the adventure, and generate system-controlled NPCs from active-ruleset templates only if needed to complete the party roster.

#### Scenario: Excluding a dead campaign NPC
- **WHEN** a campaign NPC has been marked dead before party assembly
- **THEN** system SHALL preserve that NPC's identity and history but SHALL NOT select the NPC for a later adventure party.
