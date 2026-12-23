# Quest and Scene Ingestion Specification

## Purpose

Enables ingestion and parsing of narrative text quests, adventure modules, and scenario descriptions into structured board layouts, environment tiles, lighting, interactive objects, and entity placements.

## Requirements

### Requirement: Narrative quest parsing and scene synthesis
The system SHALL ingest text quest files and parse narrative descriptions into structured scene definitions including rooms, biomes, atmospheric descriptors, and tactical encounters.

#### Scenario: Ingesting a structured text dungeon quest
- **WHEN** a user uploads a text quest describing a multi-room ruin with encounters and traps
- **THEN** the system generates a structured scene manifest detailing individual rooms, corridors, lighting levels, and ambient traits

#### Scenario: Handling ambiguous text in quest ingestion
- **WHEN** a narrative description lacks explicit coordinate dimensions
- **THEN** the system synthesizes a coherent grid topology based on descriptive keywords, room connectivity, and standard encounter sizes

### Requirement: Dynamic tilemap and environment generation
The system SHALL translate scene manifests into concrete grid tiles, terrain types, elevation, obstacles, walls, and visibility barriers on the board.

#### Scenario: Generating board tiles from environment descriptions
- **WHEN** a scene with a gothic cathedral environment (stone floor, pillars, stained glass windows) is ingested
- **THEN** the system populates the board grid with matching walkable tiles, impassable column tiles, and line-of-sight blocking wall edges

### Requirement: NPC extraction and ruleset instantiation
The system SHALL extract all mentioned NPCs and monsters from ingested quest text and generate complete ruleset-compliant entity instances on the board.

#### Scenario: Instantiating quest adversaries and neutrals
- **WHEN** quest text specifies an encounter with three cultists and a mutant leader
- **THEN** the system creates corresponding NPC tokens with assigned ruleset stat profiles, positions them in the designated encounter zone, and equips stated weapons

### Requirement: Player character deployment and party entry anchors
The system SHALL identify party entry points and deploy active player characters (PGs) into appropriate starting tiles.

#### Scenario: Positioning player characters at scene entry
- **WHEN** a quest scene is loaded into an active session with an existing player party
- **THEN** the system anchors each player character at designated entry tiles while preserving active character health, status, and inventories

### Requirement: Interactive encounter triggers and hazard synthesis
The system SHALL convert narrative secrets, traps, loot containers, and ambush zones into board triggers.

#### Scenario: Stepping on an ingested hazard trigger
- **WHEN** a character token moves onto a tile containing an ingested tripwire trap
- **THEN** the system pauses movement, fires a trap trigger event, and requests an appropriate test per the active ruleset

### Requirement: PDF map imagery can define playable grid geometry
The system SHALL derive playable tile geometry from a legible map in an adventure PDF and retain its source page or crop aligned to the extracted grid for comparison.

#### Scenario: Importing a gridded map
- **WHEN** a PDF contains a legible grid map with walls, doors, and terrain features
- **THEN** the resulting board reflects the detected dimensions and tile features, and the adventure retains the corresponding source image

### Requirement: Map review gates board activation
The system SHALL present a source-aligned preview of extracted geometry and allow the user to correct grid bounds, dimensions, and tile types before explicit confirmation, regardless of model-reported confidence. It SHALL revalidate corrected geometry and SHALL NOT activate geometry that fails deterministic validation. When a candidate map image is available but its geometry is unusable, the user SHALL be able to define its geometry for review.

#### Scenario: Reviewing map geometry
- **WHEN** a map extraction produces valid proposed geometry, even with high model-reported confidence
- **THEN** the user sees the source map with the proposed geometry and must accept it before it can define the playable board

#### Scenario: Invalid map geometry
- **WHEN** proposed geometry fails deterministic validation
- **THEN** it cannot be activated and the system reports the problem

#### Scenario: Correcting an inaccurate grid
- **WHEN** a candidate's grid is inaccurate or cannot be extracted
- **THEN** the user can align the grid to the source image, set its dimensions and edit tile types before submitting it for validation and acceptance

### Requirement: PDF map analysis remains local
The application SHALL send PDF content and rendered map images only to a configured loopback model service, without remote redirects or proxies. Before enabling analysis, it SHALL require an explicit operator acknowledgment that the independently managed Ollama server has cloud features disabled and uses a local model. The application cannot verify the server's outbound behavior. The operator SHALL be able to configure the per-request inference timeout; its default SHALL be 600 seconds.

#### Scenario: Importing a PDF with local analysis enabled
- **WHEN** a PDF map is analyzed
- **THEN** the application sends the analysis request only to the configured loopback service after the operator has acknowledged the local-only server prerequisite

#### Scenario: Local-only server configuration is not acknowledged
- **WHEN** the operator has not acknowledged the local-only server prerequisite
- **THEN** map analysis remains disabled and no PDF content or rendered image is sent to the model service

### Requirement: Unusable maps preserve narrative board synthesis
When a map is absent, ungridded, invalid, rejected, or cannot be analyzed locally, the system SHALL explain why map geometry was not used and provide one shared adventure-wide narrative-generated fallback board. The fallback can include multiple parsed areas and is not split into floors or assigned to individual map locations. PDF imports SHALL retain the source locally for retry, and the map review view SHALL offer re-analysis without overwriting existing reviewed maps, entry points or links. When a legacy import has no retained PDF, the user SHALL select the original PDF before retrying.

#### Scenario: Falling back when a map cannot be used
- **WHEN** a PDF map cannot produce accepted playable geometry
- **THEN** the system reports the limitation and generates the board from the extracted adventure text without applying partial map geometry

#### Scenario: Choosing the shared fallback
- **WHEN** the user selects the narrative fallback as a starting point or a transition destination
- **THEN** the system uses the shared adventure-wide board and requires a valid walkable entry tile

#### Scenario: Retrying failed analysis
- **WHEN** a user retries map analysis from map review
- **THEN** the system uses the saved PDF or requests the original for a legacy import, preserves existing reviews, and presents any new candidates for explicit review.

#### Scenario: Slow or unavailable local model
- **WHEN** initial PDF import or retry is analyzed in the browser
- **THEN** analysis runs as a background job with status checks, and model timeout or failure is reported without requiring one long-lived browser request.

### Requirement: Journeys launch and navigate linked locations
The system SHALL let the user define or confirm a journey's starting location and walkable party entry point, and review or create transitions between accepted map locations and the shared narrative fallback with valid destination entry points. It SHALL launch the selected journey with its assembled party on the starting location and load a linked destination when the party uses its transition, preserving party state and presenting the authoritative location in both tactical and immersive views.

#### Scenario: Starting a reviewed journey
- **WHEN** the user starts a journey with a reviewed starting location and assembled party
- **THEN** the session loads that location and places the party at valid entry tiles derived from the confirmed starting point

#### Scenario: Moving between floors or locations
- **WHEN** the party uses a confirmed door, stair, or map-exit transition
- **THEN** the session loads its linked destination at the confirmed entry point, preserves party state, and updates both views

#### Scenario: Missing transition destination
- **WHEN** a destination or its entry point is missing or invalid
- **THEN** the transition is not activated and the user is told what needs review without losing the current session state
