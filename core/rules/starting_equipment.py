"""Equipaggiamento di partenza per classe ed edizione (Task 47): oggetti inerti e monete.

Una tabella per classe ed edizione: una lista di gruppi, ogni gruppo una lista di alternative.
Un gruppo con una sola alternativa e' fisso. Ogni alternativa e' una stringa `chiave[*quantita]+...`,
con `gold:N` per le monete. Le chiavi sono indici dell'SRD (armi e armature, dati da `equipment.json`)
oppure voci di `GENERIC`. I pacchetti non sono scomposti: un oggetto generico col nome del pacchetto.
Nessun equipaggiamento automatico, nessun effetto: il giocatore equipaggia a mano.
"""
from __future__ import annotations

import json
import random
from functools import cache
from pathlib import Path
from typing import Any

from core.data.tools import TOOLS
from core.rules.types import Edition

_SRD = Path(__file__).resolve().parents[2] / "webapp" / "src" / "data" / "srd" / "equipment.json"

# chiave -> (item_type, it, en). I segnaposto «a scelta» li rinomina il giocatore.
GENERIC: dict[str, tuple[str, str, str]] = {
    "simple-weapon": ("generic", "Arma semplice a scelta", "Simple weapon of choice"),
    "simple-melee": ("generic", "Arma semplice da mischia a scelta", "Simple melee weapon of choice"),
    "martial-weapon": ("generic", "Arma da guerra a scelta", "Martial weapon of choice"),
    "martial-melee": ("generic", "Arma da guerra da mischia a scelta", "Martial melee weapon of choice"),
    "wooden-shield": ("shield", "Scudo di legno", "Wooden shield"),
    "arrows": ("ammunition", "Frecce", "Arrows"),
    "bolts": ("ammunition", "Quadrelli", "Crossbow bolts"),
    "quiver": ("generic", "Faretra", "Quiver"),
    "explorer-pack": ("generic", "Dotazione da esploratore", "Explorer's pack"),
    "dungeoneer-pack": ("generic", "Dotazione da avventuriero", "Dungeoneer's pack"),
    "priest-pack": ("generic", "Dotazione da sacerdote", "Priest's pack"),
    "scholar-pack": ("generic", "Dotazione da studioso", "Scholar's pack"),
    "burglar-pack": ("generic", "Dotazione da scassinatore", "Burglar's pack"),
    "diplomat-pack": ("generic", "Dotazione da diplomatico", "Diplomat's pack"),
    "entertainer-pack": ("generic", "Dotazione da intrattenitore", "Entertainer's pack"),
    "holy-symbol": ("generic", "Simbolo sacro", "Holy symbol"),
    "druidic-focus": ("generic", "Focus druidico", "Druidic focus"),
    "arcane-focus": ("generic", "Focus arcano", "Arcane focus"),
    "component-pouch": ("generic", "Borsa componenti", "Component pouch"),
    "instrument": ("tool", "Strumento musicale a scelta", "Musical instrument of choice"),
    "lute": ("tool", "Liuto", "Lute"),
    "artisan-or-instrument": ("tool", "Strumenti da artigiano o strumento musicale", "Artisan's tools or musical instrument"),
    "thieves-tools": ("tool", "Arnesi da scasso", "Thieves' tools"),
    "herbalism-kit": ("tool", "Kit da erborista", "Herbalism kit"),
    "spellbook": ("generic", "Libro degli incantesimi", "Spellbook"),
    "occult-book": ("generic", "Libro (sapere occulto)", "Book (occult lore)"),
    "robe": ("generic", "Veste", "Robe"),
    # Pacchetti dei background 2024 (pag. 178-185)
    "book-prayers": ("generic", "Libro (preghiere)", "Book (prayers)"),
    "book-philosophy": ("generic", "Libro (filosofia)", "Book (philosophy)"),
    "book-history": ("generic", "Libro (storia)", "Book (history)"),
    "parchment": ("generic", "Pergamena (foglio)", "Parchment (sheet)"),
    "pouch": ("generic", "Borsa", "Pouch"),
    "travelers-clothes": ("generic", "Abiti da viaggiatore", "Traveler's clothes"),
    "fine-clothes": ("generic", "Abiti raffinati", "Fine clothes"),
    "costume": ("generic", "Costume", "Costume"),
    "crowbar": ("generic", "Piede di porco", "Crowbar"),
    "mirror": ("generic", "Specchio", "Mirror"),
    "perfume": ("generic", "Profumo", "Perfume"),
    "healers-kit": ("generic", "Kit da guaritore", "Healer's kit"),
    "iron-pot": ("generic", "Pentola di ferro", "Iron pot"),
    "shovel": ("generic", "Pala", "Shovel"),
    "hooded-lantern": ("generic", "Lanterna schermabile", "Hooded lantern"),
    "manacles": ("generic", "Manette", "Manacles"),
    "bedroll": ("generic", "Sacco a pelo", "Bedroll"),
    "tent": ("generic", "Tenda", "Tent"),
    "lamp": ("generic", "Lampada", "Lamp"),
    "oil": ("generic", "Olio (fiasca)", "Oil (flask)"),
    "rope": ("generic", "Corda", "Rope"),
    "gaming-set": ("tool", "Set da gioco a scelta", "Gaming set of choice"),
}

