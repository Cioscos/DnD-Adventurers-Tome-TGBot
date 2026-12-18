"""Costruzione del blocco ``CharacterFull.spellcasting``.

Funzione sincrona e senza query: richiede ``char.classes``,
``char.ability_scores`` e ``char.spells`` già caricati — vero per ogni chiamante
di ``build_character_response`` (le stesse relazioni sono serializzate da
``CharacterFull.model_validate``). Le regole sono in ``core.rules.spellcasting``.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Iterable

from api.schemas.character import ClassSpellLimits, SpellCasterStats, SpellcastingInfo
from api.schemas.spell import SpellRead
from api.services.spell_effects import UPCAST_SUFFIX
from core.data.spell_slots import caster_kind
from core.data.spellcasting import has_wizard
from core.db.models import Character, Spell
from core.game.stats import effective_ability_mod
from core.rules.condition_removal import spell_removal, view as removal_view
from core.rules.catalog.spells import hurled_lit, spell_effect
from core.rules.catalog.y2014.warlock_invocations import attack_rays
from core.rules.catalog.y2024.warlock_subclasses import psychic_silent
from core.rules.edition import character_edition, class_key
from core.rules.level_choices import CLASS_CANTRIPS, FREE_KNOWN_KEY, active_choice_specs
from core.rules.modifiers import modifiers_for
from core.rules.spell_healing import healing_dice, healing_fixed, healing_spec
from core.rules.pact_casts import pact_cast
from core.rules.spellbook import wizard_row
from core.rules.states import SPELL_CAST_TYPE
from core.rules.spellcasting import (
    FIXED_SAVE_DC, at_will, bonus_cast, caster_stats, champion_bonus_cast, can_ritual, casting_kind, granted_ritual, ki_cast_info, known_limits, normalize_school, prepared_limit,
    no_verbal, prepares, school_limit, spell_range_override, spell_stats,
)


def effect_view(char: Character, srd_index: str | None, name: str | None, level: int) -> dict | None:
    """L'effetto del catalogo per l'edizione di chi lancia (forma di ``SpellRead.effect``); ``None`` se non c'è."""
    edition = character_edition(char)
    if (found := spell_effect(edition, srd_index, name)) is None:
        return None
    fx, variant = found
    return {"target_kind": fx.target.kind,
            "max_targets_by_slot": {lvl: fx.max_targets(edition, lvl) for lvl in range(max(level, 1), 10)},
            # il tipo dei dadi in più scelto all'ultimo lancio: il client lo usa per contare i dadi 3D (decisione 42)
            "cast_upcast_type": ((char.settings or {}).get(SPELL_CAST_TYPE) or {}).get(fx.key + UPCAST_SUFFIX),
            # il danno arriva dall'opzione all'attacco (punizione al colpo, dadi in più prima del tiro: Manto del Crociato, Favore Divino):
            # il lancio non tira i dadi dell'incantesimo
            "hit_damage": any(o.phase == "after_hit" or (o.phase == "before" and "attack" in o.rolls and o.extra_dice)
                              for o in (*variant.options, *variant.on_hit)),
            "weapon_choice": variant.weapon_choice, "weapon_kinds": list(variant.weapon_kinds),
            **({"lit": lit} if (lit := hurled_lit(char, srd_index, name)) is not None else {}),  # attacca solo da acceso (Produrre Fiamma 2024, Lama Infuocata)
            "not_self": variant.not_self,  # chi lancia non è fra i bersagli (Vincolo di Interdizione)
            "choices": [{"key": c.key, "label": c.label, "options": c.options(edition), "when": list(c.when) if c.when else None,
                         **({"per_target": True} if c.per_target else {}),  # ogni bersaglio la sua (Potenziamento Caratteristica 2024)
                         **({"options_by_slot": {lvl: c.by_slot(lvl) for lvl in range(max(level, 1), 10)}} if c.by_slot else {})}
                        for c in variant.choices]}


