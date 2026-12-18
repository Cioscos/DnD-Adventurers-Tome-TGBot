"""Incantesimi sui punti ferita: PF temporanei, CA impostata, Interdizione alla Morte, Legame di Protezione, rigenerazione."""
from __future__ import annotations

from core.game.stats import effective_ability_mod
from core.rules.catalog.spells.defenses import HOUR, both, txt
from core.rules.spell_effects import SpellChoice, SpellEffect, SpellTarget, SpellVariant, roll
from core.rules.types import Cost, Modifier, RollOptionSpec

EIGHT_HOURS = 4800


# --- CA impostata -------------------------------------------------------------------------------------------------
# Armatura Magica: CA base 13 + Des solo senza armatura (lo verifica ``ac_delta``); indossare un'armatura la chiude (``end_unarmored_spells``).
_MAGE_ARMOR = SpellVariant(
    modifiers=lambda d: (Modifier("ac_base", lambda ctx: 13 + effective_ability_mod(ctx.char, "dexterity")),), rounds=EIGHT_HOURS,
    text=txt("CA base 13 + Destrezza: l'incantesimo termina se il bersaglio indossa un'armatura (l'app lo chiude da sola).",
             "Base AC 13 + Dexterity: the spell ends if the target puts on armor (the app ends it for you)."))
# Pelle Coriacea: CA totale minima, qualunque armatura si indossi (2014 16 con concentrazione; 2024 17 senza)
_BARKSKIN_2014 = SpellVariant(modifiers=lambda d: (Modifier("ac_min", 16),), concentration=True, rounds=HOUR)
_BARKSKIN_2024 = SpellVariant(modifiers=lambda d: (Modifier("ac_min", 17),), rounds=HOUR)

# --- PF temporanei -------------------------------------------------------------------------------------------------
_HIGHER = lambda d: 5 * max(d.get("slot_level", 1) - 1, 0)  # noqa: E731  +5 per livello oltre il 1°


def _agathys_note(d: dict, had_temp: bool) -> dict[str, str] | None:
    if not had_temp:
        return None
    n = 5 * max(d.get("slot_level", 1), 1)
    return txt(f"Armatura di Agathys: se il colpo era in mischia, chi ti ha colpito subisce {n} danni da freddo.",
               f"Armor of Agathys: if the hit was a melee attack, the attacker takes {n} cold damage.")


def _agathys(ends_at_zero: bool) -> SpellVariant:
    return SpellVariant(
        temp_hp=lambda d: 5 * max(d.get("slot_level", 1), 1), track=True, rounds=HOUR, ends_at_zero_temp=ends_at_zero,
        retaliation=_agathys_note,
        text=txt("5 PF temporanei (+5 per livello oltre il 1°): chi ti colpisce in mischia finché li hai subisce 5 danni da freddo (+5 per livello), "
                 "l'app te lo ricorda a ogni danno." + (" Finisce quando i PF temporanei sono esauriti." if ends_at_zero else ""),
                 "5 temporary HP (+5 per level above 1st): a creature that hits you in melee while you have them takes 5 cold damage (+5 per level), "
                 "the app reminds you on every damage." + (" It ends when the temporary HP are gone." if ends_at_zero else "")))


# Vita Falsata: istantanea nel 2024; nel 2014 i PF temporanei valgono «per la durata» (1 ora, p.289): quelli rimasti svaniscono alla fine
_FALSE_LIFE_2014 = SpellVariant(
    temp_hp=lambda d: roll(1, 4, 4) + _HIGHER(d), track=True, rounds=HOUR, temp_hp_ends=True,
    text=txt("I PF temporanei durano 1 ora: alla fine quelli rimasti svaniscono (automatico).",
             "The temporary HP last 1 hour: those left vanish when it ends (automatic)."))
_FALSE_LIFE_2024 = SpellVariant(temp_hp=lambda d: roll(2, 4, 4) + _HIGHER(d))
# Parola del Potere: Fortificare: 120 PF temporanei divisi in parti uguali (la ripartizione a scelta non c'è)
_FORTIFY = SpellVariant(
    temp_hp=lambda d: 120 // max(d.get("targets", 1), 1),
    text=txt("120 PF temporanei divisi in parti uguali fra i bersagli: per una ripartizione diversa correggi i PF temporanei a mano.",
             "120 temporary HP split equally among the targets: for a different split, edit the temporary HP by hand."))