# Peso in lb per unità delle voci con un peso unico stampato, uguale nelle due edizioni (2014 pag. 145, 150, 154; 2024
# pag. 219-223; libro degli incantesimi 2024 pag. 165). Le altre restano 0: pacchetti 2014 (non scomposti), focus, simbolo sacro
# e segnaposti «a scelta», il cui peso dipende da ciò che il giocatore sceglie.
_WEIGHT_LB: dict[str, float] = {
    "wooden-shield": 6, "arrows": 0.05, "bolts": 0.075, "quiver": 1, "component-pouch": 2, "lute": 2,
    "thieves-tools": 1, "herbalism-kit": 3, "spellbook": 3, "occult-book": 5, "robe": 4,
    "book-prayers": 5, "book-philosophy": 5, "book-history": 5, "pouch": 1, "travelers-clothes": 4, "fine-clothes": 6,
    "costume": 4, "crowbar": 5, "mirror": 0.5, "healers-kit": 3, "iron-pot": 10, "shovel": 5, "hooded-lantern": 2,
    "manacles": 6, "bedroll": 7, "tent": 20, "lamp": 1, "oil": 1,
    "rope": 5,  # solo nei background 2024: la corda del 2024 (la canapa 2014 pesa 10)
}
# 2024 pag. 223: le dotazioni hanno un peso stampato. Il 2014 (pag. 151) dà solo costo e contenuto: lì restano 0.
_PACK_WEIGHT_LB_2024: dict[str, float] = {
    "burglar-pack": 42, "diplomat-pack": 39, "dungeoneer-pack": 55, "entertainer-pack": 58.5, "explorer-pack": 55,
    "priest-pack": 29, "scholar-pack": 22,
}

# 2014 pag. 151: contenuto e costo di ogni dotazione. L'oggetto resta uno solo (non scomposto): il contenuto va nella descrizione.
_PACK_CONTENTS_2014: dict[str, tuple[str, str]] = {
    "dungeoneer-pack": (
        "12 mo: zaino, piede di porco, martello, 10 chiodi da rocciatore, 10 torce, acciarino e pietra focaia, 10 razioni, otre, 15 m di corda di canapa",
        "12 gp: backpack, crowbar, hammer, 10 pitons, 10 torches, tinderbox, 10 days of rations, waterskin, 50 feet of hempen rope"),
    "diplomat-pack": (
        "39 mo: forziere, 2 custodie per mappe e pergamene, abito pregiato, boccetta di inchiostro, pennino, lampada, 2 ampolle di olio, 5 fogli di carta, fiala di profumo, cera per sigillo, sapone",
        "39 gp: chest, 2 map or scroll cases, fine clothes, bottle of ink, ink pen, lamp, 2 flasks of oil, 5 sheets of paper, vial of perfume, sealing wax, soap"),
    "explorer-pack": (
        "10 mo: zaino, giaciglio, gavetta, acciarino e pietra focaia, 10 torce, 10 razioni, otre, 15 m di corda di canapa",
        "10 gp: backpack, bedroll, mess kit, tinderbox, 10 torches, 10 days of rations, waterskin, 50 feet of hempen rope"),
    "entertainer-pack": (
        "40 mo: zaino, giaciglio, 2 costumi, 5 candele, 5 razioni, otre, trucchi per il camuffamento",
        "40 gp: backpack, bedroll, 2 costumes, 5 candles, 5 days of rations, waterskin, disguise kit"),
    "priest-pack": (
        "19 mo: zaino, coperta, 10 candele, acciarino e pietra focaia, cassetta per le offerte, 2 cubetti di incenso, incensiere, veste, 2 razioni, otre",
        "19 gp: backpack, blanket, 10 candles, tinderbox, alms box, 2 blocks of incense, censer, vestments, 2 days of rations, waterskin"),
    "burglar-pack": (
        "16 mo: zaino, sacchetto con 1.000 sfere metalliche, 3 m di spago, campanella, 5 candele, piede di porco, martello, 10 chiodi da rocciatore, lanterna schermabile, 2 ampolle di olio, 5 razioni, acciarino e pietra focaia, otre, 15 m di corda di canapa",
        "16 gp: backpack, bag of 1,000 ball bearings, 10 feet of string, bell, 5 candles, crowbar, hammer, 10 pitons, hooded lantern, 2 flasks of oil, 5 days of rations, tinderbox, waterskin, 50 feet of hempen rope"),
    "scholar-pack": (
        "40 mo: zaino, libro di studio, boccetta d'inchiostro, pennino, 10 fogli di pergamena, sacchetto di sabbia, coltellino",
        "40 gp: backpack, book of lore, bottle of ink, ink pen, 10 sheets of parchment, little bag of sand, small knife"),
}

