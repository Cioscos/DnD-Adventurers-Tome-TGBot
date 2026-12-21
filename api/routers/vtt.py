"""Collegamento al tavolo virtuale (VTT).

``/vtt/link/*``: chiamate del server del VTT, autenticate con ``Bearer <linkToken>`` (tranne il riscatto del codice).
``/campaigns/{id}/vtt-link``: la sezione del master nella Mini App (codice, stato, scollega).
Contratto: tabletop_dnd/docs/handoff/2026-12-20-bot-collegamento-vtt.md.
"""
from __future__ import annotations

import asyncio
import os
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import get_current_user
from api.database import get_db
from api.locks import _LOCKS
from api.routers.campaigns import _get_campaign
from api.routers.encounters import _turn_endpoint
from api.services import vtt_link as vtt
from api.services.game_sessions import active_session_id
from core.db.models import Campaign, CampaignMember, Character, GameSession, VttLink

router = APIRouter(prefix="/vtt/link", tags=["vtt"])
campaign_router = APIRouter(prefix="/campaigns", tags=["vtt"])

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_TTL = 600
FAIL_WINDOW = 600
MAX_FAILS_CAMPAIGN = 5
MAX_FAILS_IP = 20


@dataclass
class _Code:
    campaign_id: int
    gm_user_id: int
    expires: float


# shortcut: codici e tentativi in memoria (un solo processo API); un riavvio li azzera, il master ne genera uno nuovo.
_codes: dict[str, _Code] = {}
_fails: dict[str, list[float]] = {}


def _iso(ts: float) -> str:
    return datetime.utcfromtimestamp(ts).isoformat(timespec="seconds")


def _blocked(key: str, limit: int) -> bool:
    now = time.time()
    recent = [t for t in _fails.get(key, []) if t > now - FAIL_WINDOW]
    if recent:
        _fails[key] = recent
    else:
        _fails.pop(key, None)
    return len(recent) >= limit


def _valid_events_url(url: str) -> bool:
    if url.startswith("https://"):
        return True
    return bool(os.environ.get("DEV_USER_ID")) and url.startswith(("http://localhost", "http://127.0.0.1"))


async def link_auth(
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    authorization: Annotated[Optional[str], Header()] = None,
) -> VttLink:
    """Nuova autenticazione accanto a quella di Telegram: vale solo per ``/vtt/link/*`` e solo per la sua campagna."""
    scheme, _, token = (authorization or "").partition(" ")
    link = await db.scalar(select(VttLink).where(VttLink.token_hash == vtt.hash_token(token))) if scheme == "Bearer" and token else None
    if link is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid_link")
    return link


# --------------------------------------------------------------------------- chiamate del VTT

class RedeemRequest(BaseModel):
    code: str = Field(max_length=16)
    vttCampaignId: str = Field(min_length=1, max_length=200)
    eventsUrl: str = Field(min_length=1, max_length=500)


@router.post("/redeem")
async def redeem(
    body: RedeemRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> dict:
    ip = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
    keys = ((f"camp:{body.vttCampaignId}", MAX_FAILS_CAMPAIGN), (f"ip:{ip}", MAX_FAILS_IP))
    if any(_blocked(k, limit) for k, limit in keys):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="too_many_attempts")
    code = body.code.strip().upper()
    entry = _codes.get(code)
    if entry is None or entry.expires < time.time():
        _codes.pop(code, None)
        for k, _limit in keys:
            _fails.setdefault(k, []).append(time.time())
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_code")
    if not _valid_events_url(body.eventsUrl):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_events_url")
    del _codes[code]
    await vtt.unlink(db, entry.campaign_id)  # un solo collegamento per campagna: il vecchio riceve link.revoked
    token, secret = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    link = VttLink(id=f"lk_{secrets.token_urlsafe(9)}", campaign_id=entry.campaign_id, vtt_campaign_id=body.vttCampaignId,
                   events_url=body.eventsUrl, token_hash=vtt.hash_token(token), webhook_secret=secret, seq=0,
                   created_at=vtt._now())
    db.add(link)
    await db.flush()
    vtt.LINKED.add(entry.campaign_id)
    camp = await db.get(Campaign, entry.campaign_id)
    return {"linkId": link.id, "linkToken": token, "webhookSecret": secret, "botCampaignName": camp.name[:vtt.MAX_TEXT],
            "snapshot": await vtt.snapshot(db, link)}


