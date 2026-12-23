# Design

## Context

See `proposal.md` for motivation. Character creation and ruleset flows exist, but there is no pathway to select adventures, ingest narrative texts or PDFs, configure required party sizes, or auto-fill companion rosters.

## Goals / Non-Goals

**Goals:**
- Provide a game-scoped journey picker and ingestion modal in Unity (`ClientScreen.Journeys`).
- Support plain text and PDF extraction using Python's `pypdf`.
- Extract adventure level, party size, quest objectives (main and side), NPCs, and tiered shops.
- Assemble the player's character with story-relevant NPCs; generate system-controlled NPCs from ruleset templates only when the adventure does not provide enough.
- Persist campaign NPC identity and alive status so living NPCs can return in later adventures.
- Link synthesized scenes to pre-baked low-poly asset references.

**Non-Goals:**
- Cross-game adventure sharing (D&D adventures stay D&D; 40k stays 40k).
- Full procedural 3D mesh modeling at runtime (pre-baked catalogs are referenced instead).
- Animal companions and familiars, which are separately user-controlled.
- Multiplayer player-character party members, which may be added in a future change.

## Architecture & Data Flow

```
+-------------------------------------------------------------------------+
|                        JOURNEY SYSTEM TOPOLOGY                          |
+-------------------------------------------------------------------------+
|                                                                         |
|  [Unity Client: ClientScreen.Journeys]                                  |
|   ├── Browse game-scoped journeys (GET /api/rulesets/{id}/adventures)   |
|   ├── Ingest Text/PDF (POST /api/rulesets/{id}/adventures/ingest)       |
|   └── Party Roster: Player PG + System-selected living NPCs             |
|                                                                         |
|  [Python Ingestion Service]                                             |
|   ├── PDF Extractor: `pypdf.PdfReader` -> text stream                   |
|   ├── Quest Parser: extracts level, party_size, quests, NPCs, shops     |
|   └── Shop Tier Filter: filters `srd-equipment-inventory.json`          |
|                                                                         |
|  [Campaign NPC Registry]                                               |
|   ├── Campaign-stable NPC identity, story role, and alive status        |
|   └── Selects relevant NPCs; ruleset templates supply fallback mechanics|
|                                                                         |
|  [Asset Resolution & Session Launch]                                    |
|   ├── Pre-baked environment & monster IDs (e.g. `monster.goblin`)       |
|   └── Board Synthesizer: produces playable `SessionEnvelopeDto`         |
|                                                                         |
+-------------------------------------------------------------------------+
```

## Decisions

### Decision 1: Game-scoped adventure storage
- **Rationale**: Storing adventures partitioned by `ruleset_id` (`data/adventures/<ruleset_id>/`) guarantees complete mechanical isolation. A D&D 3.5 character cannot enter an adventure referencing 40k weapon profiles or psychic phenomenon triggers.
- **Alternatives considered**: Global adventure list with tag filtering (rejected: increases incompatibility risks and invalid equipment references).

### Decision 2: Static catalog filtering for shop tiers
- **Rationale**: Reusing `content/dnd35-core/srd-equipment-inventory.json` by applying price/category cutoffs based on narrative keywords ("outpost" vs "citadel") provides hundreds of items with zero new database schemas.
- **Alternatives considered**: Separate hand-crafted shop databases (rejected: redundant and labor-intensive).

### Decision 3: Adventure NPC party assembly
- **Rationale**: Select NPCs identified in the current adventure and living NPCs from prior adventures in the same campaign, preferring roles relevant to the current story. Persist their campaign identity and alive status. If the pool is too small, create additional system-controlled NPCs with active-ruleset template mechanics and adventure-relevant roles.
- **Alternatives considered**: Requiring the player to create or directly control every party member (rejected: it conflicts with NPC story agency and adds friction before embarking). Animal companions, familiars, and multiplayer player characters remain separate concerns.

### Decision 4: Pre-baked monster/environment asset catalog
- **Rationale**: Fast synthesis requires static asset IDs. Linking `monster.goblin` and `tile.stone_floor` directly to existing Unity prefabs avoids runtime procedural mesh generation delay.

### Decision 5: Bounded WebGL PDF uploads
- **Rationale**: Browser uploads are base64-encoded into JSON, so the WebGL server allows a larger request body for adventure PDF ingestion and map-analysis retries while keeping the existing limit on ordinary API requests. PDF files are capped at 8 MiB to bound browser memory and extraction work.

### Decision 6: Journey text, ranges and deletion
- Retain imported text locally and present a bounded extract, preferring an explicit synopsis or introduction. Provide the full text in navigable portions on request. Legacy PDF imports can extract text from a retained source; otherwise show the saved description as incomplete.
- Treat supported level ranges as advisory; keep explicit single required levels as eligibility checks. Preserve party-size ranges and validate the user's chosen size when assembling companions.
- Use a red X and centered confirmation for journey deletion. Delete only the selected journey's record and source/map assets, clear its cached party, and refuse deletion while a journey session is active.

## Risks / Trade-offs

- **[Risk]** Complex multi-column PDFs might produce jumbled text output.
  - **Mitigation**: Extract text in page order and expose the retained text for inspection; PDF layout artifacts may remain.
- **[Risk]** Newly generated NPCs may not feel connected to the adventure.
  - **Mitigation**: Assign an adventure-relevant role and preserve the NPC's story identity and status across later adventures.
