# Spec Delta

## ADDED Requirements

### Requirement: Source-grounded PDF scene blueprints
The system SHALL extract text page by page, preferring usable native text and applying dedicated local OCR to pages without usable native text. It SHALL identify OCR-derived text and its source page, and report OCR failures rather than treating missing text as complete. It SHALL identify PDF pages containing relevant images or maps and analyze their visual content, and SHALL separately analyze extracted text with a configured language model. It SHALL combine available results into a structured per-location scene blueprint identifying known layout, floors, walls, furniture, weapons, armor, enemies, NPCs and environmental components where present. It SHALL retain source page references, distinguish source-supported information from inferred or unknown details, and expose conflicts rather than presenting them as certain. A failed stage SHALL permit an explicitly partial blueprint when usable results exist.

#### Scenario: Mixed scanned and native pages
- **WHEN** a PDF contains a page with usable native text and a scanned page without usable native text
- **THEN** the system retains native text for the first page and locally OCRs the scanned page, identifying the source and extraction method for each

#### Scenario: Combining text and visual evidence
- **WHEN** text describes a room's furnishings and a map depicts its layout
- **THEN** the blueprint associates those observations with the location and their respective source pages

#### Scenario: Conflicting or missing evidence
- **WHEN** sources disagree or do not establish an object's placement
- **THEN** the blueprint identifies the conflict or unknown placement without asserting a definitive value

#### Scenario: One analysis stage fails
- **WHEN** usable results exist from one stage but another fails
- **THEN** the blueprint is marked partial and the failed stage is identified

### Requirement: Augmented 2D adventure blueprint is independent of visual assets
The system SHALL generate an augmented 2D spatial blueprint from available text and visual-map evidence without requiring visual assets to be available. It SHALL represent identified spaces with squares, distinguish source-supported relationships from inferred or unknown layout, and show required visual assets with their available or missing status separately from the space geometry. Missing assets SHALL NOT be represented as prop placeholders such as houses or furniture. The blueprint MAY be partial when analysis stages fail, with the partial state and uncertainty exposed.

#### Scenario: Text describes spaces but no assets are available
- **WHEN** analyzed adventure text describes one or more spaces and required visual assets are missing
- **THEN** the system produces a square-based 2D blueprint, lists the missing assets, and does not represent them as prop placeholders

#### Scenario: Text supports only an inferred layout
- **WHEN** the text describes spaces but provides no map or explicit dimensions
- **THEN** the system may propose a square-based spatial arrangement, clearly labels inferred relationships, and does not present them as source facts

#### Scenario: Map and text describe the same spaces
- **WHEN** a PDF map and text describe the same location
- **THEN** the blueprint combines their evidence, preserves source references, and distinguishes observed map details from text-supported or inferred details

### Requirement: PDF map candidates require visual map evidence
The system SHALL identify genuine raster or vector map content without treating ordinary text-only pages as map candidates. Invalid or malformed map-region analysis SHALL NOT cause an entire page to be retained as a map candidate; the affected analysis SHALL instead report its failure or leave the page unselected.

#### Scenario: Text-only PDF page
- **WHEN** a PDF page contains ordinary text but no map or relevant visual content
- **THEN** the page is not selected as a map candidate, while its extracted text remains available for blueprint generation

#### Scenario: Invalid map-region response
- **WHEN** map-region analysis returns invalid or malformed regions for a page
- **THEN** the whole page is not converted into a map candidate

#### Scenario: Vector map
- **WHEN** a PDF contains a map drawn with vector content rather than an embedded raster image
- **THEN** the map remains eligible for visual analysis and blueprint evidence

### Requirement: PDF text and image model analysis remains local
The system SHALL send extracted PDF text and images only to configured loopback model services without proxies or redirects, after explicit operator acknowledgment that the independently managed server has cloud features disabled and uses local models. The text and vision model identifiers SHALL be separately configurable, and the system SHALL report configuration or inference failures without sending content to a remote fallback. It SHALL retain the existing configurable per-request timeout with a 600-second default.

