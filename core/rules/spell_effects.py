"""Effetti degli incantesimi lanciati sui personaggi: tipi del catalogo e modificatori degli stati ``spell:<chiave>``."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from core.rules.edition import character_edition
from core.rules.types import Modifier, RollOptionSpec

SPELL_STATE_PREFIX = "spell:"
SPELL_CLOCK_PREFIX = "spell_cast:"


def roll(count: int, sides: int, bonus: int = 0) -> int:
    """``count`` dadi a ``sides`` facce più ``bonus`` (Vita Falsata, Rigenerazione, Resistenza dell'Orso)."""
    return sum(random.randint(1, sides) for _ in range(count)) + bonus


@dataclass(frozen=True)
class SpellTarget:
    kind: Literal["self", "ally", "allies", "aura"]
    count: Callable[[int], int] = lambda slot: 1  # numero massimo di bersagli per livello di slot


@dataclass(frozen=True)
class SpellChoice:
    key: str
    label: dict[str, str]
    options: Callable[[str], list[str]]  # per edizione
    inflicts: bool = True  # False: il tipo scelto è un tipo a cui si resiste (Protezione dall'Energia), non un danno inflitto
    when: tuple[str, str] | None = None  # si chiede solo se la scelta ``(chiave, valore)`` è stata fatta prima (il tipo delle Rune Esplosive del Glifo)
    per_target: bool = False  # ogni bersaglio può averne una sua: ``choices["<chiave>@<id>"]`` (Potenziamento Caratteristica 2024)
    by_slot: Callable[[int], list[str]] | None = None  # le opzioni secondo lo slot, al posto di ``options`` (Vigore Arcano: quanti Dadi Vita)


@dataclass(frozen=True)
class SpellVariant:
    # riceve i ``data`` dello stato: slot_level, choices, caster_id, caster_name, spell_key
    modifiers: Callable[[dict], tuple[Modifier, ...]] = lambda d: ()
    options: tuple[RollOptionSpec, ...] = ()
    # Opzioni dopo il colpo di un incantesimo che si lancia proprio lì (punizioni 2024): le offre chi ha l'incantesimo, senza uno stato;
    # ``data`` per l'opzione: ``spell_id``, ``spell_key``, ``edition``
    on_hit: tuple[RollOptionSpec, ...] = ()
    rounds: int | None = None
    rounds_by_slot: Callable[[int], int] | None = None  # durata in round secondo lo slot (Sortilegio, Marchio del Cacciatore)
    until_rest: Literal["long"] | None = None  # l'incantesimo dura fino a questo riposo (Aiuto: il lungo)
    concentration: bool = False
    ends_on_recast: bool = False  # un nuovo lancio di chi lo ha lanciato toglie lo stato ai bersagli di prima (Previsione, Arma Magica 2024)
    choices: tuple[SpellChoice, ...] = ()
    on_apply: Callable[[Any, dict], None] | None = None
    text: dict[str, str] | None = None
    condition: str | None = None  # condizione che lo stato impone al bersaglio e toglie quando finisce (Invisibile)
    also_conditions: tuple[str, ...] = ()  # altre condizioni imposte e tolte con ``condition`` (Morte Apparente: Accecato)
    immune_conditions: tuple[str, ...] = ()  # condizioni che il bersaglio non può avere finché dura
    ends_on: tuple[str, ...] = ("manual",)  # fini dello stato sul bersaglio (``attack`` / ``cast``: Invisibilità)
    not_self: bool = False  # il bersaglio è un'altra creatura, mai chi lancia (Vincolo di Interdizione)
    # chi porta ancora lo stato non ne è influenzato di nuovo (409 ``already_affected``): lo stato cade con il suo Riposo Lungo (Preghiera di Guarigione 2024)
    once_per_long_rest: bool = False
    max_targets: Callable[[int], int] | None = None  # sostituisce ``target.count`` quando il numero di bersagli cambia con l'edizione (Saltare 2014)
    track: bool = False  # lo stato (e l'orologio di concentrazione) esiste anche senza modificatori: effetti solo descrittivi
    # PF al lancio, per ogni bersaglio: i temporanei (il maggiore vince) e la cura (limitata al massimo, Aiuto alza prima il massimo).
    # Senza altro effetto l'incantesimo è istantaneo: nessuno stato né orologio (Vita Falsata 2024, Parola del Potere: Fortificare).
    per_target: Callable[[dict], dict] | None = None  # dati tirati per ogni bersaglio e uniti ai ``data`` dello stato (Banchetto degli Eroi: 2d10)
    temp_hp: Callable[[dict], int] | None = None
    temp_hp_ends: bool = False  # i PF temporanei dati e rimasti al bersaglio svaniscono quando lo stato finisce (Eroismo, Resistenza dell'Orso)
    heal: Callable[[dict], int] | None = None
    stabilize: bool = False  # il bersaglio vivo a 0 PF diventa stabile, senza cure (Salvare i Morenti)
    # A inizio del turno del bersaglio: ``turn_heal(data, personaggio)`` (Rigenerazione, Aura di Vita) e PF temporanei (Eroismo)
    turn_heal: Callable[[dict, Any], int] | None = None
    turn_temp_hp: Callable[[dict], int] | None = None
    clock_ends_on: tuple[str, ...] = ()  # fini dell'orologio del lanciatore oltre a concentrazione e riposo (``unconscious``: Legame di Protezione)
    ends_at_zero_temp: bool = False  # 2024: lo stato sul bersaglio finisce quando i PF temporanei sono esauriti (Armatura di Agathys)
    # Promemoria per il GM quando il bersaglio subisce danno: ``f(data, aveva_PF_temporanei) -> {"it", "en"}`` o ``None``
    retaliation: Callable[[dict, bool], dict[str, str] | None] | None = None
    needs_dc: bool = False  # la CD dei TS di chi lancia si fissa al lancio nei ``data`` dello stato (le punizioni)
    shares_damage: bool = False  # il lanciatore subisce lo stesso danno del bersaglio (Legame di Protezione)
    weapon_choice: bool = False  # il lancio sceglie un'arma non magica del bersaglio: ``choices["item_id"]`` (Arma Magica, Arma Elementale)
    weapon_kinds: tuple[str, ...] = ()  # chiavi di ``WEAPONS`` fra cui scegliere (Randello Incantato: club, quarterstaff); vuoto: qualunque arma non magica
    weapon_ability: bool = False  # l'arma scelta (senza ``weapon_choice``: ogni arma, Colpo Accurato 2024) usa la caratteristica da incantatore (``data["ability"]``, fissata al lancio) per attacco e danno
    weapon_die: Callable[[int], str] | None = None  # il dado dell'arma scelta, secondo il livello del personaggio
    on_close: Callable[[dict], dict] | None = None  # stato che lo stato sul bersaglio lascia alla fine (Velocità: la letargia), come ``data["on_close"]``
    extra_action: bool = False  # a ogni turno del bersaglio un'azione in più, limitata (Velocità)
    hurled: bool = False  # il tiro per colpire non è il lancio: si fa finché lo stato dura, con un'azione (Produrre Fiamma 2024, Lama Infuocata)
    cast_attacks: bool = False  # con ``hurled``: anche il lancio è un attacco, e finché lo stato dura si riattacca senza slot (Tocco del Vampiro)
    drain: bool = False  # chi lancia recupera PF pari alla metà del danno tirato (Tocco del Vampiro)
    # Il Colpo Senz'Armi diventa 1d6 di questo tipo con la caratteristica da incantatore (``data["ability"]``) per colpire e danni;
    # ``None`` se la scelta del lancio non dà armi naturali (Alterare Se Stesso 2024)
    natural_weapon: Callable[[dict], str | None] | None = None
    # le scelte del lancio valgono per quel bersaglio, ``f(scelte, personaggio)`` (Metamorfosi 2024: GS della Bestia non oltre il livello); 422 ``invalid_choice``
    choice_fits: Callable[[dict, Any], bool] | None = None
    hit_dice_heal: bool = False  # chi lancia spende i Dadi Vita scelti (``choices["hit_dice"]``) e recupera il totale più il modificatore da incantatore (Vigore Arcano)

    def duration(self, slot: int) -> int | None:
        """Durata in round dell'incantesimo lanciato con lo slot ``slot``."""
        return self.rounds_by_slot(slot) if self.rounds_by_slot else self.rounds


@dataclass(frozen=True)
class SpellEffect:
    key: str
    srd_index: tuple[str, ...]
    names: tuple[str, ...]  # it, en, e gli altri nomi (2024)
    target: SpellTarget
    variants: dict[str, SpellVariant] = field(default_factory=dict)  # "2014" / "2024"

    def max_targets(self, edition: str, slot: int) -> int:
        variant = self.variants.get(edition)
        return (variant.max_targets if variant and variant.max_targets else self.target.count)(slot)


def own_aura_clocks(char: Any) -> list[dict]:
    """Le aure che ``char`` proietta con un suo incantesimo in corso (orologio ``spell_cast:*`` di un incantesimo con ``target.kind == "aura"``):
    ``{spell_key, name, edition, data}``. Nessuno stato sui bersagli: chi siede alla serata le riceve da qui (``projected_auras``)."""
    from core.rules.catalog.spells import SPELL_EFFECTS  # import locale: il registro importa questo modulo

    out: list[dict] = []
    for state in char.active_states or []:
        key = str(state.get("key", ""))
        data = (state.get("data") or {}).get("state_data")
        effect = SPELL_EFFECTS.get(key[len(SPELL_CLOCK_PREFIX):]) if key.startswith(SPELL_CLOCK_PREFIX) and data else None
        if effect and effect.target.kind == "aura":
            out.append({"spell_key": effect.key, "name": state.get("name") or effect.key, "edition": data.get("edition") or character_edition(char), "data": data})
    return out


def _potency(variant: SpellVariant, data: dict) -> tuple[int, int]:
    """Fra due lanciatori dello stesso incantesimo vale il più potente: PF massimi, poi PF temporanei a inizio turno (Eroismo)."""
    return sum(m.value for m in variant.modifiers(data) if m.target == "hp_max"), variant.turn_temp_hp(data) if variant.turn_temp_hp else 0


def spell_instances(char: Any) -> list[tuple[dict, "SpellEffect", SpellVariant, dict]]:
    """Gli incantesimi che agiscono su ``char``: ``(stato, effetto, variante, data)``. Sono i suoi stati ``spell:*`` e le aure vive di incantesimi,
    sue (orologio) e dei compagni della serata (``char.party_auras``, messe dal server): una sola per incantesimo (con due lanciatori sullo stesso bersaglio, l'ultimo; per i PF massimi e i PF temporanei il più forte)."""
    from core.rules.auras import party_auras  # import locale: auras usa il catalogo
    from core.rules.catalog.spells import SPELL_EFFECTS  # import locale: il registro importa questo modulo

    by_spell: dict[str, tuple[dict, SpellEffect, SpellVariant, dict]] = {}  # due lanciatori, stesso incantesimo: vale l'ultimo
    for state in char.active_states or []:
        key = str(state.get("key", ""))
        if not key.startswith(SPELL_STATE_PREFIX):
            continue
        data = state.get("data") or {}
        effect = SPELL_EFFECTS.get(data.get("spell_key") or key[len(SPELL_STATE_PREFIX):])
        variant = effect and effect.variants.get(data.get("edition") or character_edition(char))
        if variant:
            held = by_spell.get(effect.key)
            if held and _potency(held[2], held[3]) > _potency(variant, data):
                continue  # fra due lanciatori vale il più potente (Combinare Effetti Magici, 2014 pag. 205), non il più recente
            by_spell.pop(effect.key, None)
            by_spell[effect.key] = (state, effect, variant, data)
    out = list(by_spell.values())
    seen: set[str] = set()
    for aura in [*own_aura_clocks(char), *party_auras(char, "spell")]:
        effect = SPELL_EFFECTS.get(aura["spell_key"])
        variant = effect and effect.variants.get(aura["edition"])
        if variant and aura["spell_key"] not in seen:
            seen.add(aura["spell_key"])
            out.append(({"key": SPELL_STATE_PREFIX + effect.key, "name": aura["name"]}, effect, variant, aura["data"]))
    return out


def spell_state_modifiers(char: Any) -> list[tuple[Modifier, str]]:
    """Per ogni incantesimo che agisce su ``char`` i modificatori della variante dell'edizione del lanciatore (``data["edition"]``)."""
    return [(m, f"spell:{effect.key}") for _s, effect, variant, data in spell_instances(char) for m in variant.modifiers(data)]


def spell_state_options(char: Any) -> list[tuple[RollOptionSpec, dict]]:
    """Le opzioni al tiro degli incantesimi che agiscono su ``char`` (variante dell'edizione del lanciatore), ognuna con i ``data`` del suo stato."""
    return [(o, data) for _s, _e, variant, data in spell_instances(char) for o in variant.options]


def on_hit_spell_options(char: Any) -> list[tuple[RollOptionSpec, dict]]:
    """Le opzioni dopo il colpo degli incantesimi che ``char`` ha e lancia al momento del colpo, con i loro ``data``."""
    from core.rules.catalog.spells import spell_effect  # import locale: il registro importa questo modulo
    from core.rules.edition import character_edition
    from core.rules.spellcasting import spell_stats

    edition = character_edition(char)
    out: list[tuple[RollOptionSpec, dict]] = []
    for spell in getattr(char, "spells", None) or []:
        found = spell_effect(edition, spell.srd_index, spell.name)
        if found and found[1].on_hit:
            stats = spell_stats(char, spell)
            data = {"spell_id": spell.id, "spell_key": found[0].key, "edition": edition, "save_dc": stats.save_dc if stats else 8 + char.proficiency_bonus}
            out += [(option, data) for option in found[1].on_hit]
    return out


def natural_weapon(char: Any) -> tuple[str, str] | None:
    """``(tipo di danno, caratteristica)`` delle armi naturali di un incantesimo in corso su ``char`` (Alterare Se Stesso 2024), se ci sono."""
    return next(((kind, data["ability"]) for _s, _e, variant, data in spell_instances(char)
                 if variant.natural_weapon and data.get("ability") and (kind := variant.natural_weapon(data))), None)


def enchanted_weapon(char: Any, item: Any) -> tuple[SpellVariant, dict] | None:
    """La variante e i ``data`` dell'incantesimo che ha cambiato caratteristica o dado di ``item`` (Randello Incantato), se ce n'è uno."""
    return next(((variant, data) for _s, _e, variant, data in spell_instances(char)
                 if (variant.weapon_ability or variant.weapon_die) and str((data.get("choices") or {}).get("item_id")) == str(item.id)), None)
