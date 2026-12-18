"""Stati attivi dei privilegi, funzioni pure su ``Character.active_states`` (nessun import da ``api/``)."""
from __future__ import annotations

from typing import Any

from core.rules.edition import character_edition
from core.rules.spell_effects import SPELL_CLOCK_PREFIX, SPELL_STATE_PREFIX, _potency
from core.rules.types import StateSpec


def get_states(char: Any) -> list[dict]:
    return list(char.active_states or [])


def has_state(char: Any, key: str) -> bool:
    return any(s.get("key") == key for s in char.active_states or [])


CAST_ONCE = "cast_once:"  # turn_state: un bonus già preso da un lancio, ``cast_once:<bonus>:<incantesimo>``; vive quanto il lancio (D-051)


def cast_once(bonus: str, spell: Any) -> str:
    return f"{CAST_ONCE}{bonus}:{spell.id}"


def drop_cast_once(char: Any, spell_id: int | None) -> None:
    """Un nuovo lancio, o la fine della concentrazione, chiude quello di prima: i suoi bonus si riaprono."""
    turn = char.turn_state or {}
    if any(k.startswith(CAST_ONCE) and k.endswith(f":{spell_id}") for k in turn):
        char.turn_state = {k: v for k, v in turn.items() if not (k.startswith(CAST_ONCE) and k.endswith(f":{spell_id}"))}


def state_conditions(state: dict) -> dict[str, bool]:
    """Le condizioni che uno stato impone, ognuna con «c'era già»: quella principale e le ``also_conditions``."""
    main = {state["condition"]: state.get("condition_was_on", False)} if state.get("condition") else {}
    return {**main, **(state.get("also_conditions") or {})}


def begin_state(char: Any, spec: StateSpec, feature_key: str, name: str | None = None) -> dict:
    """Avvia lo stato; se la chiave è già attiva lo rinnova. ``name``: come lo chiama il giocatore (``None``: nome generico)."""
    state = {"key": spec.key, "feature_key": feature_key, "rounds_left": spec.rounds,
             "ends_on": list(spec.ends_on), "data": dict(spec.data), "name": name,
             "blocks_casting": spec.blocks_casting, "exhaustion_on_end": spec.exhaustion_on_end,
             "immune_conditions": list(spec.immune_conditions), "end_slot": spec.end_slot}
    if spec.condition:
        # rinnovare lo stato non cambia di chi era l'invisibilità: la prima volta ricorda se c'era già
        previous = next((s for s in get_states(char) if s.get("key") == spec.key and s.get("condition")), None)
        wanted = (spec.condition, *spec.also_conditions)
        before = state_conditions(previous) if previous else {}
        # accesa da un altro stato: c'era già solo se c'era già per quello (ogni effetto ha la sua durata, 2014 pag. 290)
        imposed = {c: w for s in get_states(char) if s.get("key") != spec.key for c, w in state_conditions(s).items()}
        was = {c: before.get(c, imposed.get(c, bool((char.conditions or {}).get(c)))) for c in wanted}
        state.update(condition=spec.condition, condition_was_on=was[spec.condition])
        if spec.also_conditions:
            state["also_conditions"] = {c: was[c] for c in spec.also_conditions}
        from core.rules.catalog._common import INCAPACITATING  # import locale: il catalogo importa questo modulo
        if any(c in INCAPACITATING and not (char.conditions or {}).get(c) for c in wanted):
            state["data"]["drops_concentration"] = True  # incapacitato: la concentrazione cade (2014 pag. 203), la chiude il flush
        char.conditions = {**(char.conditions or {}), **{c: True for c in wanted}}
    char.active_states = [*(s for s in get_states(char) if s.get("key") != spec.key), state]
    return state


def _spell_potency(char: Any, key: str, data: dict) -> tuple[int, int]:
    from core.rules.catalog.spells import SPELL_EFFECTS  # import locale: il catalogo importa questo modulo
    effect = SPELL_EFFECTS.get(data.get("spell_key") or key[len(SPELL_STATE_PREFIX):])
    variant = effect and effect.variants.get(data.get("edition") or character_edition(char))
    return _potency(variant, data) if variant else (0, 0)


