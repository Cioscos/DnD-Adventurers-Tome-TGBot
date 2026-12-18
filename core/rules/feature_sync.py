"""Sync delle feature di classe come righe Ability.

Una classe a catalogo per l'edizione del personaggio segue il catalogo; le altre
restano su ``CLASS_RESOURCES`` finché i Task 19-42 non le sostituiscono. Le righe si
ritrovano via ``(source_class_id, feature_key)``. Usi spesi e descrizioni modificate
non si perdono: una riga tolta lascia il suo stato in ``settings["archived_features"]``.
"""
from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.data.classes import CLASS_RESOURCES, class_table_key, get_class_feature_specs
from core.game.stats import con_hp_delta, effective_ability_mod, stored_rolls, sync_base_ac
from core.db.models import Ability, Character, CharacterClass, ConditionEffect, RestorationType, Spell
from core.rules.catalog import active_features, features_for
from core.rules.catalog.granted_spells import GRANTED_SPELLS, RENAMED_SPELLS, granted_spell
from core.rules.edition import EDITIONS, character_edition, class_key
from core.rules.level_choices import reconcile_choices, seed_from_sheet
from core.rules.proficiencies import apply_feature_grants
from core.rules.states import STOLEN_SPELL, begin_state, has_state, settle_closed
from core.rules.types import FeatureSpec, RuleContext
from core.rules.uses import max_uses

ARCHIVED_FEATURES = "archived_features"
ABILITY_BONUS_KEY = "feature_ability_bonus"  # settings: {feature_key: {ability: punti realmente aggiunti}}
RETROFIT_DONE = "retrofit_done"  # settings: chiavi di classe già passate dal retrofit (una volta per classe, N7)
LEGACY_BOOK_GRANTS = ("see-invisibility",)  # Terzo Occhio la scriveva nel libro (book_spells) prima di diventare una concessione
REPLACED_AT_REST = "replaced_at_rest"  # per classe: in quale riposo lungo è già stata fatta la sostituzione (Maestria 2024)
GRANTED_CREATED = "granted_created"  # gli incantesimi creati dalla concessione (non erano già del personaggio)
GRANTED_SPELL_KEYS = "granted_spell_keys"  # incantesimi il cui «sempre preparato» è stato messo da un privilegio


def _mark(edition: str, cls: object) -> str:
    """Chiave del segno: edizione e classe, perché un catalogo 2024 che arriva dopo non eredita il segno del 2014 (R34)."""
    return f"{edition}:{class_key(cls)}"


def _retro_ids(char: Character, retrofit: bool) -> set[int]:
    """Classi a catalogo che il retrofit (R34, R39) riguarda: solo quelle mai passate di qui. Una classe che entra con un
    catalogo successivo ci passa per quel catalogo, le altre non tornano ``retrofit`` a ogni versione."""
    if not retrofit:
        return set()
    edition = character_edition(char)
    done = set((char.settings or {}).get(RETROFIT_DONE) or [])
    return {c.id for c in char.classes if features_for(edition, class_key(c)) and _mark(edition, c) not in done}


def _fill_hp_bonus(char: Character, retro: set[int]) -> None:
    """R34: un personaggio che esisteva prima del catalogo e stava a PF pieni sul vecchio massimo segue il nuovo (Resilienza
    Draconica alza il massimo, non ferisce chi non lo era). Chi era ferito non cambia: i suoi PF correnti sono quelli scritti."""
    if not retro or not (char.settings or {}).get("hp_auto_calc", True) or char.hit_points <= 0:
        return
    if char.current_hit_points >= char.hit_points:
        from core.rules.modifiers import effective_hp_max  # import locale: modifiers usa il catalogo
        char.current_hit_points = max(char.current_hit_points, effective_hp_max(char))


def _mark_retrofitted(char: Character) -> None:
    """Ogni classe a catalogo sincronizzata (anche alla creazione) non è più da retrofit."""
    edition = character_edition(char)
    done = list((char.settings or {}).get(RETROFIT_DONE) or [])
    new = [_mark(edition, c) for c in char.classes if features_for(edition, class_key(c)) and _mark(edition, c) not in done]
    if new:
        char.settings = {**(char.settings or {}), RETROFIT_DONE: [*done, *dict.fromkeys(new)]}