def healing_preview(char: Character, spell: SpellRead, stats) -> dict[int, str] | None:
    """La formula della cura per ogni slot, con gli stessi addendi di ``roll_spell_healing`` (Discepolo della Vita compreso)."""
    if not spell.is_healing or (spec := healing_spec(spell.srd_index, character_edition(char))) is None or spec.full:
        return None
    mod = effective_ability_mod(char, stats.ability) if spec.add_mod and stats else 0
    out: dict[int, str] = {}
    for lvl in range(max(spell.level, 1), 10):
        count, sides = healing_dice(spec, spell.level, lvl)
        applied = modifiers_for(char, "spell_healing", spell=spell, casting_level=lvl)
        bonus = healing_fixed(spec, spell.level, lvl) + mod + applied.flat
        if count and applied.maximize_healing:  # Guarigione Suprema: i dadi valgono il massimo
            count, bonus = 0, bonus + count * sides
        out[lvl] = f"{count}d{sides}{bonus:+d}" if count and bonus else f"{count}d{sides}" if count else str(max(0, bonus))
    return out


def fill_spell_stats(char: Character, spells: Iterable[SpellRead]) -> None:
    for spell in spells:
        stats = spell_stats(char, spell)
        if stats:
            spell.save_dc, spell.attack_bonus = stats.save_dc, stats.attack_bonus
        spell.at_will = at_will(char, spell)
        spell.effective_casting_time = spell.casting_time
        if casting_kind(spell) == "action" and (bonus_cast(char, spell) or champion_bonus_cast(char, spell)):  # Rompi-Incantesimi, Campione degli Antichi: l'elenco lo dice
            spell.effective_casting_time = "1 bonus action" if "action" in (spell.casting_time or "").lower() else "1 azione bonus"
        spell.effective_range_area, spell.effective_components = spell.range_area, spell.components
        spell.has_book = spell.level >= 1 and wizard_row(char, spell) is not None
        if (shown := spell_range_override(char, spell)) is not None:
            spell.effective_range_area = shown
        if spell.components and no_verbal(char, spell):  # Illusioni Migliorate
            spell.effective_components = ", ".join(c for c in (x.strip() for x in spell.components.split(",")) if c.upper() != "V")
        if spell.components and psychic_silent(char, spell):  # Incantesimi Psichici: né V né S
            spell.effective_components = ", ".join(c for c in (x.strip() for x in spell.components.split(",")) if c.upper() not in ("V", "S"))
        pact = pact_cast(char, spell)
        if pact is not None:
            spell.pact_cast = {"kind": pact.kind, "feature_key": pact.feature_key, "pact_only": pact.pact_only,
                               "uses_left": pact.uses_left, **({"also_slot": True} if pact.also_slot else {}), **({"level": pact.level} if pact.level else {})}
        if (rm := spell_removal(character_edition(char), spell.srd_index, spell.name)) is not None:
            spell.removal = removal_view(rm)
        spell.effect = effect_view(char, spell.srd_index, spell.name, spell.level)
        if spell.effect and spell.effect.get("lit"):  # acceso: l'uso è scagliarlo, con l'azione
            spell.effective_casting_time = "1 action" if "action" in (spell.casting_time or "").lower() else "1 azione"
        spell.healing_preview = healing_preview(char, spell, stats)
        spell.rays = rays if (rays := attack_rays(char, spell)) > 1 else None
        ki = ki_cast_info(char, spell)
        if ki is not None:
            spell.ki_cast = {"cost": ki.cost, "max_extra": ki.max_extra, "ki_left": ki.ki_left, "feature_key": ki.feature_key,
                             **({"self_only": True} if ki.self_only else {})}
            if not stats:  # chi lancia solo col ki ha la CD del ki, non quella di un incantatore
                spell.save_dc, spell.attack_bonus = ki.dc, char.proficiency_bonus + effective_ability_mod(char, "wisdom")
        if spell.srd_index in FIXED_SAVE_DC:
            spell.save_dc = FIXED_SAVE_DC[spell.srd_index]