def begin_spell_state(char: Any, spec: StateSpec, feature_key: str, name: str | None = None) -> dict:
    """Come ``begin_state`` per uno stato ``spell:*``: uno stato per coppia (incantesimo, lanciatore). Quello di un altro lanciatore
    resta (finisce col suo orologio) e il nuovo, ultimo nell'elenco, è quello che i lettori applicano. Lo stesso lanciatore che lo
    rilancia più debole non toglie il più potente (2014 pag. 205, 2024 pag. 238: vale il bonus più alto, non l'ultimo)."""
    caster = spec.data.get("caster_id")
    mine = next((s for s in get_states(char) if s.get("key") == spec.key and (s.get("data") or {}).get("caster_id") == caster), None)
    if mine and _spell_potency(char, spec.key, mine.get("data") or {}) > _spell_potency(char, spec.key, spec.data):
        # shortcut: un orologio per lanciatore, il più potente dura quanto il nuovo lancio; servirebbero due orologi se le durate differiscono
        return mine
    others = [s for s in get_states(char) if s.get("key") == spec.key and (s.get("data") or {}).get("caster_id") != caster]
    state = begin_state(char, spec, feature_key, name)
    if others:
        char.active_states = [*others, *char.active_states]  # ``begin_state`` li aveva tolti
    if mine and (given := (mine.get("data") or {}).get("temp_given")):  # i PF temporanei del lancio di prima restano, e finiscono con questo
        note_spell_temp_hp(char, spec.key, given, caster)
    return state


def free_cast_state(char: Any, spell: Any) -> dict | None:
    """Lo stato attivo che autorizza a lanciare ``spell`` senza slot (``data["free_cast"]`` = ``srd_index``): R43.
    L'autorizzazione sta sul server e si chiude col lancio."""
    key = getattr(spell, "srd_index", None)
    return next((s for s in char.active_states or [] if key and (s.get("data") or {}).get("free_cast") == key), None)


def immune_conditions(char: Any) -> set[str]:
    """Condizioni che gli stati attivi e i privilegi (Interdizione della Natura) impediscono, sospendendo quelle già presenti."""
    from core.rules.catalog import active_features  # import locale: il catalogo importa questo modulo
    from_states = {c for s in char.active_states or [] for c in s.get("immune_conditions") or []}
    specs = [spec for spec, _row in active_features(char)]
    conscious = is_conscious(char) if any(s.needs_conscious for s in specs) else True
    return from_states | {c for spec in specs if conscious or not spec.needs_conscious for c in spec.condition_immunities}


def is_conscious(char: Any) -> bool:
    """Cosciente: vivo, con almeno 1 PF e non Privo di sensi (le aure del paladino valgono solo così). Nel 2024 le aure
    sono inattive con qualunque condizione che incapacita (Aura di Protezione), non solo a 0 PF."""
    from core.rules.catalog._common import INCAPACITATING  # import locale: il catalogo importa questo modulo
    from core.rules.edition import character_edition
    conditions = char.conditions or {}
    if getattr(char, "is_dead", False) or (char.current_hit_points or 0) <= 0 or conditions.get("unconscious"):
        return False
    return not (character_edition(char) == "2024" and any(conditions.get(c) for c in INCAPACITATING))


def casting_blocked_by(char: Any) -> bool:
    return any(s.get("blocks_casting") for s in char.active_states or [])


STOLEN_SPELL = "stolen:"  # prefisso dello `srd_index` di un incantesimo rubato (Ladro di Incantesimi); lo stato lo ricorda in `data`


def drop_stolen_spells(char: Any, closed: list[dict]) -> None:
    """Gli incantesimi rubati da uno stato appena chiuso si tolgono dalla scheda (l'eliminazione la fa la cascata sulla
    relazione). Se gli incantesimi non sono caricati si salta: la sincronizzazione del catalogo li toglie comunque."""
    tags = {(s.get("data") or {}).get("stolen_spell") for s in closed} - {None}
    orm = getattr(char, "_sa_instance_state", None)
    if not tags or (orm is not None and "spells" in orm.unloaded) or getattr(char, "spells", None) is None:
        return
    char.spells[:] = [sp for sp in char.spells if sp.srd_index not in tags]


