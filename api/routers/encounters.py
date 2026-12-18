"""Combat tracker endpoints (encounters inside game sessions).

The GM opens an encounter (light = initiative/turns only, full = monsters
with HP/AC too), players roll their own initiative, the GM drives turns.
Spec: docs/superpowers/specs/2026-06-09-combat-tracker-design.md
"""

from __future__ import annotations

import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.auth import get_current_lang, get_current_user
from api.database import get_db
from api.services.ammo import recover_ammo
from api.services.game_sessions import assert_participant, load_session, utc_now_iso, touch
from api.schemas.encounter import (
    CombatantAddRequest,
    CombatantPatchRequest,
    EncounterCreateRequest,
    EncounterLive,
    InitiativeRollInfo,
    EncounterStartRequest,
    GmConditionApply,
    InitiativeRollRequest,
    PendingSaveResolve,
    ReorderRequest,
    check_condition_value,
)
from api.services import telegram_notify
from api.services.d20 import d20_records, resolve_body
from api.services.dice_stats import record_dice
from api.services.effects import apply_heal
from core.rules.edition import character_edition
from core.rules.modifiers import Applied, modifiers_for
from core.rules.roll_options import AppliedOptions
from api.services.condition_effects import (
    UndoLog, clear_effects_for, expire_effect, release_concentration_effects, undo_last_advance,
)
from api.services.durations import end_concentration, mark_turn_owner, process_edge
from api.services.rules_states import MINUTE_ROUNDS, end_minute_states
from api.services.rules_options import merge_options, option_result, remember_roll, roll_option_dice, use_options
from api.services.rules_targets import (
    activate_pending_effect, apply_condition_to_combatant, drop_pending_effect, drop_pending_effects,
    knocked_prone, pc_char as _pc_char, set_condition as _set_condition,
)
from api.services.rules_turn import clear_turn, reset_turn, set_others_turn, set_surprised
from api.services.thiefs_reflexes import add_second_turns
from api.services.turn_start import apply_turn_start
from api.services.encounter_view import build_encounter_block, pc_initiative_mod
from core.db.models import (
    Character,
    Combatant,
    ConditionEffect,
    Encounter,
    GameSession,
    PendingSave,
    SessionMessage,
    SessionRole,
    SessionStatus,
)
from core.data.labels import ability_label, condition_label
from api.services.telegram_notify import notify_saves

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sessions", tags=["encounters"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _assert_gm(session: GameSession, user_id: int) -> None:
    if user_id != session.gm_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Game Master can do this",
        )


def _assert_session_active(session: GameSession) -> None:
    if session.status != SessionStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Session is closed")


async def _load_open_encounter(session_id: int, db: AsyncSession) -> Optional[Encounter]:
    result = await db.execute(
        select(Encounter)
        .options(selectinload(Encounter.combatants))
        .where(Encounter.session_id == session_id, Encounter.status != "ended")
    )
    return result.scalars().first()


async def _require_open_encounter(session_id: int, db: AsyncSession) -> Encounter:
    enc = await _load_open_encounter(session_id, db)
    if enc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No open encounter")
    return enc


async def _add_missing_pc_combatants(
    session: GameSession, enc: Encounter, db: AsyncSession
) -> list[Combatant]:
    # Query esplicita: leggere enc.combatants su un'istanza appena flushata
    # scatenerebbe un lazy-load sincrono (MissingGreenlet) in contesto async.
    res = await db.execute(
        select(Combatant.character_id).where(
            Combatant.encounter_id == enc.id,
            Combatant.character_id.is_not(None),
        )
    )
    existing = set(res.scalars().all())
    added: list[Combatant] = []
    for p in session.participants:
        if p.character_id is None or p.character_id in existing:
            continue
        res = await db.execute(
            select(Character)
            .options(selectinload(Character.ability_scores), selectinload(Character.items))
            .where(Character.id == p.character_id)
        )
        char = res.scalar_one_or_none()
        if char is None:
            continue
        comb = Combatant(
            encounter_id=enc.id,
            kind="pc",
            character_id=char.id,
            owner_user_id=p.user_id,
            name=char.name,
            initiative_mod=await pc_initiative_mod(db, char),
            created_at=utc_now_iso(),
        )
        db.add(comb)
        added.append(comb)
    return added