async def sync_class_feature_abilities(
    session: AsyncSession,
    char: Character,
    cls: CharacterClass,
    *,
    lang: str = "it",
    retrofit: bool = False,
) -> None:
    """Crea/aggiorna le Ability auto-generate dalla classe ``cls``.

    Richiede che ``char.abilities``, ``char.classes``, ``char.ability_scores`` e
    ``char.items`` siano già caricati (selectinload). ``retrofit``: personaggio che esisteva prima del catalogo o
    importato (R34): i bonus ai punteggi che ha già diritto ad avere si segnano come applicati senza toccare i punteggi.
    """
    edition = character_edition(char)
    retro = _retro_ids(char, retrofit)
    if features_for(edition, class_key(cls)):
        _sync_from_catalog(session, char, cls, lang)
    else:
        _sync_from_class_resources(session, char, cls, lang)
    # Il bonus di competenza dipende dal livello totale: può cambiare anche le altre classi.
    for other in char.classes:
        if other is not cls and features_for(edition, class_key(other)):
            _sync_from_catalog(session, char, other, lang)
    _sync_feat_rows(char, lang)
    _sync_species_rows(session, char, lang)
    seed_from_sheet(char, retro)
    reconcile_choices(char, retro)
    apply_feature_grants(char, lang)
    _resync_if_scores_moved(session, char, _sync_ability_bonuses(char, retrofit=retrofit, retro_ids=retro), lang)
    _fill_hp_bonus(char, retro)
    _mark_retrofitted(char)
    _sync_permanent_states(char)
    _end_unwielded_states(char)
    await _sync_granted_spells(session, char, lang)


async def sync_cataloged_features(
    session: AsyncSession, char: Character, lang: str = "it", *, retrofit: bool = False,
) -> None:
    """Cambio di edizione, sottoclasse, caratteristica o import: tocca solo le classi a catalogo (``retrofit``: vedi sopra)."""
    edition = character_edition(char)
    retro = _retro_ids(char, retrofit)
    for cls in char.classes:
        if features_for(edition, class_key(cls)):
            _sync_from_catalog(session, char, cls, lang)
    _sync_feat_rows(char, lang)
    _sync_species_rows(session, char, lang)
    seed_from_sheet(char, retro)
    reconcile_choices(char, retro)
    apply_feature_grants(char, lang)
    _resync_if_scores_moved(session, char, _sync_ability_bonuses(char, retrofit=retrofit, retro_ids=retro), lang)
    _fill_hp_bonus(char, retro)
    _mark_retrofitted(char)
    _sync_permanent_states(char)
    _end_unwielded_states(char)
    await _sync_granted_spells(session, char, lang)
    await session.flush()


def _end_unwielded_states(char: Character) -> None:
    """Gli stati legati a un'arma (``data["bound_item"]``, Arma Consacrata) finiscono quando quell'arma non è più impugnata:
    tolta, riposta, sostituita o eliminata. Rimetterla in mano non li riavvia."""
    states = list(char.active_states or [])
    if not any((s.get("data") or {}).get("bound_item") is not None for s in states):
        return  # nessuno stato legato a un'arma: non serve nemmeno caricare gli oggetti (lazy load fuori da greenlet)
    wielded = {i.id for i in char.items or [] if i.is_equipped}
    closed = [s for s in states if (s.get("data") or {}).get("bound_item") not in (None, *wielded)]
    if closed:
        char.active_states = [s for s in states if s not in closed]
        settle_closed(char, closed)


def _sync_permanent_states(char: Character) -> None:
    """Gli stati sempre attivi dei privilegi (Purezza di Spirito): li avvia se mancano, tolgono quelli di un privilegio che non c'è più."""
    wanted = {spec.permanent_state.key: spec for spec, _row in active_features(char) if spec.permanent_state}
    states = list(char.active_states or [])
    kept = [s for s in states if not (s.get("data") or {}).get("permanent") or s.get("key") in wanted]
    if len(kept) != len(states):
        char.active_states = kept
    for key, spec in wanted.items():
        if not has_state(char, key):
            begin_state(char, spec.permanent_state, spec.key, spec.name["it"])


def _resync_if_scores_moved(session: AsyncSession, char: Character, moved: bool, lang: str) -> None:
    """Gli usi a catalogo (Integrità del Corpo 2024: usi = Saggezza) vanno ricalcolati coi punteggi nuovi di Corpo e Mente."""
    if moved:
        edition = character_edition(char)
        for cls in char.classes:
            if features_for(edition, class_key(cls)):
                _sync_from_catalog(session, char, cls, lang)