def settle_closed(char: Any, closed: list[dict]) -> None:
    """Ciò che lasciano gli stati appena chiusi: la spossatezza dichiarata, la fine della condizione che imponevano e gli
    incantesimi che avevano portato."""
    charge_exhaustion(char, closed)
    drop_stolen_spells(char, closed)
    release_given_temp_hp(char, closed)
    drop_spell_temp_hp(char, closed)
    release_given_spells(char, closed)
    release_suspended(char, closed)
    end_extra_action(char, closed)
    close_wild_shape_rows(char, closed)
    for s in closed:  # alla fine dello stato resta ciò che dichiarava (la cura di fine illusione, Duplicato Migliorato)
        offer = (s.get("data") or {}).get("on_close")
        if offer and not any(x.get("key") == s.get("key") for x in char.active_states or []):  # un altro lanciatore la tiene ancora (Velocità): l'effetto non è finito
            begin_state(char, StateSpec(offer["key"], ends_on=tuple(offer["ends_on"]), data=offer.get("data") or {}, condition=offer.get("condition")),
                        s["feature_key"], offer.get("name"))
    gone = {c for s in closed for c, was_on in state_conditions(s).items() if not was_on}
    gone -= {c for s in char.active_states or [] for c in state_conditions(s)}  # un altro stato la impone ancora
    if gone:
        char.conditions = {**(char.conditions or {}), **{c: False for c in gone}}


def close_wild_shape_rows(char: Any, closed: list[dict]) -> None:
    """Finito lo stato «wild_shape» la forma non è più attiva: la riga si chiude qui, nelle scritture, così le letture non devono
    ripararla. Solo se i compagni sono già caricati (altrimenti la lettura la tratta comunque come chiusa)."""
    if any(s.get("key") == "wild_shape" for s in closed):
        for c in char.__dict__.get("companions") or ():
            if c.kind == "wild_shape":
                c.is_active = False


def end_extra_action(char: Any, closed: list[dict]) -> None:
    """Velocità finisce nel turno in corso: l'azione extra che aveva dato a questo turno (``turn_state["haste_action"]``) non resta."""
    from core.rules.catalog.spells import SPELL_EFFECTS  # import locale: il registro importa i tipi degli incantesimi
    turn = getattr(char, "turn_state", None) or {}
    if not turn.get("haste_action"):
        return
    for s in closed:
        if any(x.get("key") == s.get("key") for x in char.active_states or []):
            continue  # la Velocità di un altro lanciatore dà ancora l'azione extra
        effect = SPELL_EFFECTS.get((s.get("data") or {}).get("spell_key"))
        variant = effect and effect.variants.get((s.get("data") or {}).get("edition") or character_edition(char))
        if variant and variant.extra_action and str(s.get("key", "")).startswith(SPELL_STATE_PREFIX):
            char.turn_state = {**turn, "extra_actions": max(0, int(turn.get("extra_actions") or 0) - 1), "haste_action": False}
            return


def release_given_temp_hp(char: Any, closed: list[dict]) -> None:
    """I PF temporanei che chi ha avviato questi stati ha consegnato ad altri svaniscono con lo stato: li segna da togliere."""
    settings = getattr(char, "settings", None) or {}
    given = dict(settings.get(TEMP_GIVEN) or {})
    gone = [entry for s in closed for entry in given.pop(s.get("key"), [])]
    if gone:
        char.settings = {**settings, TEMP_GIVEN: given, TEMP_RELEASE: [*(settings.get(TEMP_RELEASE) or []), *gone]}


def note_spell_temp_hp(char: Any, state_key: str, amount: int, caster_id: int | None = None) -> None:
    """Lo stato ``state_key`` di ``char`` (di ``caster_id``, se indicato) ricorda i PF temporanei che ha appena dato (l'ultimo valore vince)."""
    char.active_states = [{**s, "data": {**(s.get("data") or {}), "temp_given": amount}}
                          if s.get("key") == state_key and (caster_id is None or (s.get("data") or {}).get("caster_id") == caster_id) else s
                         for s in char.active_states or []]


