# Proposal

## Why

Currently, players select rulesets and build characters in isolation without adventure context, party requirements, or narrative objectives. Enabling narrative adventure ingestion (from plain text or PDF modules), ruleset-scoped journey selection, and campaign NPC continuity allows the system to assemble a story-relevant party for each adventure.

## What Changes

- Add a "Choose the journey" button in `CharacterCreationClient.cs` within the template selection view before "Back to rulesets".
- Introduce a dedicated Journey Selection screen in Unity (`ClientScreen.Journeys`) displaying adventures scoped strictly to the active ruleset.
- Implement narrative ingestion for text and PDF adventure modules (via `pypdf`), extracting adventure title, synopsis, required character level, party size, main/side quest objectives, NPCs, and tiered shops.
- Retain imported text locally, show a short extract and offer the full text on request; preserve level ranges as advisory and let users choose a party size within a range.
- Allow confirmed deletion of journeys and their source and map assets without deleting campaign records.
- Integrate dynamic shop tiering that filters the existing SRD equipment catalog into basic vs epic merchant offerings based on narrative descriptions.
- Implement party assembly: validate the user's primary character against the adventure's required level, select NPCs from the current or prior adventures that are still alive, and generate system-controlled NPCs from active-ruleset templates when needed to fulfill party size.
- Map ingested entities and terrain to pre-baked monster and environment asset catalogs for instant board synthesis without procedural generation delays.

## Capabilities

### New Capabilities
- `journey-selection-and-ingestion`: Manages ruleset-scoped adventure discovery, narrative text/PDF ingestion, tiered shop filtering, campaign NPC continuity, and party assembly.

### Modified Capabilities
- None.

## Impact

- Adds `quest/pdf_extractor.py` and expands `quest/parser.py` to extract adventure metadata (level, party size, quest objectives, shops).
- Adds REST endpoints in `clients/creation_service.py`: `GET /api/rulesets/{id}/adventures` and `POST /api/rulesets/{id}/adventures/ingest`.
- Expands `UnityClient/Assets/Scripts/CharacterCreationClient.cs` with `ClientScreen.Journeys`, "Choose the journey" navigation, and party roster UI.
- Adds campaign NPC identity and alive-state tracking plus role- and context-based party selection under `campaign/`; active-ruleset templates provide mechanics for newly generated NPCs.
- Reuses the existing D&D 3.5 SRD equipment catalog (`content/dnd35-core/srd-equipment-inventory.json`) for shop tiering.
- No breaking changes to existing character draft workflows or board session runtime.
- Multiplayer player-character party members and user-controlled animal companions/familiars are outside this change.
