"""Incantesimi che l'app non modella in numeri (tabella D e righe rinviate): uno stato con nome e durata (se durano) e un testo it/en, nessun modificatore."""
from __future__ import annotations

import json
from dataclasses import replace
from functools import cache
from pathlib import Path

from core.rules.catalog.spells.defenses import DAY, HOUR, MIN10, PHYSICAL, adv, both, res, txt
from core.rules.spell_effects import SpellChoice, SpellEffect, SpellTarget, SpellVariant
from core.rules.types import Modifier

MIN1, HOUR8 = 10, 4800  # round (6 secondi)
_SELF, _ALLY = SpellTarget("self"), SpellTarget("ally")


def _text(it: str, en: str, rounds: int | None = None, *, concentration: bool = False, track: bool = True) -> SpellVariant:
    """``track=False``: istantaneo, solo il promemoria per il GM. Altrimenti lo stato resta visibile per tutta la durata."""
    return SpellVariant(track=track, rounds=rounds, concentration=concentration, text=txt(it, en))


def _instant(it: str, en: str) -> SpellVariant:
    return _text(it, en, track=False)


def _upcast_type(*types: str) -> SpellChoice:
    """Il tipo dei dadi in più dello slot più alto, scelto al lancio: il tiro di danno li dà a quel tipo (``upcast_type``)."""
    return SpellChoice("upcast_type", txt("Tipo dei dadi in più (slot più alto)", "Type of the extra dice (higher slot)"), lambda _ed: list(types))


_SRD_DIR = Path(__file__).resolve().parents[4] / "webapp" / "src" / "data" / "srd"


@cache
def monsters_2024() -> dict[str, tuple[int, float, str, str]]:
    """Le creature dell'SRD 5.2 (indice → (PF, GS, tipo, taglia)) per GS crescente: lo stesso catalogo da cui la webapp sceglie le forme."""
    items = json.loads((_SRD_DIR / "monsters-2024.json").read_text(encoding="utf-8"))["items"]
    return {m["index"]: (m["hit_points"], m["challenge_rating"], m["type"], m["size"])
            for m in sorted(items, key=lambda m: (m["challenge_rating"], m["index"]))}


@cache
def beasts_2024() -> dict[str, tuple[int, float]]:
    """Le Bestie dell'SRD 5.2 (indice → (PF, GS)) per GS crescente."""
    return {k: m[:2] for k, m in monsters_2024().items() if m[2] == "beast"}


def _form_hp(key: str):
    """I PF della creatura scelta in ``choices[key]`` (quella del bersaglio, se ne ha una sua): i PF temporanei della forma."""
    return lambda d: monsters_2024().get((d.get("choices") or {}).get(key), (0,))[0]


_beast_hp = _form_hp("beast")


# 2024 pag. 306 (D-065): la Bestia scelta al lancio, GS non oltre il livello del bersaglio; PF temporanei pari ai suoi PF, che
# svaniscono a fine incantesimo; finisce prima se il bersaglio li esaurisce
_POLYMORPH_2024 = SpellVariant(
    choices=(SpellChoice("beast", txt("Bestia", "Beast"), lambda _ed: list(beasts_2024())),),
    choice_fits=lambda ch, target: beasts_2024()[ch["beast"]][1] <= target.total_level,
    temp_hp=_beast_hp, temp_hp_ends=True, ends_at_zero_temp=True, track=True, rounds=HOUR, concentration=True,
    text=txt("La creatura prende la forma della Bestia scelta (GS non oltre il suo livello): ha già PF temporanei pari ai PF della Bestia, "
             "finisce quando li esaurisce e i rimasti svaniscono a fine incantesimo. Non parla né lancia incantesimi; applica il profilo a mano.",
             "The creature takes the chosen Beast's form (CR no higher than its level): it already has temporary HP equal to the Beast's HP, "
             "the spell ends when they run out and any left vanish when it ends. It can't speak or cast spells; apply the stat block by hand."))
