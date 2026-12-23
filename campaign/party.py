"""System-selected NPC party assembly for adventures."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping
from uuid import NAMESPACE_URL, uuid4, uuid5

from campaign.model import CampaignNPC, CharacterIncarnation
from campaign.store import CampaignNPCStore
from character.model import Character
from character.templates import CharacterTemplate


_RECORD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class AdventureParty:
    campaign_id: str
    adventure_id: str
    primary_character_id: str
    primary_level: int
    npcs: list[CampaignNPC]

    def to_record(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "adventure_id": self.adventure_id,
            "primary_character_id": self.primary_character_id,
            "primary_level": self.primary_level,
            "party_size": len(self.npcs) + 1,
            "npcs": [npc.to_record() for npc in self.npcs],
        }


def templates_from_package(
    package: Mapping[str, Any],
    *,
    ruleset_id: str,
) -> list[CharacterTemplate]:
    package_id = package.get("id") or package.get("package_id")
    version = package.get("version")
    definitions = package.get("definitions", {})
    if not isinstance(package_id, str) or not package_id:
        raise ValueError("Ruleset package must have an id")
    if not isinstance(version, str) or not version:
        raise ValueError("Ruleset package must have a version")
    if not isinstance(definitions, dict):
        raise ValueError("Ruleset package definitions must be an object")

    templates: list[CharacterTemplate] = []
    for definition_id, definition in definitions.items():
        if not isinstance(definition, dict) or definition.get("type") != "template":
            continue
        template_id = definition.get("id", definition_id)
        name = definition.get("name")
        defaults = definition.get("creation_defaults")
        recommendations = definition.get("recommendations", {})
        if not isinstance(template_id, str) or not template_id:
            raise ValueError("Ruleset template must have an id")
        if not isinstance(name, str) or not name:
            raise ValueError(f"Ruleset template '{template_id}' must have a name")
        if not isinstance(defaults, dict):
            raise ValueError(
                f"Ruleset template '{template_id}' must have creation defaults"
            )
        if not isinstance(recommendations, dict):
            raise ValueError(
                f"Ruleset template '{template_id}' recommendations must be an object"
            )
        templates.append(
            CharacterTemplate(
                template_id=template_id,
                name=name,
                package_versions={package_id: version},
                defaults=defaults,
                recommendations=recommendations,
                ruleset_id=ruleset_id,
            )
        )
    return templates


def assemble_party(
    primary_character: Character,
    primary_incarnation: CharacterIncarnation,
    adventure: Mapping[str, Any],
    templates: Iterable[CharacterTemplate],
    npc_store: CampaignNPCStore,
    *,
    selected_party_size: int | None = None,
) -> AdventureParty:
    campaign_id = _validate_id(primary_incarnation.campaign_id, "Campaign")
    adventure_id = adventure.get("id") or adventure.get("quest_id")
    adventure_id = _validate_id(adventure_id, "Adventure")
    primary_level = primary_incarnation.level
    if (
        isinstance(primary_level, bool)
        or not isinstance(primary_level, int)
        or primary_level < 1
    ):
        raise ValueError("Primary character level must be a positive integer")
    if primary_incarnation.character_id != primary_character.character_id:
        raise ValueError("Primary character and incarnation ids must match")

    ruleset_id = primary_character.ruleset_id
    if not ruleset_id or adventure.get("ruleset_id") != ruleset_id:
        raise ValueError("Primary character and adventure must use the same ruleset")

    required_level = adventure.get("required_level")
    if required_level is not None and (
        isinstance(required_level, bool)
        or not isinstance(required_level, int)
        or required_level < 1
    ):
        raise ValueError("Adventure required level must be a positive integer")
    if required_level is not None and primary_level < required_level:
        raise ValueError(
            f"Primary character must be level {required_level} or higher"
        )

    party_size = adventure.get("party_size")
    if party_size is None:
        party_size = 1
    if (
        isinstance(party_size, bool)
        or not isinstance(party_size, int)
        or party_size < 1
    ):
        raise ValueError("Adventure party size must be a positive integer")
    party_size_max = adventure.get("party_size_max")
    if party_size_max is not None and (
        isinstance(party_size_max, bool)
        or not isinstance(party_size_max, int)
        or party_size_max < party_size
    ):
        raise ValueError("Adventure maximum party size is invalid")
    if selected_party_size is not None:
        if (
            isinstance(selected_party_size, bool)
            or not isinstance(selected_party_size, int)
            or selected_party_size < party_size
            or selected_party_size > (party_size_max or party_size)
        ):
            raise ValueError("Selected party size must be within the adventure's range")
        party_size = selected_party_size

    adventure_npcs = adventure.get("npcs", [])
    if not isinstance(adventure_npcs, list):
        raise ValueError("Adventure NPCs must be a list")
    stored_npcs = npc_store.list_npcs(campaign_id)
    persisted_current = _persist_adventure_npcs(
        campaign_id,
        adventure_id,
        ruleset_id,
        adventure_npcs,
        stored_npcs,
        npc_store,
    )
    context = _adventure_context(adventure)
    candidates = {
        npc.npc_id: npc
        for npc in npc_store.list_npcs(campaign_id, alive_only=True)
        if npc.ruleset_id == ruleset_id
    }
    candidates.update(
        {npc.npc_id: npc for npc in persisted_current if npc.alive}
    )

    npc_slots = party_size - 1
    selected = sorted(
        candidates.values(),
        key=lambda npc: (
            -_npc_relevance(npc, context),
            0 if _appears_in_adventure(npc, adventure_id) else 1,
            npc.name.casefold(),
            npc.npc_id,
        ),
    )[:npc_slots]

    compatible_templates = _compatible_templates(
        templates,
        ruleset_id,
        primary_character.package_versions,
    )
    template_uses: dict[str, int] = {}
    while len(selected) < npc_slots:
        if not compatible_templates:
            raise ValueError(
                "No compatible ruleset templates are available to complete the party"
            )
        template = max(
            compatible_templates,
            key=lambda candidate: (
                _role_relevance(_template_role(candidate), context),
                -template_uses.get(candidate.template_id, 0),
            ),
        )
        template_uses[template.template_id] = (
            template_uses.get(template.template_id, 0) + 1
        )
        selected.append(
            _create_campaign_npc(
                template,
                campaign_id,
                adventure_id,
                _adventure_title(adventure),
                _adventure_goal(adventure),
                template_uses[template.template_id],
                npc_store,
            )
        )

    return AdventureParty(
        campaign_id=campaign_id,
        adventure_id=adventure_id,
        primary_character_id=primary_character.character_id,
        primary_level=primary_level,
        npcs=selected,
    )


def _persist_adventure_npcs(
    campaign_id: str,
    adventure_id: str,
    ruleset_id: str,
    adventure_npcs: list[Any],
    stored_npcs: list[CampaignNPC],
    npc_store: CampaignNPCStore,
) -> list[CampaignNPC]:
    by_name = {
        _normalize_name(npc.name): npc
        for npc in stored_npcs
        if npc.ruleset_id == ruleset_id
    }
    persisted: list[CampaignNPC] = []
    for source in adventure_npcs:
        if not isinstance(source, dict):
            raise ValueError("Adventure NPC records must be objects")
        name = source.get("name")
        description = source.get("description", "")
        role = source.get("role")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Adventure NPC must have a name")
        if not isinstance(description, str):
            raise ValueError(f"Adventure NPC '{name}' description must be a string")
        if role is not None and (not isinstance(role, str) or not role.strip()):
            raise ValueError(f"Adventure NPC '{name}' role must be a non-empty string")

        normalized_name = _normalize_name(name)
        npc = by_name.get(normalized_name)
        if npc is None:
            stable_id = uuid5(
                NAMESPACE_URL,
                f"{campaign_id}:{adventure_id}:{normalized_name}",
            ).hex
            npc = CampaignNPC(
                npc_id=stable_id,
                campaign_id=campaign_id,
                name=name.strip(),
                role=role.strip() if role else _infer_role(description),
                ruleset_id=ruleset_id,
                description=description.strip(),
                source_adventure_id=adventure_id,
            )
            npc_store.save_npc(npc)
            by_name[normalized_name] = npc
        elif not npc.alive:
            persisted.append(npc)
            continue
        else:
            if role and npc.role == "story NPC":
                npc.role = role.strip()
            if description and not npc.description:
                npc.description = description.strip()
            if npc.source_adventure_id != adventure_id and not any(
                event.get("type") == "NPCAppearedInAdventure"
                and event.get("adventure_id") == adventure_id
                for event in npc.history
            ):
                npc.record_event(
                    {
                        "type": "NPCAppearedInAdventure",
                        "adventure_id": adventure_id,
                    }
                )
            npc_store.save_npc(npc)
        persisted.append(npc)
    return persisted


def _create_campaign_npc(
    template: CharacterTemplate,
    campaign_id: str,
    adventure_id: str,
    title: str,
    goal: str,
    use_number: int,
    npc_store: CampaignNPCStore,
) -> CampaignNPC:
    npc_id = uuid4().hex
    role = _template_role(template)
    suffix = f" {use_number}" if use_number > 1 else ""
    name = f"{template.name}{suffix}"
    character = template.apply(
        character_id=f"npc-{npc_id}",
        name=name,
    )
    npc = CampaignNPC(
        npc_id=npc_id,
        campaign_id=campaign_id,
        name=name,
        role=role,
        ruleset_id=template.ruleset_id or "",
        description=f"A {role} recruited for {title} to support: {goal}",
        source_adventure_id=adventure_id,
        template_id=template.template_id,
        character_record=character.to_record(),
    )
    npc.record_event({"type": "NPCGenerated", "adventure_id": adventure_id})
    npc_store.save_npc(npc)
    return npc


def _compatible_templates(
    templates: Iterable[CharacterTemplate],
    ruleset_id: str,
    package_versions: dict[str, str],
) -> list[CharacterTemplate]:
    return sorted(
        (
            template
            for template in templates
            if template.ruleset_id == ruleset_id
            and template.package_versions
            and all(
                package_versions.get(package_id) == version
                for package_id, version in template.package_versions.items()
            )
        ),
        key=lambda template: template.template_id,
    )


def _template_role(template: CharacterTemplate) -> str:
    recommendations = template.recommendations
    role = recommendations.get("party_role", recommendations.get("role"))
    if isinstance(role, str) and role.strip():
        return role.strip()
    if isinstance(role, list):
        for candidate in role:
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    choices = template.defaults.get("choices", {})
    if isinstance(choices, Mapping):
        for category in ("class", "classes", "career", "careers"):
            values = choices.get(category, [])
            if isinstance(values, list):
                for candidate in values:
                    if isinstance(candidate, str) and candidate:
                        return candidate.rsplit(".", 1)[-1].replace("-", " ")
    return template.name


def _npc_relevance(npc: CampaignNPC, context: set[str]) -> int:
    role_words = _words(npc.role)
    description_words = _words(npc.description)
    return 3 * len(role_words & context) + len(description_words & context)


def _role_relevance(role: str, context: set[str]) -> int:
    return len(_words(role) & context)


def _adventure_context(adventure: Mapping[str, Any]) -> set[str]:
    text = [
        _adventure_title(adventure),
        str(adventure.get("description", "")),
        *_string_list(adventure.get("main_quests", [])),
        *_string_list(adventure.get("side_quests", [])),
    ]
    return _words(" ".join(text))


def _adventure_title(adventure: Mapping[str, Any]) -> str:
    title = adventure.get("title", "the adventure")
    return title.strip() if isinstance(title, str) and title.strip() else "the adventure"


def _adventure_goal(adventure: Mapping[str, Any]) -> str:
    main_quests = _string_list(adventure.get("main_quests", []))
    if main_quests:
        return main_quests[0]
    description = adventure.get("description")
    return description.strip() if isinstance(description, str) and description.strip() else _adventure_title(adventure)


def _string_list(value: Any) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _appears_in_adventure(npc: CampaignNPC, adventure_id: str) -> bool:
    return npc.source_adventure_id == adventure_id or any(
        event.get("type") == "NPCAppearedInAdventure"
        and event.get("adventure_id") == adventure_id
        for event in npc.history
    )


def _infer_role(description: str) -> str:
    match = re.match(r"\s*(?:a|an|the)\s+([^.;]+)", description, re.IGNORECASE)
    if match:
        role = re.split(
            r"\s+(?:who|that|with|known as|known for|is|was)\b",
            match.group(1),
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0].strip()
        if role:
            return role
    return "story NPC"


def _normalize_name(name: str) -> str:
    return " ".join(name.casefold().split())


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold()))


def _validate_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _RECORD_ID.fullmatch(value):
        raise ValueError(
            f"{label} id must contain only letters, numbers, '_' or '-'"
        )
    return value