# 2014, Chierico (pag. 57): martello da guerra e cotta di maglia «solo se competente». La competenza dipende da dominio,
# specie e talento: l'etichetta lo dice e la scelta resta al giocatore.
_IF_PROFICIENT: dict[tuple[str, str], tuple[str, ...]] = {("2014", "cleric"): ("warhammer", "chain-mail")}

_E, _D = "explorer-pack", "dungeoneer-pack"
_S, _SM, _M, _MM = "simple-weapon", "simple-melee", "martial-weapon", "martial-melee"
_WEAPON_CHOICES = (_S, _SM, _M, _MM)
_XB = "crossbow-light+bolts*20"
_FOCUS = ("component-pouch", "arcane-focus")

Groups = tuple[tuple[str, ...], ...]

STARTING_EQUIPMENT: dict[tuple[Edition, str], Groups] = {
    ("2014", "barbarian"): (("greataxe", _MM), ("handaxe*2", _S), (_E,), ("javelin*4",)),
    ("2014", "bard"): (("rapier", "longsword", _S), ("diplomat-pack", "entertainer-pack"), ("lute", "instrument"),
                       ("leather-armor",), ("dagger",)),
    ("2014", "cleric"): (("mace", "warhammer"), ("scale-mail", "leather-armor", "chain-mail"), (_XB, _S),
                         ("priest-pack", _E), ("shield+holy-symbol",)),
    ("2014", "druid"): (("wooden-shield", _S), ("scimitar", _SM), ("leather-armor+explorer-pack+druidic-focus",)),
    ("2014", "fighter"): (("chain-mail", "leather-armor+longbow+arrows*20"), (f"{_M}+shield", f"{_M}*2"),
                          (_XB, "handaxe*2"), (_D, _E)),
    ("2014", "monk"): (("shortsword", _S), (_D, _E), ("dart*10",)),
    ("2014", "paladin"): ((f"{_M}+shield", f"{_M}*2"), ("javelin*5", _SM), ("priest-pack", _E),
                          ("chain-mail+holy-symbol",)),
    ("2014", "ranger"): (("scale-mail", "leather-armor"), ("shortsword*2", f"{_SM}*2"), (_D, _E),
                         ("longbow+quiver+arrows*20",)),
    ("2014", "rogue"): (("rapier", "shortsword"), ("shortbow+quiver+arrows*20", "shortsword"),
                        ("burglar-pack", _D, _E), ("leather-armor+dagger*2+thieves-tools",)),
    ("2014", "sorcerer"): ((_XB, _S), _FOCUS, (_D, _E), ("dagger*2",)),
    ("2014", "warlock"): ((_XB, _S), _FOCUS, ("scholar-pack", _D), (f"leather-armor+{_S}+dagger*2",)),
    ("2014", "wizard"): (("quarterstaff", "dagger"), _FOCUS, ("scholar-pack", _E), ("spellbook",)),
    ("2024", "barbarian"): (("greataxe+handaxe*4+explorer-pack+gold:15", "gold:75"),),
    ("2024", "bard"): (("leather-armor+dagger*2+instrument+entertainer-pack+gold:19", "gold:90"),),
    ("2024", "cleric"): (("chain-shirt+shield+mace+holy-symbol+priest-pack+gold:7", "gold:110"),),
    ("2024", "druid"): (("leather-armor+shield+sickle+druidic-focus+explorer-pack+herbalism-kit+gold:9", "gold:50"),),
    ("2024", "fighter"): (("chain-mail+greatsword+flail+javelin*8+dungeoneer-pack+gold:4",
                           "studded-leather-armor+scimitar+shortsword+longbow+arrows*20+quiver+dungeoneer-pack+gold:11",
                           "gold:155"),),
    ("2024", "monk"): (("spear+dagger*5+artisan-or-instrument+explorer-pack+gold:11", "gold:50"),),
    ("2024", "paladin"): (("chain-mail+shield+longsword+javelin*6+holy-symbol+priest-pack+gold:9", "gold:150"),),
    ("2024", "ranger"): (("studded-leather-armor+scimitar+shortsword+longbow+arrows*20+quiver+druidic-focus"
                          "+explorer-pack+gold:7", "gold:150"),),
    ("2024", "rogue"): (("leather-armor+dagger*2+shortsword+shortbow+arrows*20+quiver+thieves-tools"
                         "+burglar-pack+gold:8", "gold:100"),),
    ("2024", "sorcerer"): (("spear+dagger*2+arcane-focus+dungeoneer-pack+gold:28", "gold:50"),),
    ("2024", "warlock"): (("leather-armor+sickle+dagger*2+arcane-focus+occult-book+scholar-pack+gold:15", "gold:100"),),
    ("2024", "wizard"): (("dagger*2+quarterstaff+robe+spellbook+scholar-pack+gold:5", "gold:55"),),
}