def _ordered(combatants: list[Combatant]) -> list[Combatant]:
    rows = [c for c in combatants if c.sort_order is not None]
    rows.sort(key=lambda c: (c.sort_order, c.id))
    return rows


def _place_by_initiative(enc: Encounter, comb: Combatant) -> None:
    """Scontro avviato: sposta ``comb`` prima del primo combattente con iniziativa più bassa (o non ancora tirata),
    senza toccare l'ordine degli altri (anche quello scelto a mano dal GM). Il turno segue l'id: nessuno salta."""
    if enc.status != "active" or comb.initiative is None:
        return
    rows = [c for c in _ordered(enc.combatants) if c.id != comb.id]
    idx = next((i for i, c in enumerate(rows) if c.initiative is None or c.initiative < comb.initiative), len(rows))
    rows.insert(idx, comb)
    for i, c in enumerate(rows):
        c.sort_order = (i + 1) * 10


async def _late_second_turns(db: AsyncSession, enc: Encounter, lang: str) -> None:
    """Chi entra in uno scontro già avviato e tira l'iniziativa nel primo round ha anche lui i Riflessi da Furfante."""
    if enc.status == "active" and enc.round == 1:
        for extra in await add_second_turns(db, enc, lang, utc_now_iso()):
            _place_by_initiative(enc, extra)


def _advance_turn(
    enc: Encounter, combatants: list[Combatant], *, backward: bool = False
) -> Optional[Combatant]:
    """Move the turn pointer skipping dead combatants.

    Forward wrap increments the round; backward wrap decrements it, but at
    round 1 the move is a no-op (returns None, pointer untouched).
    """
    rows = _ordered(combatants)
    if not rows or all(c.is_dead for c in rows):
        return None
    try:
        idx = next(i for i, c in enumerate(rows) if c.id == enc.active_combatant_id)
    except StopIteration:
        idx = 0 if backward else -1
    n = len(rows)
    for step in range(1, n + 1):
        pos = idx - step if backward else idx + step
        cand = rows[pos % n]
        round_of_cand = enc.round - 1 if backward and pos < 0 else enc.round + 1 if not backward and pos >= n else enc.round
        # Il secondo turno dei Riflessi da Furfante esiste solo nel primo round
        if cand.is_dead or (cand.extra_turn_of is not None and round_of_cand > 1):
            continue
        if backward and pos < 0:
            if enc.round <= 1:
                return None
            enc.round -= 1
        elif not backward and pos >= n:
            enc.round += 1
        enc.active_combatant_id = cand.id
        return cand
    return None


async def _notify_encounter_opened(
    session: GameSession, gm_user_id: int, db: AsyncSession
) -> None:
    """Best-effort 'encounter opened' ping to every player of the session."""
    players = [
        p for p in session.participants
        if p.role == SessionRole.PLAYER and p.user_id != gm_user_id
    ]
    char_ids = [p.character_id for p in players if p.character_id is not None]
    chars_by_id: dict[int, Character] = {}
    if char_ids:
        res = await db.execute(select(Character).where(Character.id.in_(char_ids)))
        chars_by_id = {c.id: c for c in res.scalars()}
    url = telegram_notify.miniapp_url(f"/session/{session.id}")
    for p in players:
        rec_char = chars_by_id.get(p.character_id) if p.character_id else None
        if not telegram_notify.notifications_enabled(rec_char, "encounter"):
            continue
        telegram_notify.send_detached(telegram_notify.send_telegram_message(
            p.user_id, "⚔️ Incontro iniziato — tira l'iniziativa!",
            button=("Apri la sessione", url),
        ))


def _system_feed_message(session: GameSession, body: str) -> SessionMessage:
    return SessionMessage(
        session_id=session.id,
        user_id=session.gm_user_id,
        role=SessionRole.GAME_MASTER,
        body=body,
        sent_at=utc_now_iso(),
        sender_display_name="__GM__",
    )


