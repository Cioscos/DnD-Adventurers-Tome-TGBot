"""Collegamento al tavolo virtuale (VTT): raccolta degli avvisi, costruzione dei batch e consegna firmata.

Contratto: tabletop_dnd/docs/handoff/2026-12-20-bot-collegamento-vtt.md (§3-§6).
Un solo punto di emissione: gli eventi ORM della sessione (``after_flush`` raccoglie cosa è cambiato, ``after_commit`` lo
mette in coda) più i tiri annotati da ``record_dice``. La coda si svuota in background, con una sessione propria: la richiesta
della Mini App non aspetta mai la rete. Senza collegamenti (``LINKED`` vuoto) gli ascoltatori non fanno nulla.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from itertools import chain

import httpx
from sqlalchemy import event, select, update
from sqlalchemy.orm import Session, object_session

from core.db.models import (
    CampaignMember, Character, CharacterHistory, Combatant, Encounter, GameSession, Item, SessionStatus, VttLink,
)

logger = logging.getLogger(__name__)

LINKED: set[int] = set()  # campagne collegate: vuoto = nessun lavoro negli ascoltatori
RETRY_DELAYS = (1, 5, 30)
TIMEOUT = 5
HEARTBEAT_SECONDS = 300
MAX_TEXT = 200
_NOTES = "vtt_notes"
_ROLL_EVENTS = {
    "dice_roll", "skill_roll", "saving_throw", "attack_roll", "death_save", "spell_attack", "spell_damage",
    "concentration_save", "hit_dice", "roll", "roll_option", "wild_magic",
}
_ENCOUNTER_STATUS = {"setup": "preparing", "active": "active", "ended": "ended"}

sessions = None  # fabbrica delle sessioni del lavoro in background; None = api.database.AsyncSessionLocal (i test la sostituiscono)
transport: httpx.AsyncBaseTransport | None = None  # i test mettono un httpx.MockTransport
_queue: deque = deque(maxlen=200)  # piena: si perdono i più vecchi, lo snapshot rimedia
_worker: asyncio.Task | None = None
_background: set[asyncio.Task] = set()


@dataclass
class _Notes:
    chars: set[int] = field(default_factory=set)
    removed: list[tuple[int, int]] = field(default_factory=list)  # (campaign_id, character_id)
    sessions: set[int] = field(default_factory=set)
    encounters: set[int] = field(default_factory=set)
    rolls: list[dict] = field(default_factory=list)
    labels: dict[int, list[str]] = field(default_factory=dict)

    def empty(self) -> bool:
        return not (self.chars or self.removed or self.sessions or self.encounters or self.rolls)


@dataclass
class _Batch:
    link_id: str
    url: str
    secret: str
    body: dict


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def _notes(session) -> _Notes | None:
    session = getattr(session, "sync_session", session)
    if session is None or session.info.get("vtt_skip"):
        return None
    return session.info.setdefault(_NOTES, _Notes())


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --------------------------------------------------------------------------- raccolta (dentro la richiesta, nessuna query)

def note_roll(char: Character, rolls: list, total: int | None) -> None:
    """Da ``record_dice``: un tiro del PG. Etichetta e attore si aggiungono alla costruzione del batch."""
    if not LINKED or not rolls or (notes := _notes(object_session(char))) is None:
        return
    dice = [{"sides": int(str(kind).removeprefix("d") or 0) if str(kind).removeprefix("d").isdigit() else 0,
             "value": int(value), "kept": bool(getattr(r, "kept", True))}
            for r in rolls for kind, value in [r]]
    kept_sum = sum(d["value"] for d in dice if d["kept"])
    notes.rolls.append({"characterId": char.id, "dice": dice, "total": kept_sum if total is None else int(total),
                        "modifier": 0 if total is None else int(total) - kept_sum})


def note_removed(session, campaign_id: int | None, character_id: int) -> None:
    """Per chi toglie un PG con una DELETE in blocco, che gli ascoltatori ORM non vedono."""
    if LINKED and campaign_id in LINKED and (notes := _notes(session)) is not None:
        notes.removed.append((campaign_id, character_id))


@event.listens_for(Session, "after_flush")
def _collect(session: Session, _ctx) -> None:
    if not LINKED or (notes := _notes(session)) is None:
        return
    for obj in chain(session.new, session.dirty):
        if isinstance(obj, Character):
            notes.chars.add(obj.id)
        elif isinstance(obj, (Item, CampaignMember)):  # CA dagli oggetti; ingresso o stato nella campagna
            notes.chars.add(obj.character_id)
        elif isinstance(obj, GameSession) and obj.campaign_id in LINKED:
            notes.sessions.add(obj.id)
        elif isinstance(obj, Encounter):
            notes.encounters.add(obj.id)
        elif isinstance(obj, Combatant):
            notes.encounters.add(obj.encounter_id)
    for obj in session.deleted:
        if isinstance(obj, CampaignMember) and obj.campaign_id in LINKED:
            notes.removed.append((obj.campaign_id, obj.character_id))
        elif isinstance(obj, Item):
            notes.chars.add(obj.character_id)
        elif isinstance(obj, Combatant):
            notes.encounters.add(obj.encounter_id)
    for row in sorted((o for o in session.new if isinstance(o, CharacterHistory) and o.event_type in _ROLL_EVENTS),
                      key=lambda o: o.id or 0):
        notes.labels.setdefault(row.character_id, []).append(_label(row))


@event.listens_for(Session, "after_commit")
def _enqueue_notes(session: Session) -> None:
    notes = session.info.pop(_NOTES, None)
    if notes is not None and not notes.empty():
        _submit(notes)


@event.listens_for(Session, "after_rollback")
def _drop_notes(session: Session) -> None:
    session.info.pop(_NOTES, None)


def _label(row: CharacterHistory) -> str:
    """Il nome del tiro dallo storico: la parte prima dei due punti («Abilità Atletica: 15 + 5 = 20»)."""
    text = row.description or ""
    head = text.split(":", 1)[0].strip() if ":" in text else text.strip()
    return "Tiro di dadi" if not head or head.startswith("🎲") else head[:MAX_TEXT]


# --------------------------------------------------------------------------- forme del contratto

def _conditions(raw: dict | None) -> list[dict]:
    from core.data.labels import condition_label
    out = []
    for slug, value in (raw or {}).items():
        if not value:
            continue
        cond = {"slug": slug, "label": condition_label(slug)[:MAX_TEXT]}
        if slug == "exhaustion" and isinstance(value, int) and not isinstance(value, bool):
            cond["level"] = value
        out.append(cond)
    return out


def _portrait_version(path: str | None) -> str | None:
    return path.replace("\\", "/").rsplit("/", 1)[-1] if path else None  # il file ha un nome nuovo a ogni caricamento


def _character_wire(raw: dict) -> dict:
    return {"characterId": raw["id"], "name": raw["name"][:MAX_TEXT],
            "hp": {"current": raw["current_hit_points"] or 0, "max": raw["hit_points"] or 0, "temp": raw["temp_hp"] or 0},
            "ac": raw["ac"], "conditions": _conditions(raw["conditions"]),
            "portraitVersion": _portrait_version(raw.get("silhouette_path"))}


async def _characters(db, char_ids) -> dict[int, dict]:
    from api.routers.sessions import _load_live_characters
    return await _load_live_characters(sorted(set(char_ids)), db)


def _session_wire(gs: GameSession) -> dict:
    return {"sessionId": gs.id, "status": "active" if gs.status == SessionStatus.ACTIVE else "closed",
            "title": (gs.title or None) and gs.title[:MAX_TEXT]}


def _combatant_wire(c, pcs: dict[int, dict]) -> dict:
    pc = pcs.get(c.character_id) if c.kind == "pc" and c.character_id else None
    if pc is not None:
        hp, ac = {"current": pc["current_hit_points"] or 0, "max": pc["hit_points"] or 0}, pc["ac"]
    else:
        hp = {"current": c.current_hp, "max": c.max_hp} if c.current_hp is not None and c.max_hp is not None else None
        ac = c.ac
    return {"combatantId": c.id, "kind": c.kind, "characterId": c.character_id, "name": c.name[:MAX_TEXT],
            "initiative": c.initiative, "isDead": c.is_dead, "surprised": c.surprised,
            "conditions": _conditions(pc["conditions"] if pc is not None else c.conditions),
            "hp": hp, "hpBucket": c.hp_bucket, "ac": ac}


async def _encounter_wire(db, enc: Encounter) -> dict:
    """Le due viste: ``combatants`` come la vede un giocatore (mostri senza PF e CA), ``gmCombatants`` come il master."""
    from api.services.encounter_view import build_encounter_block
    players = await build_encounter_block(db, enc, viewer_is_gm=False)
    gm = await build_encounter_block(db, enc, viewer_is_gm=True)
    pcs = await _characters(db, [c.character_id for c in enc.combatants if c.kind == "pc" and c.character_id])
    return {"encounterId": enc.id, "status": _ENCOUNTER_STATUS.get(enc.status, "preparing"), "round": enc.round,
            "activeCombatantId": enc.active_combatant_id,
            "combatants": [_combatant_wire(c, pcs) for c in players.combatants],
            "gmCombatants": [_combatant_wire(c, pcs) for c in gm.combatants]}


async def _active_session(db, campaign_id: int) -> GameSession | None:
    return await db.scalar(select(GameSession).where(
        GameSession.campaign_id == campaign_id, GameSession.status == SessionStatus.ACTIVE).limit(1))


async def open_encounter(db, campaign_id: int) -> Encounter | None:
    from sqlalchemy.orm import selectinload
    gs = await _active_session(db, campaign_id)
    if gs is None:
        return None
    return await db.scalar(select(Encounter).options(selectinload(Encounter.combatants)).where(
        Encounter.session_id == gs.id, Encounter.status != "ended").limit(1)
        .execution_options(populate_existing=True))


async def snapshot(db, link: VttLink) -> dict:
    ids = list((await db.scalars(select(CampaignMember.character_id).where(
        CampaignMember.campaign_id == link.campaign_id))).all())
    chars = await _characters(db, ids)
    gs = await _active_session(db, link.campaign_id)
    enc = await open_encounter(db, link.campaign_id)
    return {"seq": link.seq, "characters": [_character_wire(chars[i]) for i in sorted(chars)],
            "session": _session_wire(gs) if gs is not None else None,
            "encounter": await _encounter_wire(db, enc) if enc is not None else None}


# --------------------------------------------------------------------------- costruzione dei batch (in background)

async def next_seq(db, link_id: str) -> int:
    seq = await db.scalar(update(VttLink).where(VttLink.id == link_id).values(seq=VttLink.seq + 1).returning(VttLink.seq))
    await db.commit()
    return seq


def make_batch(link: VttLink, seq: int, events: list[dict]) -> _Batch:
    return _Batch(link.id, link.events_url, link.webhook_secret,
                  {"linkId": link.id, "seq": seq, "ts": int(time.time()), "events": events})


async def _build(db, notes: _Notes) -> list[_Batch]:
    links = {lk.campaign_id: lk for lk in (await db.scalars(select(VttLink))).all()}
    if not links:
        return []
    char_ids = notes.chars | {r["characterId"] for r in notes.rolls}
    camp_of = dict((await db.execute(select(CampaignMember.character_id, CampaignMember.campaign_id).where(
        CampaignMember.character_id.in_(char_ids), CampaignMember.campaign_id.in_(list(links))))).all()) if char_ids else {}
    touched_sessions = set(notes.sessions)
    ended: dict[int, list[int]] = {}  # campagna -> incontri finiti
    if notes.encounters:
        for enc_id, status, sid in (await db.execute(select(Encounter.id, Encounter.status, Encounter.session_id).where(
                Encounter.id.in_(notes.encounters)))).all():
            touched_sessions.add(sid)
            if status == "ended":
                ended.setdefault(sid, []).append(enc_id)
    camp_of_session = dict((await db.execute(select(GameSession.id, GameSession.campaign_id).where(
        GameSession.id.in_(touched_sessions), GameSession.campaign_id.in_(list(links))))).all()) if touched_sessions else {}
    chars = await _characters(db, camp_of)
    names = {c: r["name"] for c, r in chars.items()}
    batches = []
    for camp_id, link in links.items():
        events: list[dict] = []
        used: dict[int, int] = {}
        for roll in notes.rolls:
            cid = roll["characterId"]
            if camp_of.get(cid) != camp_id:
                continue
            labels = notes.labels.get(cid) or ["Tiro"]
            label = labels[min(used.get(cid, 0), len(labels) - 1)]
            used[cid] = used.get(cid, 0) + 1
            events.append({"type": "roll", "rollId": f"r_{uuid.uuid4().hex}", "characterId": cid,
                           "actor": names.get(cid, "")[:MAX_TEXT], "label": label, "notation": _notation(roll),
                           "dice": roll["dice"], "modifier": roll["modifier"], "total": roll["total"], "visibility": "public"})
        events += [{"type": "character.public", **_character_wire(chars[c])}
                   for c in sorted(chars) if camp_of.get(c) == camp_id and c in notes.chars | {r["characterId"] for r in notes.rolls}]
        events += [{"type": "character.removed", "characterId": c} for k, c in notes.removed if k == camp_id]
        camp_sessions = [sid for sid, k in camp_of_session.items() if k == camp_id]
        for sid in camp_sessions:
            if sid in notes.sessions and (gs := await db.get(GameSession, sid)) is not None:
                events.append({"type": "session.state", **_session_wire(gs)})
        if camp_sessions or any(k == camp_id for k in camp_of.values()):
            if (enc := await open_encounter(db, camp_id)) is not None:
                events.append({"type": "encounter.state", **await _encounter_wire(db, enc)})
        events += [{"type": "encounter.ended", "encounterId": e} for sid in camp_sessions for e in ended.get(sid, [])]
        if events:
            batches.append(make_batch(link, await next_seq(db, link.id), events))
    return batches


def _notation(roll: dict) -> str:
    groups: dict[int, list[dict]] = {}
    for d in roll["dice"]:
        groups.setdefault(d["sides"], []).append(d)
    parts = []
    for sides, dice in groups.items():
        part = f"{len(dice)}d{sides}"
        kept = [d["value"] for d in dice if d["kept"]]
        if len(kept) < len(dice):
            part += f"k{'h' if min(kept) >= max(d['value'] for d in dice if not d['kept']) else 'l'}{len(kept)}"
        parts.append(part)
    mod = roll["modifier"]
    return "+".join(parts) + (f"{mod:+d}" if mod else "")


# --------------------------------------------------------------------------- consegna

def _factory():
    if sessions is not None:
        return sessions
    from api.database import AsyncSessionLocal
    return AsyncSessionLocal


def submit_batch(batch: _Batch) -> None:
    _submit(batch)


def _submit(item) -> None:
    global _worker
    _queue.append(item)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # nessun loop (script sincroni): l'avviso si perde, lo snapshot rimedia
    if _worker is None or _worker.done() or _worker.get_loop() is not loop:
        _worker = loop.create_task(_drain())


async def drain() -> None:
    """Attende che la coda e i nuovi tentativi in corso finiscano (per i test)."""
    while (_worker is not None and not _worker.done()) or _background:
        await asyncio.gather(*([_worker] if _worker is not None and not _worker.done() else []), *list(_background))


async def _drain() -> None:
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
        while _queue:
            item = _queue.popleft()
            try:
                if isinstance(item, _Notes):
                    async with _factory()() as db:
                        db.sync_session.info["vtt_skip"] = True
                        batches = await _build(db, item)
                else:
                    batches = [item]
                for batch in batches:
                    if await _send(client, batch) == "retry":
                        _spawn(_retry(batch))
            except Exception:  # un batch rotto non ferma la coda
                logger.exception("vtt: batch non costruito")


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


async def _retry(batch: _Batch) -> None:
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
        for delay in RETRY_DELAYS:
            await asyncio.sleep(delay)
            if await _send(client, batch) != "retry":
                return
    await _record(batch.link_id, error="consegna fallita dopo i tentativi")


def sign(secret: str, raw: bytes, t: int) -> str:
    return hmac.new(secret.encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()


async def _send(client: httpx.AsyncClient, batch: _Batch) -> str:
    """Un tentativo: "ok", "drop" (400/401/410, niente nuovi tentativi) o "retry" (5xx o rete)."""
    raw = json.dumps(batch.body, separators=(",", ":"), ensure_ascii=False).encode()
    t = int(time.time())
    headers = {"Content-Type": "application/json", "X-VTT-Signature": f"t={t},v1={sign(batch.secret, raw, t)}"}
    try:
        r = await client.post(batch.url, content=raw, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("vtt: invio %s seq %s fallito: %s", batch.link_id, batch.body["seq"], type(exc).__name__)
        return "retry"
    if r.status_code == 200:
        await _record(batch.link_id, ok=True)
        return "ok"
    if r.status_code == 410:  # il VTT non conosce più il collegamento
        logger.info("vtt: collegamento %s rifiutato dal VTT (410), cancellato", batch.link_id)
        await _drop_link(batch.link_id)
        return "drop"
    if r.status_code >= 500:
        return "retry"
    logger.warning("vtt: batch %s seq %s rifiutato (%s)", batch.link_id, batch.body["seq"], r.status_code)
    await _record(batch.link_id, error=f"HTTP {r.status_code}" + (" (firma o orologio)" if r.status_code == 401 else ""))
    return "drop"


async def _record(link_id: str, *, ok: bool = False, error: str | None = None) -> None:
    values = {"last_ok_at": _now(), "last_error": None} if ok else {"last_error": (error or "")[:MAX_TEXT]}
    try:
        async with _factory()() as db:
            await db.execute(update(VttLink).where(VttLink.id == link_id).values(**values))
            await db.commit()
    except Exception as exc:
        logger.warning("vtt: stato del collegamento non salvato: %s", exc)


async def _drop_link(link_id: str) -> None:
    async with _factory()() as db:
        link = await db.get(VttLink, link_id)
        if link is not None:
            LINKED.discard(link.campaign_id)
            await db.delete(link)
            await db.commit()


async def unlink(db, campaign_id: int, *, notify: bool = True) -> bool:
    """Cancella il collegamento della campagna; ``notify``: prima manda ``link.revoked`` al VTT."""
    link = await db.scalar(select(VttLink).where(VttLink.campaign_id == campaign_id))
    if link is None:
        return False
    if notify:
        submit_batch(make_batch(link, link.seq + 1, [{"type": "link.revoked"}]))
    LINKED.discard(campaign_id)
    await db.delete(link)
    await db.flush()
    return True


async def load_links() -> None:
    async with _factory()() as db:
        LINKED.clear()
        LINKED.update((await db.scalars(select(VttLink.campaign_id))).all())


async def heartbeat_once() -> None:
    async with _factory()() as db:
        rows = (await db.execute(select(VttLink).join(GameSession, GameSession.campaign_id == VttLink.campaign_id).where(
            GameSession.status == SessionStatus.ACTIVE))).scalars().unique().all()
        for link in rows:  # solo heartbeat: stesso seq, non lo incrementa
            submit_batch(make_batch(link, link.seq, [{"type": "heartbeat"}]))


async def run_heartbeats() -> None:
    """Ogni 5 minuti, solo per le campagne collegate con una serata aperta."""
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        try:
            if LINKED:
                await heartbeat_once()
        except Exception as exc:
            logger.warning("vtt: heartbeat non inviato: %s", exc)