def _sync_ability_bonuses(char: Character, *, retrofit: bool = False, retro_ids: set[int] | None = None) -> bool:
    """Punteggi dei privilegi con ``ability_bonus`` (Campione Primordiale): scritti sul punteggio una volta sola, con il
    massimo del privilegio, e tolti se il privilegio non è più attivo. I punti davvero aggiunti stanno in
    ``settings``, così un punteggio già al massimo non perde nulla quando il privilegio sparisce.

    R34: con ``retrofit`` (personaggio esistente al primo sync dopo l'arrivo del catalogo, import) il bonus si segna come
    già applicato senza punti: i punteggi sono quelli che il giocatore ha scritto. Chi sale di livello lo riceve."""
    wanted = {spec.key: spec for spec, _row in active_features(char) if spec.ability_bonus}
    owner = {spec.key: row.id for spec, row in active_features(char) if spec.ability_bonus}
    retro_ids = _retro_ids(char, retrofit) if retro_ids is None else retro_ids
    applied = clean_ability_bonus((char.settings or {}).get(ABILITY_BONUS_KEY))
    if not wanted and not applied:
        return False
    scores = {a.name: a for a in char.ability_scores}
    old_con = effective_ability_mod(char, "constitution")
    changed = moved = False
    for key in [k for k in applied if k not in wanted and applied[k]]:  # `{}`: nessun punto dato, il segno resta (R34)
        for ability, points in applied.pop(key).items():
            if ability in scores:
                scores[ability].value -= points
                moved = True
        changed = True
    for key, spec in wanted.items():
        if key in applied:
            continue
        applied[key] = {}
        if retrofit and owner[key] in retro_ids:
            changed = True
            continue
        for ability, bonus in spec.ability_bonus.items():
            row = scores.get(ability)
            if row is None:
                continue
            points = max(0, min(row.value + bonus, max(spec.ability_cap, row.value)) - row.value)
            row.value += points
            if points:
                applied[key][ability] = points
                moved = True
        changed = True
    if not changed:
        return False
    char.settings = {**(char.settings or {}), ABILITY_BONUS_KEY: applied}
    char.recalculate_carry_capacity()
    sync_base_ac(char)
    delta = con_hp_delta(char.classes, old_con, effective_ability_mod(char, "constitution"), stored_rolls(char))
    if delta and (char.settings or {}).get("hp_auto_calc", True):
        char.hit_points = max(0, char.hit_points + delta)
        char.current_hit_points = max(0, char.current_hit_points + delta)  # il tetto lo mette cap_current_hp (Aiuto supera il massimo base)
    return moved


def _concentrates(data: object, edition: str) -> bool:
    return bool(data.is_concentration or (edition == "2024" and data.concentration_2024))  # type: ignore[attr-defined]


async def _realign_renamed(session: AsyncSession, char: Character, rows: list[Spell]) -> list[Spell]:
    """Le righe con una chiave di prima (``RENAMED_SPELLS``) passano all'indice del catalogo. Se il giocatore ha già quella del
    catalogo resta la sua, che eredita concentrazione, effetti in corso e testi scritti, e la copia concessa si toglie; una riga
    che la concessione non ha creato (import da Beyond) non si toglie mai."""
    old = [r for r in rows if r.srd_index in RENAMED_SPELLS]
    created, previous = ((char.settings or {}).get(s) or [] for s in (GRANTED_CREATED, GRANTED_SPELL_KEYS))
    merged = set()
    for row in old:
        key = row.srd_index
        twin = next((r for r in rows if r.srd_index == RENAMED_SPELLS[key]), None)
        if twin is None:
            row.srd_index = RENAMED_SPELLS[key]
            continue
        merged.add(key)  # la riga che resta è del giocatore: i segni della copia non passano a lei
        if key not in created:
            row.srd_index = RENAMED_SPELLS[key]
            row.always_prepared = row.always_prepared and key not in previous
            continue
        twin.is_pinned = twin.is_pinned or row.is_pinned
        twin.is_prepared = twin.is_prepared or row.is_prepared
        for column in ("description", "higher_level"):
            mine, other = getattr(twin, column), getattr(row, column)
            if other and other != mine:
                setattr(twin, column, f"{mine}\n\n{other}" if mine else other)
        if char.concentrating_spell_id == row.id:
            char.concentrating_spell_id = twin.id
        await session.execute(update(ConditionEffect).where(ConditionEffect.source_spell_id == row.id).values(source_spell_id=twin.id))
        if "spells" in char.__dict__ and row in char.spells:  # relazione già caricata: la riga tolta non torna nella risposta
            char.spells.remove(row)
        await session.delete(row)
        rows = [r for r in rows if r is not row]
    for setting in (GRANTED_SPELL_KEYS, GRANTED_CREATED):
        keys = (char.settings or {}).get(setting) or []
        if any(k in RENAMED_SPELLS for k in keys):
            char.settings = {**char.settings, setting: list(dict.fromkeys(RENAMED_SPELLS.get(k, k) for k in keys if k not in merged))}
    return rows


