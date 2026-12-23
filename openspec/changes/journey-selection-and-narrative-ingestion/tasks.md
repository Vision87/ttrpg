# Tasks

## 1. Narrative Ingestion & Adventure Models

- [x] 1.1 Implement PDF text extraction using `pypdf` in `quest/pdf_extractor.py` and enhance `quest/parser.py` to extract required level, party size, main/side quests, and NPCs; verify with `python3 -m pytest -q tests/quest_parser_test.py 2>&1 | tail -5`.
- [x] 1.2 Implement dynamic shop tiering in `quest/parser.py` that filters `srd-equipment-inventory.json` into basic vs epic merchant inventories; verify with `python3 -m pytest -q tests/test_adventure_shop_tiering.py 2>&1 | tail-5`.

## 2. Adventure API & Party Assembly Service

- [x] 2.1 Add ruleset-scoped adventure endpoints (`GET /api/rulesets/{id}/adventures` and `POST /api/rulesets/{id}/adventures/ingest`) in `clients/creation_service.py`; verify with `python3 -m pytest -q tests/creation_service_test.py 2>&1 | tail -5`.
- [x] 2.2 Add campaign-persistent NPC identity and alive-status storage so living NPCs can return across adventures; verify with focused campaign NPC lifecycle tests.
- [x] 2.3 Implement system-selected NPC party assembly in `campaign/`: validate the primary character level, select current-adventure and living campaign NPCs by story role/context, and create system-controlled NPCs from active-ruleset templates only when needed to fill party size; verify with `python3 -m pytest -q tests/test_party_assembly.py 2>&1 | tail -5`.

## 3. Unity Client UI & Navigation

- [x] 3.1 Add "Choose the journey" button in `CharacterCreationClient.cs` within template selection before "Back to rulesets", and implement `ClientScreen.Journeys` view; verify contract with `python3 -m pytest -q tests/unity_client_contract_test.py 2>&1 | tail -5`.
- [x] 3.2 Wire adventure selection, text/PDF upload modal, and party roster UI to backend endpoints, showing NPC story roles and keeping NPCs system-controlled; verify with `python3 -m pytest -q tests/unity_client_contract_test.py 2>&1 | tail -5`.

## 4. Journey usability

- [x] 4.1 Extract supported metadata from introductory prose and preserve advisory level and selectable party-size ranges; verify with `python3 -m pytest -q tests/quest_parser_test.py tests/creation_service_test.py tests/test_party_assembly.py`.
- [x] 4.2 Retain source text, show a short extract, and provide on-demand paginated text with an explicit legacy fallback; verify with `python3 -m pytest -q tests/creation_service_test.py tests/unity_client_contract_test.py`.
- [x] 4.3 Add centered confirmed journey deletion with scoped asset cleanup and active-session protection; verify with `python3 -m pytest -q tests/creation_service_test.py tests/unity_client_contract_test.py`.