# 2014, p.143: ricchezza di partenza in alternativa all'equipaggiamento. classe -> (dadi d4, moltiplicatore in mo).
STARTING_WEALTH: dict[str, tuple[int, int]] = {
    "barbarian": (2, 10), "druid": (2, 10), "sorcerer": (3, 10), "rogue": (4, 10), "wizard": (4, 10), "warlock": (4, 10),
    "bard": (5, 10), "cleric": (5, 10), "fighter": (5, 10), "paladin": (5, 10), "ranger": (5, 10), "monk": (5, 1),
}


def starting_wealth(edition: str, class_key: str) -> dict[str, Any] | None:
    """`{"dice": "5d4", "multiplier": 10}` per le classi 2014; `None` nel 2024 e per le classi custom."""
    entry = STARTING_WEALTH.get(class_key) if edition != "2024" else None
    return {"dice": f"{entry[0]}d4", "multiplier": entry[1]} if entry else None


def roll_starting_wealth(class_key: str) -> int:
    """Monete d'oro tirate per la classe 2014 (`KeyError` se non ha la tabella)."""
    n, mult = STARTING_WEALTH[class_key]
    return sum(random.randint(1, 4) for _ in range(n)) * mult


@cache
def _srd() -> dict[str, dict[str, Any]]:
    return {e["index"]: e for e in json.loads(_SRD.read_text(encoding="utf-8"))["items"]}


def _parse(alt: str) -> tuple[list[tuple[str, int]], int]:
    """Alternativa -> (oggetti `(chiave, quantita)`, oro)."""
    items: list[tuple[str, int]] = []
    gold = 0
    for token in alt.split("+"):
        if token.startswith("gold:"):
            gold += int(token[5:])
            continue
        key, _, qty = token.partition("*")
        if key not in GENERIC and key not in TOOLS and key not in _srd():
            raise KeyError(key)
        items.append((key, int(qty or 1)))
    return items, gold


def _item(key: str, qty: int, lang: str, edition: str) -> dict[str, Any]:
    """Riga di inventario: dati dell'SRD per armi e armature, oggetto generico per il resto."""
    if key in GENERIC or key in TOOLS:
        kind, it, en = GENERIC[key] if key in GENERIC else ("tool", TOOLS[key].it, TOOLS[key].en)
        # U8: l'arma «a scelta» porta la categoria: l'inventario la fa sostituire con un'arma del catalogo
        meta = {"ac_bonus": 2} if kind == "shield" else {"choice": key} if key in _WEAPON_CHOICES else None
        weight = _PACK_WEIGHT_LB_2024.get(key, 0) if edition == "2024" else 0
        row = {"name": it if lang == "it" else en, "item_type": kind, "quantity": qty,
               "weight": float(_WEIGHT_LB.get(key, weight)), "item_metadata": meta}
        if edition != "2024" and key in _PACK_CONTENTS_2014:
            row["description"] = _PACK_CONTENTS_2014[key][0 if lang == "it" else 1]
        return row
    e = _srd()[key]
    meta: dict[str, Any] = {"srd_index": key}
    if e.get("armor_type") == "shield":
        kind, meta["ac_bonus"] = "shield", e.get("ac_value", 2)
    elif e.get("armor_type"):
        kind = "armor"
        meta.update(armor_type=e["armor_type"], ac_value=e.get("ac_value", 10),
                    stealth_disadvantage=bool(e.get("stealth_disadvantage")), strength_req=e.get("strength_req", 0))
    else:
        kind = "weapon"
        dice = e.get("damage_dice") or "1d6"
        meta.update(damage_dice=f"{dice}d1" if dice.isdigit() else dice,
                    damage_type=f"dmg_{e.get('damage_type', 'slashing')}",
                    weapon_type=e.get("weapon_range", "melee"), properties=e.get("properties", []))
        if e.get("versatile_dice"):
            meta["versatile_dice"] = e["versatile_dice"]
        if e.get("weapon_category"):
            meta["weapon_category"] = e["weapon_category"]
    return {"name": e["name"].get(lang) or e["name"]["en"], "item_type": kind,
            "quantity": qty if kind == "weapon" else 1, "weight": float(e.get("weight_lb", 0)), "item_metadata": meta}