#### Scenario: Local configuration is not acknowledged
- **WHEN** local-only server configuration has not been acknowledged
- **THEN** neither PDF text nor images are sent to a model service and the affected stages report the limitation

### Requirement: Required visual assets gate playable tactical-map generation
The system SHALL match each required blueprint component for the first generated location to an available compatible visual asset and expose unresolved components with their source descriptions. It SHALL block playable tactical-map generation while any required asset is unresolved or the relevant analysis is incomplete, without silently substituting placeholders or treating nonvisual rules definitions as visual assets. This gate SHALL NOT block creation or inspection of the augmented 2D adventure blueprint. Existing accepted maps and the existing narrative fallback SHALL remain available under their existing rules.

The starting location SHALL be the uniquely identified, explicitly text-supported starting location when one exists. If it is absent or ambiguous, the importing user SHALL choose a location from the blueprint. Compatible assets SHALL be registered in a checked-in manifest of Unity Resources prefabs available to both projections.

When required components are unresolved, the system SHALL expose the missing-component list and allow user-triggered local procedural-asset proposal requests. Asset proposals SHALL be generated by a separately configured, loopback-only Ollama model path (default `llama3.1:8b-instruct-q4_K_M` on the current Intel i7 / 32GB environment), with explicit local-only acknowledgement, no proxy or redirect, and a 600-second default request timeout. The response SHALL be validated structured mesh data with finite bounded vertices, valid triangle indices, bounded material data and references only to requested components; model-produced code SHALL never be executed. Proposals SHALL remain drafts until explicit review and acceptance. Accepted meshes SHALL be durably associated with the adventure and become compatible assets for both projections without replacing the checked-in prefab manifest.

#### Scenario: Missing furniture asset
- **WHEN** the blueprint requires furniture for which no compatible visual asset is available
- **THEN** the system keeps the 2D blueprint available, identifies the missing furniture, and blocks playable tactical-map generation for that location

#### Scenario: Asset check passes
- **WHEN** the relevant analysis is complete and every required component has an available compatible visual asset
- **THEN** the user can request playable tactical-map generation

#### Scenario: Missing asset proposal request
- **WHEN** readiness reports unresolved components and the user requests generation
- **THEN** the service returns validated draft procedural mesh proposals for only those components, keeps playable tactical-map generation blocked, and requires explicit review before any proposal can be used as a compatible asset

#### Scenario: Asset proposal acceptance
- **WHEN** the importing user accepts a valid procedural mesh proposal
- **THEN** the mesh is durably stored with the adventure and may satisfy matching readiness checks for both projections

#### Scenario: Invalid model mesh
- **WHEN** the asset model returns out-of-bounds vertices, invalid indices, code, or unrequested components
- **THEN** the response is rejected, readiness remains blocked, and no proposal is accepted

### Requirement: User-requested playable tactical-map generation
The system SHALL generate the first location's playable tactical scene only on user request after its readiness checks pass. The configured local text model SHALL propose bounded tile topology, component placements and an entry anchor from a reviewed 2D blueprint containing identified spaces; a component list alone is insufficient. Source-supported and inferred layout SHALL remain distinguishable, and model-proposed geometry and placements SHALL be labeled as inferred. The system SHALL validate complete connected walkable geometry, placements, assets and entry anchors and SHALL present the draft for explicit review before activation. An accepted scene SHALL provide consistent location geometry and components to both tactical and immersive views, without overwriting existing accepted maps, entry points or links.

#### Scenario: Generating and reviewing a playable scene
- **WHEN** the user requests generation for a reviewed blueprint with complete analysis and all required assets available
- **THEN** the proposed scene is presented for review and is not activated until explicitly accepted and validated

#### Scenario: Viewing an accepted scene
- **WHEN** the accepted scene is loaded in a journey
- **THEN** both views represent the same authoritative location and its scene components