async def _sync_granted_spells(session: AsyncSession, char: Character, lang: str) -> None:
    """Incantesimi dei privilegi attivi: sempre preparati. Mai cancellati: se il privilegio sparisce (cambio di
    edizione, livello) l'incantesimo resta e torna a contare come gli altri. Si toglie solo il segno messo da un
    privilegio: quello dato a mano o dall'import resta dell'utente."""
    if not GRANTED_SPELLS:
        return
    granted = {key: row for spec, row in active_features(char) for key in spec.granted_spells}
    # Query e non `char.spells`: non tutti i chiamanti caricano la relazione.
    rows = list((await session.execute(select(Spell).where(Spell.character_id == char.id))).scalars())
    rows = await _realign_renamed(session, char, rows)
    live = {(st.get("data") or {}).get("stolen_spell") for st in char.active_states or []}
    for row in rows:  # un incantesimo rubato il cui stato non c'è più (chiuso dove le relazioni non erano caricate)
        if (row.srd_index or "").startswith(STOLEN_SPELL) and row.srd_index not in live:
            await session.delete(row)
    have = {s.srd_index: s for s in rows if s.srd_index in GRANTED_SPELLS}
    previous = (char.settings or {}).get(GRANTED_SPELL_KEYS) or []
    for key, spell in have.items():
        if key in previous and key not in granted:
            spell.always_prepared = False
    owned: list[str] = []
    created = list((char.settings or {}).get(GRANTED_CREATED) or [])
    for key, owner in granted.items():
        spell = have.get(key)
        if spell is None:
            data = granted_spell(key, character_edition(char))
            spell = Spell(character_id=char.id, name=data.name.get(lang) or data.name["it"], level=data.level,
                          casting_time=data.casting_time, range_area=data.range_area, duration=data.duration,
                          is_concentration=_concentrates(data, character_edition(char)), is_ritual=data.is_ritual,
                          attack_save=data.attack_save, damage_dice=data.damage_dice, damage_type=data.damage_type,
                          higher_levels_dice=data.higher_levels_dice, srd_index=key,
                          extra_damage_dice=data.extra_damage_dice, extra_damage_type=data.extra_damage_type,
                          components=data.components, school=data.school)
            session.add(spell)
            if key not in created:
                created.append(key)
        elif key in LEGACY_BOOK_GRANTS and key not in previous and spell.in_spellbook and not spell.is_prepared                 and not spell.always_prepared and spell.class_id == owner.id:
            # shortcut: una copia a mano nel libro con lo stesso class_id è indistinguibile dalla riga del vecchio book_spells; si ripulisce lo stesso
            spell.in_spellbook = False
            if key not in created:
                created.append(key)
        elif not spell.components and GRANTED_SPELLS[key].components:
            spell.components = GRANTED_SPELLS[key].components  # una riga sincronizzata prima delle componenti le riceve ora
        spell.school = spell.school or granted_spell(key, character_edition(char)).school  # idem per la scuola (Magia Ammaliante)
        if key in created:  # riga creata da noi: la Concentrazione segue l'edizione (Arma Spirituale, Arma Magica)
            data = granted_spell(key, character_edition(char))
            spell.is_concentration = _concentrates(data, character_edition(char))
            for column in ("attack_save", "damage_dice", "damage_type", "higher_levels_dice"):  # solo se vuoti (D-036)
                setattr(spell, column, getattr(spell, column) or getattr(data, column))
        if key in previous or not spell.always_prepared:
            owned.append(key)
        spell.always_prepared = spell.is_prepared = True
        spell.class_id = spell.class_id or owner.id
    if set(owned) != set(previous):
        char.settings = {**(char.settings or {}), GRANTED_SPELL_KEYS: owned}
    if created != list((char.settings or {}).get(GRANTED_CREATED) or []):
        char.settings = {**(char.settings or {}), GRANTED_CREATED: created}
    # Libro del Mago: l'incantesimo c'è e sta nel libro, ma non è preparato né sempre preparato (Servitori Non Morti, Mutaforma)
    for key, owner in {key: row for spec, row in active_features(char) for key in spec.book_spells}.items():
        spell = have.get(key)
        if spell is None:
            data = GRANTED_SPELLS[key]
            spell = Spell(character_id=char.id, name=data.name.get(lang) or data.name["it"], level=data.level,
                          casting_time=data.casting_time, range_area=data.range_area, duration=data.duration,
                          is_concentration=data.is_concentration, is_ritual=data.is_ritual, attack_save=data.attack_save,
                          srd_index=key, components=data.components, school=data.school, class_id=owner.id)
            session.add(spell)
        spell.in_spellbook = True
        spell.school = spell.school or GRANTED_SPELLS[key].school
        spell.class_id = spell.class_id or owner.id


