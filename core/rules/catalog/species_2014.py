"""Tratti meccanici delle razze 2014 nel motore delle regole (Manuale del Giocatore, cap. 2, pag. 17-43).

La razza 2014 nasce dal wizard come righe di testo (``webapp/src/data/srd/races.json``): velocità, sensi, aumenti, competenze e
resistenze fisse le scrive la creazione. Qui stanno i tratti che hanno un effetto sui tiri o un uso: come i tratti 2024
(``species_2024.py``) sono ``FeatureSpec`` letti da ``active_features``, ma la razza è ``Character.settings["race_2014"]``
(l'indice della razza o sottorazza scelta) e non ``species_key``, che resta delle specie 2024. Un personaggio creato prima
non ha la chiave: i suoi tratti restano testo.
"""
from __future__ import annotations

from typing import Any

from core.rules.catalog.feats import D20_TESTS
from core.rules.catalog.species_2024 import _both, _con_mod, _rolled_a_one
from core.rules.catalog.y2014.paladin import _drops_to_zero
from core.rules.types import Cost, FeatureSpec, Modifier, OnUse, RollOptionSpec, RuleContext, Uses

RACE_KEY = "race_2014"  # settings: indice della razza o sottorazza scelta nel wizard (scritto alla creazione dal server)


def trait(race: str, key: str, level: int, page: int, name: tuple[str, str], summary: tuple[str, str], **kw: Any) -> FeatureSpec:
    """``race`` è il segmento della chiave (``half_orc``): la spec è ``species.2014_<race>_<key>``. I nomi sono quelli di races.json."""
    kw.setdefault("passive", kw.get("on_use") is None)
    return FeatureSpec(key=f"species.2014_{race}_{key}", class_key="species", edition="2014", level=level,
                       source_title=f"{name[0]} / {name[1]} (Razze, pag. {page})", name={"it": name[0], "en": name[1]},
                       summary={"it": summary[0], "en": summary[1]}, action_type=kw.pop("action_type", None), **kw)


def _race(ctx: RuleContext) -> str:
    raw = (ctx.char.settings or {}).get(RACE_KEY)
    return raw if isinstance(raw, str) else ""


# --- Mezzorco (pag. 41) -----------------------------------------------------------------------------------------------
def _melee_weapon_damage(ctx: RuleContext) -> bool:
    from core.rules.catalog.feats_2024 import _weapon_damage  # import locale: i talenti importano questo modulo
    return _weapon_damage(ctx) and ctx.attack_mode not in ("ranged", "thrown")


RELENTLESS = "species.2014_half_orc_relentless_endurance"
HALF_ORC = (
    trait("half_orc", "savage_attacks", 1, 41, ("Attacchi selvaggi", "Savage Attacks"),
          ("Con un colpo critico con un'arma da mischia tiri un dado di danno dell'arma in più per i danni extra del critico.",
           "When you score a critical hit with a melee weapon attack, you can roll one of the weapon's damage dice one additional time and add it to the extra damage."),
          modifiers=(Modifier("crit_dice", 1, when=_melee_weapon_damage),)),
    trait("half_orc", "relentless_endurance", 1, 41, ("Resistenza implacabile", "Relentless Endurance"),
          ("Se scendi a 0 PF ma non muori sul colpo, resti a 1 PF. Una volta per riposo lungo.",
           "When you are reduced to 0 hit points but not killed outright, you can drop to 1 hit point instead. Once per long rest."),
          uses=Uses(table={1: 1}), restoration="long_rest", roll_options=(RollOptionSpec(
              key=RELENTLESS, phase="damage_in", rolls=("damage_taken",), holds_at_one=True, cost=Cost(feature_key=RELENTLESS),
              available=_drops_to_zero,
              label=_both("Resistenza implacabile: se il danno ti porta a 0 PF senza ucciderti sul colpo, resti a 1 PF (un uso, riposo lungo)",
                          "Relentless Endurance: if the damage would drop you to 0 HP without killing you outright, you stay at 1 HP (one use, long rest)")),)),
)

