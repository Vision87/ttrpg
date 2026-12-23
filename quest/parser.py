"""Parser for narrative text quests into Intermediate Scene Manifests (ISM)."""

from __future__ import annotations

import re
from typing import Any

from quest.model import (
    IntermediateSceneManifest,
    SceneEntity,
    SceneRoom,
    SceneTrigger,
)

_METADATA_SECTIONS = {
    "main quest": "main_quests",
    "main quests": "main_quests",
    "main objective": "main_quests",
    "main objectives": "main_quests",
    "side quest": "side_quests",
    "side quests": "side_quests",
    "side objective": "side_quests",
    "side objectives": "side_quests",
    "npc": "npcs",
    "npcs": "npcs",
    "non-player characters": "npcs",
}
_BASIC_SHOP_MARKERS = ("village", "outpost", "frontier trading post")
_EPIC_SHOP_MARKERS = (
    "citadel armory",
    "archmage vault",
    "legendary treasury",
)
_BASIC_ARMOR_NAMES = {
    "padded armor",
    "leather",
    "studded leather",
    "chain shirt",
}
_BASIC_EQUIPMENT_COST_LIMIT = 10_000
_EPIC_EQUIPMENT_COST_THRESHOLD = 100_000

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
_NUMBER = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
_RANGE = rf"({_NUMBER})(?:\s*(?:-|–|—|to)\s*({_NUMBER}))?"


def _number(value: str) -> int:
    return int(value) if value.isdigit() else _NUMBER_WORDS[value.casefold()]


def _bounds(match: re.Match[str]) -> tuple[int, int | None]:
    lower = _number(match.group(1))
    upper = _number(match.group(2)) if match.group(2) else None
    if lower < 1 or (upper is not None and upper < lower):
        raise ValueError("Adventure metadata range must contain positive ascending values")
    return lower, upper


def _narrative_metadata(lines: list[str]) -> tuple[str | None, tuple[int, int | None] | None, tuple[int, int | None] | None]:
    # Metadata generally occurs in the introduction, not room descriptions.
    intro_lines: list[str] = []
    for line in lines[:100]:
        if line.strip().startswith("## "):
            break
        intro_lines.append(line)
    intro = " ".join(line.strip() for line in intro_lines)
    party_pattern = (
        rf"{_RANGE}\s+(?:\d+(?:st|nd|rd|th)?\s+level\s+)?"
        r"(?:player\s+)?(?:characters|players|adventurers|pcs)\b"
    )
    level_pattern = rf"(?:levels?\s+{_RANGE}|{_RANGE}(?:st|nd|rd|th)?\s+level(?:\s+characters?)?)"
    context = (
        r"\b(?:adventure|module|scenario|quest)\b"
        r".*?\b(?:for|designed|recommended|suitable|meant|intended|challenges)\b"
    )
    sentences = re.split(r"(?<=[.!?])\s+", intro)
    party = level = None
    for sentence in sentences:
        if not re.search(context, sentence, re.IGNORECASE):
            continue
        party_match = re.search(party_pattern, sentence, re.IGNORECASE)
        if party_match and party is None:
            lower = _number(party_match.group(1))
            upper = _number(party_match.group(2)) if party_match.group(2) else None
            if lower > 0 and (upper is None or upper >= lower):
                party = (lower, upper)
        level_match = re.search(level_pattern, sentence, re.IGNORECASE)
        if level_match and level is None:
            values = level_match.groups()
            lower = _number(values[0] or values[2])
            upper_text = values[1] or values[3]
            upper = _number(upper_text) if upper_text else None
            if lower > 0 and (upper is None or upper >= lower):
                level = (lower, upper)

    title = None
    for index, line in enumerate(intro_lines):
        cleaned = line.strip()
        if not re.search(r"\badventure\b.*\bfor\b", cleaned, re.IGNORECASE):
            continue
        if index:
            previous = intro_lines[index - 1].strip().rstrip(" —–-")
            if (
                2 <= len(previous) <= 120
                and not re.search(r"[.!?:/]", previous)
                and not previous.startswith("#")
            ):
                title = previous
                break
    return title, level, party


def classify_shop_tier(narrative: str) -> str | None:
    """Classify a merchant from the adventure's narrative descriptors."""
    lowered = narrative.casefold()
    if any(marker in lowered for marker in _EPIC_SHOP_MARKERS):
        return "epic"
    if any(marker in lowered for marker in _BASIC_SHOP_MARKERS):
        return "basic"
    return None


