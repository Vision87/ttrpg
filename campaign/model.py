"""Campaign configuration and character-incarnation models."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Campaign:
    campaign_id: str
    name: str
    game_family: str
    packages: dict[str, str]
    validation_policy: str = "guided"
    package_lock: bool = True


@dataclass
class CharacterIncarnation:
    incarnation_id: str
    character_id: str
    campaign_id: str
    level: int = 1
    experience: int = 0
    inventory: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    relationships: dict[str, str] = field(default_factory=dict)
    quest_state: dict[str, Any] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)

    def record_event(self, event: dict[str, Any]) -> None:
        self.history.append(dict(event))


@dataclass
class CampaignNPC:
    npc_id: str
    campaign_id: str
    name: str
    role: str
    ruleset_id: str
    description: str = ""
    source_adventure_id: str | None = None
    template_id: str | None = None
    character_record: dict[str, Any] | None = None
    alive: bool = True
    history: list[dict[str, Any]] = field(default_factory=list)

    @property
    def player_controlled(self) -> bool:
        return False

    def record_event(self, event: dict[str, Any]) -> None:
        self.history.append(deepcopy(event))

    def mark_dead(self, reason: str) -> None:
        if not self.alive:
            raise ValueError("Campaign NPC is already dead")
        self.alive = False
        self.record_event({"type": "NPCMarkedDead", "reason": reason})

    def to_record(self) -> dict[str, Any]:
        return {
            "id": self.npc_id,
            "campaign_id": self.campaign_id,
            "name": self.name,
            "role": self.role,
            "ruleset_id": self.ruleset_id,
            "description": self.description,
            "source_adventure_id": self.source_adventure_id,
            "template_id": self.template_id,
            "character_record": deepcopy(self.character_record),
            "player_controlled": False,
            "alive": self.alive,
            "history": deepcopy(self.history),
        }

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> CampaignNPC:
        required_fields = ("id", "campaign_id", "name", "role", "ruleset_id")
        if any(
            not isinstance(record.get(field), str) or not record[field]
            for field in required_fields
        ):
            raise ValueError("Campaign NPC record is missing required string fields")
        alive = record.get("alive", True)
        history = record.get("history", [])
        if not isinstance(alive, bool) or not isinstance(history, list):
            raise ValueError("Campaign NPC alive status or history is invalid")
        if not all(isinstance(event, dict) for event in history):
            raise ValueError("Campaign NPC history entries must be objects")
        description = record.get("description", "")
        source_adventure_id = record.get("source_adventure_id")
        template_id = record.get("template_id")
        character_record = record.get("character_record")
        if not isinstance(description, str):
            raise ValueError("Campaign NPC description must be a string")
        if source_adventure_id is not None and not isinstance(
            source_adventure_id, str
        ):
            raise ValueError("Campaign NPC source adventure id must be a string")
        if template_id is not None and not isinstance(template_id, str):
            raise ValueError("Campaign NPC template id must be a string")
        if character_record is not None and not isinstance(character_record, dict):
            raise ValueError("Campaign NPC character record must be an object")
        if record.get("player_controlled", False) is not False:
            raise ValueError("Campaign NPCs cannot be directly player-controlled")
        return cls(
            npc_id=record["id"],
            campaign_id=record["campaign_id"],
            name=record["name"],
            role=record["role"],
            ruleset_id=record["ruleset_id"],
            description=description,
            source_adventure_id=source_adventure_id,
            template_id=template_id,
            character_record=deepcopy(character_record),
            alive=alive,
            history=deepcopy(history),
        )
