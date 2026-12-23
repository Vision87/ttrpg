from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from campaign.model import CampaignNPC
from campaign.store import CampaignNPCStore


def _npc(
    *,
    campaign_id: str = "campaign-1",
    npc_id: str = "npc-1",
) -> CampaignNPC:
    return CampaignNPC(
        npc_id=npc_id,
        campaign_id=campaign_id,
        name="Mara Venn",
        role="guide",
        ruleset_id="dnd35-core",
        description="Knows the old road.",
        source_adventure_id="adventure-1",
    )


def test_campaign_npc_round_trip_preserves_identity_and_lifecycle() -> None:
    with TemporaryDirectory() as directory:
        store = CampaignNPCStore(Path(directory) / "data")
        npc = _npc()
        store.save_npc(npc)

        loaded = store.load_npc("campaign-1", "npc-1")
        assert loaded.to_record() == npc.to_record()

        loaded.mark_dead("Sacrificed herself to hold the gate.")
        store.save_npc(loaded)

        assert store.list_npcs("campaign-1", alive_only=True) == []
        dead_npcs = store.list_npcs("campaign-1")
        assert len(dead_npcs) == 1
        assert dead_npcs[0].alive is False
        assert dead_npcs[0].history == [
            {
                "type": "NPCMarkedDead",
                "reason": "Sacrificed herself to hold the gate.",
            }
        ]


def test_campaign_npc_records_are_scoped_by_campaign() -> None:
    with TemporaryDirectory() as directory:
        store = CampaignNPCStore(Path(directory) / "data")
        store.save_npc(_npc(campaign_id="campaign-1"))
        store.save_npc(_npc(campaign_id="campaign-2"))

        assert len(store.list_npcs("campaign-1")) == 1
        assert len(store.list_npcs("campaign-2")) == 1
        assert store.list_npcs("campaign-3") == []


@pytest.mark.parametrize("record_id", ["../outside", "bad/id", ""])
def test_campaign_npc_store_rejects_unsafe_ids(record_id: str) -> None:
    with TemporaryDirectory() as directory:
        store = CampaignNPCStore(Path(directory) / "data")
        with pytest.raises(ValueError, match="ids must contain"):
            store.load_npc(record_id, "npc-1")