async def _notify_turn(enc: Encounter, combatant: Combatant) -> None:
    """Fire-and-forget 'your turn' ping to the PC owner's private chat."""
    if combatant.kind != "pc" or not combatant.owner_user_id:
        return
    telegram_notify.send_detached(telegram_notify.send_telegram_message(
        combatant.owner_user_id,
        f"⚔️ Tocca a te! Round {enc.round} — {combatant.name}",
        button=("Apri la sessione",
                telegram_notify.miniapp_url(f"/session/{enc.session_id}")),
    ))


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/{session_id}/encounter",
    response_model=EncounterLive,
    status_code=status.HTTP_201_CREATED,
)
async def create_encounter(
    session_id: int,
    body: EncounterCreateRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    if await _load_open_encounter(session_id, db) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An encounter is already open in this session",
        )
    enc = Encounter(
        session_id=session_id, mode=body.mode, status="setup",
        round=1, created_at=utc_now_iso(),
    )
    db.add(enc)
    await db.flush()
    await _add_missing_pc_combatants(session, enc, db)
    touch(session)
    await db.flush()
    await db.refresh(enc, attribute_names=["combatants"])
    await _notify_encounter_opened(session, user_id, db)
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


@router.post(
    "/{session_id}/encounter/combatants",
    response_model=EncounterLive,
    status_code=status.HTTP_201_CREATED,
)
async def add_combatants(
    session_id: int,
    body: CombatantAddRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    if enc.mode == "light" and (body.max_hp is not None or body.ac is not None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="HP/AC fields are not allowed in light mode",
        )
    rows = _ordered(enc.combatants)
    next_order = (rows[-1].sort_order + 10) if rows else 10
    for i in range(body.count):
        name = body.name if body.count == 1 else f"{body.name} {i + 1}"
        db.add(Combatant(
            encounter_id=enc.id,
            kind="monster",
            name=name,
            initiative_mod=body.initiative_mod,
            max_hp=body.max_hp,
            current_hp=body.max_hp,
            ac=body.ac,
            # Rinforzi a combattimento avviato: in coda all'ordine corrente.
            sort_order=(next_order + i * 10) if enc.status == "active" else None,
            created_at=utc_now_iso(),
        ))
    touch(session)
    await db.flush()
    await db.refresh(enc, attribute_names=["combatants"])
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


@router.post(
    "/{session_id}/encounter/combatants/{combatant_id}/initiative",
    response_model=EncounterLive,
)
async def roll_initiative(
    session_id: int,
    combatant_id: int,
    body: InitiativeRollRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    comb = next((c for c in enc.combatants if c.id == combatant_id), None)
    if comb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Combatant not found")
    is_gm = user_id == session.gm_user_id
    if not is_gm and comb.owner_user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not your combatant",
        )
    if comb.initiative is not None:
        # Anche per il GM: la correzione passa dal PATCH.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Initiative already rolled",
        )
    char = await _pc_for_initiative(db, comb)
    if char is None and body.options:
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"code": "option_unavailable", "key": body.options[0]})
    if body.options and comb.owner_user_id != user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Not your combatant")
    applied = Applied() if char is None else modifiers_for(char, "initiative", ability="dexterity")
    if char is not None:  # la DES può essere cambiata dopo l'apertura dell'incontro
        comb.initiative_mod = await pc_initiative_mod(db, char)
    _surprise_disadvantage(comb, char, applied)
    opts = AppliedOptions() if char is None else use_options(db, char, "initiative", body, ability="dexterity")
    merge_options(applied, opts)
    if char is not None and opts.self_heal:  # Metabolismo Prodigioso, come nel tiro fuori incontro
        await apply_heal(db, char, opts.self_heal)
    outcome = resolve_body(body, applied)
    option_rolls, option_total = ([], 0) if char is None else roll_option_dice(char, opts)
    comb.initiative_die = outcome.kept
    comb.initiative = outcome.kept + comb.initiative_mod + applied.flat + opts.bonus + option_total
    _place_by_initiative(enc, comb)
    await _late_second_turns(db, enc, lang)
    if char is not None:  # il d20 del PG conta nelle sue statistiche e nel riepilogo della serata, anche se lo tira il GM
        record_dice(char, d20_records(outcome), comb.initiative)
    if char is not None and comb.owner_user_id == user_id:  # il GM che tira per un PG non ha i suoi privilegi
        remember_roll(char, "initiative", opts, {
            "die": outcome.kept, "dice": outcome.dice, "mode": outcome.mode,
            "bonus": comb.initiative - outcome.kept - option_total, "total": comb.initiative, "notes": applied.notes,
            "auto_fail": False, "description": "initiative",
        }, ability="dexterity", combatant_id=comb.id)
    touch(session)
    await db.flush()
    live = await build_encounter_block(db, enc, viewer_is_gm=is_gm, lang=lang)
    live.initiative_roll = InitiativeRollInfo(mode_applied=outcome.mode, notes=applied.notes,
                                              option_result=option_result(opts, option_rolls, option_total))
    return live