def _is_basic_shop_item(item: dict[str, Any]) -> bool:
    source = str(item.get("source_reference", "")).casefold()
    name = str(item.get("name", "")).casefold()
    cost = item.get("cost")
    if (
        not isinstance(cost, (int, float))
        or isinstance(cost, bool)
        or cost > _BASIC_EQUIPMENT_COST_LIMIT
        or "masterwork" in name
    ):
        return False
    if source.endswith("/equipment/armor.htm"):
        return name in _BASIC_ARMOR_NAMES
    return source.endswith(
        ("/equipment/weapons.htm", "/equipment/goodsandservices.htm")
    )


def _is_epic_shop_item(item: dict[str, Any]) -> bool:
    source = str(item.get("source_reference", "")).casefold()
    name = str(item.get("name", "")).casefold()
    cost = item.get("cost")
    if "masterwork" in name:
        return True
    if not isinstance(cost, (int, float)) or isinstance(cost, bool):
        return False
    return (
        "/magicitems/wondrousitems.htm" in source
        or ("/magicitems/" in source and cost >= _EPIC_EQUIPMENT_COST_THRESHOLD)
        or (
            "/equipment/" in source
            and cost > _BASIC_EQUIPMENT_COST_LIMIT
        )
    )


def tier_shop_inventory(
    narrative: str,
    equipment_inventory: list[dict[str, Any]],
) -> tuple[str | None, list[dict[str, Any]]]:
    """Filter catalog entries for the basic or epic merchant described."""
    tier = classify_shop_tier(narrative)
    if tier is None:
        return None, []

    basic_items = [item for item in equipment_inventory if _is_basic_shop_item(item)]
    if tier == "basic":
        return tier, basic_items
    epic_items = [item for item in equipment_inventory if _is_epic_shop_item(item)]
    return tier, basic_items + epic_items


def _npc_record(value: str) -> dict[str, str]:
    parts = re.split(r"\s+(?:--|[—–-])\s+", value.strip(), maxsplit=1)
    description = parts[1].strip() if len(parts) == 2 else ""
    role_match = re.search(
        r"(?:^|;)\s*role\s*:\s*([^;]+)",
        description,
        re.IGNORECASE,
    )
    if role_match:
        role = role_match.group(1).strip()
        description = re.sub(
            r"(?:^|;)\s*role\s*:\s*[^;]+",
            "",
            description,
            count=1,
            flags=re.IGNORECASE,
        ).strip(" ;")
        description_match = re.match(
            r"description\s*:\s*(.*)",
            description,
            re.IGNORECASE,
        )
        if description_match:
            description = description_match.group(1).strip()
        return {
            "name": parts[0].strip(),
            "description": description,
            "role": role,
        }
    return {"name": parts[0].strip(), "description": description}


