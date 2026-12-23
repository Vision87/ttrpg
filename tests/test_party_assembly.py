import json
from pathlib import Path

import pytest

from campaign.model import CampaignNPC, CharacterIncarnation
from campaign.party import assemble_party, templates_from_package
from campaign.store import CampaignNPCStore
from character.model import Character
from character.templates import CharacterTemplate


def _primary(level: int = 2) -> tuple[Character, CharacterIncarnation]:
    character = Character(
        character_id="player-1",
        name="Player",
        package_versions={"fantasy-core": "1.0.0"},
        abilities={"strength": 14},
        choices={"class": ["class.fighter"]},
        ruleset_id="fantasy",
    )
    incarnation = CharacterIncarnation(
        incarnation_id="incarnation-1",
        character_id=character.character_id,
        campaign_id="campaign-1",
        level=level,
    )
    return character, incarnation


def _adventure(
    *,
    party_size: int = 3,
    npcs: list[dict[str, str]] | None = None,
    required_level: int = 2,
) -> dict:
    return {
        "id": "adventure-current",
        "ruleset_id": "fantasy",
        "title": "The Missing Scout",
        "description": "Find the missing scout before nightfall.",
        "required_level": required_level,
        "party_size": party_size,
        "main_quests": ["Rescue the missing scout."],
        "side_quests": [],
        "npcs": npcs or [],
    }


def _template(template_id: str, role: str) -> CharacterTemplate:
    return CharacterTemplate(
        template_id=template_id,
        name=role.title(),
        package_versions={"fantasy-core": "1.0.0"},
        defaults={
            "abilities": {"strength": 12},
            "choices": {"class": [f"class.{role}"]},
        },
        recommendations={"party_role": role},
        ruleset_id="fantasy",
    )


def test_party_selects_relevant_living_npcs_from_campaign_and_adventure(
    tmp_path,
) -> None:
    store = CampaignNPCStore(tmp_path / "data")
    scout = CampaignNPC(
        npc_id="scout-1",
        campaign_id="campaign-1",
        name="Tovin",
        role="scout",
        ruleset_id="fantasy",
        description="A scout who went missing.",
        source_adventure_id="adventure-previous",
    )
    innkeeper = CampaignNPC(
        npc_id="innkeeper-1",
        campaign_id="campaign-1",
        name="Bryn",
        role="innkeeper",
        ruleset_id="fantasy",
        description="Keeps the village inn.",
        source_adventure_id="adventure-previous",
    )
    dead_npc = CampaignNPC(
        npc_id="healer-1",
        campaign_id="campaign-1",
        name="Sera",
        role="healer",
        ruleset_id="fantasy",
        source_adventure_id="adventure-previous",
    )
    dead_npc.mark_dead("Fell in the prior adventure.")
    for npc in (scout, innkeeper, dead_npc):
        store.save_npc(npc)

    character, incarnation = _primary()
    party = assemble_party(
        character,
        incarnation,
        _adventure(
            npcs=[
                {
                    "name": "Mara",
                    "role": "guide",
                    "description": "Knows the old road.",
                }
            ]
        ),
        [],
        store,
    )

    assert [npc.name for npc in party.npcs] == ["Tovin", "Mara"]
    assert all(not npc.player_controlled for npc in party.npcs)
    assert all(npc.alive for npc in party.npcs)
    assert party.to_record()["party_size"] == 3
    assert store.list_npcs("campaign-1", alive_only=True)


def test_party_generates_persistent_system_controlled_npcs_for_shortfall(
    tmp_path,
) -> None:
    store = CampaignNPCStore(tmp_path / "data")
    character, incarnation = _primary()
    party = assemble_party(
        character,
        incarnation,
        _adventure(party_size=3),
        [_template("template-scout", "scout")],
        store,
    )

    assert len(party.npcs) == 2
    assert all(npc.template_id == "template-scout" for npc in party.npcs)
    assert all(npc.character_record is not None for npc in party.npcs)
    assert all(npc.player_controlled is False for npc in party.npcs)
    assert len(store.list_npcs("campaign-1")) == 2

    resumed = assemble_party(
        character,
        incarnation,
        _adventure(party_size=3),
        [],
        store,
    )
    assert {npc.npc_id for npc in resumed.npcs} == {
        npc.npc_id for npc in party.npcs
    }


def test_party_reuses_current_adventure_npc_identity_on_reassembly(tmp_path) -> None:
    store = CampaignNPCStore(tmp_path / "data")
    character, incarnation = _primary()
    adventure = _adventure(
        party_size=2,
        npcs=[
            {
                "name": "Mara",
                "role": "guide",
                "description": "Knows the old road.",
            }
        ],
    )

    first = assemble_party(character, incarnation, adventure, [], store)
    second = assemble_party(character, incarnation, adventure, [], store)

    assert first.npcs[0].npc_id == second.npcs[0].npc_id
    appearances = [
        event
        for event in second.npcs[0].history
        if event["type"] == "NPCAppearedInAdventure"
    ]
    assert appearances == []
    assert len(store.list_npcs("campaign-1")) == 1


def test_party_rejects_underleveled_primary_character(tmp_path) -> None:
    store = CampaignNPCStore(tmp_path / "data")
    character, incarnation = _primary(level=1)

    with pytest.raises(ValueError, match="level 2 or higher"):
        assemble_party(
            character,
            incarnation,
            _adventure(party_size=2),
            [_template("template-scout", "scout")],
            store,
        )


def test_party_requires_compatible_template_when_slots_remain(tmp_path) -> None:
    store = CampaignNPCStore(tmp_path / "data")
    character, incarnation = _primary()
    incompatible = CharacterTemplate(
        template_id="other-game",
        name="Other Game",
        package_versions={"other-core": "1.0.0"},
        defaults={"abilities": {"strength": 10}},
        recommendations={},
        ruleset_id="other-game",
    )

    with pytest.raises(ValueError, match="No compatible ruleset templates"):
        assemble_party(
            character,
            incarnation,
            _adventure(party_size=2),
            [incompatible],
            store,
        )


def test_templates_from_package_loads_ruleset_template_defaults() -> None:
    templates = templates_from_package(
        {
            "id": "dark-heresy-core",
            "version": "1.0.0",
            "definitions": {
                "template.guardsman": {
                    "id": "template.guardsman",
                    "type": "template",
                    "name": "Guardsman",
                    "creation_defaults": {
                        "abilities": {"strength": 30},
                        "choices": {"career": ["career.guardsman"]},
                    },
                },
                "career.guardsman": {
                    "id": "career.guardsman",
                    "type": "career",
                    "name": "Guardsman",
                },
            },
        },
        ruleset_id="dark-heresy",
    )

    assert len(templates) == 1
    assert templates[0].template_id == "template.guardsman"
    assert templates[0].package_versions == {"dark-heresy-core": "1.0.0"}
    assert templates[0].defaults["choices"]["career"] == ["career.guardsman"]


def test_templates_from_bundled_dnd_package() -> None:
    package = json.loads(Path("content/dnd35-core/package.json").read_text())

    templates = templates_from_package(package, ruleset_id=package["id"])

    assert templates
    assert all(
        template.package_versions[package["id"]] == package["version"]
        for template in templates
    )