def starting_groups(edition: str, class_key: str) -> Groups:
    """Gruppi di scelta; vuoto per una classe custom."""
    return STARTING_EQUIPMENT.get(("2024" if edition == "2024" else "2014", class_key), ())


def describe(edition: str, class_key: str, lang: str) -> list[list[str]]:
    """Etichette delle alternative di ogni gruppo, nella lingua richiesta."""
    out: list[list[str]] = []
    conditional = _IF_PROFICIENT.get(("2024" if edition == "2024" else "2014", class_key), ())
    for group in starting_groups(edition, class_key):
        labels = []
        for alt in group:
            items, gold = _parse(alt)
            parts = [f"{r['quantity']}x {r['name']}" if r["quantity"] > 1 else r["name"]
                     for r in (_item(k, q, lang, edition) for k, q in items)]
            if gold:
                parts.append(f"{gold} mo" if lang == "it" else f"{gold} gp")
            label = ", ".join(parts)
            if alt in conditional:
                label += " (solo se competente)" if lang == "it" else " (only if proficient)"
            labels.append(label)
        out.append(labels)
    return out


def resolve(edition: str, class_key: str, picks: list[int], lang: str) -> tuple[list[dict[str, Any]], int]:
    """Scelte (una alternativa per gruppo) -> righe di inventario e oro. `ValueError` se non valide."""
    groups = starting_groups(edition, class_key)
    if not groups or len(picks) != len(groups) or any(not 0 <= p < len(g) for p, g in zip(picks, groups)):
        raise ValueError("invalid_starting_equipment")
    return _rows([group[pick] for pick, group in zip(picks, groups)], lang, edition)


def resolve_package(alt: str, lang: str) -> tuple[list[dict[str, Any]], int]:
    """Una stringa di pacchetto (es. quello di un background 2024) -> righe di inventario e oro."""
    return _rows([alt], lang, "2024")


def _rows(alts: list[str], lang: str, edition: str) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    total_gold = 0
    for alt in alts:
        items, gold = _parse(alt)
        total_gold += gold
        for key, qty in items:
            row = _item(key, qty, lang, edition)
            # Stessa riga da gruppi diversi (due pugnali): una riga sola, quantita' sommata.
            same = next((r for r in rows if r["name"] == row["name"] and r["item_metadata"] == row["item_metadata"]), None)
            if same:
                same["quantity"] += row["quantity"]
            else:
                rows.append(row)
    # Poche armi (due asce) = una riga ciascuna, cosi' si impugnano una per mano; le pile (giavellotti, dardi) restano.
    out: list[dict[str, Any]] = []
    for r in rows:
        n = r["quantity"] if r["item_type"] == "weapon" and r["quantity"] <= 2 else 1
        out += [{**r, "quantity": r["quantity"] // n} for _ in range(n)]
    return out, total_gold


ASSASSIN_KITS_FLAG = "assassin_kits_given"
_KITS = (("Kit da travestimento", "Disguise Kit", 3.0), ("Kit da avvelenatore", "Poisoner's Kit", 2.0))  # 2024 pag. 220-221


def grant_assassin_kits(char, lang: str) -> None:
    """Assassino 2024 (Strumenti dell'Assassino): i due kit entrano in inventario, inerti, una volta sola."""
    from core.db.models import Item
    from core.rules.edition import character_edition
    if (char.settings or {}).get(ASSASSIN_KITS_FLAG) or character_edition(char) != "2024":
        return
    if not any(c.subclass_key == "assassin" for c in char.classes):
        return
    for it, en, lb in _KITS:
        char.items.append(Item(name=it if lang == "it" else en, item_type="tool", quantity=1, weight=lb))
    char.settings = {**(char.settings or {}), ASSASSIN_KITS_FLAG: True}
    char.recalculate_encumbrance()
