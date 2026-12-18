"""Lancio di un incantesimo con effetto sui bersagli: validazione prima della spesa, stati sui bersagli e orologio sul lanciatore.

Ogni stato ``spell:<chiave>`` sul bersaglio non ha durata propria: la scandisce lo stato ``spell_cast:<chiave>`` di chi lancia
(round, concentrazione, riposo). Alla chiusura dell'orologio ``settle_closed`` segna i bersagli da liberare e il flush
della richiesta (``api.services.effects``) toglie loro lo stato."""
from __future__ import annotations

import random
from dataclasses import replace
from types import SimpleNamespace
from typing import Collection

from fastapi import HTTPException, status
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.spell import SpellEffectsRead
from api.services.durations import end_concentration
from api.services.dice_stats import record_dice
from api.services.effects import apply_heal, cap_hp_to_max, grant_temp_hp
from api.services.history import add_history
from api.services.homebrew.passive import get_passive_modifiers
from api.services.session_allies import ally_target
from core.db.models import Character, GameSession, Item, SessionParticipant, SessionStatus
from core.game.item_bonuses import is_magic_item
from core.rules.catalog.spells import SPELL_EFFECTS, spell_effect
from core.rules.catalog.y2014.sorcerer import EXTENDED_KEY, MAX_DURATION_ROUNDS, TWINNED_KEY
from core.rules.edition import character_edition
from core.game.stats import effective_ability_mod
from core.rules.spell_healing import healing_spec
from core.rules.spellcasting import best_caster, spell_stats
from core.rules.roll_options import _spend_state_token
from core.rules.spell_effects import SPELL_CLOCK_PREFIX, SPELL_STATE_PREFIX, SpellEffect, SpellVariant
from core.data.damage_types import canonical_damage_type
from core.rules.weapons import weapon_key
from core.rules.states import SPELL_CAST_TYPE, SPELL_GIVEN, SPELL_RELEASE, SPELL_TEMP_DROPPED, begin_spell_state, begin_state, forget_spell_temp_drop, note_spell_temp_hp, settle_closed
from core.rules.types import StateSpec

UPCAST_SUFFIX = ":upcast"  # nella voce di SPELL_CAST_TYPE: il tipo dei dadi in più dello slot più alto
_OUTSIDE_TEXT = {"it": "Fuori da una serata l'effetto non si applica da solo: lo applica il GM ai bersagli.",
                 "en": "Outside an evening the effect is not applied automatically: the GM applies it to the targets."}
_AURA_TEXT = {"it": "L'aura vale per tutti i personaggi seduti alla serata finché dura: sta al GM escludere chi è lontano.",
              "en": "The aura applies to everyone seated at the evening while it lasts: the GM leaves out whoever is far away."}
_NO_SHEET_TEXT = {"it": "L'effetto non è sulla scheda di nessun personaggio: riferiscilo al GM.",
                  "en": "The effect is not on any character's sheet: tell the GM."}


def cast_level(char: Character, spell, slot_id: int | None, slot_level: int | None) -> int:
    """Il livello a cui si lancia: quello dello slot scelto (per id o per livello), altrimenti il livello dell'incantesimo."""
    if slot_id is not None:
        slot_level = next((s.level for s in char.spell_slots if s.id == slot_id), slot_level)
    return slot_level if slot_level and slot_level >= spell.level else spell.level