def keep_manual_temp_hp(char: Any) -> None:
    """I PF temporanei sono ora quelli impostati a mano: nessun effetto in corso li toglie più quando finisce (D-039)."""
    char.active_states = [{**s, "data": {k: v for k, v in s["data"].items() if k != "temp_given"}}
                          if (s.get("data") or {}).get("temp_given") else s for s in char.active_states or []]
    settings = {k: v for k, v in (char.settings or {}).items() if k != TEMP_MANUAL}
    char.settings = {**settings, TEMP_MANUAL: char.temp_hp} if char.temp_hp else settings


def drop_spell_temp_hp(char: Any, closed: list[dict]) -> None:
    """Alla fine di un incantesimo i PF temporanei che aveva dato svaniscono, ma solo se non superano quanto diede: se ora ne ha di più
    alti da un'altra fonte restano. shortcut: un valore uguale o minore preso dopo da un'altra fonte svanisce insieme a questo."""
    given = [g for g in ((s.get("data") or {}).get("temp_given") for s in closed) if g]
    temp = getattr(char, "temp_hp", 0) or 0
    if given and 0 < temp <= max(given):
        char.temp_hp = 0
        # ricordati per l'annullo (``regrant_spells``) e per lo storico (il flush scrive la riga: qui non c'è una sessione)
        dropped = {s["key"]: {"caster_id": (s.get("data") or {}).get("caster_id"), "amount": temp, "name": s.get("name"), "logged": False}
                   for s in closed if (s.get("data") or {}).get("temp_given")}
        settings = getattr(char, "settings", None) or {}  # le voci d'altri incantesimi non ancora annullate restano
        char.settings = {**settings, SPELL_TEMP_DROPPED: {**(settings.get(SPELL_TEMP_DROPPED) or {}), **dropped}}


def forget_spell_temp_drop(char: Any, key: str | None = None, restored: bool = False) -> None:
    """La voce di ``SPELL_TEMP_DROPPED`` per lo stato ``key`` (tutte con ``None``) non serve più: un nuovo lancio, l'annullo o il riposo lungo.

    Una voce di cui il flush non ha ancora scritto la riga di storico (la fine e il nuovo lancio cadono nello stesso salvataggio) resta
    come ``log_only``: il flush la scrive e la toglie, e nessun annullo la ridà. ``restored``: i PF sono tornati, niente riga."""
    settings = getattr(char, "settings", None) or {}
    dropped = settings.get(SPELL_TEMP_DROPPED)
    if dropped and (key is None or key in dropped):
        pending = {k: {**v, "log_only": True} for k, v in dropped.items()
                   if not restored and not v.get("logged") and (key is None or k == key)}
        left = {**{k: v for k, v in dropped.items() if key is not None and k != key}, **pending}
        char.settings = {**{k: v for k, v in settings.items() if k != SPELL_TEMP_DROPPED}, **({SPELL_TEMP_DROPPED: left} if left else {})}


def release_given_spells(char: Any, closed: list[dict]) -> None:
    """Gli effetti che chi lancia ha dato ad altri con un incantesimo finiscono con il suo orologio ``spell_cast:*``: i bersagli
    passano in ``SPELL_RELEASE``, che il flush della richiesta applica togliendo loro lo stato ``spell:*``."""
    settings = getattr(char, "settings", None) or {}
    given = dict(settings.get(SPELL_GIVEN) or {})
    gone = [{"id": t, "key": SPELL_STATE_PREFIX + s["key"][len(SPELL_CLOCK_PREFIX):]}
            for s in closed if str(s.get("key")).startswith(SPELL_CLOCK_PREFIX) for t in given.pop(s["key"], [])]
    if gone:
        char.settings = {**settings, SPELL_GIVEN: given, SPELL_RELEASE: [*(settings.get(SPELL_RELEASE) or []), *gone]}