def parse_quest_text(
    text: str,
    default_system: str = "dnd35",
    equipment_inventory: list[dict[str, Any]] | None = None,
) -> IntermediateSceneManifest:
    """Parse adventure quest text into an Intermediate Scene Manifest."""
    lines = text.strip().splitlines()
    inferred_title, inferred_level, inferred_party = _narrative_metadata(lines)
    title = inferred_title or "Untitled Quest"
    system_hint = default_system
    description_lines: list[str] = []
    required_level: int | None = (
        inferred_level[0] if inferred_level and inferred_level[1] is None else None
    )
    recommended_level_min: int | None = (
        inferred_level[0] if inferred_level and inferred_level[1] is not None else None
    )
    recommended_level_max: int | None = inferred_level[1] if inferred_level else None
    party_size: int | None = inferred_party[0] if inferred_party else None
    party_size_max: int | None = inferred_party[1] if inferred_party else None
    main_quests: list[str] = []
    side_quests: list[str] = []
    npcs: list[dict[str, str]] = []
    shop_tier, shop_inventory = tier_shop_inventory(
        text,
        equipment_inventory or [],
    )
    rooms: list[SceneRoom] = []
    entities: list[SceneEntity] = []
    triggers: list[SceneTrigger] = []
    entry_points: list[dict[str, int]] = []

    current_room: SceneRoom | None = None
    in_header = True
    metadata_section: str | None = None
    has_explicit_title = False

    # Room offset tracker to layout rooms side-by-side or stacked
    current_x_offset = 0

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        metadata_line = re.sub(r"^[-*]\s+", "", stripped)

        # Quest title
        if stripped.startswith("# Quest:") and not has_explicit_title:
            title = stripped[len("# Quest:"):].strip()
            has_explicit_title = True
            metadata_section = None
            continue
        elif stripped.startswith("# ") and not has_explicit_title:
            title = stripped[2:].strip()
            has_explicit_title = True
            metadata_section = None
            continue
        title_match = re.fullmatch(
            r"(?:(?:quest\s+)?title|quest)\s*:\s*(.+)",
            metadata_line,
            re.IGNORECASE,
        )
        if in_header and title_match and not has_explicit_title:
            title = title_match.group(1).strip()
            has_explicit_title = True
            continue

        # System hint
        if stripped.lower().startswith("system:"):
            system_hint = stripped.split(":", 1)[1].strip()
            continue

        level_match = re.fullmatch(
            rf"(?:required\s+)?(?:character\s+)?levels?\s*:\s*{_RANGE}\s*",
            metadata_line,
            re.IGNORECASE,
        )
        if in_header and level_match:
            lower, upper = _bounds(level_match)
            required_level = lower if upper is None else None
            recommended_level_min = lower if upper is not None else None
            recommended_level_max = upper
            continue

        party_size_match = re.fullmatch(
            rf"party\s+size\s*:\s*{_RANGE}\s*",
            metadata_line,
            re.IGNORECASE,
        )
        if in_header and party_size_match:
            party_size, party_size_max = _bounds(party_size_match)
            continue

        heading_match = re.fullmatch(r"#{1,6}\s*(.+?)\s*#*", stripped)
        if heading_match:
            heading = re.sub(
                r"\s+",
                " ",
                heading_match.group(1).strip().rstrip(":"),
            ).casefold()
            metadata_section = _METADATA_SECTIONS.get(heading)
            if metadata_section:
                in_header = False
                continue
            metadata_section = None

        objective_match = re.match(
            r"(main|side)\s+(?:quest|objective)s?\s*:\s*(.*)",
            metadata_line,
            re.IGNORECASE,
        )
        if objective_match:
            objective = objective_match.group(2).strip()
            target = (
                main_quests
                if objective_match.group(1).casefold() == "main"
                else side_quests
            )
            if objective:
                target.append(objective)
                metadata_section = None
            else:
                metadata_section = (
                    "main_quests"
                    if objective_match.group(1).casefold() == "main"
                    else "side_quests"
                )
            continue

        npc_match = re.match(
            r"(?:npc|non-player character)s?\s*:\s*(.*)",
            metadata_line,
            re.IGNORECASE,
        )
        if npc_match:
            npc_text = npc_match.group(1).strip()
            if npc_text:
                values = (
                    [npc_text]
                    if re.search(r"\brole\s*:", npc_text, re.IGNORECASE)
                    else npc_text.split(";")
                )
                npcs.extend(_npc_record(value) for value in values if value.strip())
                metadata_section = None
            else:
                metadata_section = "npcs"
            continue

        # Area / Room declaration
        if stripped.startswith("## Area ") or stripped.startswith("## Room ") or stripped.startswith("## "):
            metadata_section = None
            in_header = False
            raw_title = stripped.lstrip("#").strip()
            room_id = f"room-{len(rooms) + 1}"
            
            # If previous room existed, advance offset
            if current_room:
                current_x_offset += current_room.width + 2

            current_room = SceneRoom(
                room_id=room_id,
                name=raw_title,
                width=8,
                height=8,
                origin_x=current_x_offset,
                origin_y=0,
                terrain="stone_floor",
                ambient_light="bright",
            )
            rooms.append(current_room)
            continue

        if metadata_section:
            if metadata_section == "main_quests":
                main_quests.append(metadata_line)
            elif metadata_section == "side_quests":
                side_quests.append(metadata_line)
            elif metadata_section == "npcs":
                npcs.append(_npc_record(metadata_line))
            continue

        if in_header:
            description_lines.append(stripped)
            continue

        if current_room is None:
            continue

        # Room attributes
        dim_match = re.search(r"Dimensions:\s*(\d+)\s*x\s*(\d+)", stripped, re.IGNORECASE)
        if dim_match:
            current_room.width = int(dim_match.group(1))
            current_room.height = int(dim_match.group(2))
            continue

        terrain_match = re.search(r"Terrain:\s*([\w_]+)", stripped, re.IGNORECASE)
        if terrain_match:
            current_room.terrain = terrain_match.group(1)
            continue

        light_match = re.search(r"Light:\s*([\w_]+)", stripped, re.IGNORECASE)
        if light_match:
            current_room.ambient_light = light_match.group(1)
            continue

        entry_match = re.findall(r"\(\s*(\d+)\s*,\s*(\d+)\s*\)", stripped)
        if "entry" in stripped.lower() and entry_match:
            for x_s, y_s in entry_match:
                abs_x = current_room.origin_x + int(x_s)
                abs_y = current_room.origin_y + int(y_s)
                entry_points.append({"x": abs_x, "y": abs_y})
            continue

        # Traps / Triggers
        if any(keyword in stripped.lower() for keyword in ("trap", "secret door", "trigger", "hazard")):
            coord_match = re.search(r"\(\s*(\d+)\s*,\s*(\d+)\s*\)", stripped)
            trigger_pos = {"x": current_room.origin_x + 1, "y": current_room.origin_y + 1}
            if coord_match:
                trigger_pos = {
                    "x": current_room.origin_x + int(coord_match.group(1)),
                    "y": current_room.origin_y + int(coord_match.group(2)),
                }

            # Extract test requirements
            test_req: dict[str, Any] = {}
            test_match = re.search(r"test:\s*(\w+)\s*(?:dc|target)?\s*(\d+)?", stripped, re.IGNORECASE)
            if test_match:
                skill_rule = test_match.group(1).lower()
                dc_val = int(test_match.group(2)) if test_match.group(2) else 15
                test_req = {"rule": skill_rule, "dc": dc_val}

            kind = "trap" if "trap" in stripped.lower() else "secret_door" if "secret" in stripped.lower() else "hazard"
            triggers.append(
                SceneTrigger(
                    trigger_id=f"trigger-{len(triggers) + 1}",
                    name=f"{kind.replace('_', ' ').capitalize()} in {current_room.name}",
                    kind=kind,
                    position=trigger_pos,
                    test_requirement=test_req,
                    effect={"description": stripped},
                )
            )
            continue

        # Encounters / Monsters
        encounter_match = re.search(
            r"[-*]?\s*(?:(\d+)\s+)?([\w\s]+?)\s+at\s+\(\s*(\d+)\s*,\s*(\d+)\s*\)(?:.*?definition\s+([\w\.\-]+))?",
            stripped,
            re.IGNORECASE,
        )
        if encounter_match:
            count = int(encounter_match.group(1) or 1)
            monster_name = encounter_match.group(2).strip()
            local_x = int(encounter_match.group(3))
            local_y = int(encounter_match.group(4))
            def_ref = encounter_match.group(5) or (
                "monster.cultist" if "cultist" in monster_name.lower()
                else "monster.goblin" if "goblin" in monster_name.lower()
                else f"monster.{monster_name.lower().replace(' ', '_')}"
            )

            for i in range(count):
                entities.append(
                    SceneEntity(
                        entity_id=f"npc-{len(entities) + 1}",
                        name=f"{monster_name} {i+1}" if count > 1 else monster_name,
                        kind="monster",
                        position={
                            "x": current_room.origin_x + local_x + i,
                            "y": current_room.origin_y + local_y,
                        },
                        definition_ref=def_ref,
                        ruleset_system=system_hint,
                    )
                )
            continue

    # Default entry point if none specified
    if not entry_points and rooms:
        entry_points.append({"x": rooms[0].origin_x + 1, "y": rooms[0].origin_y + 1})

    return IntermediateSceneManifest(
        quest_id=f"quest-{re.sub(r'[^a-zA-Z0-9]+', '-', title).lower().strip('-')}",
        title=title,
        system_hint=system_hint,
        description=" ".join(description_lines),
        required_level=required_level,
        recommended_level_min=recommended_level_min,
        recommended_level_max=recommended_level_max,
        party_size=party_size,
        party_size_max=party_size_max,
        main_quests=main_quests,
        side_quests=side_quests,
        npcs=npcs,
        shop_tier=shop_tier,
        shop_inventory=shop_inventory,
        rooms=rooms,
        entities=entities,
        triggers=triggers,
        entry_points=entry_points,
    )