# 2024 pag. 240 (D-065): ogni bersaglio una Bestia Grande o più piccola con GS 4 o meno (``beast@<id>``), PF temporanei pari ai suoi PF;
# finisce sul bersaglio che li esaurisce, i rimasti svaniscono a fine incantesimo; niente concentrazione
_ANIMAL_SHAPES_2024 = SpellVariant(
    choices=(SpellChoice("beast", txt("Bestia", "Beast"), lambda _ed: [
        k for k, (_hp, cr, kind, size) in monsters_2024().items() if kind == "beast" and cr <= 4 and size in ("tiny", "small", "medium", "large")],
        per_target=True),),
    temp_hp=_beast_hp, temp_hp_ends=True, ends_at_zero_temp=True, track=True, rounds=DAY,
    text=txt("Ogni creatura prende la forma della Bestia scelta per lei: ha già PF temporanei pari ai PF della Bestia, la forma finisce quando li esaurisce "
             "o con un'Azione Bonus e i rimasti svaniscono a fine incantesimo. Non lancia incantesimi; applica i profili a mano.",
             "Each creature takes the form of the Beast chosen for it: it already has temporary HP equal to the Beast's HP, the form ends when they run out "
             "or with a Bonus Action and any left vanish when the spell ends. It can't cast spells; apply the stat blocks by hand."))
# 2024 pag. 315-316 (D-065): una creatura già vista, non Costrutto né Non Morto, con GS non oltre il tuo livello; PF temporanei pari ai suoi PF,
# finisce quando li esaurisci e i rimasti svaniscono a fine incantesimo
_SHAPECHANGE_2024 = SpellVariant(
    choices=(SpellChoice("creature", txt("Creatura", "Creature"), lambda _ed: [
        k for k, (_hp, _cr, kind, _size) in monsters_2024().items() if kind != "construct" and "undead" not in kind]),),
    choice_fits=lambda ch, target: monsters_2024()[ch["creature"]][1] <= target.total_level,
    temp_hp=_form_hp("creature"), temp_hp_ends=True, ends_at_zero_temp=True, track=True, rounds=HOUR, concentration=True,
    text=txt("Prendi la forma della creatura scelta (già vista, GS non oltre il tuo livello) e ne usi il profilo, tenendo PF, Dadi Vita, punteggi mentali e "
             "Lancio di Incantesimi: hai già PF temporanei pari ai suoi PF, finisce quando li esaurisci e i rimasti svaniscono a fine incantesimo. Applica il profilo a mano.",
             "You take the chosen creature's form (one you have seen, CR no higher than your level) and use its stat block, keeping your HP, Hit Dice, mental "
             "scores and spellcasting: you already have temporary HP equal to its HP, the spell ends when they run out and any left vanish when it ends. Apply the stat block by hand."))
_POLYMORPH = {
    "2014": _text("La creatura prende la forma di una bestia: usa i PF della forma e il danno in eccesso passa alla forma normale. Applica il profilo a mano.",
                  "The creature takes a beast's form: it uses the form's HP and excess damage carries over to its normal form. Apply the stat block by hand.", HOUR, concentration=True),
    "2024": _POLYMORPH_2024,
}
_MIRROR_2014 = _text("Tre duplicati illusori: quando vieni attaccato tira un d20 per vedere se il colpo va a un duplicato (6+ con 3 duplicati, 8+ con 2, 11+ con 1). Lo risolve il GM.",
                     "Three illusory duplicates: when you are attacked roll a d20 to see whether the attack targets a duplicate (6+ with 3, 8+ with 2, 11+ with 1). The GM resolves it.", MIN1)
_MIRROR_2024 = _text("Tre duplicati illusori: un attacco contro di te può colpire un duplicato (un d6 per duplicato: con 3 o più colpisce un duplicato, che viene distrutto). Lo risolve il GM.",
                     "Three illusory duplicates: an attack against you may hit a duplicate (a d6 per duplicate: 3 or higher hits a duplicate, which is destroyed). The GM resolves it.", MIN1)