# --- Interdizione alla Morte -----------------------------------------------------------------------------------------
# Il manuale (2014 e 2024) non esclude il danno massiccio: ciò che porta a 0 PF lascia a 1 PF e l'incantesimo finisce.
DEATH_WARD_HOLD = "spell:death_ward:hold"
_DEATH_WARD_OPTION = RollOptionSpec(
    key=DEATH_WARD_HOLD, phase="damage_in", rolls=("damage_taken",), holds_at_one=True, holds_vs_massive=True,
    cost=Cost(state_key="spell:death_ward"),
    label=txt("Interdizione alla Morte: se il colpo ti porta a 0 PF resti a 1 PF", "Death Ward: if the hit takes you to 0 HP you stay at 1 HP"))
_DEATH_WARD = SpellVariant(
    options=(_DEATH_WARD_OPTION,), rounds=EIGHT_HOURS,
    text=txt("La prima volta che scendi a 0 PF resti a 1 PF e l'incantesimo finisce (lo applica l'app da sola al danno). Un effetto che uccide all'istante senza danni "
             "viene annullato dal GM, e l'incantesimo finisce.",
             "The first time you would drop to 0 HP you stay at 1 HP and the spell ends (the app applies it by itself on the damage). An effect that kills outright without "
             "damage is negated by the GM, and the spell ends."))

# --- Legame di Protezione --------------------------------------------------------------------------------------------
_WARDING_BOND = SpellVariant(
    modifiers=lambda d: (Modifier("ac", 1), Modifier("save", 1), Modifier("resistance:all", 1)),
    shares_damage=True, not_self=True, clock_ends_on=("unconscious",), rounds=HOUR,
    text=txt("Chi lancia subisce lo stesso danno del bersaglio (l'app lo scrive sulla sua scheda) e l'incantesimo finisce se scende a 0 PF. "
             "La distanza (18 m) la controlla il GM. Il danno si gira solo dai danni sulla scheda (non da quelli di altre vie, come le azioni homebrew).",
             "The caster takes the same damage as the target (the app writes it on their sheet) and the spell ends if they drop to 0 HP. "
             "The GM checks the distance (60 ft). The damage is shared only from damage written on the sheet (not from other paths, like homebrew actions)."))

# --- Rigenerazione e cure nel tempo -----------------------------------------------------------------------------------
# I 4d8+15 iniziali li tira la «Cura» dell'incantesimo (con Discepolo della Vita): qui valgono solo dove non c'è (oggetto, riga senza indice SRD)
_REGENERATE = SpellVariant(
    heal=lambda d: roll(4, 8, 15), turn_heal=lambda d, c: 1, rounds=HOUR,
    text=txt("4d8+15 PF subito (li tira «Cura» dell'incantesimo; da un oggetto sono automatici) e 1 PF a inizio di ogni tuo turno (automatico). Gli arti recisi ricrescono in 2 minuti: lo applica il GM.",
             "4d8+15 HP now (the spell's healing roll rolls them; automatic from an item) and 1 HP at the start of each of your turns (automatic). Severed limbs regrow in 2 minutes: the GM applies it."))
# Aura di Vitalità: ogni PG legge solo la regola della sua edizione (2014 pag. 216 con l'azione bonus, 2024 pag. 244 a inizio turno)
_VITALITY_TEXT = {
    "2014": txt("2d6 PF a una creatura nell'aura: li tira la «Cura» dell'incantesimo, al lancio e poi dal Turno con un'azione bonus a ogni tuo turno finché sei concentrato.",
                "2d6 HP to a creature in the aura: the spell's healing roll rolls them, on casting and then from the Turn page with a bonus action on each of your turns while you concentrate."),
    "2024": txt("2d6 PF a una creatura nell'aura: li tira la «Cura» dell'incantesimo, alla creazione e poi dal Turno a inizio di ogni tuo turno finché sei concentrato.",
                "2d6 HP to a creature in the aura: the spell's healing roll rolls them, on casting and then from the Turn page at the start of each of your turns while you concentrate."),
}
_AURA_VITALITY = {ed: SpellVariant(track=True, concentration=True, rounds=10, text=t) for ed, t in _VITALITY_TEXT.items()}
# Preghiera di Guarigione 2024: promemoria «già ricevuta» fino al Riposo Lungo; il Riposo Breve lo fa ogni bersaglio dalla propria scheda
# 2024 p.307: «una creatura non può essere influenzata di nuovo finché non termina un Riposo Lungo»: il segno cade con il Riposo Lungo del bersaglio
_PRAYER_OF_HEALING = SpellVariant(
    track=True, until_rest="long", once_per_long_rest=True, ends_on=("rest_long", "manual"),
    text=txt("Fino a cinque creature ottengono i benefici di un Riposo Breve e recuperano 2d8 PF (la cura la tira «Cura» dell'incantesimo): ogni bersaglio fa il Riposo Breve dalla propria scheda. "
             "Non vale di nuovo su una creatura finché non termina un Riposo Lungo: il segno resta fino ad allora e l'app rifiuta il lancio su chi lo porta.",
             "Up to five creatures gain the benefits of a Short Rest and regain 2d8 HP (the spell's healing roll rolls it): each target takes the Short Rest from their own sheet. "
             "It cannot affect a creature again until it finishes a Long Rest: the mark stays until then and the app refuses the cast on whoever bears it."))