def _invalid(code: str, http: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(http, detail={"code": code})


async def _seated(session: AsyncSession, char: Character) -> bool:
    row = await session.execute(
        select(SessionParticipant.id).join(GameSession, GameSession.id == SessionParticipant.session_id)
        .where(SessionParticipant.character_id == char.id, GameSession.status == SessionStatus.ACTIVE).limit(1))
    return row.first() is not None


def _check_choices(variant: SpellVariant, edition: str, choices: dict[str, str] | None, slot: int = 0,
                   targets: list[int] | None = None) -> dict[str, str]:
    chosen = dict(choices or {})
    item = chosen.pop("item_id", None) if variant.weapon_choice else None  # l'arma è del bersaglio: si controlla quando i bersagli sono noti
    if item is not None and not (isinstance(item, str) and item.isdigit()):
        raise _invalid("invalid_choice")
    own = {k: chosen.pop(k) for k in [k for k in chosen if "@" in k]}  # la scelta di un solo bersaglio: «<chiave>@<id>»
    wanted: dict[str, list[str]] = {}
    for c in variant.choices:  # una scelta condizionata si chiede solo se la precedente ha il valore che la apre
        if c.when is None or chosen.get(c.when[0]) == c.when[1]:
            wanted[c.key] = c.by_slot(slot) if c.by_slot else c.options(edition)
    if set(chosen) != set(wanted) or any(chosen[k] not in opts for k, opts in wanted.items()):
        raise _invalid("invalid_choice")
    per_target = {c.key for c in variant.choices if c.per_target}
    for k, v in own.items():
        key, _, tid = k.partition("@")
        if key not in per_target or key not in wanted or v not in wanted[key] or not tid.isdigit() or int(tid) not in (targets or ()):
            raise _invalid("invalid_choice")
    chosen.update(own)
    if item is not None:
        chosen["item_id"] = item
    return chosen


async def plain_weapons(session: AsyncSession, char_id: int, kinds: tuple[str, ...] = ()) -> list[Item]:
    """Le armi che un incantesimo può incantare: senza bonus magico (Arma Magica, Arma Elementale) o, con ``kinds``, di quei tipi (Randello Incantato)."""
    rows = await session.execute(select(Item).where(Item.character_id == char_id, Item.item_type == "weapon").order_by(Item.id))
    return [i for i in rows.scalars() if (weapon_key(i) in kinds if kinds else not is_magic_item(i))]


async def _check_weapon(session: AsyncSession, variant: SpellVariant, target: Character, chosen: dict[str, str]) -> None:
    """422 ``invalid_choice`` se l'arma scelta manca o non è un'arma non magica del bersaglio."""
    if variant.weapon_choice and "item_id" not in chosen:
        raise _invalid("invalid_choice")
    if variant.weapon_choice and int(chosen["item_id"]) not in {i.id for i in await plain_weapons(session, target.id, variant.weapon_kinds)}:
        raise _invalid("invalid_choice")


async def _check_fits(session: AsyncSession, variant: SpellVariant, chars: list[Character], chosen: dict[str, str]) -> None:
    """422 ``invalid_choice`` se la scelta non vale per un bersaglio con la scheda (``SpellVariant.choice_fits``)."""
    for target in chars if variant.choice_fits else ():
        if "classes" in inspect(target).unloaded:  # un alleato arriva senza le classi
            await session.refresh(target, attribute_names=["classes"])
        if not variant.choice_fits(chosen, target):
            raise _invalid("invalid_choice")


def _check_again(effect: SpellEffect, variant: SpellVariant, chars: list[Character]) -> None:
    """409 ``already_affected``: un bersaglio porta ancora lo stato di un incantesimo che non lo influenza di nuovo prima del suo Riposo Lungo."""
    key = f"{SPELL_STATE_PREFIX}{effect.key}"
    if variant.once_per_long_rest and any(s.get("key") == key for c in chars for s in c.active_states or []):
        raise _invalid("already_affected", status.HTTP_409_CONFLICT)


async def _resolve(session: AsyncSession, caster: Character, spell, slot_level: int,
                   targets: list[int] | None, choices: dict[str, str] | None, options: Collection[str] = ()):
    """``(effetto, variante, bersagli, scelte, fuori_serata)`` o ``None`` se l'incantesimo non è nel catalogo.
    Tutti i rifiuti (422 ``invalid_target`` / ``invalid_choice``, 409 ``target_dead``) escono da qui, prima di spendere."""
    edition = character_edition(caster)
    found = spell_effect(edition, spell.srd_index, spell.name)
    if found is None:
        return None
    effect, variant = found
    chosen = _check_choices(variant, edition, choices, slot_level, targets)
    if variant.hit_dice_heal and int(chosen["hit_dice"]) > sum(max(0, c.level - (c.hit_dice_used or 0)) for c in caster.classes):
        raise _invalid("hit_dice_exhausted", status.HTTP_409_CONFLICT)  # Vigore Arcano: servono Dadi Vita non spesi
    if effect.target.kind == "self" and any(t != caster.id for t in targets or []):
        raise _invalid("self_only_spell")  # un effetto solo su chi lancia non si dà ad altri
    if variant.not_self and (targets is None or caster.id in targets):
        raise _invalid("invalid_target")  # lega chi lancia a un'altra creatura, mai a sé stesso (Vincolo di Interdizione)
    if effect.target.kind in ("self", "aura") or targets is None:  # l'aura è del lanciatore: nessun bersaglio
        await _check_weapon(session, variant, caster, chosen)
        await _check_fits(session, variant, [caster], chosen)
        _check_again(effect, variant, [caster])
        return effect, variant, [caster], chosen, False
    if len(targets) != len(set(targets)) or len(targets) > effect.max_targets(edition, slot_level) + (TWINNED_KEY in options):  # Raddoppiato: una creatura in più
        raise _invalid("invalid_target")
    others = [t for t in targets if t != caster.id]
    outside = bool(others) and not await _seated(session, caster)
    chars = [caster] if caster.id in targets else []
    if not outside:
        for tid in others:
            ally = await ally_target(session, caster, tid)
            if ally.is_dead:
                raise _invalid("target_dead", status.HTTP_409_CONFLICT)
            chars.append(ally)
    _check_again(effect, variant, chars)
    await _check_fits(session, variant, chars, chosen)
    if not outside and chars:
        await _check_weapon(session, variant, chars[0], chosen)
    else:
        chosen.pop("item_id", None)  # nessuna scheda bersaglio: nessuna scelta d'arma, l'effetto va al GM come testo
    return effect, variant, chars, chosen, outside


async def validate_spell_targets(session: AsyncSession, caster: Character, spell, slot_level: int,
                                 targets: list[int] | None, choices: dict[str, str] | None, options: Collection[str] = ()
                                 ) -> tuple[SpellEffect, SpellVariant, list[Character]] | None:
    """Da chiamare prima della spesa del lancio. ``None``: l'incantesimo non ha un effetto nel catalogo."""
    resolved = await _resolve(session, caster, spell, slot_level, targets, choices, options)
    return resolved and resolved[:3]


def _damage_choice(char: Character, spell):
    """``(effetto, scelta del tipo di danno inflitto)`` dell'incantesimo nell'edizione di chi lancia, o ``None``."""
    found = spell_effect(character_edition(char), spell.srd_index, spell.name)
    choice = next((c for c in found[1].choices if c.key == "damage_type" and c.inflicts), None) if found else None
    return (found[0], choice) if choice else None


def resists_chosen_type(char: Character, spell) -> bool:
    """Il tipo scelto al lancio è un tipo a cui si resiste (Protezione dall'Energia), non un danno inflitto."""
    found = spell_effect(character_edition(char), spell.srd_index, spell.name)
    return bool(found) and any(c.key == "damage_type" and not c.inflicts for c in found[1].choices)


def cast_damage_type(char: Character, spell, choices: dict[str, str] | None) -> str | None:
    """Il tipo di danno inflitto scelto in un lancio (non quello a cui si resiste): per le opzioni del lancio."""
    return canonical_damage_type((choices or {}).get("damage_type")) if _damage_choice(char, spell) else None


def chosen_damage_type(char: Character, spell, requested: str | None) -> str | None:
    """Il tipo di danno scelto al lancio, per il tiro di danno: quello dell'ultimo lancio di questo incantesimo o, per uno con durata,
    quello dell'orologio. 422 ``invalid_choice`` se manca o se la richiesta ne indica un altro. ``None``: l'incantesimo non offre la scelta."""
    found = _damage_choice(char, spell)
    if found is None:
        if requested is not None:
            raise _invalid("invalid_choice")
        return None
    effect = found[0]
    stored = ((char.settings or {}).get(SPELL_CAST_TYPE) or {}).get(effect.key)
    if stored is None:
        clock = next((s for s in char.active_states or [] if s.get("key") == f"{SPELL_CLOCK_PREFIX}{effect.key}"), None)
        stored = (((clock or {}).get("data") or {}).get("state_data") or {}).get("choices", {}).get("damage_type")
    if stored is None or (requested is not None and requested != stored):
        raise _invalid("invalid_choice")
    return stored


def cast_upcast_type(char: Character, spell) -> str | None:
    """Il tipo scelto al lancio per i dadi in più dello slot più alto (Colpo Infuocato 2014, Fame di Hadar 2024), o ``None``."""
    found = spell_effect(character_edition(char), spell.srd_index, spell.name)
    return ((char.settings or {}).get(SPELL_CAST_TYPE) or {}).get(found[0].key + UPCAST_SUFFIX) if found else None


def _remember_cast_type(caster: Character, effect_key: str | None, choice_type: str | None) -> None:
    """Il tipo scelto in un lancio, per incantesimo: scrive solo la voce di questo incantesimo (un lancio senza scelta la toglie,
    gli altri non la toccano). Resta piccolo: ha solo gli incantesimi del catalogo con scelta del tipo."""
    if not effect_key:
        return
    types = dict((caster.settings or {}).get(SPELL_CAST_TYPE) or {})
    if choice_type:
        types[effect_key] = choice_type
    elif not types.pop(effect_key, None):
        return
    caster.settings = {**(caster.settings or {}), SPELL_CAST_TYPE: types}


def _spend_hit_dice(session: AsyncSession, caster: Character, spell, count: int) -> dict:
    """Vigore Arcano: spende ``count`` Dadi Vita (prima quelli più grandi) e cura il totale più il modificatore da incantatore."""
    rolls: list[tuple[int, int]] = []
    for cls in sorted(caster.classes, key=lambda c: -(c.hit_die or 8)):  # shortcut: il giocatore non sceglie la classe dei dadi in multiclasse
        take = min(count - len(rolls), max(0, cls.level - (cls.hit_dice_used or 0)))
        rolls += [(cls.hit_die or 8, random.randint(1, cls.hit_die or 8)) for _ in range(take)]
        cls.hit_dice_used = (cls.hit_dice_used or 0) + take
    stats = spell_stats(caster, spell) if hasattr(spell, "class_id") else best_caster(caster)
    mod = effective_ability_mod(caster, stats.ability) if stats else 0
    amount = max(0, sum(v for _, v in rolls) + mod)
    record_dice(caster, [(f"d{s}", v) for s, v in rolls])
    shown = f"{[v for _, v in rolls]} {mod:+d} = {amount}"
    add_history(session, caster.id, "hit_dice", f"{spell.name}: {len(rolls)} Dadi Vita {shown}")
    return {"heal": lambda _d: amount, "text": {"it": f"Dadi Vita spesi: {shown} PF.", "en": f"Hit Point Dice spent: {shown} HP."}}


def end_unarmored_spells(char: Character) -> None:
    """Chi indossa un'armatura perde Armatura Magica: l'incantesimo termina (il flush chiude anche l'orologio di chi l'ha lanciato)."""
    while any(s.get("key") == "spell:mage_armor" for s in char.active_states or []):  # uno stato per lanciatore
        _spend_state_token(char, "spell:mage_armor")


async def _drop_state(session: AsyncSession, target: Character, key: str, caster_id: int) -> None:
    states = target.active_states or []
    kept = [s for s in states if not (s.get("key") == key and (s.get("data") or {}).get("caster_id") == caster_id)]
    if len(kept) != len(states):
        target.active_states = kept
        settle_closed(target, [s for s in states if s not in kept])  # la condizione imposta (Invisibile) cade con lo stato
        cap_hp_to_max(target, [s for s in states if s not in kept], await get_passive_modifiers(session, target, "character.hit_points_max"))


async def _cap_hp(session: AsyncSession, char: Character, changed: list[dict]) -> None:
    """Riporta i PF correnti al massimo effettivo se tra gli stati ``changed`` c'è un effetto che ne alza il massimo (Aiuto)."""
    if missing := {"classes", "items", "ability_scores"} & inspect(char).unloaded:
        await session.refresh(char, attribute_names=list(missing))
    cap_hp_to_max(char, changed, await get_passive_modifiers(session, char, "character.hit_points_max"))


def drop_clock_target(caster: Character, key: str, target_id: int) -> None:
    """Il bersaglio ha perso lo stato ``key``: l'orologio di chi lancia lo toglie e, se era l'ultimo, si chiude con la
    concentrazione (D-032, anche su sé stessi): non resta nulla da mantenere."""
    clock = SPELL_CLOCK_PREFIX + key[len(SPELL_STATE_PREFIX):]
    settings = dict(caster.settings or {})
    given = dict(settings.get(SPELL_GIVEN) or {})
    left = [t for t in given.get(clock, []) if t != target_id]
    if left:
        caster.settings = {**settings, SPELL_GIVEN: {**given, clock: left}}
        return
    caster.settings = {**settings, SPELL_GIVEN: {k: v for k, v in given.items() if k != clock}}
    closing = [s for s in caster.active_states or [] if s.get("key") == clock]
    if not closing:
        return
    caster.active_states = [s for s in caster.active_states if s.get("key") != clock]
    settle_closed(caster, closing)
    if any("concentration_end" in (s.get("ends_on") or ()) for s in closing) \
            and not any("concentration_end" in (s.get("ends_on") or ()) for s in caster.active_states):
        end_concentration(caster)


async def end_by_target(session: AsyncSession, char: Character, closed: list[dict]) -> None:
    """``char`` ha chiuso a mano gli stati ``closed``: i PF non superano il nuovo massimo e gli orologi dei lanciatori
    (``spell_cast:*``) perdono questo bersaglio, e si chiudono se non ne restano altri."""
    for state in closed:
        data, key = state.get("data") or {}, str(state.get("key", ""))
        caster = None if data.get("caster_id") is None else char if data["caster_id"] == char.id else await session.get(Character, data["caster_id"])
        if caster is not None and key.startswith(SPELL_STATE_PREFIX):
            drop_clock_target(caster, key, char.id)
    await _cap_hp(session, char, closed)


def _stateful(variant: SpellVariant, data: dict) -> bool:
    return bool(variant.modifiers(data) or variant.options or variant.track or variant.condition
                or variant.turn_heal or variant.turn_temp_hp)


async def _give_hp(session: AsyncSession, target: Character, variant: SpellVariant, data: dict, state_key: str | None = None) -> None:
    """I PF dell'incantesimo al bersaglio: i temporanei (il maggiore vince) e la cura, dopo che lo stato ha alzato il massimo."""
    if variant.temp_hp and (amount := variant.temp_hp(data)) > 0:
        if grant_temp_hp(session, target, amount)["applied"] and variant.temp_hp_ends and state_key:
            note_spell_temp_hp(target, state_key, amount, data.get("caster_id"))  # a fine incantesimo svaniscono solo se sono ancora questi
    if variant.heal and (amount := variant.heal(data)) > 0:
        if missing := {"classes", "items", "ability_scores"} & inspect(target).unloaded:  # un alleato arriva senza le relazioni dei massimi
            await session.refresh(target, attribute_names=list(missing))
        await apply_heal(session, target, amount)
    if variant.stabilize and target.current_hit_points == 0 and not target.is_dead:  # 2014 p.197: i conteggi tornano a zero
        target.death_saves = {"successes": 0, "failures": 0, "stable": True}
        add_history(session, target.id, "death_save", "Stabilizzato")


def spell_state_spec(key: str, data: dict, target: Character | None = None) -> StateSpec:
    """Lo stato ``spell:*`` di un bersaglio con ciò che la variante dell'edizione impone (condizione, immunità, fini)."""
    effect = SPELL_EFFECTS.get(data.get("spell_key"))
    variant = effect and effect.variants.get(data.get("edition") or character_edition(target))
    extra = {"condition": variant.condition, "also_conditions": variant.also_conditions, "immune_conditions": variant.immune_conditions, "ends_on": variant.ends_on} if variant else {}
    return StateSpec(key, data=dict(data), **{"ends_on": ("manual",), **extra})


def with_spell_hints(states: list[dict] | None) -> list[dict] | None:
    """Gli stati ``spell:*`` con le opzioni che danno al bersaglio (Benedizione: «somma 1d4 al tiro»), da leggere sulla scheda (U23)."""
    out = []
    for s in states or []:
        d = s.get("data") or {}
        effect = SPELL_EFFECTS.get(d.get("spell_key")) if str(s.get("key", "")).startswith(SPELL_STATE_PREFIX) else None
        variant = effect and effect.variants.get(d.get("edition") or "2014")
        hints = [o.label for o in variant.options if o.label] if variant else []
        out.append({**s, "hints": hints} if hints else s)
    return out if states is not None else None


async def apply_spell_effects(session: AsyncSession, caster: Character, spell, slot_level: int,
                              targets: list[int] | None, choices: dict[str, str] | None, options: Collection[str] = (),
                              no_concentration: bool = False, lasts: dict | None = None) -> SpellEffectsRead | None:
    """Dopo la spesa: uno stato per bersaglio e l'orologio su chi lancia. Fuori serata (o per un effetto solo descrittivo)
    nessuno stato e un testo per il GM. ``options``: le opzioni di lancio scelte (Esteso raddoppia la durata, Raddoppiato un bersaglio in più);
    ``no_concentration``: lanciato senza concentrazione (Schiavo), lo stato non è legato a quella del lanciatore;
    ``lasts``: la durata propria del lancio (``rounds``, ``ends_on``) al posto di quella dell'incantesimo (Benedizione del Dio della Guerra)."""
    resolved = await _resolve(session, caster, spell, slot_level, targets, choices, options)
    if resolved is None:
        _remember_cast_type(caster, None, None)
        return None
    effect, variant, chars, chosen, outside = resolved
    own = {k: chosen.pop(k) for k in [k for k in chosen if "@" in k]}  # le scelte dei singoli bersagli (Potenziamento Caratteristica 2024)
    if variant.hit_dice_heal:
        variant = replace(variant, **_spend_hit_dice(session, caster, spell, int(chosen["hit_dice"])))
    inflicts = any(c.key == "damage_type" and c.inflicts for c in variant.choices)
    _remember_cast_type(caster, effect.key, chosen.get("damage_type") if inflicts else None)
    _remember_cast_type(caster, effect.key + UPCAST_SUFFIX, chosen.get("upcast_type"))
    if hasattr(spell, "class_id") and healing_spec(spell.srd_index, character_edition(caster)) is not None:
        variant = replace(variant, heal=None)  # la cura la tira la «Cura» dell'incantesimo (Rigenerazione); un oggetto non ce l'ha
    concentration = variant.concentration and not no_concentration
    rounds = variant.duration(slot_level) if lasts is None else lasts.get("rounds")
    if EXTENDED_KEY in options and rounds is not None:
        rounds = min(rounds * 2, MAX_DURATION_ROUNDS)  # Esteso: l'orologio dell'effetto raddoppia come la concentrazione
    data = {"spell_key": effect.key, "slot_level": slot_level, "choices": chosen, "caster_id": caster.id,
            "caster_name": caster.name, "edition": character_edition(caster),
            "duration": {"rounds": rounds, "concentration": concentration, "until_rest": bool(variant.until_rest)},
            "targets": len(chars)}
    if variant.turn_temp_hp:  # Eroismo: il modificatore da incantatore di chi lancia, fissato ora
        stats = spell_stats(caster, spell) if hasattr(spell, "class_id") else best_caster(caster)  # l'oggetto concede un incantesimo senza classe
        data["cast_mod"] = effective_ability_mod(caster, stats.ability) if stats else 0
    if variant.weapon_choice and chars and chosen.get("item_id") and (weapon := await session.get(Item, int(chosen["item_id"]))):
        data["weapon_name"] = weapon.name  # lo stato dice quale arma è incantata
    if variant.weapon_ability or variant.natural_weapon:  # Randello Incantato: la caratteristica da incantatore di chi lancia, fissata ora
        stats = spell_stats(caster, spell) if hasattr(spell, "class_id") else best_caster(caster)
        if stats:
            data["ability"] = stats.ability
    if variant.on_close:  # Velocità: la letargia che il bersaglio avrà alla fine
        data["on_close"] = variant.on_close(data)
    if variant.needs_dc:  # la CD dei TS delle punizioni, fissata ora
        stats = spell_stats(caster, spell) if hasattr(spell, "class_id") else best_caster(caster)
        data["save_dc"] = stats.save_dc if stats else 8 + caster.proficiency_bonus
    if variant.choices and not variant.text and not (_stateful(variant, data) or variant.temp_hp or variant.heal or variant.stabilize):
        return SpellEffectsRead(applied=[])  # solo una scelta (il tipo di danno): viaggia con il tiro di danno, nulla da dire al GM
    if not chars or not (_stateful(variant, data) or variant.temp_hp or variant.heal or variant.stabilize):  # nessun personaggio: l'effetto lo applica il GM
        ended = [s for s in caster.active_states or [] if s.get("key") == f"{SPELL_CLOCK_PREFIX}{effect.key}"] if variant.ends_on_recast else []
        if ended:  # rilanciato su un PNG: i bersagli di prima lo perdono lo stesso
            caster.active_states = [s for s in caster.active_states if s not in ended]
            settle_closed(caster, ended)
        return SpellEffectsRead(applied=[], text=variant.text or (_OUTSIDE_TEXT if outside else _NO_SHEET_TEXT))
    if not _stateful(variant, data):  # istantaneo: solo PF, nessuno stato né orologio
        for target in chars:
            await _give_hp(session, target, variant, {**data, **(variant.per_target(data) if variant.per_target else {})})
        return SpellEffectsRead(applied=[{"id": c.id, "name": c.name} for c in chars], text=variant.text or (_OUTSIDE_TEXT if outside else None))
    key, clock = f"{SPELL_STATE_PREFIX}{effect.key}", f"{SPELL_CLOCK_PREFIX}{effect.key}"
    settings = dict(caster.settings or {})
    given = dict(settings.get(SPELL_GIVEN) or {})
    older = set(given.get(clock, [])) - {c.id for c in chars}
    replaces = concentration or variant.ends_on_recast or lasts is not None  # lanciato di nuovo su altri: i vecchi bersagli lo perdono (altrimenti restano); con la durata propria del lancio termina se lo si rilancia
    for old in older if replaces else ():
        previous = caster if old == caster.id else await session.get(Character, old)
        if previous is not None:
            await _drop_state(session, previous, key, caster.id)
    aura = effect.target.kind == "aura"  # l'aura è viva: solo l'orologio del lanciatore, nessuno stato sui bersagli
    applied = []
    rolled: dict[str, dict] = {}  # i dati tirati per ogni bersaglio: l'orologio li tiene, un annullo li ridà (Banchetto degli Eroi)
    if not replaces and older:  # i vecchi bersagli restano: ognuno tiene i dati e lo slot del proprio lancio, non quelli del nuovo
        before = next(((s.get("data") or {}).get("state_data") or {} for s in caster.active_states or [] if s.get("key") == clock), {})
        for old in older:
            rolled[str(old)] = {"slot_level": before.get("slot_level", slot_level), **(before.get("per_target") or {}).get(str(old), {})}
    for target in [] if aura else chars:
        extra = variant.per_target(data) if variant.per_target else {}
        if mine := {k.partition("@")[0]: v for k, v in own.items() if k.partition("@")[2] == str(target.id)}:
            extra = {**extra, "choices": {**chosen, **mine}}  # l'orologio la tiene come i dati tirati: un annullo la ridà
        if extra:
            rolled[str(target.id)] = extra
        mine = {**data, **extra}
        begin_spell_state(target, spell_state_spec(key, mine, target), key, spell.name)
        forget_spell_temp_drop(target, key)  # la voce del lancio precedente non vale per l'annullo di questo
        if variant.on_apply:
            variant.on_apply(target, mine)
        await _give_hp(session, target, variant, mine, key)
        await _cap_hp(session, target, [{"key": key, "data": mine}])  # un nuovo stato più debole può abbassare il massimo effettivo
        applied.append({"id": target.id, "name": target.name})
    if rolled:
        data["per_target"] = rolled
    ends = [*(["concentration_end"] if concentration else []), *([f"rest_{variant.until_rest}"] if variant.until_rest else []), *variant.clock_ends_on,
            *((lasts or {}).get("ends_on") or ())]
    counted = {"skip_new_turns": 1} if "turn_end_counted" in ends else {}  # fino alla fine del turno seguente (Interdizione alle Lame 2014)
    begin_state(caster, StateSpec(clock, rounds=rounds, ends_on=tuple(ends) or ("manual",), data={"spell_key": effect.key, "state_data": data, **counted}),
                clock, spell.name)
    settings = dict(caster.settings or {})  # riletto: la chiusura del lancio precedente può averlo cambiato
    regranted = {(a["id"], key) for a in applied}
    pending = [e for e in settings.get(SPELL_RELEASE) or [] if (e["id"], e["key"]) not in regranted]  # chiuso e riaperto nella stessa richiesta
    settings[SPELL_GIVEN] = {**(settings.get(SPELL_GIVEN) or {}), clock: [*([] if replaces else sorted(older)), *(a["id"] for a in applied)]}  # per l'aura: vuoto
    if pending:
        settings[SPELL_RELEASE] = pending
    else:
        settings.pop(SPELL_RELEASE, None)
    caster.settings = settings
    text = {k: f"{variant.text[k]} {_AURA_TEXT[k]}" for k in _AURA_TEXT} if aura and variant.text else _AURA_TEXT if aura else variant.text  # l'aura non è «su <lanciatore>»
    return SpellEffectsRead(applied=applied, text=text or (_OUTSIDE_TEXT if outside else None))


async def regrant_spells(session: AsyncSession, caster: Character, before_given: dict | None) -> None:
    """Un annullo ha riaperto l'orologio ``spell_cast:*`` che la chiusura aveva spento: i bersagli riavuti ritrovano lo stato
    (ricostruito dai dati dell'orologio) e ``SPELL_GIVEN`` torna. Un bersaglio cancellato o con lo stato di un altro lanciatore si salta."""
    settings = dict(caster.settings or {})
    given = dict(settings.get(SPELL_GIVEN) or {})
    for clock, ids in (before_given or {}).items():
        state = next((s for s in caster.active_states or [] if s.get("key") == clock), None)
        if clock in given or state is None or not (state.get("data") or {}).get("state_data"):
            continue
        key = SPELL_STATE_PREFIX + state["data"]["spell_key"]
        back = []
        for tid in ids:
            target = caster if tid == caster.id else await session.get(Character, tid)
            held = next((s for s in (target.active_states or []) if s.get("key") == key and (s.get("data") or {}).get("caster_id") == caster.id),
                        None) if target is not None else None  # lo stato di un altro lanciatore non è questo
            if target is None:
                continue
            if held is None:
                saved = state["data"]["state_data"]
                begin_spell_state(target, spell_state_spec(key, {**saved, **(saved.get("per_target") or {}).get(str(tid), {})}, target), key, state.get("name"))
                if offer := state["data"]["state_data"].get("on_close"):  # lo stato che la chiusura aveva lasciato (la letargia) non ha più motivo di esserci
                    await _drop_state(session, target, offer["key"], caster.id)
                lost = (target.settings or {}).get(SPELL_TEMP_DROPPED, {}).get(key)  # i PF temporanei che la chiusura le aveva tolto
                if lost and not lost.get("log_only") and lost["caster_id"] == caster.id and not target.temp_hp:
                    target.temp_hp = lost["amount"]
                    note_spell_temp_hp(target, key, lost["amount"], caster.id)
                forget_spell_temp_drop(target, key, restored=True)
            back.append(tid)
        given[clock] = back
    caster.settings = {**settings, SPELL_GIVEN: given} if given else settings


def item_spell(spell: dict) -> SimpleNamespace:
    """L'incantesimo concesso da un oggetto (un dict dei metadati) con la forma che il servizio si aspetta."""
    return SimpleNamespace(name=spell.get("name"), srd_index=spell.get("srd_index"), level=int(spell.get("level") or 1),
                           duration=spell.get("duration"))