@router.post("/{session_id}/encounter/sync-pcs", response_model=EncounterLive)
async def sync_pcs(
    session_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    # next_order calcolato PRIMA di aggiungere (enc.combatants non vede i nuovi)
    rows = _ordered(enc.combatants)
    next_order = (rows[-1].sort_order + 10) if rows else 10
    added = await _add_missing_pc_combatants(session, enc, db)
    if enc.status == "active":
        for j, comb in enumerate(added):
            comb.sort_order = next_order + j * 10
    touch(session)
    await db.flush()
    await db.refresh(enc, attribute_names=["combatants"])
    if enc.status == "active":
        await mark_turn_owner(db, enc)  # chi entra a scontro avviato sa subito che è il turno di un altro
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


@router.post("/{session_id}/encounter/start", response_model=EncounterLive)
async def start_encounter(
    session_id: int,
    body: EncounterStartRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    if enc.status != "setup":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Encounter already started")
    if not enc.combatants:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No combatants")
    missing = [c for c in enc.combatants if c.initiative is None]
    # L'iniziativa dei mostri la tira il server senza chiedere (U27): si chiede solo per i PG che non l'hanno tirata.
    missing_pcs = [c for c in missing if c.kind == "pc"]
    if missing_pcs and not body.auto_roll_missing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "missing_initiative", "names": [c.name for c in missing_pcs]},
        )
    for c in missing:
        applied, opts, pc = await _pc_initiative_modifiers(db, c)
        outcome = resolve_body(None, applied)
        _, option_total = ([], 0) if pc is None else roll_option_dice(pc, opts)
        c.initiative_die = outcome.kept
        c.initiative = c.initiative_die + c.initiative_mod + applied.flat + opts.bonus + option_total
        if pc is not None:
            record_dice(pc, d20_records(outcome), c.initiative)  # tirata d'ufficio, è comunque il d20 del PG
    await add_second_turns(db, enc, lang, utc_now_iso())
    ordered = sorted(
        enc.combatants, key=lambda c: (-(c.initiative or 0), -c.initiative_mod, c.id),
    )
    for i, c in enumerate(ordered):
        c.sort_order = (i + 1) * 10
    enc.status = "active"
    enc.round = 1
    enc.started_at = utc_now_iso()
    first = next((c for c in ordered if not c.is_dead), None)
    enc.active_combatant_id = first.id if first else None
    db.add(_system_feed_message(session, "⚔️ Combattimento iniziato"))
    touch(session)
    for c in enc.combatants:  # badge e stato del PG partono allineati, qualunque cosa sia successo in preparazione
        await _sync_surprise(db, c)
    if first is not None and first.kind == "pc" and first.character_id:
        first_char = await db.get(Character, first.character_id)
        if first_char is not None:
            reset_turn(first_char)  # il primo turno non passa da process_edge
            await apply_turn_start(db, first_char)
    await mark_turn_owner(db, enc)

    await db.flush()
    if first is not None:
        await _notify_turn(enc, first)
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


async def _turn_endpoint(
    session_id: int, user_id: int, db: AsyncSession, lang: str, *, backward: bool
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    is_gm = user_id == session.gm_user_id
    if backward:
        _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    if enc.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Encounter not active")
    if not backward and not is_gm:
        # A player may only end their own PC's turn. This check doubles as the
        # anti-race guard: a stale "end turn" after the GM already advanced
        # fails here instead of advancing twice.
        active = next(
            (c for c in enc.combatants if c.id == enc.active_combatant_id), None
        )
        if (
            active is None
            or active.kind != "pc"
            or active.owner_user_id != user_id
            or active.is_dead
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "not_your_turn"},
            )
    touch(session)
    if backward:
        await undo_last_advance(db, enc)
        moved = _advance_turn(enc, list(enc.combatants), backward=True)
        await mark_turn_owner(db, enc)
        await db.flush()
        if moved is not None:
            await _notify_turn(enc, moved)
    else:
        await _advance_forward(db, enc)
    return await build_encounter_block(db, enc, viewer_is_gm=is_gm, lang=lang)