def release_suspended(char: Any, closed: list[dict]) -> None:
    """Le condizioni sospese da chi lancia (Calmare Emozioni) tornano quando la concentrazione, da qualunque via, chiude lo stato:
    passano in ``COND_RELEASE``, che il flush della richiesta applica ai riceventi."""
    settings = getattr(char, "settings", None) or {}
    held = settings.get(SUSPENDED_KEY)
    if held and any(s.get("key") == SUSPENDED_KEY for s in closed):
        char.settings = {**{k: v for k, v in settings.items() if k != SUSPENDED_KEY}, COND_RELEASE: [*(settings.get(COND_RELEASE) or []), *held]}


def item_spell_held(char: Any) -> dict:
    """Incantesimo di un oggetto o privilegio su cui ``char`` si concentra; vuoto se non c'è o è illeggibile (vecchi import)."""
    held = (char.settings or {}).get("concentration_item_spell")
    if not isinstance(held, dict):
        return {}
    return {k: v for k, v in held.items() if isinstance(v, str if k in ("name", "feature_key") else int)}


def charge_exhaustion(char: Any, closed: list[dict]) -> None:
    """Gli stati appena chiusi lasciano la spossatezza che dichiaravano (Frenesia). Al 6° livello si muore.

    shortcut: nessuna riga di cronologia (gli stati si chiudono anche dove non c'è una sessione di database)."""
    levels = sum(int(s.get("exhaustion_on_end") or 0) for s in closed)
    if not levels:
        return
    conditions = dict(char.conditions or {})
    current = conditions.get("exhaustion", 0)
    new = min(6, (int(current) if isinstance(current, (int, bool)) else 0) + levels)
    char.conditions = {**conditions, "exhaustion": new}
    if new >= 6:
        char.is_dead = True


RETURNED_FROM_DEATH = "returned_from_death"  # Rianimare Morti / Resurrezione: data["d20_penalty"] ai d20, -1 a ogni riposo lungo


def d20_penalty(char: Any) -> int:
    """Penalità ai d20 di chi è tornato dalla morte (2014 pag. 270, 2024 pag. 310 e 312)."""
    return max((int((s.get("data") or {}).get("d20_penalty") or 0) for s in char.active_states or [] if s.get("key") == RETURNED_FROM_DEATH), default=0)


def exhaustion_level(char: Any) -> int:
    """Livello di spossatezza della scheda (0 se assente o non numerico)."""
    value = (char.conditions or {}).get("exhaustion", 0)
    return int(value) if isinstance(value, (int, bool)) else 0


def restore_exhaustion(char: Any, level: int) -> None:
    """Rimette la spossatezza com'era prima di un'operazione annullata."""
    conditions = {k: v for k, v in (char.conditions or {}).items() if k != "exhaustion"}
    char.conditions = {**conditions, "exhaustion": level} if level else conditions


ZERO_HP_USES = "zero_hp_save_uses"  # settings: {feature_key: usi dal riposo}