def mark_ability_bonuses(char: Character) -> None:
    """Import di un file senza ``rules_edition``: niente sync del catalogo, ma i bonus che il personaggio ha già diritto
    ad avere si segnano comunque come applicati (R34), altrimenti il primo sync li ridarebbe. Anche le scelte di livello
    passano dal retrofit (R39): il segno resta assente, così non si perde al primo sync normale."""
    edition = character_edition(char)
    retro = {c.id for c in char.classes if features_for(edition, class_key(c))}
    seed_from_sheet(char, retro)
    reconcile_choices(char, retro)
    _sync_ability_bonuses(char, retrofit=True)


def clean_ability_bonus(raw: object) -> dict[str, dict[str, int]]:
    """Da un file importato o da un PATCH tiene solo `{str: {str: int >= 0}}`; il resto è scartato."""
    if not isinstance(raw, dict):
        return {}
    return {key: {a: p for a, p in points.items() if isinstance(a, str) and type(p) is int and p >= 0}
            for key, points in raw.items() if isinstance(key, str) and isinstance(points, dict)}


def clean_zero_hp_uses(raw: object) -> dict[str, int]:
    """Da un file importato tiene solo `{str: int >= 0}`."""
    if not isinstance(raw, dict):
        return {}
    return {key: n for key, n in raw.items() if isinstance(key, str) and type(n) is int and n >= 0}


def clean_target_immunity(raw: object) -> dict[str, list[str]]:
    """Da un file importato tiene solo `{str: [str]}`."""
    if not isinstance(raw, dict):
        return {}
    return {key: [t for t in targets if isinstance(t, str)] for key, targets in raw.items()
            if isinstance(key, str) and isinstance(targets, list)}


def clean_granted_keys(raw: object) -> list[str]:
    """Da un file importato tiene solo le stringhe di una lista; il resto è scartato."""
    return [key for key in raw if isinstance(key, str)] if isinstance(raw, list) else []


def clean_archive(raw: object) -> dict[str, dict]:
    """Da un file importato tiene solo `{str: {"spent": int >= 0, "description": str}}`; il resto è scartato."""
    if not isinstance(raw, dict):
        return {}
    clean: dict[str, dict] = {}
    for key, state in raw.items():
        if not isinstance(state, dict):
            continue
        entry: dict = {}
        if type(state.get("spent")) is int and state["spent"] >= 0:
            entry["spent"] = state["spent"]
        if isinstance(state.get("description"), str):
            entry["description"] = state["description"]
        if entry:
            clean[key] = entry
    return clean


_OLD_FEAT_NAMES = {"feat.lucky": ("Punti fortuna", "Luck points")}  # la riga contatore di Fortunato prima della 3.4.0
# Nomi e riassunti dei talenti 2014 prima della 3.6.0 (scheda di selezione e motore): una riga che li ha ancora si aggiorna
_OLD_2014_TEXTS: dict[str, tuple[str, ...]] = {
    'feat.grappler': ('Lottatore', 'Grappler', 'Vantaggio ai tiri per colpire le creature che stai lottando; puoi tentare di immobilizzarle.', 'Advantage on attacks against creatures you are grappling; you can try to pin them.'),
    'feat.alert': ('Allerta', 'Alert', "+5 all'iniziativa; non puoi essere sorpreso se sei cosciente.", '+5 to initiative; you cannot be surprised while conscious.', "+5 all'iniziativa; da cosciente non puoi essere sorpreso; chi non vedi non ha vantaggio contro di te per questo.", "+5 to initiative; you can't be surprised while conscious; unseen attackers gain no advantage from it."),
    'feat.tough': ('Robusto', 'Tough', '+2 punti ferita massimi per ogni livello.', '+2 maximum hit points per level.'),
    'feat.mobile': ('Mobile', "+3 metri (+10 piedi) di velocita'; lo scatto non provoca attacchi di opportunita'.", '+10 feet speed; Dash does not provoke opportunity attacks.', '+10 piedi di velocità; lo Scatto ignora il terreno difficile; chi attacchi in mischia non ti fa attacchi di opportunità.', '+10 feet speed; Dash ignores difficult terrain; creatures you attack in melee get no opportunity attack on you.'),
    'feat.observant': ('Osservatore', 'Observant', '+1 Intelligenza o Saggezza; +5 a Percezione e Indagare passive.', '+1 Intelligence or Wisdom; +5 to passive Perception and Investigation.', '+1 Intelligenza o Saggezza; +5 a Percezione e Indagare passive; leggi le labbra.', '+1 Intelligence or Wisdom; +5 to passive Perception and Investigation; you can read lips.'),
    'feat.resilient': ('Resiliente', 'Resilient', '+1 a una caratteristica a scelta e competenza nei suoi tiri salvezza.', '+1 to one ability of your choice and proficiency in its saving throws.'),
    'feat.war_caster': ('Incantatore Bellico', 'War Caster', 'Vantaggio ai tiri salvezza su Costituzione per mantenere la concentrazione.', 'Advantage on Constitution saves to maintain concentration.', 'Incantatore da Guerra', 'Vantaggio ai TS di Costituzione per la concentrazione; componenti somatiche con le mani occupate; un incantesimo come attacco di opportunità.', 'Advantage on Constitution saves for concentration; somatic components with full hands; a spell as an opportunity attack.'),
    'feat.lucky': ('Fortunato', 'Lucky', '3 punti fortuna per riposo lungo per ritirare un d20.', '3 luck points per long rest to reroll a d20.', '3 punti fortuna per riposo lungo: ritiri un tuo d20 (attacco, prova, TS) o quello di un attacco contro di te.', '3 luck points per long rest: reroll your d20 (attack, check, save) or one rolled to attack you.'),
}


