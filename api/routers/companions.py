"""Companions: familiars, companions, mounts, summons and wild shape records."""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import get_current_lang, get_current_user
from api.database import get_db
from api.schemas.common import HPOp, HPUpdate
from api.schemas.companion import (
    DICE_RE, MAX_COMPANIONS, CompanionActivate, CompanionAttack, CompanionAttackResult, CompanionCommand,
    CompanionCommandResult, CompanionCreate, CompanionHp, CompanionRead, CompanionUpdate, HitDiceRequest, HitDiceResult,
    WildHealRequest, WildHealResult,
)
from api.routers.hp import update_hp
from api.services.d20 import d20_history_label, d20_records, resolve_applied
from api.services.dice_stats import record_dice
from api.services.effects import end_hide
from api.services.last_damage import pairs
from api.services.rules_options import merge_options, option_result, remember_roll, use_options
from core.rules.roll_options import refund_spent
from api.services.rules_states import end_on_action
from api.services.rules_turn import forgo_attack, get_turn, refuse_if_incapacitated, spend
from api.services.wild_shape import (
    deactivate_other_forms, end_form, form_armor_class, form_limits, form_own_hp, get_active_form, return_to_normal, start_form,
)
from api.services.history import add_history
from core.db.models import Ability, Character, Companion, SpellSlot
from core.rules.companions import (
    BEAST_BONUS_ORDERS, BEAST_COMPANION, BEAST_KEYS, MAX_MULTIATTACK, PRIMAL_COMPANION, THRALL_KEY, companion_stats, other_edition,
    rangers_beast_allowed, stat_int, summon_temp_hp, thrall_stats,
)
from core.rules.edition import character_edition
from core.rules.catalog import active_features
from core.rules.spirit_summons import spirit_gone
from core.rules.forms import elemental_violations, form_violations, is_elemental_form
from core.rules.modifiers import Applied, is_incapacitated, modifiers_for
from api.services.character_load import get_owned_full_with_resources
from api.services.weapon_damage import option_damage

router = APIRouter(prefix="/characters", tags=["companions"])
PACT_OF_THE_CHAIN = "warlock.pact_of_the_chain"  # il famiglio attacca solo col Patto della Catena (entrambe le edizioni)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def _get_char(session: AsyncSession, char_id: int, user_id: int) -> Character:
    return await get_owned_full_with_resources(char_id, user_id, session)


def form_limits_moon(char: Character) -> bool:
    return any(c.subclass_key == "moon" for c in char.classes)


def _read(char: Character, comp: Companion) -> CompanionRead:
    """La riga com'è scritta, con PF, CA e bonus del compagno di privilegio calcolati dal livello e dalla competenza."""
    out = CompanionRead.model_validate(comp)
    out.armor_class = form_armor_class(char, comp)
    stats = companion_stats(char, comp)
    if stats is not None:
        out.max_hp = stats.max_hp if stats.max_hp is not None else comp.max_hp
        out.armor_class = stats.armor_class if stats.armor_class is not None else comp.armor_class
        out.attack_bonus_extra, out.damage_bonus_extra = stats.attack_bonus, stats.damage_bonus
        out.save_dc, out.fly_or_swim_m, out.can_resist = stats.save_dc, stats.fly_or_swim_m, stats.can_resist
        out.damage_type_options = list(stats.damage_types)
        out.current_hp = min(comp.current_hp, out.max_hp)
        if stats.hit_dice:
            out.statblock = {**out.statblock, "hit_dice": stats.hit_dice}
    return out


def _effective_max_hp(char: Character, comp: Companion) -> int:
    stats = companion_stats(char, comp)
    return stats.max_hp if stats is not None and stats.max_hp is not None else comp.max_hp


async def _get_companion(session: AsyncSession, char: Character, comp_id: int) -> Companion:
    comp = (await session.execute(
        select(Companion).where(Companion.id == comp_id, Companion.character_id == char.id)
    )).scalar_one_or_none()
    if comp is None or other_edition(char, comp) or spirit_gone(char, comp):  # quello dell'altra edizione è nascosto: come se non ci fosse
        raise HTTPException(status_code=404, detail="Companion not found")
    return comp


async def _refuse_second_beast(session: AsyncSession, char: Character, comp: Companion) -> None:
    """Una bestia a 0 PF non si rialza a mano se un'altra è viva: una sola alla volta, come alla creazione."""
    if comp.feature_key not in BEAST_KEYS or comp.current_hp > 0:
        return
    alive = await session.scalar(select(Companion.id).where(
        Companion.character_id == char.id, Companion.feature_key == comp.feature_key,
        Companion.id != comp.id, Companion.current_hp > 0).limit(1))
    if alive is not None:
        raise HTTPException(status_code=422, detail="companion_exists")