_BLINK = {
    "2014": _text("A fine di ogni tuo turno tira un d20: con 11 o più sparisci nel Piano Etereo e torni all'inizio del turno dopo. Lo gestisce il GM.",
                  "At the end of each of your turns roll a d20: on 11 or higher you vanish to the Ethereal Plane and return at the start of your next turn. The GM handles it.", MIN1),
    "2024": _text("A fine di ogni tuo turno tira un d6: con 4-6 sparisci nel Piano Etereo e torni all'inizio del turno dopo. Lo gestisce il GM.",
                  "At the end of each of your turns roll a d6: on 4-6 you vanish to the Ethereal Plane and return at the start of your next turn. The GM handles it.", MIN1),
}
_WIND_WALK = {
    "2014": _text("Tu e fino a dieci alleati diventate nubi con volo 90 m e resistenza ai danni delle armi non magiche; cambiare forma richiede 1 minuto, durante il quale si è incapacitati e immobili.",
                  "You and up to ten allies become clouds with a 300 ft fly speed and resistance to nonmagical weapon damage; changing form takes 1 minute, during which you are incapacitated and unable to move.", HOUR8),
    "2024": _text("Tu e fino a dieci alleati diventate nubi con volo 90 m e immunità a Prono e resistenza ai danni contundenti, perforanti e taglienti; tornare normali richiede 1 minuto, durante il quale si è storditi.",
                  "You and up to ten allies become clouds with a 300 ft fly speed, immunity to Prone and resistance to bludgeoning, piercing and slashing damage; reverting takes 1 minute, during which you are stunned.", HOUR8),
}

def _form(d: dict) -> str | None:
    return (d.get("choices") or {}).get("form")


# 2024 pag. 239: l'opzione scelta al lancio; Adattamento Acquatico nuota alla Velocità, Armi Naturali fanno 1d6 del tipo con la caratteristica da incantatore
_ALTER_SELF_2024 = SpellVariant(
    modifiers=lambda d: (Modifier("swim_speed", 1),) if _form(d) == "aquatic" else (),
    natural_weapon=lambda d: (d.get("choices") or {}).get("natural_weapon") if _form(d) == "natural_weapons" else None,
    choices=(SpellChoice("form", txt("Opzione", "Option"), lambda _ed: ["aquatic", "appearance", "natural_weapons"]),
             SpellChoice("natural_weapon", txt("Armi naturali", "Natural weapons"), lambda _ed: ["slashing", "piercing", "bludgeoning"],
                         when=("form", "natural_weapons"))),
    track=True, concentration=True, rounds=HOUR,
    text=txt("Adattamento Acquatico: respiri sott'acqua e nuoti alla tua Velocità. Armi Naturali: il Colpo Senz'Armi fa 1d6 del tipo scelto, con il modificatore da incantatore per colpire e per i danni. "
             "Già nei tiri; per cambiare opzione (azione Magia) rilancia o avvisa il GM.",
             "Aquatic Adaptation: you breathe underwater and swim at your Speed. Natural Weapons: your Unarmed Strike deals 1d6 of the chosen type, using your spellcasting modifier for attack and damage. "
             "Already in the rolls; to change option (Magic action) cast it again or tell the GM."))

