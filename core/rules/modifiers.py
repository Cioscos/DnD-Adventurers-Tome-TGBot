"""Modificatori di classe ed effetti delle condizioni: unica fonte per ogni tiro e valore derivato.

I modificatori homebrew restano sommati dai router accanto a questi: qui non si importano.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any

from core.data.damage_types import damage_multiplier
from core.game.containers import encumbrance_level, encumbrance_variant
from core.game.item_bonuses import item_meta
from core.rules.catalog import active_features
from core.rules.edition import character_edition
from core.rules.proficiencies import is_armor_proficient
from core.rules.spell_effects import spell_state_modifiers
from core.rules.states import d20_penalty, exhaustion_level, immune_conditions
from core.rules.types import Edition, Modifier, RuleContext
from core.rules.weapons import ability_score, has_property, small_race

INCAPACITATING = frozenset({"incapacitated", "paralyzed", "petrified", "stunned", "unconscious"})

_SAVES = {"save", "death_save", "concentration"}
_CHECKS = {"skill", "ability", "initiative", "passive"}
_STR_DEX = {"strength", "dexterity"}
_STR_DEX_CON = _STR_DEX | {"constitution"}

# Tiro -> target le cui somme gli si applicano.
_FLAT_TARGET = {
    "attack": "attack", "damage": "damage", "ac": "ac", "speed": "speed", "hp_max": "hp_max",
    "initiative": "initiative", "passive": "passive", "skill": "skill", "ability": "skill",
    "reach": "reach", "save": "save", "death_save": "save", "concentration": "save", "spell_healing": "healing",
}
_FLAGS = {"advantage", "disadvantage", "auto_fail", "speed_zero", "speed_half", "speed_double", "carry_double", "fly_speed",
          "climb_speed", "swim_speed", "swim_speed_double", "fly_speed_double",
          "maximize_healing", "magic_weapon"}
_FLAG_FIELD = {"hp_max_half": "hp_half"}


@dataclass
class Applied:
    flat: int = 0
    advantage: bool = False
    disadvantage: bool = False
    auto_fail: bool = False
    min_d20: int | None = None
    crit_min: int = 20
    resistances: set[str] = field(default_factory=set)
    immunities: set[str] = field(default_factory=set)
    vulnerabilities: set[str] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)
    speed_zero: bool = False
    speed_half: bool = False
    speed_double: bool = False  # velocità raddoppiata, dopo tutte le somme (Velocità)
    hp_half: bool = False
    replace_die: int | None = None  # d20 dichiarato (Portento): nessun dado si tira
    min_total: int | None = None  # totale minimo di una prova (Potenza Indomabile)
    crit_dice: int = 0  # dadi dell'arma in più al critico (Critico Brutale)
    damage_reroll: int = 0  # i dadi dell'arma che mostrano al più questo valore si ritirano una volta (Armi Possenti)
    damage_min_die: int = 0  # i dadi dell'arma che mostrano meno di questo valore contano come questo (Armi a Due Mani 2024)
    damage_minus_die: int = 0  # un dado di queste facce tolto al danno dell'arma, minimo 1 (Ridurre)
    carry_double: bool = False
    fly_speed: bool = False
    climb_speed: bool = False  # velocità di scalare pari a quella a terra (Pantera)
    swim_speed: bool = False  # idem per nuotare (Salmone)
    swim_speed_double: bool = False  # velocità di nuotare pari al doppio di quella a terra (Adattamento Acquatico)
    fly_speed_double: bool = False  # velocità di volo pari al doppio di quella a terra già modificata (Salto Potenziato dalla Psiche)
    fly_speed_value: int = 0  # velocità di volo fissa, in piedi (Angelo Vendicatore)
    ac_base: int | None = None  # CA di base minima se non si indossa armatura (Armatura Magica: 13 + Des)
    ac_min: int | None = None  # CA totale minima (Pelle Coriacea)
    maximize_healing: bool = False  # i dadi di cura di un incantesimo valgono il massimo
    magic_weapon: bool = False  # l'arma del colpo conta come magica (Arma Consacrata)
    senses: dict[str, int] = field(default_factory=dict)  # tipo -> portata in piedi (Percezione Cieca)
    jump_bonus_ft: int | None = None  # piedi in più al salto in lungo con rincorsa (Lavoro al Secondo Piano); 0 se il privilegio c'è
    advantage_from: list[str] = field(default_factory=list)
    disadvantage_from: list[str] = field(default_factory=list)
    reroll_of: dict | None = None  # il tiro che l'Ispirazione rilancia: {"dice", "mode"}


def _medium_armor_master(char) -> bool:
    from core.rules.catalog.feats_2014 import medium_armor_master  # import locale: il catalogo usa i modificatori
    return medium_armor_master(char)


def has_state(ctx: RuleContext, key: str) -> bool:
    """Per i ``when`` dei modificatori: lo stato attivo ``key`` è in corso (Ira, Forma Selvatica...)."""
    return any(s.get("key") == key for s in ctx.char.active_states or [])


def surprised_turn(char: Any) -> bool:
    """2014: è il turno della sorpresa, la creatura non agisce né si muove né reagisce (``turn_state``, scritto dal turno).
    Un privilegio con ``acts_when_surprised`` (Istinto Ferino) la toglie finché ha lo stato richiesto (Ira)."""
    if not (getattr(char, "turn_state", None) or {}).get("surprised"):
        return False
    return not any(spec.acts_when_surprised and any(s.get("key") == spec.acts_when_surprised
                                                    for s in char.active_states or [])
                   for spec, _row in active_features(char))


def surprise_exit_features(char: Any) -> list[str]:
    """Con il turno da sorpreso in corso: i privilegi il cui «Usa» avvia lo stato che permette di agire (Ira per
    l'Istinto Ferino). Restano utilizzabili anche se la scheda è incapacitata (la UI non li spegne)."""
    surprised = surprised_turn(char)
    down = char.current_hit_points <= 0 < char.hit_points and not char.is_dead  # a 0 PF: Vendetta Ardente (``usable_at_zero_hp``)
    if not (surprised or down):
        return []
    wanted = {spec.acts_when_surprised for spec, _row in active_features(char) if spec.acts_when_surprised}
    out: list[str] = []
    for spec, row in active_features(char):
        use = spec.on_use
        if use is None:
            continue
        ctx = RuleContext(char=char, edition=character_edition(char), class_row=row, class_level=row.level)
        if down and use.usable_at_zero_hp and (use.available is None or use.available(ctx)):
            out.append(spec.key)
            continue
        if not surprised or use.state is None:
            continue
        state = use.state(ctx, {}) if callable(use.state) else use.state
        if state is not None and state.key in wanted and (use.available is None or use.available(ctx)):
            out.append(spec.key)
    return out


def is_incapacitated(char: Any) -> bool:
    """Niente azioni né reazioni: una condizione che incapacita, la sorpresa o uno stato che lo dice (``data["no_actions"]``: la Letargia 2014)."""
    return (surprised_turn(char) or any((char.conditions or {}).get(c) for c in INCAPACITATING)
            or any((s.get("data") or {}).get("no_actions") for s in char.active_states or []))


def compute_condition_effects(char: Any, edition: Edition, ctx: RuleContext) -> list[Modifier]:
    """Effetti sui tiri del personaggio. Quelli degli attacchi subiti sono del pannello Combat (Task 14)."""
    on = {k for k, v in (char.conditions or {}).items()
          if v and k != "exhaustion" and not k.startswith("custom:")} - immune_conditions(char)
    if "petrified" in on:
        on.discard("poisoned")  # 2014 veleno sospeso, 2024 immune alla condizione
    level = exhaustion_level(char)
    roll = ctx.roll
    is_2024 = edition == "2024"
    out: list[Modifier] = []

    def add(target: str, *slugs: str, value: int = 1) -> None:
        out.extend(Modifier(target, value, source=f"condition:{s}") for s in slugs)

    if roll == "attack":
        add("disadvantage", *sorted(on & {"blinded", "poisoned", "prone", "restrained"}))
        if "invisible" in on:
            add("advantage", "invisible")
        if "charmed" in on:
            add("note", "charmed")  # non può attaccare chi lo ha affascinato: l'app non sa chi è, resta una nota (2014 p.290, 2024 p.363)
    if roll in _CHECKS and "poisoned" in on:
        add("disadvantage", "poisoned")
    # Spaventato, Afferrato 2024, Accecato e Assordato sulle prove dipendono da ciò che l'app non vede:
    # sono conferme al tiro in core.rules.roll_options.
    if roll == "initiative" and is_2024:
        if "invisible" in on:
            add("advantage", "invisible")
        add("disadvantage", *sorted(on & INCAPACITATING))
    if roll in _SAVES and ctx.ability in _STR_DEX:
        add("auto_fail", *sorted(on & {"paralyzed", "petrified", "stunned", "unconscious"}))
    if roll in _SAVES and ctx.ability == "dexterity" and "restrained" in on:
        add("disadvantage", "restrained")

    zero = {"grappled", "restrained", "paralyzed", "petrified", "unconscious"}
    add("speed_zero", *sorted(on & (zero if is_2024 else zero | {"stunned"})))
    if surprised_turn(char):
        add("speed_zero", "surprised")
    if "petrified" in on:
        add("resistance:all", "petrified")
        if not is_2024:
            add("immunity:poison", "petrified")

    if (penalty := d20_penalty(char)) and (roll == "attack" or roll in _SAVES or (roll in _CHECKS and roll != "passive")):
        out.append(Modifier(_FLAT_TARGET[roll], -penalty, source="spell:returned_from_death"))
    if level:
        if is_2024:
            # La passiva parte dal bonus di abilità, che ha già il meno fisso.
            if roll == "attack" or roll in _SAVES or (roll in _CHECKS and roll != "passive"):
                add(_FLAT_TARGET[roll], "exhaustion", value=-2 * level)
            add("speed", "exhaustion", value=-5 * level)
        else:
            if roll in _CHECKS:
                add("disadvantage", "exhaustion")
            if level >= 3 and (roll == "attack" or roll in _SAVES):
                add("disadvantage", "exhaustion")
            if level >= 2:
                add("speed_half", "exhaustion")
            if level >= 4:
                add("hp_max_half", "exhaustion")
            if level >= 5:
                add("speed_zero", "exhaustion")
    return out


def _strength_required(item: Any) -> int:
    try:
        return int(item_meta(item).get("strength_req") or 0)
    except (TypeError, ValueError):
        return 0


_DWARF = re.compile(r"\b(dwarf|nan[oa])\b")


def _ignores_armor_strength(ctx: RuleContext) -> bool:
    """La colonna Forza delle armature non vale con la variante dell'ingombro (2014 pag. 176: conta solo il peso) né per il
    nano 2014, non rallentato dall'armatura pesante (pag. 28; il nano 2024 sì)."""
    return encumbrance_variant(ctx.char) or (
        ctx.edition == "2014" and bool(_DWARF.search((getattr(ctx.char, "race", None) or "").lower())))


def _armor_modifiers(ctx: RuleContext) -> list[Modifier]:
    """Armatura o scudo (R21): senza addestramento, Forza insufficiente (velocità -10 ft) e Furtività. Il blocco degli
    incantesimi è del Task 15."""
    out: list[Modifier] = []
    is_2024 = ctx.edition == "2024"
    d20 = ctx.roll == "attack" or ctx.roll in _SAVES or ctx.roll in _CHECKS
    for item in ctx.char.items or []:
        if not item.is_equipped or item.item_type not in ("armor", "shield"):
            continue
        if item.item_type == "armor":
            required = _strength_required(item)
            if required and ability_score(ctx.char, "strength") < required and not _ignores_armor_strength(ctx):
                out.append(Modifier("speed", -10, source="armor:strength"))
            if (item_meta(item).get("stealth_disadvantage") and ctx.roll == "skill" and ctx.skill == "stealth"
                    and not _medium_armor_master(ctx.char)):
                out.append(Modifier("disadvantage", 1, source="armor:stealth"))
        if is_armor_proficient(ctx.char, item):
            continue
        if item.item_type == "shield" and is_2024:
            out.append(Modifier("ac", -(ctx.char.shield_armor_class or 0), source="armor:untrained"))
        elif d20 and ctx.ability in _STR_DEX:
            out.append(Modifier("disadvantage", 1, source="armor:untrained"))
    return out


def _encumbrance_modifiers(ctx: RuleContext) -> list[Modifier]:
    """Variante dell'ingombro, 2014 p.176: oltre For x10 svantaggio su prove, attacchi e TS con For, Des o Cos."""
    if not (ctx.roll == "attack" or ctx.roll in _SAVES or ctx.roll in _CHECKS) or ctx.ability not in _STR_DEX_CON:
        return []
    return [Modifier("disadvantage", 1, source="encumbrance:heavily")] if encumbrance_level(ctx.char) == "heavily" else []


def _heavy_weapon(ctx: RuleContext) -> list[Modifier]:
    """2024: Forza o Destrezza sotto 13. 2014: creatura Piccola; una razza sconosciuta passa dalla conferma al tiro."""
    if ctx.roll != "attack" or ctx.item is None or not has_property(ctx.item, "heavy"):
        return []
    if ctx.edition == "2024":
        weak = ability_score(ctx.char, "dexterity" if ctx.attack_mode == "ranged" else "strength") < 13
    else:
        weak = small_race(ctx.char) is True
    return [Modifier("disadvantage", 1, source="weapon:heavy")] if weak else []


DWARVEN_TOUGHNESS = {"robustezza nanica", "dwarven toughness"}  # nome del tratto in races.json (it/en)


def _race_2014(ctx: RuleContext) -> list[Modifier]:
    """Le razze 2014 del wizard sono righe di testo: Robustezza Nanica dà +1 PF massimo per livello (pag. 28)."""
    if ctx.edition != "2014" or ctx.roll != "hp_max":
        return []
    from core.rules.catalog.feats import _abilities  # righe solo se caricate: niente lazy load asincrono
    if not any(not a.feature_key and (a.name or "").strip().lower() in DWARVEN_TOUGHNESS for a in _abilities(ctx.char)):
        return []
    return [Modifier("hp_max", sum(c.level or 0 for c in ctx.char.classes or []), source="race:dwarven_toughness")]


def _dodge(ctx: RuleContext) -> list[Modifier]:
    """Azione Schivata (2014 pag. 193, 2024 pag. 366): vantaggio ai TS su Destrezza fino al turno dopo; si perde con velocità 0.
    L'incapacitato chiude già lo stato."""
    if ctx.roll != "save" or ctx.ability != "dexterity" or not any(s.get("key") == "dodge" for s in ctx.char.active_states or []):
        return []
    if any((ctx.char.conditions or {}).get(c) for c in ("grappled", "restrained")):
        return []
    return [Modifier("advantage", 1, source="state:dodge")]


def _half_prof(ctx: RuleContext) -> int:
    """Mezza competenza per difetto su prove e TS, solo dove il personaggio non è già competente.
    La passiva parte dal bonus di abilità, che la comprende già."""
    if ctx.roll not in _SAVES and ctx.roll not in ("skill", "ability", "initiative"):
        return 0
    if ctx.skill and (ctx.char.skills or {}).get(ctx.skill):
        return 0
    if ctx.roll in _SAVES and ctx.ability and (ctx.char.saving_throws or {}).get(ctx.ability):
        return 0
    return ctx.char.proficiency_bonus // 2


def collect_modifiers(ctx: RuleContext) -> Applied:
    """Somma condizioni, armatura e privilegi attivi per il tiro ``ctx.roll``."""
    pairs: list[tuple[Modifier, RuleContext, str]] = [
        (m, ctx, m.source) for m in compute_condition_effects(ctx.char, ctx.edition, ctx)
    ]
    pairs += [(m, ctx, m.source) for m in [*_armor_modifiers(ctx), *_encumbrance_modifiers(ctx), *_heavy_weapon(ctx), *_race_2014(ctx), *_dodge(ctx)]]
    for spec, row in active_features(ctx.char):
        feature_ctx = replace(ctx, class_row=row, class_level=row.level)
        pairs += [(m, feature_ctx, m.source or f"feature:{spec.key}") for m in spec.modifiers]
    pairs += [(m, ctx, src) for m, src in spell_state_modifiers(ctx.char)]

    out = Applied()
    half_prof = False
    sense_plus: dict[str, int] = {}
    flat_target = _FLAT_TARGET.get(ctx.roll)
    for m, mctx, source in pairs:
        if m.when is not None and not m.when(mctx):
            continue
        counted = False
        if m.target == flat_target:
            value = m.value(mctx) if callable(m.value) else m.value
            out.flat += value
            counted = value != 0
        elif m.target == "half_prof":
            half_prof = counted = True
        elif m.target == "note":
            counted = True
        elif m.target in _FLAGS:
            setattr(out, m.target, True)
            if m.target in ("advantage", "disadvantage"):
                getattr(out, f"{m.target}_from").append(source)
            counted = m.target in ("advantage", "disadvantage", "auto_fail")
        elif m.target in _FLAG_FIELD:
            setattr(out, _FLAG_FIELD[m.target], True)
        elif m.target == "min_d20":
            out.min_d20 = max(out.min_d20 or 0, m.value(mctx) if callable(m.value) else m.value)
            counted = True
        elif m.target in ("ac_base", "ac_min"):
            if ctx.roll != "ac":  # il valore può leggere i dati della scheda: solo dove si calcola la CA (``ac_delta``)
                continue
            current = getattr(out, m.target)
            value = m.value(mctx) if callable(m.value) else m.value
            setattr(out, m.target, value if current is None else max(current, value))
            counted = True
        elif m.target == "min_total":
            out.min_total = max(out.min_total or 0, m.value(mctx) if callable(m.value) else m.value)
            counted = True
        elif m.target.startswith("sense:"):
            kind = m.target.split(":", 1)[1]
            out.senses[kind] = max(out.senses.get(kind, 0), m.value(mctx) if callable(m.value) else m.value)
            counted = False  # un senso non sta dietro nessun tiro: non è una fonte del risultato (Vista del Diavolo)
        elif m.target.startswith("sense_plus:"):  # «portata N, o +N se ce l'hai già» (Gufo, Vista Ombrale 2024): si somma
            kind = m.target.split(":", 1)[1]
            sense_plus[kind] = sense_plus.get(kind, 0) + (m.value(mctx) if callable(m.value) else m.value)
        elif m.target == "jump_bonus":
            out.jump_bonus_ft = (out.jump_bonus_ft or 0) + (m.value(mctx) if callable(m.value) else m.value)
            counted = True
        elif m.target == "fly_speed_value":
            out.fly_speed_value = max(out.fly_speed_value, m.value(mctx) if callable(m.value) else m.value)
            counted = True
        elif m.target == "crit_dice":
            out.crit_dice += m.value(mctx) if callable(m.value) else m.value
            counted = True
        elif m.target == "damage_min_die":
            out.damage_min_die = max(out.damage_min_die, m.value(mctx) if callable(m.value) else m.value)
            counted = True
        elif m.target == "damage_minus_die":
            out.damage_minus_die = max(out.damage_minus_die, m.value(mctx) if callable(m.value) else m.value)
            counted = True
        elif m.target == "damage_reroll":
            out.damage_reroll = max(out.damage_reroll, m.value(mctx) if callable(m.value) else m.value)
            counted = True
        elif m.target == "crit_min":
            out.crit_min = min(out.crit_min, m.value(mctx) if callable(m.value) else m.value)
        elif m.target.startswith("resistance:"):
            out.resistances.add(m.target.split(":", 1)[1])
        elif m.target.startswith("immunity:"):
            out.immunities.add(m.target.split(":", 1)[1])
        elif m.target.startswith("vulnerability:"):
            out.vulnerabilities.add(m.target.split(":", 1)[1])
        if counted and source and source not in out.notes:
            out.notes.append(source)
    if half_prof:
        out.flat += _half_prof(ctx)
    for kind, ft in sense_plus.items():  # la portata già posseduta: specie, altri privilegi o scritta a mano nella scheda
        manual = max((int(s.get("range_ft") or 0) for s in (getattr(ctx.char, "settings", None) or {}).get("senses") or []
                      if isinstance(s, dict) and s.get("type") == kind), default=0)
        out.senses[kind] = max(out.senses.get(kind, 0), manual) + ft
    return out


def modifiers_for(char: Any, roll: str | None, **kw: Any) -> Applied:
    return collect_modifiers(RuleContext(char=char, edition=character_edition(char), roll=roll, **kw))


def ac_delta(char: Any, ac: int, extra: int = 0) -> int:
    """Quanto le regole cambiano la CA ``ac`` della scheda: somme, CA di base senza armatura (Armatura Magica) e minimo (Pelle Coriacea).
    ``extra`` è ciò che si somma dopo (oggetti, homebrew): il minimo vale sul totale, non su ``ac``."""
    applied = modifiers_for(char, "ac")
    total = ac + applied.flat
    if applied.ac_base is not None and not any(i.is_equipped and i.item_type == "armor" for i in char.items or []):
        total += max(0, applied.ac_base - char.base_armor_class)
    if applied.ac_min is not None:
        total = max(total + extra, applied.ac_min) - extra
    return total - ac


def final_mode(player_mode: str, applied: Applied) -> str:
    """Modo scelto dal giocatore + automatici: più fonti uguali contano una volta, i due opposti si annullano."""
    advantage = player_mode == "advantage" or applied.advantage
    disadvantage = player_mode == "disadvantage" or applied.disadvantage
    if advantage == disadvantage:
        return "normal"
    return "advantage" if advantage else "disadvantage"


def rule_hp_bonus(char: Any) -> int:
    """Quanto i privilegi alzano il massimo dei PF (Resilienza Draconica): chi sale di livello o nasce li ha pieni."""
    return modifiers_for(char, "hp_max").flat


def effective_hp_max(char: Any, homebrew_bonus: int = 0, exhaustion: int | None = None) -> int:
    """PF massimi: base + homebrew + privilegi; ``exhaustion`` simula un altro livello (anteprima del riposo)."""
    applied = modifiers_for(char if exhaustion is None else _WithExhaustion(char, exhaustion), "hp_max")
    total = char.hit_points + homebrew_bonus + applied.flat
    locked = any(spec.hp_max_locked for spec, _row in active_features(char))  # Impervio alla Non Morte
    return total // 2 if applied.hp_half and not locked else total


class _WithExhaustion:
    """Il personaggio con un livello di spossatezza diverso, senza toccarne i dati."""

    def __init__(self, char: Any, level: int) -> None:
        self._char = char
        self.conditions = {**(char.conditions or {}), "exhaustion": level}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._char, name)