async def _advance_forward(db: AsyncSession, enc: Encounter) -> Optional[Combatant]:
    """Passa il turno in avanti: fine turno di chi esce, inizio di chi entra, annullamento e notifiche."""
    from_id, round_before = enc.active_combatant_id, enc.round
    moved = _advance_turn(enc, list(enc.combatants))
    await db.flush()
    if moved is not None:
        undo = UndoLog(from_combatant_id=from_id, to_combatant_id=moved.id,
                       round_before=round_before, round_after=enc.round)
        outgoing = next((c for c in enc.combatants if c.id == from_id), None)
        if outgoing is not None:
            await process_edge(db, enc, outgoing, "end", undo)
        await process_edge(db, enc, moved, "start", undo)
        await mark_turn_owner(db, enc)
        enc.last_advance_undo = undo.to_json()
        await db.flush()
        await notify_saves(db, undo.created_saves)
        await _notify_turn(enc, moved)
    return moved


@router.post("/{session_id}/encounter/next-turn", response_model=EncounterLive)
async def next_turn(
    session_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    return await _turn_endpoint(session_id, user_id, db, lang, backward=False)


@router.post("/{session_id}/encounter/prev-turn", response_model=EncounterLive)
async def prev_turn(
    session_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    return await _turn_endpoint(session_id, user_id, db, lang, backward=True)


@router.patch(
    "/{session_id}/encounter/combatants/{combatant_id}",
    response_model=EncounterLive,
)
async def patch_combatant(
    session_id: int,
    combatant_id: int,
    body: CombatantPatchRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    comb = next((c for c in enc.combatants if c.id == combatant_id), None)
    if comb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Combatant not found")
    comb = _primary_row(enc, comb)
    was_dead = comb.is_dead

    if body.initiative_mod is not None and comb.kind == "pc":  # viene dalla scheda al momento del tiro; il master corregge `initiative`
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "pc_initiative_mod_on_sheet"},
        )
    if body.conditions is not None and comb.kind == "pc":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "pc_conditions_on_sheet"},
        )
    for slug, value in (body.conditions or {}).items():  # ciò che cambia: un valore vecchio rimandato non blocca
        if value != (comb.conditions or {}).get(slug):
            try:
                check_condition_value(slug, value)
            except ValueError as err:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(err)) from err
    touches_hp = (
        body.current_hp is not None or body.max_hp is not None or body.ac is not None
    )
    if touches_hp and (enc.mode == "light" or comb.kind == "pc"):
        # HP/CA dei mostri esistono solo in full; quelli dei PG vivono sulla scheda.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="HP/AC fields not allowed here",
        )

    if body.name is not None:
        comb.name = body.name
    if body.initiative_mod is not None:
        comb.initiative_mod = body.initiative_mod
    if body.initiative is not None:
        comb.initiative = body.initiative
        comb.initiative_die = None       # valore manuale: nessuna faccia da mostrare
        _place_by_initiative(enc, comb)
        for extra in [c for c in enc.combatants if comb.character_id and c.extra_turn_of == comb.character_id]:
            extra.initiative = body.initiative - 10  # il secondo turno segue il PG
            _place_by_initiative(enc, extra)
        await _late_second_turns(db, enc, lang)
    if body.ac is not None:
        comb.ac = body.ac
    if body.max_hp is not None:
        comb.max_hp = body.max_hp
        if comb.current_hp is None or comb.current_hp > body.max_hp:
            comb.current_hp = body.max_hp
    if body.current_hp is not None:
        cap = comb.max_hp if comb.max_hp is not None else body.current_hp
        comb.current_hp = max(0, min(body.current_hp, cap))
        if comb.current_hp == 0 and comb.kind == "monster":
            comb.is_dead = True
    if body.conditions is not None:
        switched_off = [k for k, v in (comb.conditions or {}).items()
                        if v and not body.conditions.get(k)]
        comb.conditions = knocked_prone(comb, body.conditions)
        await clear_effects_for(db, ("combatant", comb.id), switched_off)
    if body.is_dead is not None:        # override esplicito del GM, vince sull'auto
        comb.is_dead = body.is_dead
    if body.surprised is not None:
        comb.surprised = body.surprised
        await _sync_surprise(db, comb)

    touch(session)
    await db.flush()
    # Chi muore nel proprio turno non lo tiene (U29): il turno passa al prossimo vivo.
    if enc.status == "active" and comb.is_dead and not was_dead and enc.active_combatant_id == comb.id:
        await _advance_forward(db, enc)

    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


