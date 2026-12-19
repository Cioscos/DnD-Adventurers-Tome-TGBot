"""Campaign lore: GM-authored entries (drafts until revealed) with optional image/audio."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import DEV_USER_ID, get_current_user, verify_init_data
from api.database import get_db
from api.schemas.campaign import LoreLinkCreate, LoreLinkUpdate, LoreRead, QuestStepCreate, QuestStepReorder, QuestStepUpdate
from api.services import campaigns as svc
from api.services import compendium as comp
from api.services.campaigns import unlink_file
from core.db.models import CampaignLore, CampaignLoreLink, CampaignMap, CampaignMapMarker, CampaignQuestStep
from api.services.campaigns import campaign_access

router = APIRouter(prefix="/campaigns/{campaign_id}/lore", tags=["lore"])

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_AUDIO_EXTS = {".webm", ".ogg", ".mp3", ".wav", ".m4a", ".aac"}
_MAX_IMAGE = 10 * 1024 * 1024
_MAX_AUDIO = 5 * 1024 * 1024
_MEDIA = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
    ".gif": "image/gif", ".webm": "audio/webm", ".ogg": "audio/ogg", ".mp3": "audio/mpeg",
    ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac",
}


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")  # naive UTC, like sessions._now()


async def _read(db: AsyncSession, campaign_id: int, lore_id: int) -> LoreRead:
    """GM view of one entry (only the GM writes)."""
    entries = comp.read_entries(await comp.load_campaign(db, campaign_id), True)
    return next(e for e in entries if e.id == lore_id)


async def _lore(db: AsyncSession, campaign_id: int, lore_id: int) -> CampaignLore:
    lore = await db.get(CampaignLore, lore_id)
    if lore is None or lore.campaign_id != campaign_id:
        raise HTTPException(status_code=404, detail="lore_not_found")
    return lore


async def _gm_lore(db: AsyncSession, campaign_id: int, lore_id: int, user_id: int) -> CampaignLore:
    if not await campaign_access(db, campaign_id, user_id):
        raise HTTPException(status_code=403, detail="gm_only")
    return await _lore(db, campaign_id, lore_id)


def _title(raw: Optional[str], kind: str) -> Optional[str]:
    """Clean title; None means automatic (quests only)."""
    title = (raw or "").strip()
    if not title and kind != "quest":
        raise HTTPException(status_code=422, detail="invalid_title")
    return title or None


def _check_kind(kind: str) -> None:
    if kind not in comp.KINDS:
        raise HTTPException(status_code=422, detail="invalid_kind")


def _check_status(quest_status: Optional[str]) -> None:
    if quest_status is not None and quest_status not in comp.QUEST_STATUSES:
        raise HTTPException(status_code=422, detail="invalid_quest_status")


def _check_body(body: str, kind: str) -> None:
    if kind == "quest" and not body.strip():
        raise HTTPException(status_code=422, detail="invalid_body")


async def _next_quest_number(db: AsyncSession, campaign_id: int) -> int:
    top = (await db.execute(
        select(func.max(CampaignLore.quest_number)).where(CampaignLore.campaign_id == campaign_id)
    )).scalar()
    return (top or 0) + 1


def _tags(raw: Optional[str]) -> list[str]:
    try:
        tags = json.loads(raw or "[]")
    except ValueError:
        tags = None
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise HTTPException(status_code=422, detail="invalid_tags")
    return tags


async def _save(campaign_id: int, file: UploadFile, exts: set[str], max_size: int) -> str:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in exts:
        raise HTTPException(status_code=400, detail=f"File format not allowed. Allowed: {', '.join(sorted(exts))}")
    content = await file.read(max_size + 1)  # mai più del limite in memoria
    if len(content) > max_size:
        raise HTTPException(status_code=400, detail=f"File too large (max {max_size // (1024 * 1024)} MB)")
    folder = svc.LORE_DIR / str(campaign_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{suffix}"
    path.write_bytes(content)
    return str(path)


async def _save_both(
    campaign_id: int, image: Optional[UploadFile], audio: Optional[UploadFile]
) -> tuple[Optional[str], Optional[str]]:
    """Validate and store the optional uploads; no file is left behind if one is rejected."""
    new_image = new_audio = None
    try:
        if image is not None:
            new_image = await _save(campaign_id, image, _IMAGE_EXTS, _MAX_IMAGE)
        if audio is not None:
            new_audio = await _save(campaign_id, audio, _AUDIO_EXTS, _MAX_AUDIO)
    except HTTPException:
        unlink_file(new_image)
        raise
    return new_image, new_audio


@router.get("", response_model=list[LoreRead])
async def list_lore(
    campaign_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> list[LoreRead]:
    is_gm = await campaign_access(db, campaign_id, user_id)
    return comp.read_entries(await comp.load_campaign(db, campaign_id), is_gm)


@router.post("", response_model=LoreRead, status_code=201)
async def create_lore(
    campaign_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    title: str | None = Form(None, max_length=120),
    body: str = Form(""),
    tags: str = Form("[]"),
    kind: str = Form("lore"),
    parent_id: int | None = Form(None),
    quest_status: str | None = Form(None),
    quest_reward: str | None = Form(None),
    checklist_public: bool = Form(False),
    image: UploadFile | None = File(None),
    audio: UploadFile | None = File(None),
) -> LoreRead:
    if not await campaign_access(db, campaign_id, user_id):
        raise HTTPException(status_code=403, detail="gm_only")
    # validate before writing any file
    _check_kind(kind)
    _check_status(quest_status)
    _check_body(body, kind)
    tag_list, clean_title = _tags(tags), _title(title, kind)
    if kind not in comp.PARENT_KINDS:
        parent_id = None
    if parent_id is not None:
        comp.check_parent(None, parent_id, (await comp.load_campaign(db, campaign_id)).by_id)
    is_quest = kind == "quest"
    number = await _next_quest_number(db, campaign_id) if is_quest else None
    new_image, new_audio = await _save_both(campaign_id, image, audio)
    now = _now()
    lore = CampaignLore(
        campaign_id=campaign_id, title=clean_title or comp.quest_title(number), body=body, tags=tag_list,
        image_path=new_image, audio_path=new_audio, created_at=now, updated_at=now,
        kind=kind, parent_id=parent_id, quest_number=number,
        quest_status=(quest_status or "open") if is_quest else None,
        quest_reward=(quest_reward or None) if is_quest else None,
        checklist_public=checklist_public and is_quest,
    )
    db.add(lore)
    await db.flush()
    return await _read(db, campaign_id, lore.id)


@router.patch("/{lore_id}", response_model=LoreRead)
async def update_lore(
    campaign_id: int,
    lore_id: int,
    request: Request,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    title: str | None = Form(None, max_length=120),
    body: str | None = Form(None),
    tags: str | None = Form(None),
    kind: str | None = Form(None),
    parent_id: int | None = Form(None),
    quest_status: str | None = Form(None),
    quest_reward: str | None = Form(None),
    checklist_public: bool | None = Form(None),
    image: UploadFile | None = File(None),
    audio: UploadFile | None = File(None),
    remove_image: bool = Form(False),
    remove_audio: bool = Form(False),
) -> LoreRead:
    lore = await _gm_lore(db, campaign_id, lore_id, user_id)
    # FastAPI turns an empty form field into None: read the raw form to tell "sent empty" (= clear) apart.
    raw = await request.form()
    cleared = {k for k in ("title", "body", "quest_reward", "parent_id") if raw.get(k) == ""}
    snap = await comp.load_campaign(db, campaign_id)
    by_id = snap.by_id
    # validate before writing any file
    new_kind = kind or lore.kind
    _check_kind(new_kind)
    _check_status(quest_status)
    kind_changed = new_kind != lore.kind
    is_quest = new_kind == "quest"
    new_body = "" if "body" in cleared else (body if body is not None else lore.body)
    _check_body(new_body, new_kind)
    tag_list = _tags(tags) if tags is not None else None
    title_sent = "title" in cleared or title is not None
    clean_title = _title(title, new_kind) if title_sent else lore.title
    new_parent = None if "parent_id" in cleared else (parent_id if parent_id is not None else lore.parent_id)
    if new_kind not in comp.PARENT_KINDS:
        new_parent = None
    elif parent_id is not None:
        comp.check_parent(lore.id, parent_id, by_id)
    new_image, new_audio = await _save_both(campaign_id, image, audio)
    stale: list[Optional[str]] = []
    if new_image or remove_image:
        stale.append(lore.image_path)
        lore.image_path = new_image
    if new_audio or remove_audio:
        stale.append(lore.audio_path)
        lore.audio_path = new_audio
    if kind_changed:
        if lore.kind == "place":
            for e in snap.entries:
                if e.parent_id == lore.id:
                    e.parent_id = None
            for m in snap.maps:
                if m.place_id == lore.id:
                    m.place_id = None
        for lk in snap.links:
            if lore.id not in (lk.from_id, lk.to_id):
                continue
            src = new_kind if lk.from_id == lore.id else by_id[lk.from_id].kind
            dst = None if lk.to_id is None else new_kind if lk.to_id == lore.id else by_id[lk.to_id].kind
            if not comp.link_shape_ok(lk.kind, src, dst):
                await db.delete(lk)
        lore.checklist_public = False
        lore.quest_status = "open" if is_quest else None
    old_status = lore.quest_status
    if is_quest:
        if lore.quest_number is None:
            lore.quest_number = await _next_quest_number(db, campaign_id)
        if quest_status is not None:
            lore.quest_status = quest_status
        if "quest_reward" in cleared:
            lore.quest_reward = None
        elif quest_reward is not None:
            lore.quest_reward = quest_reward
        if checklist_public is not None:
            lore.checklist_public = checklist_public
    else:
        lore.quest_reward = None
    lore.kind = new_kind
    lore.title = clean_title or comp.quest_title(lore.quest_number)
    lore.body = new_body
    lore.parent_id = new_parent
    if tag_list is not None:
        lore.tags = tag_list
    lore.updated_at = _now()
    if is_quest and not kind_changed and lore.revealed_at is not None and lore.quest_status != old_status:
        verb = {"open": "riaperta", "completed": "completata", "failed": "fallita"}[lore.quest_status]
        await comp.feed(db, campaign_id, user_id, f"Quest {verb}: {lore.title}", {
            "kind": "quest_status", "lore_id": lore.id, "title": lore.title, "status": lore.quest_status,
        }, lore.updated_at)
    await db.flush()
    for p in stale:
        unlink_file(p)
    return await _read(db, campaign_id, lore.id)


@router.delete("/{lore_id}", status_code=204)
async def delete_lore(
    campaign_id: int,
    lore_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> Response:
    lore = await _gm_lore(db, campaign_id, lore_id, user_id)
    paths = [lore.image_path, lore.audio_path]
    # Explicit like delete_map: no reliance on FK cascades (these columns have no FK).
    await db.execute(update(CampaignLore).where(CampaignLore.parent_id == lore_id).values(parent_id=None))
    await db.execute(update(CampaignMap).where(CampaignMap.place_id == lore_id).values(place_id=None))
    await db.execute(update(CampaignMapMarker).where(CampaignMapMarker.entry_id == lore_id).values(entry_id=None))
    await db.execute(delete(CampaignLoreLink).where(
        (CampaignLoreLink.from_id == lore_id) | (CampaignLoreLink.to_id == lore_id)))
    await db.execute(delete(CampaignQuestStep).where(CampaignQuestStep.lore_id == lore_id))
    await db.delete(lore)
    await db.flush()
    for p in paths:
        unlink_file(p)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{lore_id}/reveal", response_model=LoreRead)
async def reveal_lore(
    campaign_id: int,
    lore_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    lore = await _gm_lore(db, campaign_id, lore_id, user_id)
    if lore.revealed_at is None:
        # a place brings its hidden ancestor places along (outermost first); other kinds never do
        ups = comp.ancestors(lore, (await comp.load_campaign(db, campaign_id)).by_id) if lore.kind == "place" else []
        now = _now()
        for e in [*reversed(ups), lore]:
            if e.revealed_at is not None:
                continue
            e.revealed_at = e.updated_at = now
            await comp.feed(db, campaign_id, user_id, f"Il master ha rivelato: {e.title}", {
                "kind": "lore_reveal", "lore_id": e.id, "title": e.title, "entry_kind": e.kind,
            }, now)
        await db.flush()
    return await _read(db, campaign_id, lore.id)


@router.post("/{lore_id}/hide", response_model=LoreRead)
async def hide_lore(
    campaign_id: int,
    lore_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    lore = await _gm_lore(db, campaign_id, lore_id, user_id)
    if lore.revealed_at is not None:
        lore.revealed_at = None
        lore.updated_at = _now()
        await db.flush()
    return await _read(db, campaign_id, lore.id)


async def _quest_steps(
    db: AsyncSession, campaign_id: int, lore_id: int, user_id: int
) -> list[CampaignQuestStep]:
    """GM-only: the quest's steps in order."""
    lore = await _gm_lore(db, campaign_id, lore_id, user_id)
    if lore.kind != "quest":
        raise HTTPException(status_code=422, detail="not_a_quest")
    return list((await db.execute(
        select(CampaignQuestStep).where(CampaignQuestStep.lore_id == lore_id)
        .order_by(CampaignQuestStep.position, CampaignQuestStep.id)
    )).scalars().all())