def _sync_feat_rows(char: Character, lang: str) -> None:
    """Righe dei talenti attivi: usi massimi (livello totale), ricarica e testi generati. Gli usi spesi restano; la riga
    non si archivia né si cancella mai qui, la toglie solo il giocatore."""
    from core.rules.catalog.feats import owned_feats  # import locale: il registro importa i tipi del catalogo
    for spec, source in owned_feats(char):
        ability = source.ability
        old = _OLD_2014_TEXTS.get(spec.key, ())
        if ability.name in {*spec.name.values(), *old, *_OLD_FEAT_NAMES.get(spec.key, ())}:
            ability.name = spec.name.get(lang) or spec.name["it"]
        if ability.description is None or ability.description in {*spec.summary.values(), *old}:
            ability.description = spec.summary.get(lang) or spec.summary["it"]
        ability.is_passive = spec.passive
        ability.action_type = spec.action_type
        if spec.uses is None:
            continue
        ctx = RuleContext(char=char, edition=character_edition(char), class_row=source, class_level=source.level)
        new_max = max_uses(spec, ctx)
        spent = _spent(ability) if ability.max_uses is not None else 0
        ability.max_uses = new_max
        ability.uses = None if new_max is None else new_max - min(spent, new_max)
        ability.restoration_type = _restoration(spec, source.level)
        ability.short_rest_recovers = _short_rest_recovers(spec, source.level)


def _sync_species_rows(session: AsyncSession, char: Character, lang: str) -> None:
    """Righe dei tratti di specie 2024 (``species.*``, ``source_class_id`` nullo, ``is_class_feature``): come
    ``_sync_from_catalog``. I tratti non più dovuti (specie cambiata, livello sceso, edizione 2014) si archiviano con gli
    usi spesi in ``settings["archived_features"]`` e tornano se il tratto ritorna."""
    from core.rules.catalog.species_2014 import SPECIES_TRAITS_2014  # import locale: come sotto
    from core.rules.catalog.species_2024 import SPECIES_TRAITS, owned_species  # import locale: il registro importa i tipi del catalogo
    edition = character_edition(char)
    rows = {a.feature_key: a for a in char.abilities
            if a.is_class_feature and a.source_class_id is None and (a.feature_key or "").startswith("species.")}
    old_archive = (char.settings or {}).get(ARCHIVED_FEATURES) or {}
    archive = dict(old_archive)
    due: set[str] = set()

    def generated(key: str) -> set[str]:
        return {t for traits in (*SPECIES_TRAITS.values(), *SPECIES_TRAITS_2014.values()) for s in traits if s.key == key for t in s.summary.values()}

    for spec, source in owned_species(char):
        if spec.no_row:
            continue
        ctx = RuleContext(char=char, edition=edition, class_row=source, class_level=source.level)
        new_max = max_uses(spec, ctx)
        if new_max == 0:
            continue
        due.add(spec.key)
        ability = rows.get(spec.key)
        saved = archive.pop(spec.key, {}) if ability is None or ability.max_uses is None else {}
        if ability is None:
            ability = Ability(character_id=char.id, source_class_id=None, is_class_feature=True,
                              feature_key=spec.key, is_active=True)
            session.add(ability)
            char.abilities.append(ability)
            spent = saved.get("spent", 0)
        elif ability.max_uses is None:
            spent = saved.get("spent", 0)
        else:
            spent = _spent(ability)

        ability.name = spec.name.get(lang) or spec.name["it"]
        ability.action_type = spec.action_type
        ability.is_passive = spec.passive
        ability.restoration_type = RestorationType.NONE if spec.uses is None else _restoration(spec, source.level)
        ability.short_rest_recovers = _short_rest_recovers(spec, source.level)
        if "description" in saved:
            ability.description = saved["description"]
        elif ability.description is None or ability.description in generated(spec.key):
            ability.description = spec.summary.get(lang) or spec.summary["it"]

        ability.max_uses = new_max
        if new_max is None:
            ability.uses = None
            if spent:
                archive[spec.key] = {"spent": spent}
        else:
            ability.uses = new_max - min(spent, new_max)

    for key, ability in rows.items():
        if key in due:
            continue
        state = {}
        if _spent(ability):
            state["spent"] = _spent(ability)
        if ability.description is not None and ability.description not in generated(key):
            state["description"] = ability.description
        if state:
            archive[key] = state
        char.abilities.remove(ability)

    if archive != old_archive:
        char.settings = {**(char.settings or {}), ARCHIVED_FEATURES: archive}


