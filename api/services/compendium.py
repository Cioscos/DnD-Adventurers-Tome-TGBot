"""Compendium rules (kinds, link shapes, parent checks, player visibility) and the lore read model."""
import json
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.campaign import LoreLinkRead, LoreRead, QuestStepRead
from api.services.atlas import map_visible
from api.services.game_sessions import active_session_id, touch
from core.db.models import (
    CampaignLore, CampaignLoreLink, CampaignMap, CampaignQuestStep, GameSession, SessionMessage, SessionRole,
)

KINDS = ("lore", "npc", "organization", "place", "quest", "loot")
PARENT_KINDS = {"npc", "organization", "place", "loot"}
ATTITUDES = ("ally", "friendly", "neutral", "wary", "hostile")
QUEST_STATUSES = ("open", "completed", "failed")

# link kind -> (allowed from kinds, allowed to kinds)
_SHAPES = {
    "member": ({"npc"}, {"organization"}),
    "attitude": ({"npc", "organization"}, {"organization"}),
    "giver": ({"quest"}, {"npc"}),
    "location": ({"quest"}, {"place"}),
}


def quest_title(number: int) -> str:
    return f"Quest #{number}"


def link_shape_ok(kind: str, from_kind: str, to_kind: str | None) -> bool:
    """to_kind None means the party, allowed only for attitude."""
    shape = _SHAPES.get(kind)
    if shape is None or from_kind not in shape[0]:
        return False
    return kind == "attitude" if to_kind is None else to_kind in shape[1]


def ancestors(entry, by_id: dict) -> list:
    """Parents from the nearest up; stops on a missing id or a cycle."""
    out, seen = [], {entry.id}
    pid = entry.parent_id
    while pid is not None and pid in by_id and pid not in seen:
        seen.add(pid)
        out.append(by_id[pid])
        pid = by_id[pid].parent_id
    return out


def check_parent(entry_id: int | None, parent_id: int, by_id: dict) -> None:
    parent = by_id.get(parent_id)
    bad = (
        parent is None
        or parent.kind != "place"
        or parent_id == entry_id
        or (entry_id is not None and any(a.id == entry_id for a in ancestors(parent, by_id)))
    )
    if bad:
        raise HTTPException(status_code=422, detail="invalid_parent")


def entry_visible(e, is_gm: bool) -> bool:
    return is_gm or e.revealed_at is not None


def link_visible(link, by_id: dict, is_gm: bool) -> bool:
    if is_gm:
        return True
    src = by_id.get(link.from_id)
    dst = by_id.get(link.to_id) if link.to_id is not None else None
    if src is None or not entry_visible(src, False):
        return False
    if link.to_id is not None and (dst is None or not entry_visible(dst, False)):
        return False
    if link.kind in ("member", "attitude"):
        return link.revealed_at is not None
    return True


def steps_visible(quest, is_gm: bool) -> bool:
    return is_gm or (
        quest.revealed_at is not None and (quest.checklist_public or quest.quest_status != "open")
    )


def visible_parent_id(e, by_id: dict, is_gm: bool) -> int | None:
    parent = by_id.get(e.parent_id) if e.parent_id is not None else None
    return parent.id if parent is not None and entry_visible(parent, is_gm) else None


@dataclass
class Snapshot:
    entries: list
    links: list
    steps: list
    maps: list  # only maps linked to a place

    @property
    def by_id(self) -> dict:
        return {e.id: e for e in self.entries}


async def revealed_entry_ids(db: AsyncSession, campaign_id: int) -> set[int]:
    """Ids of the campaign's revealed entries: what a player may be shown as an atlas link."""
    return set((await db.execute(
        select(CampaignLore.id).where(CampaignLore.campaign_id == campaign_id, CampaignLore.revealed_at.is_not(None))
    )).scalars())


async def load_campaign(db: AsyncSession, campaign_id: int) -> Snapshot:
    async def rows(stmt) -> list:
        return list((await db.execute(stmt)).scalars().all())

    return Snapshot(
        entries=await rows(select(CampaignLore).where(CampaignLore.campaign_id == campaign_id)),
        links=await rows(select(CampaignLoreLink).where(CampaignLoreLink.campaign_id == campaign_id)),
        steps=await rows(
            select(CampaignQuestStep).join(CampaignLore, CampaignQuestStep.lore_id == CampaignLore.id)
            .where(CampaignLore.campaign_id == campaign_id)
            .order_by(CampaignQuestStep.position, CampaignQuestStep.id)
        ),
        maps=await rows(
            select(CampaignMap).where(CampaignMap.campaign_id == campaign_id, CampaignMap.place_id.is_not(None))
            .order_by(CampaignMap.id)
        ),
    )


def read_entries(snap: Snapshot, is_gm: bool) -> list[LoreRead]:
    """Every entry the viewer may see, newest first; hidden entries never leak through links/parent/map."""
    by_id = snap.by_id
    links = [
        LoreLinkRead(
            id=lk.id, kind=lk.kind, from_id=lk.from_id, to_id=lk.to_id, role=lk.role, attitude=lk.attitude,
            revealed=lk.revealed_at is not None if lk.kind in ("member", "attitude") else True,
        )
        for lk in snap.links if link_visible(lk, by_id, is_gm)
    ]
    out = []
    for e in sorted(
        (e for e in snap.entries if entry_visible(e, is_gm)),
        key=lambda r: (r.revealed_at or r.created_at, r.id), reverse=True,
    ):
        steps = None
        if e.kind == "quest" and steps_visible(e, is_gm):
            steps = [
                QuestStepRead(id=s.id, position=s.position, text=s.text, done=s.done_at is not None)
                for s in snap.steps if s.lore_id == e.id
            ]
        out.append(LoreRead(
            id=e.id, title=e.title, body=e.body, tags=list(e.tags or []),
            has_image=bool(e.image_path), has_audio=bool(e.audio_path),
            revealed=e.revealed_at is not None, revealed_at=e.revealed_at,
            created_at=e.created_at, updated_at=e.updated_at,
            kind=e.kind, parent_id=visible_parent_id(e, by_id, is_gm), quest_number=e.quest_number,
            quest_status=e.quest_status, quest_reward=e.quest_reward, checklist_public=e.checklist_public,
            links=[lk for lk in links if e.id in (lk.from_id, lk.to_id)],
            steps=steps,
            map_id=next((m.id for m in snap.maps if m.place_id == e.id and map_visible(m, is_gm)), None),
        ))
    return out


async def feed(db: AsyncSession, campaign_id: int, user_id: int, body: str, payload: dict, now: str) -> None:
    """GM message in the active evening's feed; no-op without an active session."""
    session_id = await active_session_id(db, campaign_id)
    if session_id is None:
        return
    touch(await db.get(GameSession, session_id))
    db.add(SessionMessage(
        session_id=session_id, user_id=user_id, role=SessionRole.GAME_MASTER, body=body, sent_at=now,
        sender_display_name="__GM__", trade_payload=json.dumps(payload),
    ))