# ---------------------------------------------------------------------------
# GM conditions (spec §3): PC -> sheet via apply_conditions, monster -> Combatant
# ---------------------------------------------------------------------------

def _primary_row(enc: Encounter, comb: Combatant) -> Combatant:
    """Il secondo turno dei Riflessi da Furfante è una riga di comodo: i comandi del GM valgono per la riga del PG."""
    if comb.extra_turn_of is None:
        return comb
    return next((c for c in enc.combatants if c.character_id == comb.extra_turn_of), comb)


async def _gm_combatant(
    session_id: int, combatant_id: int, user_id: int, db: AsyncSession,
) -> tuple[GameSession, Encounter, Combatant]:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    comb = next((c for c in enc.combatants if c.id == combatant_id), None)
    if comb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Combatant not found")
    return session, enc, _primary_row(enc, comb)


async def _pc_for_initiative(db: AsyncSession, comb: Combatant) -> Character | None:
    """Il PG del combattente; un mostro non ha edizione né scheda (D7)."""
    if comb.character_id is None:
        return None
    return (await db.execute(
        select(Character).options(selectinload(Character.classes), selectinload(Character.items),
                                  selectinload(Character.abilities), selectinload(Character.spell_slots),
                                  selectinload(Character.ability_scores), selectinload(Character.currency))  # ingombro: For e monete
        .where(Character.id == comb.character_id)
    )).scalar_one_or_none()


async def _sync_surprise(db: AsyncSession, comb: Combatant, released: bool = False) -> None:
    """2014: il PG sorpreso non agisce, non si muove e non reagisce finché il suo primo turno non finisce, anche se
    prima agiscono altri. Il flag del turno del PG segue quello del combattente (o cade, se ``released``)."""
    if comb.kind != "pc" or comb.character_id is None:
        return
    char = await db.get(Character, comb.character_id)
    if char is None:
        return
    if released or not comb.surprised:
        set_surprised(char, False)
    elif character_edition(char) == "2014":
        set_surprised(char)


def _surprise_disadvantage(comb: Combatant, char: Character | None, applied: Applied) -> None:
    """2024: chi è colto di sorpresa tira l'iniziativa con svantaggio. Il 2014 salta il turno (process_edge); i mostri
    non hanno edizione e li decide il GM (D7)."""
    if comb.surprised and char is not None and character_edition(char) == "2024":
        applied.disadvantage = True
        applied.notes.append("condition:surprised")


async def _pc_initiative_modifiers(db: AsyncSession, comb: Combatant) -> tuple[Applied, AppliedOptions, Character | None]:
    """Il tiro d'ufficio è il tiro di iniziativa del PG: valgono le sue opzioni automatiche (Ispirazione Superiore)."""
    char = await _pc_for_initiative(db, comb)
    applied = Applied() if char is None else modifiers_for(char, "initiative", ability="dexterity")
    if char is not None:  # la DES può essere cambiata dopo l'apertura dell'incontro
        comb.initiative_mod = await pc_initiative_mod(db, char)
    _surprise_disadvantage(comb, char, applied)
    opts = AppliedOptions() if char is None else use_options(db, char, "initiative", None, ability="dexterity")
    merge_options(applied, opts)
    return applied, opts, char


async def _notify_gm_condition(
    session_id: int, user_id: int, comb: Combatant, db: AsyncSession, text: str,
) -> None:
    """Best-effort ping to the PC owner (gm_events)."""
    if comb.kind != "pc" or not comb.owner_user_id or comb.owner_user_id == user_id:
        return
    char = await db.get(Character, comb.character_id) if comb.character_id else None
    if not telegram_notify.notifications_enabled(char, "gm_events"):
        return
    telegram_notify.send_detached(telegram_notify.send_telegram_message(
        comb.owner_user_id, text,
        button=("Apri la sessione", telegram_notify.miniapp_url(f"/session/{session_id}")),
    ))