# --- Halfling (pag. 25) -----------------------------------------------------------------------------------------------
HALFLING = (
    trait("halfling", "lucky", 1, 25, ("Fortunato", "Lucky"),
          ("Con un 1 naturale a un tiro per colpire, una prova di caratteristica o un tiro salvezza, ritiri il d20 e usi il nuovo risultato.",
           "When you roll a 1 on an attack roll, ability check or saving throw, you can reroll the die and must use the new roll."),
          roll_options=(RollOptionSpec(
              key="species.2014_halfling_lucky", phase="after_roll", after="reroll", rolls=tuple(r for r in D20_TESTS if r != "concentration"),
              available=_rolled_a_one,
              label=_both("Fortunato: hai fatto 1 sul d20, ritiralo (vale il nuovo risultato)", "Lucky: you rolled a 1 on the d20, reroll it (the new roll stands)")),)),
)

# --- Dragonide (pag. 34): arma a soffio per colore --------------------------------------------------------------------
# colore -> (tipo di danno, forma, tiro salvezza)
DRAGON_2014 = {
    "silver": ("cold", "cone", "constitution"), "white": ("cold", "cone", "constitution"),
    "blue": ("lightning", "line", "dexterity"), "bronze": ("lightning", "line", "dexterity"),
    "black": ("acid", "line", "dexterity"), "gold": ("fire", "cone", "dexterity"),
    "brass": ("fire", "line", "dexterity"), "copper": ("acid", "line", "dexterity"),
    "red": ("fire", "cone", "dexterity"), "green": ("poison", "cone", "constitution"),
}
_SHAPE = {"cone": ("cono di 4,5 m", "15 ft cone"), "line": ("linea di 1,5 per 9 m", "5 by 30 ft line")}
_SAVE = {"constitution": ("Costituzione", "Constitution"), "dexterity": ("Destrezza", "Dexterity")}


def _color(ctx: RuleContext) -> str:
    return _race(ctx).removeprefix("dragonborn-")


def _breath_dice(ctx: RuleContext) -> str:
    return f"{2 + sum(ctx.class_level >= lv for lv in (6, 11, 16))}d6"


def _breath_message(ctx: RuleContext, _params: dict) -> dict[str, str]:
    kind, shape, save = DRAGON_2014.get(_color(ctx), ("?", "cone", "dexterity"))
    dc = 8 + _con_mod(ctx) + ctx.char.proficiency_bonus
    return _both(f"Soffio: {_SHAPE[shape][0]}, TS {_SAVE[save][0]} CD {dc}, danni da {kind}, metà se il TS riesce. Tira tu e applica il danno: lo decide il GM.",
                 f"Breath: {_SHAPE[shape][1]}, {_SAVE[save][1]} save DC {dc}, {kind} damage, half on a success. Roll it and apply it: the GM decides.")


DRAGONBORN = (
    trait("dragonborn", "breath_weapon", 1, 34, ("Arma a soffio", "Breath Weapon"),
          ("Azione: esali energia (forma, tipo di danno e TS dal colore del drago). CD 8 + Cos + competenza; 2d6, 3d6 al 6°, 4d6 all'11°, 5d6 al 16°; metà se il TS riesce. Riposo breve o lungo.",
           "Action: exhale energy (shape, damage type and save from your dragon colour). DC 8 + Con + proficiency; 2d6, 3d6 at 6th, 4d6 at 11th, 5d6 at 16th; half on a success. Short or long rest."),
          passive=False, action_type="action", dc_ability="constitution", uses=Uses(table={1: 1}), restoration="short_rest",
          on_use=OnUse(slot="action", forgoes_attack=True, rolls=_breath_dice, message=_breath_message)),
)

# --- Tiefling (pag. 43) e Elfo oscuro (pag. 22): incantesimi di razza ----------------------------------------------------
_SPELL_NOTE = ("Sempre preparato; una volta per riposo lungo.", "Always prepared; once per long rest.")


def _racial_spell(race: str, level: int, page: int, spell: str, name: tuple[str, str], cast_level: int | None = None) -> FeatureSpec:
    return trait(race, spell.replace("-", "_"), level, page, name, _SPELL_NOTE, passive=False, granted_spells=(spell,), free_spell=spell,
                 free_spell_level=cast_level, dc_ability="charisma", uses=Uses(table={1: 1}), restoration="long_rest")


