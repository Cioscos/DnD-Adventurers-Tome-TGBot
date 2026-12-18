"""Canonical CharacterFull response builder.

Populates the homebrew passive-modifier breakdown fields (ac_breakdown,
hp_max_homebrew_modifier, speed_homebrew_modifier, skills_homebrew_modifiers,
saves_homebrew_modifiers) by calling get_passive_modifiers for each relevant
target_path. Replaces bare CharacterFull.model_validate(char) usages across
the routers.
"""
from __future__ import annotations

from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.container import CoinLocationRead, ContainerStatsRead
from api.schemas.character import AcBreakdown, ActiveForm, CharacterFull, ComputedStats
from api.services.choices import _casts_spells, choice_source, is_resolvable, option_catalog, pick_count, spell_pick_info
from api.services.condition_effects import character_effect_payload
from api.services.wild_shape import form_armor_class, form_own_hp, get_active_form
from api.services.homebrew.passive import get_passive_modifiers, load_snapshot, passive_modifier
from api.services.item_charges import attunement_limit, has_use_magic_device
from api.services.session_allies import attach_spell_auras
from api.services.spellcasting import build_spellcasting_info, effect_view, fill_spell_stats
from api.services.spell_effects import with_spell_hints
from core.data.skills import SKILL_ABILITY_MAP
from core.db.models import ABILITY_NAMES, Character
from core.game.actions import attacks_per_action
from core.game.containers import COINS, carried_weight, coin_locations, container_coins, container_stats, encumbrance_level
from core.game.item_bonuses import item_bonus_total
from core.game.skills import PASSIVE_SKILLS, has_jack_of_all_trades, save_roll_part, skill_roll_part
from core.rules.condition_removal import view as removal_view
from core.rules.catalog import active_features, cached_features
from core.rules.catalog.feats import feat_status
from core.rules.edition import character_edition
from core.rules.types import RuleContext
from core.rules.uses import pool_key
from core.rules.modifiers import (
    ac_delta, effective_hp_max, effective_speed, is_incapacitated, modifiers_for, passive_adjustment, surprise_exit_features, surprised_turn,
)
from core.game.stats import effective_ability_mod, migrate_character_ac, sync_base_ac, unarmored_formula
from api.routers._helpers import initiative_bonus, unarmed_attack_profile, weapon_attack_profile
from core.game.item_bonuses import attack_bonus_total, weapon_magic_bonus
from core.rules.proficiencies import is_weapon_proficient
from core.rules.weapons import martial_arts_level


_READ_ONLY_ATTRS = ("base_armor_class", "base_armor_class_override", "settings")


async def build_character_response(
    session: AsyncSession, char: Character, *, persist: bool = True,
) -> CharacterFull:
    """Build a CharacterFull response with homebrew breakdown populated.

    ``persist=False`` (i GET): i valori ricalcolati (CA, migrazione della CA) vanno nella risposta ma non nel database;
    li salvano le scritture che li cambiano."""
    if persist:
        with cached_features():
            return await _build(session, char, persist=True)
    saved = {a: getattr(char, a) for a in _READ_ONLY_ATTRS}
    try:
        with session.no_autoflush, cached_features():  # senza flush il ricalcolo non diventa un UPDATE
            return await _build(session, char, persist=False)
    finally:
        for attr, value in saved.items():
            set_committed_value(char, attr, value)