async def _step_done(db: AsyncSession, campaign_id: int, lore_id: int) -> LoreRead:
    await db.flush()
    return await _read(db, campaign_id, lore_id)


@router.post("/{lore_id}/steps", response_model=LoreRead)
async def add_step(
    campaign_id: int,
    lore_id: int,
    body: QuestStepCreate,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    steps = await _quest_steps(db, campaign_id, lore_id, user_id)
    db.add(CampaignQuestStep(
        lore_id=lore_id, position=max((s.position for s in steps), default=-1) + 1,
        text=body.text, created_at=_now(),
    ))
    return await _step_done(db, campaign_id, lore_id)


# declared before /steps/{step_id} so "reorder" is never read as an id
@router.post("/{lore_id}/steps/reorder", response_model=LoreRead)
async def reorder_steps(
    campaign_id: int,
    lore_id: int,
    body: QuestStepReorder,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    steps = await _quest_steps(db, campaign_id, lore_id, user_id)
    if sorted(body.ids) != sorted(s.id for s in steps):
        raise HTTPException(status_code=422, detail="invalid_order")
    by_id = {s.id: s for s in steps}
    for pos, sid in enumerate(body.ids):
        by_id[sid].position = pos
    return await _step_done(db, campaign_id, lore_id)


@router.patch("/{lore_id}/steps/{step_id}", response_model=LoreRead)
async def update_step(
    campaign_id: int,
    lore_id: int,
    step_id: int,
    body: QuestStepUpdate,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    step = next((s for s in await _quest_steps(db, campaign_id, lore_id, user_id) if s.id == step_id), None)
    if step is None:
        raise HTTPException(status_code=404, detail="step_not_found")
    if body.text is not None:
        step.text = body.text
    if body.done is not None:
        step.done_at = _now() if body.done else None
    return await _step_done(db, campaign_id, lore_id)


@router.delete("/{lore_id}/steps/{step_id}", response_model=LoreRead)
async def delete_step(
    campaign_id: int,
    lore_id: int,
    step_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    step = next((s for s in await _quest_steps(db, campaign_id, lore_id, user_id) if s.id == step_id), None)
    if step is None:
        raise HTTPException(status_code=404, detail="step_not_found")
    await db.delete(step)
    return await _step_done(db, campaign_id, lore_id)


_ATTITUDE_IT = {"ally": "alleato", "friendly": "amichevole", "neutral": "neutrale", "wary": "diffidente", "hostile": "ostile"}


async def _link(db: AsyncSession, campaign_id: int, lore_id: int, link_id: int, user_id: int):
    """GM-only: (source entry, link) with the link belonging to that entry."""
    lore = await _gm_lore(db, campaign_id, lore_id, user_id)
    link = await db.get(CampaignLoreLink, link_id)
    if link is None or link.from_id != lore.id:
        raise HTTPException(status_code=404, detail="link_not_found")
    return lore, link


@router.post("/{lore_id}/links", response_model=LoreRead)
async def add_link(
    campaign_id: int,
    lore_id: int,
    body: LoreLinkCreate,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    lore = await _gm_lore(db, campaign_id, lore_id, user_id)
    target = None
    if body.to_id is not None:
        target = await db.get(CampaignLore, body.to_id)
        if target is None or target.campaign_id != campaign_id or target.id == lore_id:
            raise HTTPException(status_code=422, detail="invalid_link")
    if not comp.link_shape_ok(body.kind, lore.kind, target.kind if target else None):
        raise HTTPException(status_code=422, detail="invalid_link")
    if (body.kind == "attitude") != (body.attitude is not None):
        raise HTTPException(status_code=422, detail="invalid_attitude")
    if body.role and body.kind != "member":
        raise HTTPException(status_code=422, detail="invalid_role")
    same = select(CampaignLoreLink).where(
        CampaignLoreLink.from_id == lore_id, CampaignLoreLink.kind == body.kind,
    )
    if body.kind == "giver":
        for old in (await db.execute(same)).scalars():
            await db.delete(old)
        await db.flush()  # the UNIQUE would fire if the INSERT ran before the DELETE
    else:
        # explicit select: SQLite's UNIQUE ignores rows whose to_id is NULL
        dup = same.where(CampaignLoreLink.to_id.is_(None) if body.to_id is None else CampaignLoreLink.to_id == body.to_id)
        if (await db.execute(dup)).first() is not None:
            raise HTTPException(status_code=409, detail="link_exists")
    now = _now()
    db.add(CampaignLoreLink(
        campaign_id=campaign_id, from_id=lore_id, to_id=body.to_id, kind=body.kind,
        role=body.role or None, attitude=body.attitude, created_at=now, updated_at=now,
    ))
    return await _step_done(db, campaign_id, lore_id)


@router.patch("/{lore_id}/links/{link_id}", response_model=LoreRead)
async def update_link(
    campaign_id: int,
    lore_id: int,
    link_id: int,
    body: LoreLinkUpdate,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    _, link = await _link(db, campaign_id, lore_id, link_id, user_id)
    if "role" in body.model_fields_set:
        if body.role and link.kind != "member":
            raise HTTPException(status_code=422, detail="invalid_role")
        link.role = body.role or None
    if "attitude" in body.model_fields_set:
        if link.kind != "attitude" or body.attitude is None:
            raise HTTPException(status_code=422, detail="invalid_attitude")
        link.attitude = body.attitude
    link.updated_at = _now()
    return await _step_done(db, campaign_id, lore_id)


@router.delete("/{lore_id}/links/{link_id}", response_model=LoreRead)
async def delete_link(
    campaign_id: int,
    lore_id: int,
    link_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    _, link = await _link(db, campaign_id, lore_id, link_id, user_id)
    await db.delete(link)
    return await _step_done(db, campaign_id, lore_id)


@router.post("/{lore_id}/links/{link_id}/reveal", response_model=LoreRead)
async def reveal_link(
    campaign_id: int,
    lore_id: int,
    link_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    lore, link = await _link(db, campaign_id, lore_id, link_id, user_id)
    if link.kind not in ("member", "attitude"):
        raise HTTPException(status_code=422, detail="link_not_revealable")
    target = await db.get(CampaignLore, link.to_id) if link.to_id is not None else None
    if lore.revealed_at is None or (link.to_id is not None and (target is None or target.revealed_at is None)):
        raise HTTPException(status_code=409, detail="link_endpoint_hidden")
    if link.revealed_at is None:
        now = _now()
        link.revealed_at = link.updated_at = now
        if link.kind == "member":
            body = f"{lore.title} — {link.role} di {target.title}" if link.role else f"{lore.title} — membro di {target.title}"
        else:
            body = f"{lore.title} — {_ATTITUDE_IT[link.attitude]} verso {target.title if target else 'il gruppo'}"
        await comp.feed(db, campaign_id, user_id, body, {
            "kind": "link_reveal", "link_id": link.id, "lore_id": lore.id, "link_kind": link.kind,
            "from_title": lore.title, "to_title": target.title if target else None,
            "role": link.role, "attitude": link.attitude,
        }, now)
    return await _step_done(db, campaign_id, lore_id)


@router.post("/{lore_id}/links/{link_id}/hide", response_model=LoreRead)
async def hide_link(
    campaign_id: int,
    lore_id: int,
    link_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> LoreRead:
    _, link = await _link(db, campaign_id, lore_id, link_id, user_id)
    if link.revealed_at is not None:
        link.revealed_at = None
        link.updated_at = _now()
    return await _step_done(db, campaign_id, lore_id)


async def _serve(campaign_id: int, lore_id: int, db: AsyncSession, header: str, query: str, attr: str):
    # <img>/<audio> cannot set headers: accept init_data as query param fallback.
    if DEV_USER_ID is not None:
        user_id = DEV_USER_ID
    else:
        raw = header or query
        if not raw:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing auth")
        user_id = verify_init_data(raw)
    is_gm = await campaign_access(db, campaign_id, user_id)
    lore = await _lore(db, campaign_id, lore_id)
    stored = getattr(lore, attr)
    if (not is_gm and lore.revealed_at is None) or not stored or not Path(stored).exists():
        raise HTTPException(status_code=404, detail="file_not_found")
    path = Path(stored)
    if not path.resolve().is_relative_to(svc.LORE_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Invalid path")
    return FileResponse(path, media_type=_MEDIA.get(path.suffix.lower(), "application/octet-stream"))


@router.get("/{lore_id}/image", response_model=None)
async def get_lore_image(
    campaign_id: int, lore_id: int, db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    x_telegram_init_data: str = Header("", alias="X-Telegram-Init-Data"),
    init_data: str = Query(""),
):
    return await _serve(campaign_id, lore_id, db, x_telegram_init_data, init_data, "image_path")


@router.get("/{lore_id}/audio", response_model=None)
async def get_lore_audio(
    campaign_id: int, lore_id: int, db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    x_telegram_init_data: str = Header("", alias="X-Telegram-Init-Data"),
    init_data: str = Query(""),
):
    return await _serve(campaign_id, lore_id, db, x_telegram_init_data, init_data, "audio_path")