def _refuse_beast_out_of_rule(statblock: dict) -> None:
    """Compagno del Ranger 2014 oltre taglia, GS o tipo: si ammette solo confermando (D-042), come la Forma Selvatica."""
    if not rangers_beast_allowed(statblock):
        raise HTTPException(status_code=409, detail={"code": "beast_not_allowed"})


@router.get("/{char_id}/companions", response_model=list[CompanionRead])
async def list_companions(
    char_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> list[CompanionRead]:
    char = await _get_char(session, char_id, user_id)
    res = await session.execute(
        select(Companion).where(Companion.character_id == char_id).order_by(Companion.id)
    )
    # quello dell'altra edizione resta nascosto, lo spirito di un lancio finito non c'è più
    return [_read(char, c) for c in res.scalars() if not (other_edition(char, c) or spirit_gone(char, c))]


@router.post("/{char_id}/companions", response_model=CompanionRead, status_code=status.HTTP_201_CREATED)
async def create_companion(
    char_id: int,
    body: CompanionCreate,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> CompanionRead:
    char = await _get_char(session, char_id, user_id)
    rows = [c for c in (await session.execute(select(Companion).where(Companion.character_id == char_id))).scalars()
            if not (other_edition(char, c) or spirit_gone(char, c))]
    if len(rows) >= MAX_COMPANIONS:
        raise HTTPException(status_code=422, detail="companion_limit")
    if body.is_active and body.kind != "wild_shape":
        raise HTTPException(status_code=422, detail="active_only_wild_shape")
    if body.feature_key in BEAST_KEYS:  # solo il Signore delle Bestie, e una bestia per volta (quella morta si sostituisce)
        if not any(spec.key == body.feature_key for spec, _row in active_features(char)):
            raise HTTPException(status_code=422, detail="feature_unavailable")
        if any(c.feature_key == body.feature_key and c.current_hp > 0 for c in rows):
            raise HTTPException(status_code=422, detail="companion_exists")
        if body.feature_key == BEAST_COMPANION and not body.force:
            _refuse_beast_out_of_rule(body.statblock)
    # Trova Famiglio 2024 (pag. 272): un solo famiglio per volta; a 0 PF sparisce (0/0: PF non segnati, D-015)
    if body.kind == "familiar" and character_edition(char) == "2024" and any(
            c.kind == "familiar" and (c.current_hp > 0 or c.max_hp == 0) for c in rows):
        raise HTTPException(status_code=422, detail="familiar_exists")
    limits = form_limits(char)
    if body.is_active and limits is not None:  # il druido assume la forma solo con /activate: GS, usi e azione
        raise HTTPException(status_code=409, detail={"code": "use_activate"})
    if body.kind == "wild_shape" and limits is not None and limits.known_forms is not None:
        if sum(c.kind == "wild_shape" for c in rows) >= limits.known_forms:  # 2024: forme conosciute, se ne sostituisce una
            raise HTTPException(status_code=422, detail="known_forms_limit")
    data = body.model_dump(exclude={"force"})
    school = data.pop("spell_school", None)  # l'incantesimo che l'ha creato: i privilegi del Mago ne danno PF temporanei
    if school == "necromancy":  # Servitori Non Morti lo legge dallo statblock: PF e danni seguono il livello del mago
        data["statblock"] = {**data["statblock"], THRALL_KEY: True}
    data["current_hp"] = min(body.max_hp if body.current_hp is None else body.current_hp, body.max_hp)
    data["temp_hp"] = max(data["temp_hp"], summon_temp_hp(char, school) if body.kind != "wild_shape" else 0)
    comp = Companion(character_id=char_id, created_at=_now(), **data)
    if body.current_hp is None and (body.feature_key or thrall_stats(char, comp) is not None):  # parte dai PF che il privilegio gli dà
        comp.current_hp = _effective_max_hp(char, comp)
    session.add(comp)
    await session.flush()
    if comp.is_active:
        await deactivate_other_forms(session, char_id, comp.id)
        start_form(char, comp)
    add_history(session, char_id, "companion_added", f"Aggiunto: {comp.name}")
    return _read(char, comp)


@router.patch("/{char_id}/companions/{comp_id}", response_model=CompanionRead)
async def update_companion(
    char_id: int,
    comp_id: int,
    body: CompanionUpdate,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> CompanionRead:
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    was_active = comp.is_active
    changes = body.model_dump(exclude_unset=True, exclude={"force"})
    for required in ("kind", "name", "statblock", "max_hp", "armor_class", "temp_hp", "is_active", "current_hp"):
        if required in changes and changes[required] is None:
            raise HTTPException(status_code=422, detail=f"{required}_required")
    if changes.get("statblock") is not None:  # i Dadi Vita spesi sono del server: un PATCH non li azzera né li inventa
        kept = (comp.statblock or {}).get("hit_dice_spent")
        changes["statblock"] = {k: v for k, v in changes["statblock"].items() if k != "hit_dice_spent"}
        if kept is not None:
            changes["statblock"]["hit_dice_spent"] = kept
        if comp.feature_key == BEAST_COMPANION and not body.force and changes["statblock"] != comp.statblock:
            _refuse_beast_out_of_rule(changes["statblock"])
    limits = form_limits(char)
    if changes.get("kind") == "wild_shape" and comp.kind != "wild_shape" and limits is not None and limits.known_forms is not None:
        rows = (await session.execute(select(Companion).where(Companion.character_id == char_id))).scalars()
        if sum(c.kind == "wild_shape" and not other_edition(char, c) for c in rows) >= limits.known_forms:
            raise HTTPException(status_code=422, detail="known_forms_limit")  # come alla creazione
    if changes.get("current_hp"):
        await _refuse_second_beast(session, char, comp)
    for k, v in changes.items():
        setattr(comp, k, v)
    if comp.is_active and comp.kind != "wild_shape":
        raise HTTPException(status_code=422, detail="active_only_wild_shape")
    comp.current_hp = min(comp.current_hp, _effective_max_hp(char, comp))
    if (comp.is_active or was_active) and comp.current_hp == 0 and form_own_hp(char):  # a 0 PF la forma finisce, anche se corretta a mano
        end_form(char, comp)
    elif comp.is_active and not was_active:
        if limits is not None:  # il druido assume la forma solo con /activate: GS, usi e azione (e la conferma per superarli)
            raise HTTPException(status_code=409, detail={"code": "use_activate"})
        await deactivate_other_forms(session, char_id, comp.id)
        start_form(char, comp)
    elif was_active and not comp.is_active:
        return_to_normal(char, comp)  # come «Termina»: azione bonus, 409 se è già spesa
    return _read(char, comp)


@router.post("/{char_id}/companions/{comp_id}/activate", response_model=CompanionRead)
async def activate_wild_shape(
    char_id: int,
    comp_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
    body: Annotated[CompanionActivate | None, Body()] = None,
) -> CompanionRead:
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    if comp.kind != "wild_shape":
        raise HTTPException(status_code=422, detail="active_only_wild_shape")
    if comp.is_active:
        return _read(char, comp)
    if char.is_dead or char.current_hit_points == 0:
        raise HTTPException(status_code=409, detail="character_down")
    force = bool(body and body.force)
    limits = form_limits(char)
    if limits is not None:
        refuse_if_incapacitated(char)  # chi non può agire non si trasforma
    # Forma Selvatica Elementale (2014): un elementale costa due usi e ha regole sue
    elemental = character_edition(char) == "2014" and is_elemental_form(comp.statblock or {}, comp.srd_index)
    reasons: list[str] = []
    if limits is not None:
        reasons = (elemental_violations(limits, comp.statblock or {}, comp.srd_index) if elemental
                   else form_violations(limits, comp.statblock or {}))
    if reasons and not force:  # la forma rompe i limiti di livello e circolo: si ammette solo confermando
        raise HTTPException(status_code=409, detail={"code": "form_not_allowed", "reasons": reasons})
    if limits is not None:  # 2014 azione (Luna: bonus), 2024 azione bonus; 409 turn_slot_used prima di spendere usi
        slot = "bonus" if character_edition(char) == "2024" or form_limits_moon(char) else "action"
        try:
            spend(char, slot)
        except HTTPException as exc:  # il client dice quale slot è finito
            raise HTTPException(exc.status_code, detail={**exc.detail, "slot": slot}) from exc
    ability = (await session.execute(
        select(Ability).where(Ability.character_id == char_id, Ability.feature_key == "druid.wild_shape")
    )).scalars().first()
    if ability is not None and ability.max_uses is not None:  # NULL: illimitata
        needed, have = (2 if elemental and limits is not None else 1), ability.uses or 0
        if have >= needed:
            ability.uses = have - needed
        elif not force:
            raise HTTPException(status_code=409, detail="no_wild_shape_uses")
        else:
            ability.uses = 0
    comp.is_active = True
    comp.current_hp = comp.max_hp  # each transformation starts at full HP
    comp.temp_hp = 0
    await deactivate_other_forms(session, char_id, comp.id)
    start_form(char, comp)
    add_history(session, char_id, "companion_hp", f"Forma selvatica: {comp.name}")
    return _read(char, comp)


@router.post("/{char_id}/companions/{comp_id}/deactivate", response_model=CompanionRead)
async def deactivate_wild_shape(
    char_id: int,
    comp_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> CompanionRead:
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    if comp.is_active:
        if await get_active_form(session, char_id) is None:  # lo stato era già finito: nessun costo
            return _read(char, comp)
        return_to_normal(char, comp)  # azione bonus; già spesa = 409 e la forma resta
        add_history(session, char_id, "companion_hp", "Forma selvatica terminata")
    return _read(char, comp)


@router.post("/{char_id}/companions/{comp_id}/wild-heal", response_model=WildHealResult)
async def wild_heal(
    char_id: int,
    comp_id: int,
    body: WildHealRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> WildHealResult:
    """Forma Selvatica da Combattimento (Druido 2014, Circolo della Luna): in forma, azione bonus e uno slot per curare la
    forma di 1d8 per livello dello slot. Il server tira; lo slot si prende con un UPDATE condizionato."""
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    active = await get_active_form(session, char_id) if comp.kind == "wild_shape" else None
    if active is None or active.id != comp.id:  # lo stato attivo è la verità, non il flag della riga
        raise HTTPException(status_code=409, detail={"code": "form_not_active"})
    if not any(spec.key == "druid.combat_wild_shape" for spec, _row in active_features(char)):
        raise HTTPException(status_code=409, detail={"code": "feature_unavailable"})
    candidates = sorted((s for s in char.spell_slots if s.level == body.slot_level and s.used < s.total),
                        key=lambda s: s.is_pact)  # prima gli slot normali, poi quelli del Patto
    if not candidates:
        raise HTTPException(status_code=409, detail={"code": "no_slot"})
    refuse_if_incapacitated(char)
    if comp.current_hp >= _effective_max_hp(char, comp):  # non si spende nulla per curare chi è già pieno
        raise HTTPException(status_code=409, detail={"code": "form_full_hp"})
    spend(char, "bonus")  # 409 turn_slot_used: la risposta annulla tutto, nulla è ancora speso
    taken = await session.execute(
        update(SpellSlot).where(SpellSlot.id == candidates[0].id, SpellSlot.used < SpellSlot.total)
        .values(used=SpellSlot.used + 1))
    if taken.rowcount != 1:  # un'altra richiesta ha preso l'ultimo slot
        raise HTTPException(status_code=409, detail={"code": "no_slot"})
    await session.refresh(candidates[0])
    rolls = [random.randint(1, 8) for _ in range(body.slot_level)]
    record_dice(char, [("d8", r) for r in rolls])
    before = comp.current_hp
    comp.current_hp = min(_effective_max_hp(char, comp), before + sum(rolls))
    add_history(session, char_id, "companion_hp",
             f"Forma selvatica da combattimento: {comp.name} +{comp.current_hp - before} PF (slot di livello {body.slot_level})")
    return WildHealResult(companion=_read(char, comp), slot_level=body.slot_level, rolls=rolls,
                          healed=comp.current_hp - before)


@router.delete("/{char_id}/companions/{comp_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_companion(
    char_id: int,
    comp_id: int,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> None:
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    if comp.is_active:
        if await get_active_form(session, char_id) is None:  # lo stato era già finito: nessun costo
            end_form(char, comp)
        else:
            return_to_normal(char, comp)  # azione bonus; già spesa = 409 e la forma resta, non si elimina
    if _beast_state(char).get("id") == comp.id:  # l'ordine era per lei: SQLite riusa l'id, non deve passare alla prossima
        _save_beast_state(char, {})
    await session.delete(comp)


@router.patch("/{char_id}/companions/{comp_id}/hp", response_model=CompanionRead)
async def companion_hp(
    char_id: int,
    comp_id: int,
    body: CompanionHp,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
    lang: Annotated[str, Depends(get_current_lang)],
) -> CompanionRead:
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    active = await get_active_form(session, char_id) if comp.kind == "wild_shape" else None
    if active is not None and active.id == comp.id and (body.op == "damage" or not form_own_hp(char)):
        # il danno alla forma attiva ha un solo percorso, quello di PATCH /hp: PF temporanei, chiusura a 0 PF, eccesso al personaggio;
        # nel 2024 i PF sono quelli del druido, quindi anche cura e PF temporanei
        full = await update_hp(char_id, HPUpdate(op=HPOp(body.op), value=body.value), user_id, session, lang)
        out = _read(char, comp)
        out.down = comp.current_hp == 0 < out.max_hp
        out.concentration_save = full.concentration_save  # il TS di PATCH /hp, se l'eccesso l'ha fatto tirare
        return out
    value = body.value
    if body.resist:  # Investitura del Padrone delle Catene: la reazione del warlock dà al famiglio la resistenza a quel danno
        stats = companion_stats(char, comp)
        if body.op != "damage" or stats is None or not stats.can_resist:
            raise HTTPException(status_code=409, detail={"code": "feature_unavailable"})
        refuse_if_incapacitated(char)
        spend(char, "reaction")  # 409 turn_slot_used
        value //= 2
    if body.op == "damage":
        absorbed = min(comp.temp_hp, value)
        comp.temp_hp -= absorbed
        comp.current_hp = max(0, comp.current_hp - (value - absorbed))
    elif body.op == "heal":
        if body.value > 0:
            await _refuse_second_beast(session, char, comp)
        comp.current_hp = min(_effective_max_hp(char, comp), comp.current_hp + body.value)
    else:
        comp.temp_hp = body.value
    out = _read(char, comp)
    add_history(session, char_id, "companion_hp",
             f"{comp.name}: {body.op} {value if body.op == 'damage' else body.value} → PF {out.current_hp}/{out.max_hp}, temp {comp.temp_hp}")
    out.down = comp.current_hp == 0 < out.max_hp  # 0/0: PF non segnati (D-015)
    return out


def _beast_state(char: Character) -> dict:
    return dict(get_turn(char).get("beast") or {})


def _save_beast_state(char: Character, beast: dict) -> None:
    char.turn_state = {**get_turn(char), "beast": beast}


def _take_beast_attack(char: Character, comp: Companion, reaction: bool) -> None:
    """La bestia del ranger attacca solo se il ranger glielo ha ordinato in questo turno (un attacco per ordine, due con Furia
    Bestiale); la sua reazione non ha bisogno di ordini, e con il ranger incapacitato agisce da sola. Una reazione per round e,
    da sola, la sua azione: un attacco o il Multiattacco della scheda (2014 p.106, 2024 p.122). Lo stato «beast» si azzera
    al turno del ranger, che è anche quello della bestia."""
    if comp.current_hp <= 0:
        raise HTTPException(status_code=409, detail={"code": "companion_down"})
    beast = _beast_state(char)
    if beast.get("id") != comp.id:
        beast = {}
    if reaction:
        if beast.get("reaction_used"):
            raise HTTPException(status_code=409, detail={"code": "beast_reaction_used"})
        _save_beast_state(char, {**beast, "id": comp.id, "reaction_used": True})
        return
    if is_incapacitated(char) and not beast.get("acted_alone"):  # la sua azione, una sola nel turno
        own = max(1, stat_int(comp.statblock, "multiattack", high=MAX_MULTIATTACK))
        beast = {**beast, "id": comp.id, "acted_alone": True, "attacks_left": max(own, int(beast.get("attacks_left") or 0))}
    if beast.get("id") != comp.id or int(beast.get("attacks_left") or 0) < 1:
        if beast.get("acted_alone"):
            raise HTTPException(status_code=409, detail={"code": "beast_acted"})
        raise HTTPException(status_code=409, detail={"code": "no_order"})
    _save_beast_state(char, {**beast, "attacks_left": beast["attacks_left"] - 1, "attacked": True})


def _primal_order(char: Character, comp: Companion, body: CompanionCommand, beast: dict) -> CompanionCommandResult:
    """Ordine alla bestia primordiale (2024). Senza azione bonus solo il Colpo della Bestia, rinunciando a un tuo attacco; con
    l'azione bonus qualunque ordine, e dal 7° (Addestramento Eccezionale) uno dei quattro con in più un Colpo."""
    if not body.bonus and body.command != "attack":
        raise HTTPException(status_code=422, detail={"code": "bonus_needed"})
    if body.bonus:
        spend(char, "bonus")  # 409 turn_slot_used
    else:
        forgo_attack(char)  # 409 no_attack_left
    training = any(spec.key == "ranger.exceptional_training" for spec, _row in active_features(char))
    new = _beast_attacks(char, comp) if body.command == "attack" or (body.bonus and training) else 0
    left = new + (int(beast.get("attacks_left") or 0) if beast.get("id") == comp.id else 0)  # i Colpi degli ordini si sommano
    _save_beast_state(char, {**beast, "id": comp.id, "attacks_left": left, "commands": [*beast.get("commands", []), body.command]})
    return CompanionCommandResult(command=body.command, bonus=body.bonus, attacks_left=left)


def _beast_attacks(char: Character, comp: Companion) -> int:
    """Attacchi dell'ordine di Attacco: uno; con Furia Bestiale due, o il Multiattacco della bestia se lo possiede."""
    if not any(spec.key == "ranger.bestial_fury" for spec, _row in active_features(char)):
        return 1
    return max(2, stat_int(comp.statblock, "multiattack", high=MAX_MULTIATTACK))


@router.post("/{char_id}/companions/{comp_id}/command", response_model=CompanionCommandResult)
async def command_companion(
    char_id: int,
    comp_id: int,
    body: CompanionCommand,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> CompanionCommandResult:
    """Ordine alla bestia del ranger. Con l'azione: Attacco, Aiuto, Disimpegno, Scatto o Schivata. Con l'azione bonus
    (Addestramento Straordinario, 7°) tutti tranne l'Attacco, e solo in un turno in cui la bestia non attacca."""
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    if comp.feature_key not in BEAST_KEYS:
        raise HTTPException(status_code=409, detail={"code": "feature_unavailable"})
    if comp.current_hp <= 0:
        raise HTTPException(status_code=409, detail={"code": "companion_down"})
    refuse_if_incapacitated(char)  # il ranger incapacitato non ordina: la bestia agisce da sola
    beast = _beast_state(char)
    if comp.feature_key == PRIMAL_COMPANION:  # 2024: rinunci a un attacco per il Colpo, o l'azione bonus per qualunque ordine
        return _primal_order(char, comp, body, beast)
    if body.bonus:
        if body.command not in BEAST_BONUS_ORDERS:
            raise HTTPException(status_code=422, detail={"code": "bonus_not_attack"})
        if not any(spec.key == "ranger.exceptional_training" for spec, _row in active_features(char)):
            raise HTTPException(status_code=409, detail={"code": "feature_unavailable"})
        if beast.get("attacked") or int(beast.get("attacks_left") or 0) > 0:
            raise HTTPException(status_code=409, detail={"code": "beast_attacked"})
        spend(char, "bonus")  # 409 turn_slot_used
        beast = {**beast, "id": comp.id, "bonus_order": True}
    else:
        if body.command == "attack" and beast.get("bonus_order"):
            raise HTTPException(status_code=409, detail={"code": "beast_not_attacking"})
        if not (body.command == "attack" and get_turn(char)["action_attacks"] > 0):  # l'Attacco già iniziato è già l'azione
            spend(char, "action")  # 409 turn_slot_used
        if body.command == "attack":
            forgo_attack(char)  # l'ordine è l'azione Attacco e ne consuma un attacco; 409 no_attack_left senza
        beast = {**beast, "id": comp.id, "attacks_left": _beast_attacks(char, comp) if body.command == "attack" else 0}
    _save_beast_state(char, {**beast, "commands": [*beast.get("commands", []), body.command]})
    add_history(session, char_id, "companion_hp", f"{comp.name}: ordine {body.command}")
    return CompanionCommandResult(command=body.command, bonus=body.bonus,
                                  attacks_left=int(_beast_state(char).get("attacks_left") or 0))


@router.post("/{char_id}/companions/{comp_id}/hit-dice", response_model=HitDiceResult)
async def spend_beast_hit_dice(
    char_id: int,
    comp_id: int,
    body: HitDiceRequest,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> HitDiceResult:
    """La bestia del ranger, o la forma attiva con PF propri (Forma Selvatica 2014 pag. 66), spende Dadi Vita (quelli del suo
    profilo) in un riposo breve: dado + Costituzione, mai sotto 0 (2014); la bestia primordiale 2024 ha Dadi Vita pari al livello attuale (p.123) e ne cura almeno 1 per dado (Riposo Breve p.373)."""
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    if comp.feature_key not in BEAST_KEYS and not (form_own_hp(char) and await get_active_form(session, char.id) is comp):
        raise HTTPException(status_code=409, detail={"code": "feature_unavailable"})
    if comp.current_hp <= 0:
        raise HTTPException(status_code=409, detail={"code": "companion_down"})
    top = _effective_max_hp(char, comp)
    if comp.current_hp >= top:
        raise HTTPException(status_code=409, detail={"code": "hp_full"})
    sb = dict(comp.statblock or {})
    stats = companion_stats(char, comp)
    dice = DICE_RE.match(str((stats and stats.hit_dice) or sb.get("hit_dice") or ""))
    total, sides = (int(dice.group(1)), int(dice.group(2))) if dice else (0, 0)
    spent = stat_int(sb, "hit_dice_spent")
    if not sides or total - spent < body.count:
        raise HTTPException(status_code=409, detail={"code": "no_hit_dice"})
    con = (sb.get("abilities") or {}).get("con")
    mod = ((con if isinstance(con, int) and not isinstance(con, bool) else 10) - 10) // 2
    rolls = [random.randint(1, sides) for _ in range(body.count)]
    record_dice(char, [(f"d{sides}", r) for r in rolls])
    before = comp.current_hp
    low = 1 if character_edition(char) == "2024" else 0
    comp.current_hp = min(top, before + sum(max(low, r + mod) for r in rolls))
    comp.statblock = {**sb, "hit_dice_spent": spent + body.count}  # nuovo dict: SQLAlchemy non vede le mutazioni in place
    add_history(session, char_id, "companion_hp", f"{comp.name}: {body.count} Dadi Vita, +{comp.current_hp - before} PF")
    return HitDiceResult(companion=_read(char, comp), rolls=rolls, healed=comp.current_hp - before,
                         hit_dice_left=total - spent - body.count)


@router.post("/{char_id}/companions/{comp_id}/attack", response_model=CompanionAttackResult)
async def companion_attack(
    char_id: int,
    comp_id: int,
    body: CompanionAttack,
    user_id: Annotated[int, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db, scope="function")],
) -> CompanionAttackResult:
    char = await _get_char(session, char_id, user_id)
    comp = await _get_companion(session, char, comp_id)
    actions = (comp.statblock or {}).get("actions") or []
    if body.action_index >= len(actions):
        raise HTTPException(status_code=422, detail="unknown_action")
    action = actions[body.action_index]
    if action.get("attack_bonus") is None:
        raise HTTPException(status_code=422, detail="action_not_attack")
    if comp.kind == "wild_shape" and not comp.is_active:  # una forma salvata è una scheda, non una creatura
        raise HTTPException(status_code=409, detail={"code": "form_not_active"})
    # Trova Famiglio: il famiglio non attacca (2014 pag. 287, 2024 pag. 272), salvo col Patto della Catena (2014 pag. 115, 2024 pag. 157)
    if comp.kind == "familiar" and not any(spec.key == PACT_OF_THE_CHAIN for spec, _row in active_features(char)):
        raise HTTPException(status_code=422, detail={"code": "familiar_cannot_attack"})
    if comp.kind != "wild_shape" and comp.current_hp <= 0 < _effective_max_hp(char, comp):  # a terra: non attacca
        raise HTTPException(status_code=409, detail={"code": "companion_down"})
    if comp.feature_key in BEAST_KEYS:
        _take_beast_attack(char, comp, body.reaction)
    converted = None
    if body.bonus or body.damage_type:  # Investitura del Padrone delle Catene
        chain = companion_stats(char, comp)
        if chain is None or not chain.damage_types:
            raise HTTPException(status_code=409, detail={"code": "feature_unavailable"})
        if body.damage_type:
            if action.get("damage_type") not in ("bludgeoning", "piercing", "slashing"):
                raise HTTPException(status_code=422, detail="damage_type_not_convertible")
            converted = body.damage_type
        if body.bonus:  # il warlock ordina l'attacco con l'azione bonus
            refuse_if_incapacitated(char)
            spend(char, "bonus")  # 409 turn_slot_used

    # In Forma Selvatica attacca il personaggio: le sue condizioni restano; un compagno è un altro combattente.
    applied = Applied()
    in_form = comp.kind == "wild_shape"
    if in_form:
        refuse_if_incapacitated(char)
        applied = modifiers_for(char, "attack", ability="strength")
    # attack_mode="form": le opzioni della forma (Colpo Primordiale, Radianza Lunare) si scelgono prima del tiro
    opts = use_options(session, char, "attack", body, **({"attack_mode": "form"} if in_form else {"attack_mode": "beast"} if comp.feature_key == PRIMAL_COMPANION else {"attack_mode": "companion"}))
    merge_options(applied, opts)
    outcome = resolve_applied(body.mode, body.dice, None, applied)
    stats = companion_stats(char, comp)
    bonus = int(action["attack_bonus"]) + applied.flat + opts.bonus + (stats.attack_bonus if stats else 0)
    is_fumble = outcome.kept == 1
    is_critical = outcome.kept >= applied.crit_min or (opts.force_crit and not is_fumble)
    if in_form:  # solo la forma è il druido che attacca: un famiglio o un compagno non chiude gli stati del personaggio
        end_hide(session, char)  # il tiro per colpire rompe il nascondiglio, dopo aver contato il vantaggio (2024 p.368)
        end_on_action(char, "attack")  # il Vantaggio di Passo Lunare vale per il prossimo tiro per colpire, anche della forma
        # è un attacco del turno (l'Ira lo guarda, 2014 p.48 e 2024 p.51); own_slot: il Multiattacco o la reazione della forma
        # non sono contati fra gli attacchi dell'azione Attacco del druido
        spend(char, "attack", own_slot=True)

    rolls: list[int] = []
    flat = 0
    m = DICE_RE.match(str(action.get("damage_dice") or "").strip())
    if m:
        count, sides = int(m.group(1)), int(m.group(2))
        flat = int(m.group(3) or 0)
        need = count * (2 if is_critical else 1)
        if need > 100 or not 1 <= sides <= 1000:
            raise HTTPException(status_code=422, detail="damage_dice_out_of_range")
        if body.damage_rolls is not None:
            if len(body.damage_rolls) != need or any(not 1 <= r <= sides for r in body.damage_rolls):
                raise HTTPException(status_code=422, detail="damage_rolls_mismatch")
            rolls = list(body.damage_rolls)
        else:
            rolls = [random.randint(1, sides) for _ in range(need)]
    elif body.damage_rolls:
        raise HTTPException(status_code=422, detail="damage_rolls_mismatch")
    option_rolls: list[int] = []
    option_total = 0
    total = 0
    mod = flat + (stats.damage_bonus if stats else 0)
    if m and not is_fumble:
        base = max(0, sum(rolls) + mod)
        option_rolls, option_total, total = option_damage(char, opts, is_critical, base)

    add_history(
        session, char_id, "attack_roll",
        f"{comp.name} - {action.get('name', 'Attacco')}: colpire {d20_history_label(outcome)}+{bonus}={outcome.kept + bonus}"
        + (" (CRITICO!)" if is_critical else " (FUMBLE!)" if is_fumble else "")
        + (f" | Danno: {total}" if m else ""),
    )
    record_dice(char, d20_records(outcome) + ([(f"d{m.group(2)}", r) for r in rolls] if m and not is_fumble else []), outcome.kept + bonus)
    result = CompanionAttackResult(
        to_hit_die=outcome.kept, to_hit_bonus=bonus, to_hit_total=outcome.kept + bonus,
        dice=outcome.dice, mode=outcome.mode, notes=applied.notes, is_critical=is_critical, damage_rolls=rolls,
        damage_total=total, damage_type=converted or ("radiant" if "druid.radiant_moon" in opts.keys else "force" if "ranger.beast_force" in opts.keys else action.get("damage_type")),
        is_magical=in_form and any(spec.key == "druid.primal_strike" for spec, _row in active_features(char)),
        option_result=option_result(opts, option_rolls, option_total),
    )
    if opts.refundable:  # Colpo Primordiale / Radianza Lunare: valgono se il colpo va a segno, lo dice il giocatore
        if is_fumble:
            refund_spent(char, [t for paid in opts.refundable.values() for t in paid])
        elif not is_critical:
            remember_roll(char, "attack", opts, {
                "die": outcome.kept, "dice": outcome.dice, "mode": outcome.mode, "bonus": bonus,
                "total": result.to_hit_total, "notes": applied.notes, "auto_fail": False, "description": "",
                "option_result": result.option_result.model_dump(mode="json") if result.option_result else None})
            char.turn_state = {**get_turn(char), "last_roll": {**get_turn(char)["last_roll"], "refundable": opts.refundable}}
    turn = get_turn(char)  # i dadi di questo colpo si possono ritirare, come per l'arma
    turn.pop("last_damage", None)
    if m and (rolls or opts.rolled_dice) and not is_fumble:
        dice = [[int(m.group(2)), v] for v in rolls] + pairs(opts.rolled_dice)
        result.reroll_dice = dice
        turn["last_damage"] = {
            "kind": "companion", "roll_id": uuid.uuid4().hex, "name": comp.name, "dice": dice, "main": len(rolls),
            "base": len(rolls), "added": [], "multiplier": opts.multiplier, "mod": mod,
            "flat": opts.damage_unscaled - base - sum(v for _, v in opts.rolled_dice),
            "result": result.model_dump(mode="json"),
        }
    char.turn_state = turn
    return result