async def _build(session: AsyncSession, char: Character, *, persist: bool) -> CharacterFull:
    # Copre ogni percorso che cambia caratteristiche o oggetti senza passare da `apply_equip_ac`.
    migrate_character_ac(char)
    sync_base_ac(char)
    await attach_spell_auras(session, char)  # le aure vive dei compagni (risorse, abilità e resistenze della scheda)

    # Flush any pending mutations on `char` BEFORE serializing. CharacterFull.model_validate
    # reads ORM attributes synchronously; if the session is still dirty, that access can
    # trigger an autoflush from inside pydantic (a sync context) and blow up with
    # "greenlet_spawn has not been called" under async SQLAlchemy. Callers that mutate the
    # character and then call us without a prior awaited flush (e.g. hp.py SET_MAX/SET_CURRENT,
    # death-save and skill/save PATCH endpoints) would otherwise 500. Flushing here within the
    # awaited context keeps serialization side-effect-free. No-op on read-only (clean) sessions.
    if persist:
        await session.flush()

    snap = await load_snapshot(session, char, char.items)  # regole e oggetti letti una volta per i ~27 bonus della risposta
    response = CharacterFull.model_validate(char)
    response.active_states = with_spell_hints(response.active_states)
    response.condition_effects, response.pending_saves = await character_effect_payload(
        session, char.id)
    formula = unarmored_formula(char)
    response.unarmored_formula = list(formula) if formula else None
    response.has_custom_silhouette = bool(getattr(char, "silhouette_path", None))
    response.spellcasting = build_spellcasting_info(char)
    fill_spell_stats(char, response.spells)
    response.attacks_per_action = attacks_per_action(char.classes)
    response.inspiration_extra = bool((char.settings or {}).get("inspiration_extra"))
    response.hiding_dc = ((char.settings or {}).get("hiding") or {}).get("dc")
    form = await get_active_form(session, char.id, repair=persist)
    if form is not None:
        response.active_form = ActiveForm(
            companion_id=form.id, name=form.name, current_hp=form.current_hp,
            max_hp=form.max_hp, temp_hp=form.temp_hp, armor_class=form_armor_class(char, form),
            own_hp=form_own_hp(char))

    hb_ac = await get_passive_modifiers(session, char, "character.ac", snap)
    response.ac_breakdown = AcBreakdown(
        base=char.base_armor_class,
        shield=char.shield_armor_class,
        magic=char.magic_armor,
        homebrew=hb_ac,
        items=item_bonus_total(char.items, "ac"),
        rules=ac_delta(char, response.ac, item_bonus_total(char.items, "ac") + hb_ac),
    )
    response.ac += response.ac_breakdown.rules

    response.hp_max_homebrew_modifier = await get_passive_modifiers(
        session, char, "character.hit_points_max", snap
    )
    response.speed_homebrew_modifier = await get_passive_modifiers(
        session, char, "character.speed", snap
    )

    response.speed_items_modifier = item_bonus_total(char.items, "speed")
    response.initiative_bonus = await initiative_bonus(session, char, snap)
    _apply_encumbrance(char, response)
    _apply_containers(char, response)
    response.pending_choices = [
        {**c, "options": option_catalog(char, c), "pick_count": pick_count(char, c), "resolvable": is_resolvable(char, c),
         **choice_source(char, c), **({"spell_pick": pick} if (pick := spell_pick_info(char, c)) else {})}
        if c.get("kind") == "class_option" else c
        for c in (char.pending_choices or [])]

    usable = {spec.key: (spec.on_use, row) for spec, row in active_features(char) if spec.on_use}
    summaries = {spec.key: spec.summary for spec, _ in active_features(char) if spec.on_use and (spec.on_use.spends or "").endswith(".channel_divinity")}
    edition = character_edition(char)
    pools = {spec.key for spec, _ in active_features(char) if spec.uses is not None and not spec.on_use}
    dc_of = {spec.key: (spec.dc_ability, row) for spec, row in active_features(char) if spec.dc_ability}
    caster_ability_of = {c.class_id: c.ability for c in response.spellcasting.casters}
    rest_choices = {spec.key: list(spec.rest_damage_choice[1]) for spec, _ in active_features(char) if spec.rest_damage_choice}
    rows = {a.id: a for a in char.abilities}
    dice_of: dict[str, str] = {}
    for spec, row in active_features(char):
        option = next((o for o in spec.roll_options if o.extra_dice and o.requires_input is None and not o.for_ally), None)
        if option is not None:
            try:
                dice_of[spec.key] = option.extra_dice(RuleContext(char=char, edition=edition, class_row=row, class_level=row.level), {})
            except Exception:  # dadi che dipendono dal tiro (arma, bersaglio): si vedono solo al momento
                pass
    for ab in response.abilities:
        ab.roll_dice = dice_of.get(ab.feature_key or "")
        on_use, owner = usable.get(ab.feature_key, (None, None))
        ab.is_pool = ab.feature_key in pools
        if (ab.feature_key or "").startswith("feat.") and ab.id in rows:  # attivo, da completare o di un'altra edizione
            ab.feat_status = feat_status(char, rows[ab.id])
        if ab.feature_key in dc_of:
            ability, owner = dc_of[ab.feature_key]
            # CD della classe che lancia con la stessa caratteristica = CD degli incantesimi, oggetti compresi (Ladro di Incantesimi 2014 pag. 80)
            spell_dc = owner in char.classes and caster_ability_of.get(owner.id) == ability
            ab.dc = (8 + char.proficiency_bonus + effective_ability_mod(char, ability)
                     + (item_bonus_total(char.items, "spell_dc") if spell_dc else 0))
        ab.has_on_use = on_use is not None
        if on_use and on_use.available and owner is not None:
            try:
                ab.use_blocked = not on_use.available(RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level))
            except Exception:  # una condizione che non sa rispondere qui non deve rompere la scheda: il server la ricontrolla all'uso
                ab.use_blocked = False
        ab.rest_damage_choices = rest_choices.get(ab.feature_key, [])
        if on_use and on_use.preview and owner is not None:
            ab.use_preview = on_use.preview(RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level))
        # Le opzioni di una riserva (Incanalare Divinità: Arma Consacrata, Scacciare...) dicono cosa fanno accanto al «Usa» (PA5)
        if ab.use_preview is None and ab.feature_key in summaries:
            ab.use_preview = dict(summaries[ab.feature_key])
        ab.gives_to_ally = bool(on_use and on_use.ally_state)
        if on_use and on_use.temp_hp_ally and owner is not None:  # PF temporanei a un PG della serata (Task 46)
            ab.ally_max = on_use.ally_count(RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level)) if on_use.ally_count else 1
            ab.gives_to_ally = ab.ally_max > 0
        ab.ally_modes = list(on_use.ally_modes) if on_use else []
        ab.use_panel = on_use.panel if on_use else None
        # Un uso gratuito nasce solo con lo stato del privilegio già attivo (prolungare l'Ira 2024); gli altri `cost_by` chiedono
        # parametri (il livello dello slot) che qui non ci sono: non sono un uso libero.
        if on_use and on_use.cost_by and owner is not None and any(s.get("feature_key") == ab.feature_key for s in char.active_states or []):
            free_ctx = RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level)
            ab.free_use = on_use.cost_by(free_ctx, {}) == 0 and (on_use.available is None or bool(on_use.available(free_ctx)))
        # Uno slot di turno che dipende dal momento (Arciere): gratuito ora se non ne chiede nessuno, anche con l'azione bonus spesa
        elif on_use and on_use.slot_by and owner is not None:
            free_ctx = RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level)
            ab.free_use = on_use.slot_by(free_ctx, {}) is None and (on_use.available is None or bool(on_use.available(free_ctx)))
        # Un uso che spende un'altra riserva non tocca il contatore della riga (Magia Ammaliante: lo ripristina spendendo Ispirazione)
        elif on_use and on_use.spends and ab.max_uses is not None and owner is not None:
            free_ctx = RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level)
            ab.free_use = on_use.available is None or bool(on_use.available(free_ctx))
        if on_use and on_use.spends and on_use.spends_slot_when is None:  # pagabile anche con uno slot (Fuga Velata): la riserva vuota non lo spegne
            held = pool_key(char, on_use.spends)
            pool = next((a for a in response.abilities if a.feature_key == held), None)
            ab.spends_left = (pool.uses or 0) if pool is not None and pool.max_uses is not None else None
        ab.choose_amount = bool(on_use and on_use.choose_amount)
        ab.max_amount = on_use.max_amount if on_use and on_use.choose_amount else None
        ab.min_amount = on_use.min_amount if on_use and on_use.choose_amount else 1
        if on_use and on_use.removal and not on_use.removal.auto and owner is not None:
            shown = removal_view(on_use.removal, RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level))
            ab.removal = shown if shown["conditions"] or shown["untracked"] else None
        if on_use and (on_use.toggles or on_use.choices or on_use.texts):
            ctx = RuleContext(char=char, edition=edition, class_row=owner, class_level=owner.level)
            ab.use_toggles = [{"key": t.key, "label": dict(t.label)} for t in on_use.toggles if t.available(ctx)]
            ab.use_choices = [{"key": c.key, "label": dict(c.label),
                               "options": [{"key": o, "label": c.option_label_ctx(ctx, o) if c.option_label_ctx else c.option_label(o)}
                                           for o in c.options(ctx)],
                               **({"optional": True} if c.optional else {})}
                              for c in on_use.choices if c.applies is None or c.applies(ctx)]
            ab.use_texts = [{"key": t.key, "label": dict(t.label), "max_len": t.max_len, **({"optional": True} if t.optional else {})}
                            for t in on_use.texts]

    response.jack_of_all_trades = has_jack_of_all_trades(char)
    # Same formula as api.services.skills.skill_bonus / passive_score, reusing the
    # homebrew lookup once per skill instead of re-querying it.
    for slug, ability in SKILL_ABILITY_MAP.items():
        val = await get_passive_modifiers(session, char, f"character.skill.{slug}", snap)
        if val:
            response.skills_homebrew_modifiers[slug] = val
        response.skill_bonuses[slug] = (
            skill_roll_part(char, slug, ability) + val
            + modifiers_for(char, "skill", skill=slug, ability=ability).flat
        )
    for slug in PASSIVE_SKILLS:
        response.passives[slug] = (
            10 + response.skill_bonuses[slug] + await passive_modifier(session, char, slug, snap)
            + passive_adjustment(char, slug)
        )

    for slug in ABILITY_NAMES:
        val = await get_passive_modifiers(session, char, f"character.saving_throw.{slug}", snap)
        if val:
            response.saves_homebrew_modifiers[slug] = val
        item_val = item_bonus_total(char.items, f"save.{slug}")
        if item_val:
            response.saves_items_modifiers[slug] = item_val

    owned = {i.id: i for i in char.items}
    for it in response.items:  # effetti degli incantesimi concessi, anche se il personaggio non li conosce
        granted = (it.item_metadata or {}).get("granted_spells")
        if isinstance(granted, list) and granted:
            it.granted_effects = [effect_view(char, g.get("srd_index"), g.get("name"), int(g.get("level") or 1))
                                  if isinstance(g, dict) else None for g in granted]
    for it in response.items:  # portata in più di un'arma (Radici Percuotenti)
        if it.item_type == "weapon" and it.id in owned:
            it.reach_bonus_ft = modifiers_for(char, "reach", item=owned[it.id]).flat or None
            it.martial_arts = martial_arts_level(char, owned[it.id]) > 0
            it.attack_preview = weapon_attack_preview(char, owned[it.id])
    dex = effective_ability_mod(char, "dexterity")  # mai peggio di 10 + DES, anche con la seconda caratteristica negativa
    response.unarmored_previews = {a: 10 + dex + max(0, effective_ability_mod(char, a)) for a in ("wisdom", "constitution")}
    response.unarmed_damage_dice = unarmed_attack_profile(char)[1]

    rule_damage = modifiers_for(char, None)
    stored = char.damage_modifiers if isinstance(char.damage_modifiers, dict) else {}
    adjust = response.speed_homebrew_modifier + response.speed_items_modifier - response.speed_encumbrance_penalty_ft
    walk = effective_speed(char, char.speed + adjust)
    # Il volo fisso (Volare) cambia come la Velocità: Afferrato, Trattenuto, Indebolimento (2014 pag. 290-292), Passo Lungo (2024 pag. 374)
    fly = effective_speed(char, rule_damage.fly_speed_value + adjust) if rule_damage.fly_speed_value else 0
    if rule_damage.carry_double:
        response.carry_capacity *= 2
    response.computed = ComputedStats(
        speed=walk,
        fly_speed=(max(walk * 2 if rule_damage.fly_speed_double else walk if rule_damage.fly_speed else 0, fly) or None),
        climb_speed=walk if rule_damage.climb_speed else None,
        swim_speed=walk * 2 if rule_damage.swim_speed_double else walk if rule_damage.swim_speed else None,
        hp_max_effective=effective_hp_max(char, response.hp_max_homebrew_modifier),
        resistances=sorted({*(stored.get("resistances") or []), *rule_damage.resistances}),
        immunities=sorted({*(stored.get("immunities") or []), *rule_damage.immunities}),
        vulnerabilities=sorted({*(stored.get("vulnerabilities") or []), *rule_damage.vulnerabilities}),
        incapacitated=is_incapacitated(char),
        surprised=surprised_turn(char),
        surprise_exit_features=surprise_exit_features(char),
        # Più lo scarto della Forma Selvatica (punteggi e competenze della bestia): la scheda somma modificatore,
        # competenza e questo valore, e deve mostrare il bonus con cui il TS viene tirato.
        save_flat={a: modifiers_for(char, "save", ability=a).flat + save_roll_part(char, a) - effective_ability_mod(char, a)
                      - (char.proficiency_bonus if (char.saving_throws or {}).get(a) else 0) for a in ABILITY_NAMES},
        senses=[{"type": k, "range_ft": v} for k, v in sorted(rule_damage.senses.items())],
        long_jump_bonus_ft=rule_damage.jump_bonus_ft,
        attunement_limit=attunement_limit(char),
        casts_spells=_casts_spells(char),
        scroll_casting=has_use_magic_device(char),
    )
    hp_max = response.computed.hp_max_effective
    response.computed.bloodied = (  # 2024 p.27 e p.362: a metà PF o meno, anche a 0; un morto non ha PF (p.365)
        edition == "2024" and not char.is_dead and 0 < hp_max and char.current_hit_points * 2 <= hp_max)
    return response