TIEFLING = (
    trait("tiefling", "infernal_legacy", 1, 43, ("Eredità infernale", "Infernal Legacy"),
          ("Conosci il trucchetto taumaturgia; dal 3° livello lanci intimorire infernale come incantesimo di 2° livello e dal 5° oscurità, una volta ciascuno per riposo lungo. Caratteristica da incantatore: Carisma.",
           "You know the thaumaturgy cantrip; from 3rd level you can cast hellish rebuke as a 2nd-level spell and from 5th darkness, once each per long rest. Spellcasting ability: Charisma."),
          granted_spells=("thaumaturgy",), dc_ability="charisma"),
    _racial_spell("tiefling", 3, 43, "hellish-rebuke", ("Rimprovero infernale", "Hellish Rebuke"), cast_level=2),
    _racial_spell("tiefling", 5, 43, "darkness", ("Oscurità", "Darkness")),
)

SUNLIGHT = "species.2014_drow_sunlight_sensitivity"


def _sunlight(ctx: RuleContext) -> bool:
    return ctx.roll == "attack" or ctx.skill == "perception"


DROW = (
    trait("drow", "drow_magic", 1, 22, ("Magia drow", "Drow Magic"),
          ("Conosci il trucchetto luci danzanti; dal 3° livello lanci fuoco fatato e dal 5° oscurità, una volta ciascuno per riposo lungo. Caratteristica da incantatore: Carisma.",
           "You know the dancing lights cantrip; from 3rd level you can cast faerie fire and from 5th darkness, once each per long rest. Spellcasting ability: Charisma."),
          granted_spells=("dancing-lights",), dc_ability="charisma"),
    _racial_spell("drow", 3, 22, "faerie-fire", ("Fuoco fatato", "Faerie Fire")),
    _racial_spell("drow", 5, 22, "darkness", ("Oscurità", "Darkness")),
    trait("drow", "sunlight_sensitivity", 1, 22, ("Sensibilità alla luce solare", "Sunlight Sensitivity"),
          ("Svantaggio ai tiri per colpire e alle prove di Saggezza (Percezione) basate sulla vista se tu, il bersaglio o ciò che cerchi di percepire siete in piena luce solare.",
           "Disadvantage on attack rolls and on sight-based Wisdom (Perception) checks when you, your target or what you are trying to perceive is in direct sunlight."),
          roll_options=(RollOptionSpec(
              key=SUNLIGHT, phase="before", rolls=("attack", "skill"), mode="disadvantage", available=_sunlight,
              label=_both("Sensibilità alla luce solare: tu, il bersaglio o ciò che cerchi siete in piena luce solare? Svantaggio",
                          "Sunlight Sensitivity: are you, the target or what you are perceiving in direct sunlight? Disadvantage")),)),
)

# --- Gnomo delle foreste (pag. 37), Nano delle montagne (pag. 28) -----------------------------------------------------------
FOREST_GNOME = (
    trait("forest_gnome", "natural_illusionist", 1, 37, ("Illusionista nato", "Natural Illusionist"),
          ("Conosci il trucchetto illusione minore. Caratteristica da incantatore: Intelligenza.",
           "You know the minor illusion cantrip. Spellcasting ability: Intelligence."),
          granted_spells=("minor-illusion",), dc_ability="intelligence"),
)
MOUNTAIN_DWARF = (
    trait("mountain_dwarf", "dwarven_armor_training", 1, 28, ("Addestramento con armature naniche", "Dwarven Armor Training"),
          ("Hai competenza nelle armature leggere e medie.", "You have proficiency with light and medium armor."),
          proficiency_grants={"armor": ("light", "medium")}),
)

_DRAGON_KEYS = {f"dragonborn-{c}": DRAGONBORN for c in DRAGON_2014}

# indice della razza o sottorazza (come lo manda il wizard) -> tratti del motore; le sottorazze ereditano quelli della razza
SPECIES_TRAITS_2014: dict[str, tuple[FeatureSpec, ...]] = {
    "half-orc": HALF_ORC, "halfling": HALFLING, "lightfoot-halfling": HALFLING, "stout-halfling": HALFLING,
    "tiefling": TIEFLING, "drow": DROW, "forest-gnome": FOREST_GNOME, "mountain-dwarf": MOUNTAIN_DWARF, **_DRAGON_KEYS,
}
