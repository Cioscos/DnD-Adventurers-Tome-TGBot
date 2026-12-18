"""Evocazioni 2024 con scheda «Spirit» (D-063): al lancio lo spirito diventa un compagno «summon» con la scheda calcolata dallo
slot e dalla forma scelta. Vive finché vive l'orologio ``spell_cast:<chiave>`` del lancio (concentrazione, durata): chiuso
l'orologio è nascosto, e il lancio dopo lo sostituisce. Modulo unico per la famiglia: un'evocazione nuova è una riga di ``SPIRITS``."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from core.rules.spell_effects import SPELL_CLOCK_PREFIX

SPIRIT_PREFIX = "spirit:"  # feature_key del compagno: spirit:<chiave dell'incantesimo>


@dataclass(frozen=True)
class Spirit:
    base: int  # livello dell'incantesimo
    name: str
    ac: int  # CA base, + livello dello slot
    hp: dict[str, int]  # PF base per forma
    hp_step: int  # PF per livello di slot oltre la base
    attack: str  # nome dell'attacco
    die: str
    flat: int  # danno fisso, + livello dello slot
    damage_type: str
    form_attacks: dict[str, tuple[str, str, str]] | None = None  # attacco proprio di ogni forma: (nome, dado, tipo)
    desc: str = ""  # quello che il tiro dell'attacco non fa: lo aggiunge il GM (il veleno della Puntura Velenosa)
    form_extra: dict[str, tuple[str, str, str, str]] | None = None  # un secondo attacco della forma: (nome, dado, tipo, testo)


# 2024 pag. 322: CA 11 + livello, PF 20 (Aria) o 30 (Terra, Acqua) + 5 per livello oltre il 2°, Rend metà livello: 1d8 + 4 + livello
SPIRITS: dict[str, Spirit] = {
    "summon_beast": Spirit(2, "Spirito Bestiale", 11, {"air": 20, "land": 30, "water": 30}, 5, "Rend", "1d8", 4, "piercing"),
    # 2024 pag. 326: CA 12 + livello, PF 30 + 10 per livello oltre il 3°, Lama Fatata 2d6 + 3 + livello Forza
    "summon_fey": Spirit(3, "Spirito Fatato", 12, {"fuming": 30, "mirthful": 30, "tricksy": 30}, 10, "Lama Fatata", "2d6", 3, "force"),
    # 2024 pag. 328 (D-068): CA 11 + livello, PF 30 (Spettrale, Putrido) o 20 (Scheletrico) + 10 per livello oltre il 3°,
    # attacco della forma + 3 + livello; il terrore e la paralisi dell'attacco li applica il GM
    "summon_undead": Spirit(3, "Spirito Non Morto", 11, {"ghostly": 30, "putrid": 30, "skeletal": 20}, 10, "", "", 3, "", {
        "ghostly": ("Tocco Mortale", "1d8", "necrotic"), "putrid": ("Artiglio Putrescente", "1d6", "slashing"),
        "skeletal": ("Dardo Sepolcrale", "2d4", "necrotic")}),
    # 2024 pag. 279 (D-064): CA 11 + livello, PF 30 + 10 per livello oltre il 4°, Puntura Velenosa 1d6 + 3 + livello perforanti
    # + 1d4 veleno; il Ragno ha anche il Dardo di Ragnatela 1d10 + 3 + livello contundenti a distanza
    "giant_insect": Spirit(4, "Insetto Gigante", 11, {"centipede": 30, "spider": 30, "wasp": 30}, 10, "Puntura Velenosa", "1d6", 3,
                           "piercing", desc="Portata 3 m. Più 1d4 danni da veleno.", form_extra={"spider": (
                               "Dardo di Ragnatela", "1d10", "bludgeoning",
                               "Gittata 18 m. La Velocità del bersaglio scende a 0 fino all'inizio del prossimo turno dell'insetto.")}),
}
FORM_NAMES = {"air": "Aria", "land": "Terra", "water": "Acqua", "fuming": "Furioso", "mirthful": "Gioioso", "tricksy": "Burlone",
              "ghostly": "Spettrale", "putrid": "Putrido", "skeletal": "Scheletrico", "centipede": "Centopiedi", "spider": "Ragno",
              "wasp": "Vespa"}


def spirit_gone(char: Any, comp: Any) -> bool:
    """Lo spirito di un'evocazione il cui lancio è finito: non c'è più."""
    key = (comp.feature_key or "").removeprefix(SPIRIT_PREFIX)
    return (comp.feature_key or "").startswith(SPIRIT_PREFIX) and not any(
        s.get("key") == f"{SPELL_CLOCK_PREFIX}{key}" for s in char.active_states or [])


def make_spirit(char: Any, key: str, slot: int, form: str, attack_bonus: int, half: bool = False) -> None:
    """Crea lo spirito del lancio fra i compagni (``char.companions`` caricati), togliendo quello di un lancio precedente.
    ``half``: PF dimezzati (Creature Fantasmatiche, Mago 2024 pag. 175)."""
    from core.db.models import Companion  # import locale: i modelli non servono alle regole
    spirit = SPIRITS[key]
    form = form if form in spirit.hp else next(iter(spirit.hp))
    for old in [c for c in char.companions if c.feature_key == SPIRIT_PREFIX + key]:
        char.companions.remove(old)
    hp = spirit.hp[form] + spirit.hp_step * (slot - spirit.base)
    hp = hp // 2 if half else hp
    attack, die, damage_type = (spirit.form_attacks or {}).get(form, (spirit.attack, spirit.die, spirit.damage_type))
    actions = [{"name": attack, "attack_bonus": attack_bonus, "damage_dice": f"{die}+{spirit.flat + slot}", "damage_type": damage_type,
                **({"desc": spirit.desc} if spirit.desc else {})}]
    if extra := (spirit.form_extra or {}).get(form):
        actions.append({"name": extra[0], "attack_bonus": attack_bonus, "damage_dice": f"{extra[1]}+{spirit.flat + slot}",
                        "damage_type": extra[2], "desc": extra[3]})
    char.companions.append(Companion(
        character_id=char.id, kind="summon", name=f"{spirit.name} ({FORM_NAMES.get(form, form)})",
        statblock={"form": form, "multiattack": slot // 2, "actions": actions},
        max_hp=hp, current_hp=hp, armor_class=spirit.ac + slot, feature_key=SPIRIT_PREFIX + key,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds")))