@router.get("/snapshot")
async def get_snapshot(
    link: Annotated[VttLink, Depends(link_auth)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> dict:
    return await vtt.snapshot(db, link)


@router.get("/characters/{character_id}/portrait", response_model=None)
async def portrait(
    character_id: int,
    link: Annotated[VttLink, Depends(link_auth)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
):
    member = await db.scalar(select(CampaignMember.id).where(
        CampaignMember.campaign_id == link.campaign_id, CampaignMember.character_id == character_id))
    path = await db.scalar(select(Character.silhouette_path).where(Character.id == character_id)) if member else None
    if not path or not Path(path).is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="no_portrait")
    return FileResponse(path)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def vtt_unlink(
    link: Annotated[VttLink, Depends(link_auth)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> Response:
    await vtt.unlink(db, link.campaign_id, notify=False)  # è il VTT a scollegarsi: niente link.revoked
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _vtt_turn(link: VttLink, db: AsyncSession, *, backward: bool) -> dict:
    """Fase B: il turno come lo passa il master dalla Mini App; le regole restano quelle di encounters.py."""
    sid = await active_session_id(db, link.campaign_id)
    if sid is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="no_active_encounter")
    gm = (await db.get(GameSession, sid)).gm_user_id
    async with _LOCKS[id(asyncio.get_running_loop()), f"session:{sid}"]:  # come le rotte /sessions/{id}/...
        try:
            await _turn_endpoint(sid, gm, db, "it", backward=backward)
        except HTTPException as exc:
            if exc.status_code in (404, 409):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="no_active_encounter") from exc
            raise
        await db.commit()
    enc = await vtt.open_encounter(db, link.campaign_id)
    events = [{"type": "encounter.state", **await vtt._encounter_wire(db, enc)}] if enc is not None else []
    batch = vtt.make_batch(link, await vtt.next_seq(db, link.id), events)
    vtt.submit_batch(batch)  # lo stesso batch, con lo stesso seq, anche agli altri client del VTT
    return {"seq": batch.body["seq"], "events": events}


@router.post("/encounter/next-turn")
async def vtt_next_turn(
    link: Annotated[VttLink, Depends(link_auth)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> dict:
    return await _vtt_turn(link, db, backward=False)


@router.post("/encounter/prev-turn")
async def vtt_prev_turn(
    link: Annotated[VttLink, Depends(link_auth)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> dict:
    return await _vtt_turn(link, db, backward=True)


# --------------------------------------------------------------------------- sezione del master nella Mini App

class VttLinkStatus(BaseModel):
    linked: bool
    linked_at: Optional[str] = None
    last_ok_at: Optional[str] = None
    last_error: Optional[str] = None
    code: Optional[str] = None
    code_expires_at: Optional[str] = None


@campaign_router.get("/{campaign_id}/vtt-link", response_model=VttLinkStatus)
async def link_status(
    campaign_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> VttLinkStatus:
    await _get_campaign(db, campaign_id, user_id, gm_only=True)
    link = await db.scalar(select(VttLink).where(VttLink.campaign_id == campaign_id))
    if link is not None:
        return VttLinkStatus(linked=True, linked_at=link.created_at, last_ok_at=link.last_ok_at, last_error=link.last_error)
    code = next(((c, e) for c, e in _codes.items() if e.campaign_id == campaign_id and e.expires > time.time()), None)
    return VttLinkStatus(linked=False, code=code[0] if code else None, code_expires_at=_iso(code[1].expires) if code else None)


@campaign_router.post("/{campaign_id}/vtt-link/code", response_model=VttLinkStatus)
async def new_link_code(
    campaign_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> VttLinkStatus:
    """Codice monouso di 8 caratteri, valido 10 minuti: ne resta valido uno solo per campagna."""
    camp = await _get_campaign(db, campaign_id, user_id, gm_only=True)
    now = time.time()
    for c in [c for c, e in _codes.items() if e.campaign_id == camp.id or e.expires < now]:
        del _codes[c]
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    _codes[code] = _Code(camp.id, user_id, now + CODE_TTL)
    return VttLinkStatus(linked=False, code=code, code_expires_at=_iso(now + CODE_TTL))


@campaign_router.delete("/{campaign_id}/vtt-link", status_code=status.HTTP_204_NO_CONTENT)
async def remove_link(
    campaign_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> Response:
    await _get_campaign(db, campaign_id, user_id, gm_only=True)
    await vtt.unlink(db, campaign_id)  # link.revoked, poi la cancellazione
    return Response(status_code=status.HTTP_204_NO_CONTENT)