@router.post(
    "/{session_id}/encounter/combatants/{combatant_id}/conditions",
    response_model=EncounterLive,
)
async def gm_apply_condition(
    session_id: int,
    combatant_id: int,
    body: GmConditionApply,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session, enc, comb = await _gm_combatant(session_id, combatant_id, user_id, db)
    await apply_condition_to_combatant(db, enc, comb, body)
    touch(session)
    await db.flush()
    await _notify_gm_condition(
        session_id, user_id, comb, db,
        f"🌀 Il GM ha applicato {condition_label(body.slug)} a {comb.name}",
    )
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


@router.delete(
    "/{session_id}/encounter/combatants/{combatant_id}/conditions/{slug}",
    response_model=EncounterLive,
)
async def gm_remove_condition(
    session_id: int,
    combatant_id: int,
    slug: str,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session, enc, comb = await _gm_combatant(session_id, combatant_id, user_id, db)
    owner = await _pc_char(db, comb) if comb.kind == "pc" else comb
    was_on = bool((owner.conditions or {}).get(slug))
    await _set_condition(db, comb, slug, 0 if slug == "exhaustion" else False)
    touch(session)
    await db.flush()
    if was_on:
        await _notify_gm_condition(
            session_id, user_id, comb, db,
            f"🌀 Il GM ha rimosso {condition_label(slug)} da {comb.name}",
        )
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


@router.post(
    "/{session_id}/encounter/pending-saves/{save_id}/resolve",
    response_model=EncounterLive,
)
async def gm_resolve_monster_save(
    session_id: int,
    save_id: int,
    body: PendingSaveResolve,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    ps = await db.get(PendingSave, save_id)
    if ps is not None and ps.character_id is not None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="PC saves are rolled by the player")
    comb = next((c for c in enc.combatants if ps and c.id == ps.combatant_id), None)
    if comb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending save not found")
    if ps.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Save already resolved")
    ps.status = "passed" if body.passed else "failed"
    ps.resolved_at = utc_now_iso()
    eff = await db.get(ConditionEffect, ps.effect_id)
    if eff is not None and eff.pending:  # effetto di un privilegio: il TS decide se la condizione esiste
        if body.passed:
            await drop_pending_effect(db, eff)
        else:
            await activate_pending_effect(db, eff)
    elif body.passed and eff is not None:  # finisce questa istanza, con i suoi TS; un'altra fonte può tenere la condizione
        await expire_effect(db, eff, None, None)
    touch(session)
    await db.flush()
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


def _move_pointer_off(enc: Encounter, combatants: list[Combatant], removed_id: int) -> None:
    """Point `active_combatant_id` at the next alive combatant, skipping the
    one being removed. No round change. None if nobody else is alive."""
    rows = _ordered(combatants)
    idx = next((i for i, c in enumerate(rows) if c.id == removed_id), 0)
    n = len(rows)
    for step in range(1, n + 1):
        cand = rows[(idx + step) % n]
        if cand.id == removed_id or cand.is_dead:
            continue
        enc.active_combatant_id = cand.id
        return
    enc.active_combatant_id = None


@router.delete(
    "/{session_id}/encounter/combatants/{combatant_id}",
    response_model=EncounterLive,
)
async def delete_combatant(
    session_id: int,
    combatant_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    comb = next((c for c in enc.combatants if c.id == combatant_id), None)
    if comb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Combatant not found")
    if enc.active_combatant_id == comb.id:
        _move_pointer_off(enc, list(enc.combatants), comb.id)
    # SQLite FK cascade is not guaranteed: drop the monster's effects explicitly
    await clear_effects_for(db, ("combatant", comb.id), (comb.conditions or {}).keys())
    await _sync_surprise(db, comb, released=True)
    if comb.character_id is not None:  # il secondo turno dei Riflessi da Furfante non ha senso senza chi lo fa
        for extra in [c for c in enc.combatants if c.extra_turn_of == comb.character_id]:
            if enc.active_combatant_id == extra.id:
                _move_pointer_off(enc, list(enc.combatants), extra.id)
            await db.delete(extra)
    if comb.character_id is not None and (pc := await db.get(Character, comb.character_id)) is not None:
        set_others_turn(pc, False)  # fuori dallo scontro non c'è il turno di un altro
    await db.delete(comb)
    touch(session)
    await db.flush()
    await db.refresh(enc, attribute_names=["combatants"])
    if enc.status == "active":
        await mark_turn_owner(db, enc)
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


@router.post("/{session_id}/encounter/reorder", response_model=EncounterLive)
async def reorder_combatants(
    session_id: int,
    body: ReorderRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    if enc.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Encounter not active")
    current_ids = sorted(c.id for c in enc.combatants)
    requested = body.combatant_ids
    if sorted(requested) != current_ids or len(requested) != len(set(requested)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="combatant_ids must match the encounter combatants exactly",
        )
    position = {cid: (i + 1) * 10 for i, cid in enumerate(requested)}
    for c in enc.combatants:
        c.sort_order = position[c.id]
    touch(session)
    await db.flush()
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)


@router.post("/{session_id}/encounter/end", response_model=EncounterLive)
async def end_encounter(
    session_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> EncounterLive:
    session = await load_session(session_id, db)
    assert_participant(session, user_id)
    _assert_gm(session, user_id)
    _assert_session_active(session)
    enc = await _require_open_encounter(session_id, db)
    was_active = enc.status == "active"
    enc.status = "ended"
    enc.ended_at = utc_now_iso()
    recovered: list[str] = []
    ended: list[str] = []  # stati di un minuto o meno chiusi con lo scontro (L5), per il feed
    for c in enc.combatants:  # la sorpresa è del combattimento: finito quello, non resta sulla scheda
        if c.surprised:
            c.surprised = False
        await _sync_surprise(db, c, released=True)
    for cid in {c.character_id for c in enc.combatants if c.character_id is not None}:  # un PG con più righe conta una volta
        char = (await db.execute(
            select(Character).options(selectinload(Character.items), selectinload(Character.abilities))
            .where(Character.id == cid)
        )).scalar_one_or_none()
        for item in (char.items if char else []):
            if item.ammo_spent and (n := recover_ammo(db, char, item)):
                recovered.append(f"{char.name}: +{n} {item.name}")
        if char is not None:
            clear_turn(char)  # fuori combattimento non restano azioni e attacchi usati
            # L5: ciò che dura un minuto o meno finisce con lo scontro (in pratica il minuto passa prima del prossimo)
            names = end_minute_states(char)
            conc = (char.settings or {}).get("concentration_rounds_left")
            if isinstance(conc, int) and conc <= MINUTE_ROUNDS:
                end_concentration(char)
                await release_concentration_effects(db, char)
                names.append("Concentrazione")
            if names:
                ended.append(f"{char.name}: {', '.join(names)}")
    await db.flush()  # le concentrazioni sono finite per tutti: le condizioni che sospendevano sono tornate e cadono con le altre
    for cid in {c.character_id for c in enc.combatants if c.character_id is not None}:
        if (char := await db.get(Character, cid)) is not None:
            end_minute_states(char)  # ciò che gli stati appena finiti hanno lasciato per un turno (la letargia di Velocità)
        # Le durate in round e i TS ripetuti contano solo in combattimento: finito quello, la condizione cade (L5)
        for eff in (await db.execute(select(ConditionEffect).where(
                ConditionEffect.character_id == cid,
                or_(ConditionEffect.expiry_count.is_not(None), ConditionEffect.save_ability.is_not(None)),
                ConditionEffect.pending.is_(False)).order_by(ConditionEffect.id))).scalars().all():
            await expire_effect(db, eff, "Terminata (fine combattimento): {label}", None)
    await drop_pending_effects(db, enc.id)
    db.add(_system_feed_message(session, "🕊️ Combattimento terminato"))
    # Riepilogo e munizioni recuperate nel feed della serata: lo leggono tutti, senza PF (U30).
    monsters = [c for c in enc.combatants if c.kind == "monster"]
    summary = [f"Round: {enc.round}"] if was_active else []
    if monsters:
        summary.append(f"Nemici sconfitti: {sum(c.is_dead for c in monsters)}/{len(monsters)}")
    if dealt := sum(max(0, c.max_hp - c.current_hp) for c in monsters
                   if c.max_hp is not None and c.current_hp is not None):  # M2: PF dei mostri, non dei PG
        summary.append(f"Danni inflitti: {dealt}")
    if summary:
        db.add(_system_feed_message(session, "📜 " + " · ".join(summary)))
    if ended:
        db.add(_system_feed_message(session, "⏳ Finiti con lo scontro — " + "; ".join(ended)))
    if recovered:
        db.add(_system_feed_message(session, "🏹 Munizioni recuperate — " + "; ".join(recovered)))
    touch(session)
    await db.flush()
    return await build_encounter_block(db, enc, viewer_is_gm=True, lang=lang)