# settings, scritti dal server. TEMP_GIVEN: {chiave dello stato: [{"id": ricevente, "amount": PF}]} dei PF temporanei consegnati che
# svaniscono con quello stato (Forza Vivificante e l'Ira); alla chiusura dello stato passano in TEMP_RELEASE, che il flush della
# richiesta (``api.services.effects``) applica ai riceventi. Gli id valgono solo in questo database.
TEMP_GIVEN, TEMP_RELEASE = "temp_hp_given", "temp_hp_release"
TEMP_MANUAL = "temp_hp_manual"  # settings del ricevente: PF temporanei impostati a mano, che la fine degli effetti non toglie (D-039)
# PF temporanei tolti al ricevente dalla fine di un incantesimo: {chiave dello stato: {caster_id, amount, name, logged}}, per ridarli con l'annullo.
SPELL_TEMP_DROPPED = "spell_temp_dropped"
# Effetti di incantesimi dati ad altri. SPELL_GIVEN: {"spell_cast:<chiave>": [id dei bersagli]}; alla chiusura dell'orologio passano in
# SPELL_RELEASE ([{"id", "key"}]), che il flush toglie ai bersagli solo se lo stato è ancora di chi lancia (``data["caster_id"]``).
SPELL_GIVEN, SPELL_RELEASE = "spell_given", "spell_release"
# Tipo di danno scelto all'ultimo lancio, per incantesimo: {chiave dell'effetto: tipo}. Il tiro di danno legge la voce del proprio incantesimo; un lancio scrive (o toglie) solo la sua.
SPELL_CAST_TYPE = "spell_cast_type"
# Sul bersaglio: [{"caster_id", "key"}] degli stati ``spell:*`` spesi da un'opzione (Guida e Resistenza 2014: «poi l'incantesimo termina»);
# il flush chiude la concentrazione e l'orologio di chi ha lanciato. Con ``target_only`` (Invisibilità) solo se era l'ultimo bersaglio.
SPELL_SPENT = "spell_spent"
# Condizioni sospese (Calmare Emozioni). Su chi lancia: stato ``SUSPENDED_KEY`` che finisce con la concentrazione e, in settings,
# ``SUSPENDED_KEY``: [{"id": ricevente, "conditions": [...]}] che alla chiusura passano in ``COND_RELEASE``. Sul ricevente
# ``SUSPENDED_ON``: {condizione: id di chi la sospende}, cancellato se la condizione cambia per altra via (allora non torna).
SUSPENDED_KEY, COND_RELEASE, SUSPENDED_ON = "suspended_conditions", "conditions_release", "conditions_suspended_on"
# {condizione: riga di durata, TS e fonte tolta con la sospensione}: torna con la condizione
SUSPENDED_EFFECTS = "conditions_suspended_effects"
# su chi lancia: [{"id", "conditions"}] tornate con l'ultima fine della concentrazione; un annullo le sospende di nuovo
SUSPENDED_BACK = "conditions_suspended_back"
# sul ricevente: {condizione tornata: id di chi la sospendeva}, tolta se la condizione cambia (allora un annullo non la sospende)
RETURNED_FROM = "conditions_returned_from"
ALLY_EXCLUSIVE = "ally_exclusive"  # settings: {chiave del privilegio: id del personaggio che ha il suo stato}, scritto dal server
EXCLUSIVE_TARGETS = "exclusive_targets"  # settings: {chiave dell'effetto: ["combatant", 3] | ["character", 7]}, l'ultimo bersaglio (``TargetEffect.exclusive``)


TARGET_IMMUNITY = "target_immunity"  # settings: {chiave dell'effetto: ["combatant:3", "character:7"]}
# Effetti la cui immunità il riposo lungo non chiude: «se il TS riesce, non si può più usare contro quella creatura»
# (Comandare Non Morti 2014, pag. 88)
LASTING_IMMUNITY = frozenset({"wizard.command_undead"})


def target_key(combatant: Any) -> str:
    return f"character:{combatant.character_id}" if combatant.kind == "pc" else f"combatant:{combatant.id}"


def is_target_immune(char: Any, effect_key: str, combatant: Any) -> bool:
    return target_key(combatant) in ((char.settings or {}).get(TARGET_IMMUNITY) or {}).get(effect_key, [])


def add_target_immunity(char: Any, effect_key: str, target: str) -> None:
    immune = {k: list(v) for k, v in ((char.settings or {}).get(TARGET_IMMUNITY) or {}).items()}
    if target not in immune.setdefault(effect_key, []):
        immune[effect_key].append(target)
    char.settings = {**(char.settings or {}), TARGET_IMMUNITY: immune}


def reset_target_immunity(char: Any) -> None:
    """Il riposo lungo chiude le «24 ore» delle immunità di un effetto su altri, non quelle per sempre (``LASTING_IMMUNITY``)."""
    settings = char.settings or {}
    immune = settings.get(TARGET_IMMUNITY) or {}
    kept = {k: v for k, v in immune.items() if k in LASTING_IMMUNITY}
    if kept != immune:
        char.settings = {**{k: v for k, v in settings.items() if k != TARGET_IMMUNITY}, **({TARGET_IMMUNITY: kept} if kept else {})}


def reset_zero_hp_uses(char: Any) -> None:
    """Un riposo, breve o lungo, azzera la CD crescente dei TS a 0 PF (Ira Implacabile)."""
    settings = char.settings or {}
    if settings.get(ZERO_HP_USES):
        char.settings = {k: v for k, v in settings.items() if k != ZERO_HP_USES}