# Salvare i Morenti 2014 (pag. 272): istantaneo, il bersaglio resta a 0 PF ma stabile
_SPARE_THE_DYING_2014 = SpellVariant(
    stabilize=True,
    text=txt("Il bersaglio vivo a 0 PF diventa stabile (l'app lo segna); nessun effetto su costrutti e non morti: lo valuta il GM.",
             "A living target at 0 HP becomes stable (the app marks it); no effect on constructs and undead: the GM judges it."))
_SPARE_THE_DYING_2024 = SpellVariant(  # 2024 pag. 318: qualunque creatura a 0 PF non morta; la gittata raddoppia al 5°, 11° e 17°
    stabilize=True,
    text=txt("Il bersaglio a 0 PF non morto diventa Stabile (l'app lo segna). Gittata 4,5 m, raddoppia al 5°, 11° e 17° livello.",
             "A target at 0 HP that isn't dead becomes Stable (the app marks it). Range 15 ft, doubled at levels 5, 11 and 17."))

# Vigore Arcano 2024 (pag. 242): 1 o 2 Dadi Vita non spesi, uno in più per slot oltre il 2°; cura il totale più il modificatore da incantatore
_ARCANE_VIGOR = SpellVariant(
    hit_dice_heal=True,
    choices=(SpellChoice("hit_dice", txt("Dadi Vita da spendere", "Hit Point Dice to spend"), lambda _ed: ["1", "2"],
                         by_slot=lambda slot: [str(n) for n in range(1, max(slot, 2) + 1)]),))

SPELLS: tuple[SpellEffect, ...] = (
    SpellEffect("arcane_vigor", ("arcane-vigor",), ("Vigore Arcano", "Arcane Vigor"), SpellTarget("self"), {"2024": _ARCANE_VIGOR}),
    SpellEffect("mage_armor", ("mage-armor",), ("Armatura Magica", "Mage Armor"), SpellTarget("ally"), both(_MAGE_ARMOR)),
    SpellEffect("barkskin", ("barkskin",), ("Pelle Coriacea", "Pelle d'Albero", "Barkskin"), SpellTarget("ally"),
                {"2014": _BARKSKIN_2014, "2024": _BARKSKIN_2024}),
    SpellEffect("armor_of_agathys", ("armor-of-agathys",), ("Armatura di Agathys", "Armor of Agathys"), SpellTarget("self"),
                {"2014": _agathys(False), "2024": _agathys(True)}),
    SpellEffect("false_life", ("false-life",), ("Vita Falsata", "Falsa Vita", "False Life"), SpellTarget("self"),
                {"2014": _FALSE_LIFE_2014, "2024": _FALSE_LIFE_2024}),
    SpellEffect("power_word_fortify", ("power-word-fortify",), ("Parola del Potere: Fortificare", "Power Word Fortify"),
                SpellTarget("allies", lambda slot: 6), {"2024": _FORTIFY}),
    SpellEffect("death_ward", ("death-ward",), ("Interdizione alla Morte", "Death Ward"), SpellTarget("ally"), both(_DEATH_WARD)),
    SpellEffect("warding_bond", ("warding-bond",), ("Vincolo di Interdizione", "Legame di Protezione", "Warding Bond"),
                SpellTarget("ally"), both(_WARDING_BOND)),
    SpellEffect("regenerate", ("regenerate",), ("Rigenerazione", "Regenerate"), SpellTarget("ally"), both(_REGENERATE)),
    SpellEffect("prayer_of_healing", ("prayer-of-healing",), ("Preghiera di Guarigione", "Prayer of Healing"),
                SpellTarget("allies", lambda _s: 5), {"2024": _PRAYER_OF_HEALING}),
    SpellEffect("spare_the_dying", ("spare-the-dying",), ("Salvare i Morenti", "Risparmiare i Morenti", "Spare the Dying"), SpellTarget("ally"),
                {"2014": _SPARE_THE_DYING_2014, "2024": _SPARE_THE_DYING_2024}),
    SpellEffect("aura_of_vitality", ("aura-of-vitality",), ("Aura di Vitalità", "Aura of Vitality"), SpellTarget("self"), _AURA_VITALITY),
)