def _restoration(spec: FeatureSpec, level: int) -> RestorationType:
    value = spec.restoration
    if isinstance(value, dict):
        value = value[max((lv for lv in value if lv <= level), default=min(value))]
    return RestorationType(value)


def _short_rest_recovers(spec: FeatureSpec, level: int) -> int | None:
    value = spec.short_rest_recovers
    if isinstance(value, dict):
        return value[max(lv for lv in value if lv <= level)] if any(lv <= level for lv in value) else None
    return value


def _spec_anywhere(edition: str, key_of_class: str, feature_key: str) -> FeatureSpec | None:
    """La spec dall'edizione corrente o, se manca lì, dall'altra."""
    for ed in (edition, *EDITIONS):
        for spec in features_for(ed, key_of_class):
            if spec.key == feature_key:
                return spec
    return None


# Testi di classe sostituiti: le righe che li hanno ancora non sono modifiche dell'utente e prendono quelli nuovi (3.13.x).
_OLD_CLASS_TEXTS: dict[str, tuple[str, ...]] = {
    "paladin.divine_sense": (
        "Azione: fino alla fine del tuo prossimo turno senti celestiali, immondi e non morti entro 18 m non al coperto. 1 + Carisma usi, riposo lungo.",
        "Action: until the end of your next turn you sense celestials, fiends and undead within 60 ft not behind total cover. 1 + Charisma uses, long rest."),
    "paladin.sacred_weapon": (
        "Azione, un uso di Incanalare Divinità: per 1 minuto aggiungi il Carisma (minimo +1) ai tiri per colpire con un'arma impugnata, che fa luce e conta come magica.",
        "Action, one Channel Divinity use: for 1 minute add your Charisma (minimum +1) to attack rolls with a wielded weapon, which sheds light and counts as magical.",
        "Con l'azione Attacca, un uso di Incanalare Divinità: per 10 minuti aggiungi il Carisma (minimo +1) ai tiri per colpire con l'arma impugnata, che fa luce.",
        "With the Attack action, one Channel Divinity use: for 10 minutes add your Charisma (minimum +1) to attack rolls with the wielded weapon, which sheds light."),
}


def _generated_descriptions(key_of_class: str, feature_key: str) -> set[str]:
    """I testi scritti dall'app per questa feature: tutto il resto è una modifica dell'utente."""
    texts: set[str] = set(_OLD_CLASS_TEXTS.get(feature_key, ()))
    for ed in EDITIONS:
        for spec in features_for(ed, key_of_class):
            if spec.key == feature_key:
                texts.update(spec.summary.values())
    for cfg in CLASS_RESOURCES.get(class_table_key(key_of_class), []):
        if cfg.key == feature_key:
            texts.update(cfg.description.values())
    return texts