def _purse(char: Character) -> dict[str, int]:
    cur = char.currency
    return {c: getattr(cur, c) or 0 for c in COINS} if cur is not None else {}


def _apply_containers(char: Character, response: CharacterFull) -> None:
    """Per-container stats on the items, plus coin totals/breakdown across purse and containers."""
    stats = container_stats(char.items)
    for it in response.items:
        s = stats.get(it.id)
        if s is not None:
            it.container_stats = ContainerStatsRead(**vars(s))
    by_id = {i.id: i for i in char.items}
    places = [(None, None, _purse(char))] + [
        (cid, by_id[cid].name, container_coins(by_id[cid])) for cid in coin_locations(char.items)
    ]
    response.coin_totals = {c: sum(p[2].get(c, 0) for p in places) for c in COINS}
    response.coin_breakdown = [
        CoinLocationRead(container_id=cid, name=name, coins={c: coins.get(c, 0) for c in COINS})
        for cid, name, coins in places if any(coins.get(c, 0) for c in COINS)
    ]


def _apply_encumbrance(char: Character, response: CharacterFull) -> None:
    """Total carried weight (+ coins at 50/lb if enabled) and the optional variant level."""
    cfg = char.settings or {}
    # Live sum: the stored column can lag when items were just added/changed in this request.
    response.encumbrance = float(carried_weight(char.items, {}, False))
    total = float(carried_weight(char.items, _purse(char), bool(cfg.get("coin_weight"))))
    response.encumbrance_total = total
    level = encumbrance_level(char)
    if level != "none":
        response.encumbrance_level, response.speed_encumbrance_penalty_ft = level, 20 if level == "heavily" else 10


def weapon_attack_preview(char: Character, item) -> dict[str, int]:
    """Bonus per colpire e al danno come li calcola l'attacco (`api/routers/items.py`), con le scelte predefinite."""
    mod, ability, mode = weapon_attack_profile(char, item)
    magic = weapon_magic_bonus(item)
    pb = char.proficiency_bonus if is_weapon_proficient(char, item) else 0
    ctx = {"ability": ability, "item": item, "attack_mode": mode}
    return {
        "to_hit": (mod + pb + magic + attack_bonus_total(char.items, item, "attack")
                   + modifiers_for(char, "attack", **ctx).flat),
        "damage": (mod + magic + attack_bonus_total(char.items, item, "damage")
                   + modifiers_for(char, "damage", **ctx).flat),
    }
