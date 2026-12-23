"""Persistence for campaign-scoped NPC identity and lifecycle."""

from __future__ import annotations

import json
import re
from pathlib import Path

from campaign.model import CampaignNPC


_RECORD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class CampaignNPCStore:
    def __init__(self, data_directory: Path) -> None:
        self.data_directory = Path(data_directory)

    def save_npc(self, npc: CampaignNPC) -> None:
        campaign_id = self._validate_id(npc.campaign_id)
        npc_id = self._validate_id(npc.npc_id)
        directory = self._npc_directory(campaign_id, create=True)
        record_path = directory / f"{npc_id}.json"
        self._validate_record_path(record_path)
        record_path.write_text(
            json.dumps(npc.to_record(), sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )

    def load_npc(self, campaign_id: str, npc_id: str) -> CampaignNPC:
        campaign_id = self._validate_id(campaign_id)
        npc_id = self._validate_id(npc_id)
        record_path = self._npc_directory(campaign_id) / f"{npc_id}.json"
        self._validate_record_path(record_path, must_exist=True)
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or record.get("id") != npc_id:
            raise ValueError("Stored campaign NPC id does not match its filename")
        npc = CampaignNPC.from_record(record)
        if npc.campaign_id != campaign_id:
            raise ValueError("Stored campaign NPC belongs to a different campaign")
        return npc

    def list_npcs(
        self,
        campaign_id: str,
        *,
        alive_only: bool = False,
    ) -> list[CampaignNPC]:
        campaign_id = self._validate_id(campaign_id)
        directory = self._npc_directory(campaign_id)
        if not directory.exists():
            return []
        npcs: list[CampaignNPC] = []
        for record_path in sorted(directory.glob("*.json")):
            if record_path.is_symlink():
                raise ValueError("Campaign NPC records cannot be symbolic links")
            npc = self.load_npc(campaign_id, record_path.stem)
            if not alive_only or npc.alive:
                npcs.append(npc)
        return npcs

    def _npc_directory(self, campaign_id: str, *, create: bool = False) -> Path:
        root = self.data_directory.resolve()
        if create:
            root.mkdir(parents=True, exist_ok=True)
        paths = (
            root / "campaigns",
            root / "campaigns" / campaign_id,
            root / "campaigns" / campaign_id / "npcs",
        )
        for path in paths:
            if path.is_symlink():
                raise ValueError("Campaign NPC storage paths cannot be symbolic links")
            if path.exists() and not path.is_dir():
                raise ValueError("Campaign NPC storage path is not a directory")
            if create:
                path.mkdir(exist_ok=True)
            if path.exists() and not path.resolve().is_relative_to(root):
                raise ValueError("Campaign NPC storage path escapes the data directory")
        return paths[-1]

    def _validate_record_path(
        self,
        record_path: Path,
        *,
        must_exist: bool = False,
    ) -> None:
        if record_path.is_symlink():
            raise ValueError("Campaign NPC records cannot be symbolic links")
        if must_exist and not record_path.is_file():
            raise FileNotFoundError(record_path)
        if record_path.exists() and not record_path.resolve().is_relative_to(
            self.data_directory.resolve()
        ):
            raise ValueError("Campaign NPC record path escapes the data directory")

    @staticmethod
    def _validate_id(record_id: str) -> str:
        if not isinstance(record_id, str) or not _RECORD_ID.fullmatch(record_id):
            raise ValueError(
                "Campaign and NPC ids must contain only letters, numbers, '_' or '-'"
            )
        return record_id