def _sync_from_catalog(session: AsyncSession, char: Character, cls: CharacterClass, lang: str) -> None:
    edition = character_edition(char)
    key_of_class = class_key(cls)
    ctx = RuleContext(char=char, edition=edition, class_row=cls, class_level=cls.level)
    # Il prefisso esclude le righe `feat.*` e le chiavi estranee arrivate da un file importato.
    rows = {
        a.feature_key: a for a in char.abilities
        if a.is_class_feature and a.source_class_id == cls.id
        and (a.feature_key or "").startswith(f"{key_of_class}.")
    }
    old_archive = (char.settings or {}).get(ARCHIVED_FEATURES) or {}
    archive = dict(old_archive)
    due: set[str] = set()

    for spec, owner in active_features(char):
        if owner is not cls or spec.no_row:
            continue
        new_max = max_uses(spec, ctx)
        if new_max == 0:
            continue
        due.add(spec.key)
        ability = rows.get(spec.key)
        saved = archive.pop(spec.key, {}) if ability is None or ability.max_uses is None else {}
        if ability is None:
            ability = Ability(character_id=char.id, source_class_id=cls.id, is_class_feature=True,
                              feature_key=spec.key, is_active=True)
            session.add(ability)
            char.abilities.append(ability)
            spent = saved.get("spent", 0)
        elif ability.max_uses is None:
            spent = saved.get("spent", 0)
        else:
            spent = _spent(ability)

        ability.name = spec.name.get(lang) or spec.name["it"]
        ability.action_type = (spec.subclass_action_types or {}).get(cls.subclass_key, spec.action_type)
        ability.is_passive = spec.passive
        # Senza contatore la ricarica non esiste: `none` distingue questa riga da una risorsa illimitata.
        ability.restoration_type = RestorationType.NONE if spec.uses is None else _restoration(spec, cls.level)
        ability.short_rest_recovers = _short_rest_recovers(spec, cls.level)
        if "description" in saved:
            ability.description = saved["description"]
        elif ability.description is None or ability.description in _generated_descriptions(key_of_class, spec.key):
            ability.description = spec.summary.get(lang) or spec.summary["it"]

        ability.max_uses = new_max
        if new_max is None:
            ability.uses = None
            if spent:  # senza contatore il dato sparirebbe: serve se la riga torna limitata
                archive[spec.key] = {"spent": spent}
        else:
            ability.uses = new_max - min(spent, new_max)

    for key, ability in rows.items():
        if key in due:
            continue
        spec = _spec_anywhere(edition, key_of_class, key)
        if spec is not None and spec.subclass is not None and cls.subclass_key is None:
            continue  # sottoclasse non riconosciuta: non possiamo sapere che il privilegio non spetti
        state = {}
        if _spent(ability):
            state["spent"] = _spent(ability)
        if ability.description not in _generated_descriptions(key_of_class, key) and ability.description is not None:
            state["description"] = ability.description
        if state:
            archive[key] = state
        char.abilities.remove(ability)  # delete-orphan: la riga sparisce al flush

    if archive != old_archive:
        char.settings = {**(char.settings or {}), ARCHIVED_FEATURES: archive}


def _spent(ability: Ability) -> int:
    if ability.max_uses is None or ability.uses is None:
        return 0
    return max(0, ability.max_uses - ability.uses)


def _sync_from_class_resources(session: AsyncSession, char: Character, cls: CharacterClass, lang: str) -> None:
    """Non tocca mai la ``description`` (è editabile dall'utente) né le feature ``cha_based`` al level-up."""
    specs = get_class_feature_specs(cls.class_name, cls.level, char, lang)
    existing = {
        a.feature_key: a
        for a in char.abilities
        if a.is_class_feature and a.source_class_id == cls.id
    }

    for spec in specs:
        ability = existing.get(spec["key"])
        if ability is None:
            ability = Ability(
                character_id=char.id,
                source_class_id=cls.id,
                is_class_feature=True,
                feature_key=spec["key"],
                name=spec["name"],
                description=spec["description"],
                max_uses=spec["max_uses"],
                uses=spec["max_uses"],
                is_active=True,
                is_passive=False,
                restoration_type=spec["restoration_type"],
                action_type=spec["action_type"],
            )
            session.add(ability)
            char.abilities.append(ability)
            continue

        # Aggiorna il nome (il catalogo è la fonte di verità per le feature).
        ability.name = spec["name"]
        ability.action_type = spec["action_type"]

        # Le feature CHA-based non si ricalcolano al level-up (parità col vecchio
        # update_resources_for_level): il loro max dipende dal mod CAR, non dal livello.
        if spec["cha_based"]:
            continue

        new_max = spec["max_uses"]
        old_max = ability.max_uses if ability.max_uses is not None else new_max
        ability.max_uses = new_max
        current = ability.uses if ability.uses is not None else new_max
        delta = new_max - old_max
        if delta > 0:
            # Il level-up concede capacità: gli usi spesi restano spesi, ma i
            # punti appena guadagnati sono subito disponibili.
            ability.uses = min(new_max, current + delta)
        elif current > new_max:
            ability.uses = new_max