def effective_speed(char: Any, base: int) -> int:
    """``base`` = velocità con i bonus già sommati (homebrew, oggetti, ingombro)."""
    applied = modifiers_for(char, "speed")
    if applied.speed_zero:
        return 0
    total = (base + applied.flat) * (2 if applied.speed_double else 1)
    return max(0, total // 2 if applied.speed_half else total)


def passive_adjustment(char: Any, skill: str) -> int:
    """Passiva: +5 con vantaggio, -5 con svantaggio, più i modificatori ``passive``."""
    applied = modifiers_for(char, "passive", skill=skill)
    return applied.flat + {"advantage": 5, "disadvantage": -5, "normal": 0}[final_mode("normal", applied)]


def damage_taken_mode(char: Any, slug: str | None) -> str:
    """Come ``damage_multiplier``, con resistenze e immunità di condizioni e privilegi. Non scrive nulla."""
    applied = modifiers_for(char, None)
    mods = char.damage_modifiers if isinstance(char.damage_modifiers, dict) else {}
    if slug is None:
        return "half" if "all" in applied.resistances else "none"
    resistances = [*(mods.get("resistances") or []), *applied.resistances]
    if "all" in applied.resistances:
        resistances.append(slug)
    vulnerabilities = [*(mods.get("vulnerabilities") or []), *applied.vulnerabilities]
    if "all" in applied.vulnerabilities:
        vulnerabilities.append(slug)
    return damage_multiplier({
        "immunities": [*(mods.get("immunities") or []), *applied.immunities],
        "resistances": resistances,
        "vulnerabilities": vulnerabilities,
    }, slug)
