import json
from pathlib import Path

from quest.parser import parse_quest_text, tier_shop_inventory


def _equipment_inventory() -> list[dict]:
    path = Path("content/dnd35-core/srd-equipment-inventory.json")
    return json.loads(path.read_text(encoding="utf-8"))["entries"]


def test_basic_shop_inventory_contains_mundane_gear_only() -> None:
    tier, inventory = tier_shop_inventory(
        "A village outpost offers basic supplies.",
        _equipment_inventory(),
    )
    names = {item["name"] for item in inventory}

    assert tier == "basic"
    assert "Longsword" in names
    assert "Chain shirt" in names
    assert "Padded Armor" in names
    assert "Rope, hempen (50 ft.)" in names
    assert "Full plate" not in names
    assert "Amulet of health +2" not in names
    assert "Artisan’s tools, masterwork" not in names


def test_epic_shop_inventory_unlocks_masterwork_and_high_tier_items() -> None:
    tier, inventory = tier_shop_inventory(
        "An archmage vault offers the treasures of a legendary treasury.",
        _equipment_inventory(),
    )
    names = {item["name"] for item in inventory}

    assert tier == "epic"
    assert "Longsword" in names
    assert "Full plate" in names
    assert "Amulet of health +2" in names
    assert "Artisan’s tools, masterwork" in names


def test_unknown_shop_tier_has_no_inventory() -> None:
    assert tier_shop_inventory("A quiet road winds through the hills.", []) == (
        None,
        [],
    )


def test_parser_attaches_tiered_inventory_to_manifest() -> None:
    manifest = parse_quest_text(
        "# Quest: The Frontier Post\nA frontier trading post stocks the party.",
        equipment_inventory=_equipment_inventory(),
    )

    assert manifest.shop_tier == "basic"
    assert manifest.shop_inventory
    assert manifest.to_dict()["shop_tier"] == "basic"