SPELLS: tuple[SpellEffect, ...] = (
    SpellEffect("shield", ("shield",), ("Scudo", "Shield"), _SELF, both(SpellVariant(
        modifiers=lambda d: (Modifier("ac", 5),), rounds=1,
        text=txt("+5 alla CA fino all'inizio del tuo prossimo turno, anche contro l'attacco che l'ha scatenato; niente Dardo Incantato.",
                 "+5 to AC until the start of your next turn, including against the triggering attack; no Magic Missile.")))),
    SpellEffect("polymorph", ("polymorph",), ("Metamorfosi", "Polymorph"), _ALLY, _POLYMORPH),
    SpellEffect("animal_shapes", ("animal-shapes",), ("Forme Animali", "Animal Shapes"), SpellTarget("allies", lambda slot: 20), {  # «un numero qualsiasi»: 20 è più di ogni serata
        "2014": _text("Le creature consenzienti scelte diventano bestie: usano i PF della forma e il danno in eccesso passa alla forma normale. Applica i profili a mano.",
                      "The chosen willing creatures become beasts: they use the form's HP and excess damage carries over to the normal form. Apply the stat blocks by hand.", DAY, concentration=True),
        "2024": _ANIMAL_SHAPES_2024}),
    SpellEffect("shapechange", ("shapechange",), ("Trasformazione", "Metamorfosi Suprema", "Shapechange"), _SELF, {
        "2014": _text("Prendi la forma di una creatura vista e ne usi profilo, PF e Dadi Vita, tenendo allineamento e punteggi mentali; il danno in eccesso passa alla forma normale. Applica il profilo a mano.",
                      "You take the form of a creature you have seen and use its stat block, HP and Hit Dice, keeping alignment and mental scores; excess damage carries over to your normal form. Apply the stat block by hand.", HOUR, concentration=True),
        "2024": _SHAPECHANGE_2024}),
    SpellEffect("true_polymorph", ("true-polymorph",), ("Metamorfosi Pura", "Vera Metamorfosi", "True Polymorph"), _ALLY, both(_text(
        "Trasforma una creatura in un'altra o in un oggetto; se la concentrazione dura un'ora la forma diventa permanente. Applica il profilo a mano.",
        "Transforms a creature into another or an object; if concentration lasts an hour the change becomes permanent. Apply the stat block by hand.", HOUR, concentration=True))),
    SpellEffect("alter_self", ("alter-self",), ("Alterare Se Stesso", "Alter Self"), _SELF, {
        "2014": _text("Scegli: respirare sott'acqua e nuotare, cambiare aspetto, oppure armi naturali (colpi senz'armi 1d6, competente, magici con +1 a colpire e ai danni). Il tipo di danno delle armi naturali lo decidi a mano.",
                      "Choose: breathe underwater and swim, change appearance, or natural weapons (unarmed strikes 1d6, proficient, magical with +1 to attack and damage). You choose the natural weapons' damage type by hand.", HOUR, concentration=True),
        "2024": _ALTER_SELF_2024}),
    # 2014 p.237 e 2024 (SRD 5.2): termina sul bersaglio che scende a 0 PF
    SpellEffect("gaseous_form", ("gaseous-form",), ("Forma Gassosa", "Gaseous Form"), _ALLY, {
        "2014": replace(_text("Nube con volo 3 m, resistenza ai danni non magici e vantaggio ai TS di Forza, Destrezza e Costituzione; non può attaccare né lanciare incantesimi.",
                              "A cloud with a 10 ft fly speed, resistance to nonmagical damage and advantage on Strength, Dexterity and Constitution saves; it cannot attack or cast spells.", HOUR, concentration=True),
                        ends_on=("unconscious", "manual")),
        # 2024 p.277: resistenze, Prono, vantaggio ai TS e volo sono nella scheda (non più solo testo); un bersaglio in più per slot oltre il 3°
        "2024": replace(_text("Nube con volo 3 m, immunità a Prono, resistenza ai danni contundenti, perforanti e taglienti e vantaggio ai TS di Forza, Destrezza e Costituzione (già nella scheda); "
                              "si muove solo volando, non può parlare, attaccare né lanciare incantesimi.",
                              "A cloud with a 10 ft fly speed, immunity to Prone, resistance to bludgeoning, piercing and slashing damage and advantage on Strength, Dexterity and Constitution saves (already on the sheet); "
                              "it moves only by flying and cannot talk, attack or cast spells.", HOUR, concentration=True),
                        modifiers=lambda d: (*res(*PHYSICAL)(d), Modifier("fly_speed_value", 10),
                                             adv(lambda c: c.roll == "save" and c.ability in ("strength", "dexterity", "constitution"))),
                        immune_conditions=("prone",), ends_on=("unconscious", "manual"), max_targets=lambda slot: max(slot - 2, 1))}),
    SpellEffect("wind_walk", ("wind-walk",), ("Camminare nel Vento", "Wind Walk"), SpellTarget("allies", lambda slot: 11), _WIND_WALK),
    SpellEffect("mirror_image", ("mirror-image",), ("Immagine Speculare", "Mirror Image"), _SELF, {"2014": _MIRROR_2014, "2024": _MIRROR_2024}),
    SpellEffect("sanctuary", ("sanctuary",), ("Santuario", "Sanctuary"), _ALLY, {
        # 2014 p.272: finisce quando il protetto attacca (il lancio su un nemico lo chiude il giocatore: il server non sa chi è il bersaglio)
        "2014": replace(_text("Chi vuole attaccare il protetto o bersagliarlo con un incantesimo fa un TS Saggezza, altrimenti sceglie un altro bersaglio. Finisce se il protetto attacca o lancia un incantesimo su un nemico.",
                              "A creature that wants to attack the ward or target it with a spell makes a Wisdom save or picks another target. It ends if the ward attacks or casts a spell at an enemy.", MIN1),
                        ends_on=("attack", "manual")),
        # 2024 p.313: finisce a ogni tiro per colpire o lancio del protetto (il danno senza tiro lo chiude il giocatore)
        "2024": replace(_text("Chi vuole attaccare il protetto o bersagliarlo con un incantesimo fa un TS Saggezza, altrimenti sceglie un altro bersaglio. Finisce se il protetto fa un tiro per colpire, lancia un incantesimo o infligge danni.",
                              "A creature that wants to attack the ward or target it with a spell makes a Wisdom save or picks another target. It ends if the ward makes an attack roll, casts a spell or deals damage.", MIN1),
                        ends_on=("attack", "cast", "manual"))}),
    SpellEffect("blink", ("blink",), ("Intermittenza", "Blink"), _SELF, _BLINK),
    # 2014 p.245 e 2024 p.279: il tiro delle prove di Carisma si può sostituire con 15 (conviene solo sotto 15)
    SpellEffect("glibness", ("glibness",), ("Loquacità", "Parlantina", "Glibness"), _SELF, both(replace(_text(
        "Nelle prove di Carisma, se il dado dà meno di 15 conta 15 (automatico). La magia che determina se dici la verità ti indica sincero: lo applica il GM.",
        "On Charisma checks, a die roll below 15 counts as 15 (automatic). Magic that would determine if you are telling the truth shows you as truthful: the GM applies it.", HOUR),
        modifiers=lambda d: (Modifier("min_d20", 15, when=lambda c: c.roll in ("skill", "ability") and c.ability == "charisma"),)))),
    # 2024 pag. 322 (D-063): lo spirito nasce fra i compagni con la scheda dello slot e della forma (core/rules/spirit_summons.py)
    SpellEffect("summon_beast", ("summon-beast",), ("Evocare Bestia", "Evoca Bestia", "Summon Beast"), _SELF, {"2024": replace(_text(
        "Lo spirito bestiale è fra i compagni (Extra) con la scheda dello slot: agisce subito dopo di te e sparisce quando l'incantesimo finisce.",
        "The bestial spirit is among your companions (Extras) with the slot's stat block: it acts right after you and vanishes when the spell ends.", HOUR, concentration=True),
        choices=(SpellChoice("form", txt("Ambiente", "Environment"), lambda _ed: ["air", "land", "water"]),))}),
    # 2024 pag. 326 (D-063): lo spirito fatato nasce fra i compagni come quello di Evocare Bestia
    SpellEffect("summon_fey", ("summon-fey",), ("Evocare Fey", "Evocare fatato", "Summon Fey"), _SELF, {"2024": replace(_text(
        "Lo spirito fatato è fra i compagni (Extra) con la scheda dello slot: agisce subito dopo di te e sparisce quando l'incantesimo finisce. Passo Fatato (azione bonus, teletrasporto di 9 m) con l'effetto dell'umore: lo applica il GM.",
        "The fey spirit is among your companions (Extras) with the slot's stat block: it acts right after you and vanishes when the spell ends. Fey Step (bonus action, 30 ft teleport) with its mood's effect: the GM applies it.", HOUR, concentration=True),
        choices=(SpellChoice("form", txt("Umore", "Mood"), lambda _ed: ["fuming", "mirthful", "tricksy"]),))}),
    # 2024 pag. 328 (D-068): lo spirito non morto nasce fra i compagni come quello di Evocare Bestia
    SpellEffect("summon_undead", ("summon-undead",), ("Evocare Non Morto", "Evoca Non Morto", "Summon Undead"), _SELF, {"2024": replace(_text(
        "Lo spirito non morto è fra i compagni (Extra) con la scheda dello slot: agisce subito dopo di te e sparisce quando l'incantesimo finisce. Il Tocco Mortale (Spettrale) rende Spaventato fino alla fine del turno seguente del bersaglio; l'Artiglio Putrescente (Putrido) paralizza fino ad allora un bersaglio Avvelenato; l'Aura Purulenta (Putrido, TS Costituzione o Avvelenato) e il Passaggio Incorporeo (Spettrale): li applica il GM.",
        "The undead spirit is among your companions (Extras) with the slot's stat block: it acts right after you and vanishes when the spell ends. Deathly Touch (Ghostly) leaves the target Frightened until the end of its next turn; Rotting Claw (Putrid) Paralyzes a Poisoned target until then; the Festering Aura (Putrid, Constitution save or Poisoned) and Incorporeal Passage (Ghostly): the GM applies them.", HOUR, concentration=True),
        choices=(SpellChoice("form", txt("Forma", "Form"), lambda _ed: ["ghostly", "putrid", "skeletal"]),))}),
    # 2024 pag. 279 (D-064): l'insetto nasce fra i compagni come lo spirito di Evocare Bestia
    SpellEffect("giant_insect", ("giant-insect",), ("Insetto Gigante", "Insetto gigante", "Giant Insect"), _SELF, {"2024": replace(_text(
        "L'insetto gigante è fra i compagni (Extra) con la scheda dello slot: agisce subito dopo di te e sparisce quando l'incantesimo finisce. Il veleno della Puntura Velenosa, Movimento del Ragno e lo Sputo Velenoso del Centopiedi (TS Costituzione o Avvelenato): li applica il GM.",
        "The giant insect is among your companions (Extras) with the slot's stat block: it acts right after you and vanishes when the spell ends. Poison Jab's poison, Spider Climb and the Centipede's Venomous Spew (Constitution save or Poisoned): the GM applies them.", MIN10, concentration=True),
        choices=(SpellChoice("form", txt("Insetto", "Insect"), lambda _ed: ["centipede", "spider", "wasp"]),))}),
    SpellEffect("conjure_celestial", ("conjure-celestial",), ("Evoca Celestiale", "Conjure Celestial"), _SELF, {"2024": _text(
        "Un cilindro di luce (raggio 3 m, alto 12 m, lo muovi di 9 m): per ogni creatura a tua scelta al suo interno scegli Luce Curativa (4d12 + il tuo modificatore PF recuperati) oppure Luce Ardente (TS Destrezza, 6d12 radiante, metà se supera); +1d12 per slot oltre il 7°. Applicali a mano.",
        "A cylinder of light (10 ft radius, 40 ft high, you move it 30 ft): for each creature of your choice inside it, choose Healing Light (4d12 + your modifier HP regained) or Searing Light (Dexterity save, 6d12 radiant, half on a success); +1d12 per slot above 7th. Apply them by hand.", MIN10, concentration=True)}),
    SpellEffect("antilife_shell", ("antilife-shell",), ("Guscio Anti-Vita", "Antilife Shell"), _SELF, both(_text(
        "Barriera di 3 m intorno a te: le creature viventi non la attraversano. Zona, nessun effetto sulla scheda.",
        "A 10 ft barrier around you: living creatures cannot pass it. A zone, no effect on the sheet.", HOUR, concentration=True))),
    SpellEffect("antimagic_field", ("antimagic-field",), ("Campo Anti-Magia", "Antimagic Field"), _SELF, both(_text(
        "Sfera di 3 m: la magia al suo interno è soppressa. Zona: tienine conto a mano.",
        "A 10 ft sphere: magic inside is suppressed. A zone: account for it by hand.", HOUR, concentration=True))),
    SpellEffect("globe_of_invulnerability", ("globe-of-invulnerability",), ("Globo di Invulnerabilità", "Globe of Invulnerability"), _SELF, both(_text(
        "Sfera di 3 m: gli incantesimi di 5° livello o inferiore lanciati da fuori non la penetrano. Zona: tienine conto a mano.",
        "A 10 ft sphere: spells of 5th level or lower cast from outside do not enter. A zone: account for it by hand.", MIN1, concentration=True))),
    SpellEffect("magic_circle", ("magic-circle",), ("Cerchio Magico", "Magic Circle"), _SELF, both(replace(_text(
        "Cilindro di 3 m: celestiali, elementali, folletti, immondi e non morti ne sono ostacolati. Zona: tienine conto a mano.",
        "A 10 ft cylinder: celestials, elementals, fey, fiends and undead are hindered by it. A zone: account for it by hand.", HOUR),
        rounds_by_slot=lambda slot: HOUR * max(slot - 2, 1)))),  # 2014 p.221 e 2024 p.293: +1 ora per slot oltre il 3°
    SpellEffect("leomunds_tiny_hut", ("tiny-hut", "leomunds-tiny-hut"), ("Capanna di Leomund", "Leomund's Tiny Hut"), _SELF, both(_text(
        "Cupola di 3 m che ripara dagli elementi e dalle creature esterne. Zona: nessun effetto sulla scheda.",
        "A 10 ft dome that shelters from the elements and outside creatures. A zone: no effect on the sheet.", HOUR8))),
    SpellEffect("hallow", ("hallow",), ("Santificare", "Hallow"), _SELF, both(_text(
        "Area di 18 m consacrata finché non è dissolta, con un effetto extra a scelta. Zona: tienine conto a mano.",
        "A 60 ft area consecrated until dispelled, with a chosen extra effect. A zone: account for it by hand."))),
    SpellEffect("destructive_wave", ("destructive-wave",), ("Onda Distruttiva", "Destructive Wave"), _SELF, both(_instant(
        "Onda di tuono in 9 m: 5d6 tuono più 5d6 radiante o necrotico e Prono, TS Costituzione: chi supera dimezza i danni e resta in piedi. Tira i danni a mano.",
        "A thunder wave in 30 ft: 5d6 thunder plus 5d6 radiant or necrotic and Prone, Constitution save: on a success half damage and not Prone. Roll the damage by hand."))),
    SpellEffect("flame_strike", ("flame-strike",), ("Colpo Infuocato", "Colonna di fiamme", "Flame Strike"), _SELF, {"2014": replace(_instant(
        "Colonna di fuoco divino: 4d6 fuoco più 4d6 radiante, TS Destrezza. Con uno slot più alto, +1d6 per livello del tipo scelto al lancio (fuoco o radiante): li tira il tiro di danno.",
        "A column of divine fire: 4d6 fire plus 4d6 radiant, Dexterity save. At a higher slot, +1d6 per level of the type chosen at the cast (fire or radiant): the damage roll rolls them."),
        choices=(_upcast_type("fire", "radiant"),)),
        "2024": _instant(
        "Cilindro di 3 m di raggio e 12 m di altezza: TS Destrezza, 5d6 fuoco più 5d6 radiante, metà se riesce. Con uno slot più alto, +1d6 di ciascun tipo per livello oltre il 5°. Tira i danni a mano.",
        "A 10 ft radius, 40 ft high cylinder: Dexterity save, 5d6 fire plus 5d6 radiant, half on a success. At a higher slot, +1d6 of each type per level above 5th. Roll the damage by hand.")}),
    SpellEffect("hunger_of_hadar", ("hunger-of-hadar",), ("Fame di Hadar", "Hunger of Hadar"), _SELF, {"2024": replace(_text(
        "Sfera di oscurità di 6 m che danneggia freddo e acido chi vi sta. Con uno slot più alto il danno cresce di 1d6 del tipo scelto al lancio (freddo o acido): applicalo a mano.",
        "A 20 ft sphere of darkness that deals cold and acid damage to those in it. At a higher slot the damage grows by 1d6 of the type chosen at the cast (cold or acid): apply it by hand.", MIN1, concentration=True),
        choices=(_upcast_type("cold", "acid"),)),
        "2014": _text(
        "Sfera di oscurità di 6 m, terreno difficile: chi inizia il turno al suo interno subisce 2d6 freddo; chi lo termina al suo interno fa un TS Destrezza o subisce 2d6 acido. Nessuna scalata. Tira i danni a mano.",
        "A 20 ft sphere of darkness, difficult terrain: a creature that starts its turn inside takes 2d6 cold; one that ends its turn inside makes a Dexterity save or takes 2d6 acid. No higher-slot scaling. Roll the damage by hand.", MIN1, concentration=True)}),
    SpellEffect("conjure_barrage", ("conjure-barrage",), ("Evoca Raffica", "Conjure Barrage"), _SELF, {"2014": _instant(
        "Cono di 18 m: 3d8 danni del tipo dell'arma usata, TS Destrezza per metà. Tira i danni a mano.",
        "A 60 ft cone: 3d8 damage of the used weapon's type, Dexterity save for half. Roll the damage by hand.")}),
    SpellEffect("conjure_volley", ("conjure-volley",), ("Evoca Pioggia di Armi", "Conjure Volley"), _SELF, {"2014": _instant(
        "Cilindro di 12 m: 8d8 danni del tipo dell'arma usata, TS Destrezza per metà. Tira i danni a mano.",
        "A 40 ft radius cylinder: 8d8 damage of the used weapon's type, Dexterity save for half. Roll the damage by hand.")}),
    SpellEffect("wish", ("wish",), ("Desiderio", "Wish"), _SELF, both(_instant(
        "Duplica un incantesimo fino all'8° livello oppure realizza un desiderio a discrezione del GM. Nessun effetto automatico.",
        "Duplicates a spell of up to 8th level or grants a wish at the GM's discretion. No automatic effect."))),
)