def _class_limits(char: Character, manual_cap: bool) -> list[ClassSpellLimits]:
    edition = character_edition(char)
    casters = [c for c in char.classes if class_key(c) and caster_kind(c, edition)]
    out: list[ClassSpellLimits] = []
    free = set((char.settings or {}).get(FREE_KNOWN_KEY) or [])  # Segreti Magici Aggiuntivi: fuori dai conosciuti
    for cls in casters:
        key = class_key(cls)
        limits = known_limits(edition, key, cls.level)
        # Non assegnati: appartengono all'unica classe che lancia incantesimi, altrimenti solo al totale.
        mine = [s for s in char.spells if not s.always_prepared and s.id not in free
                and (s.class_id == cls.id or (s.class_id is None and len(casters) == 1))]
        leveled = [s for s in mine if s.level >= 1]
        # Segreti Magici 2014: un trucchetto scelto conta fra gli incantesimi conosciuti, non fra i trucchetti
        picked = {k for ch in active_choice_specs(char, cls) if ch.spell_pick == "known" and ch.group != CLASS_CANTRIPS
                  for k in (cls.options or {}).get(ch.group, [])}
        known = [s for s in mine if s.level >= 1 or (s.srd_index or s.name) in picked]
        cap = prepared_limit(edition, key, cls.level, char)
        school = school_limit(edition, cls)
        # senza scuola salvata non si sa: non conta come fuori scuola
        outside = sum(1 for s in leveled if school and (found := normalize_school(s.school)) and found not in school.names)
        out.append(ClassSpellLimits(
            school_names=list(school.names) if school else None, school_free_limit=school.free if school else None,
            school_outside_count=outside,
            class_id=cls.id, class_name=cls.class_name,
            cantrips_count=len(mine) - len(known), cantrips_limit=limits.cantrips or None,
            known_count=len(known), known_limit=limits.spells,
            prepared_count=sum(1 for s in leveled if s.is_prepared),
            prepared_limit=cap if cap and not manual_cap else None,
        ))
    return out


def prepared_class_room(char: Character, class_id: int) -> tuple[int, int] | None:
    """(preparati, limite) di una classe; ``None`` se il limite per classe non vale (classe assente, tetto a mano)."""
    manual = (char.settings or {}).get("prepared_cap_mode") == "manual"
    row = next((x for x in _class_limits(char, manual) if x.class_id == class_id), None)
    if row is None or row.prepared_limit is None:
        return None
    count = sum(1 for s in char.spells if s.class_id == class_id and s.level >= 1 and s.is_prepared and not s.always_prepared)
    return count, row.prepared_limit


def build_spellcasting_info(char: Character) -> SpellcastingInfo:
    classes = char.classes
    settings = char.settings or {}
    edition = character_edition(char)
    preparing_rows = [c for c in classes if prepares(edition, c, char)]
    preparing = bool(preparing_rows)
    cap_mode = settings.get("prepared_cap_mode") or "auto"

    cap: int | None = None
    if preparing:
        if cap_mode == "manual":
            cap = max(0, int(settings.get("prepared_cap_value") or 0))
        else:
            cap = sum(prepared_limit(edition, class_key(c), c.level, char) for c in preparing_rows)

    count = sum(1 for s in char.spells if counts_as_prepared(s))

    return SpellcastingInfo(
        has_preparing_class=preparing,
        prepared_cap=cap,
        prepared_count=count,
        cap_mode=cap_mode if preparing else "auto",
        has_ritual_caster=can_ritual(char),
        ritual_only_spell_ids=[sp.id for sp in char.spells if granted_ritual(char, sp)],
        has_wizard=has_wizard(classes),
        casters=[SpellCasterStats(**asdict(c)) for c in caster_stats(char)],
        limits=_class_limits(char, cap_mode == "manual"),
    )


def counts_as_prepared(spell: Spell) -> bool:
    return spell.level >= 1 and bool(spell.is_prepared) and not spell.always_prepared
