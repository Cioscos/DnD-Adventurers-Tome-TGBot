"""Pydantic schemas for Spell and SpellSlot."""

from __future__ import annotations

from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, computed_field, field_validator

from core.utils.reachable_names import VISIBLE
from core.rules.spell_healing import SPELL_HEALING
from api.services.dice_notation import DICE_RE as _EXTRA_DICE_RE
from api.schemas.common import D20Dice, OptionResult, RollMode, RollOptionsBody, absent_when_none


# Bonus opzionale: il dardo extra di Dardo incantato è 1d4+1 per livello.
_UPCAST_PATTERN = r"^\d{1,3}d[1-9]\d{0,3}([+-]\d+)?$"


class SpellRead(BaseModel):
    id: int
    name: str
    level: int
    description: Optional[str] = None
    casting_time: Optional[str] = None
    # Tempo di lancio che vale ora (Campione degli Antichi, Rompi-Incantesimi lo portano ad azione bonus); `casting_time` è
    # quello salvato, il solo che il form di modifica rimanda. Lo riempie `fill_spell_stats`.
    effective_casting_time: Optional[str] = None
    range_area: Optional[str] = None
    components: Optional[str] = None
    # Gittata e componenti che valgono ora (Occhio dell'Arcimago, Illusioni Migliorate...): da mostrare; i campi sopra sono
    # i salvati, i soli che il form rimanda. Li riempie `fill_spell_stats`.
    effective_range_area: Optional[str] = None
    effective_components: Optional[str] = None
    duration: Optional[str] = None
    is_concentration: bool = False
    is_ritual: bool = False
    higher_level: Optional[str] = None
    attack_save: Optional[str] = None
    damage_dice: Optional[str] = None
    damage_type: Optional[str] = None
    is_pinned: bool = False
    is_prepared: bool = True
    school: Optional[str] = None
    srd_index: Optional[str] = None
    higher_levels_dice: Optional[str] = None
    extra_damage_dice: Optional[str] = None
    extra_damage_type: Optional[str] = None
    class_id: Optional[int] = None
    always_prepared: bool = False
    in_spellbook: bool = False  # Libro del Mago: solo la copia nel libro lo cambia (``POST .../copy``)
    in_backup: bool = False
    has_book: bool = False  # l'incantesimo è del Libro del Mago (di livello 1+, di un mago 2014): il client mostra le azioni del libro
    # CD e attacco della classe dell'incantesimo; li riempie il server dove serve la scheda.
    save_dc: Optional[int] = None
    attack_bonus: Optional[int] = None
    at_will: bool = False  # un privilegio lo concede a volontà: si lancia senza slot (Mille Forme)
    # Lancio coi punti ki (Arti dell'Ombra, Quattro Elementi): `{cost, max_extra, ki_left, feature_key}`; `None` se non vale
    ki_cast: Optional[dict] = None
    # Lancio pagato da un privilegio del Warlock (Arcanum Mistico, suppliche a uso singolo): `{kind, feature_key, pact_only, uses_left}`
    pact_cast: Optional[dict] = None
    # Condizioni che il lancio può togliere nell'edizione di chi lancia (Task 48): `{conditions, untracked, count, max_targets, ally}`
    removal: Optional[dict] = None
    # Effetto dell'incantesimo nel catalogo (edizione di chi lancia): `{target_kind, max_targets_by_slot, choices}`; `None` se non c'è
    effect: Optional[dict] = None
    # Formula della cura per livello di slot (`{"2": "4d8+7"}`), da mostrare prima del tiro (U22); `None` se non cura
    healing_preview: Optional[dict[int, str]] = None
    # Raggi con un tiro per colpire e un danno ciascuno (Deflagrazione Occulta dal 5°, Raggio Rovente; D-037, D-045); `None` se il tiro è uno solo
    rays: Optional[int] = None

    model_config = {"from_attributes": True}

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_healing(self) -> bool:
        """«Lancia» apre il tiro di cura (punto 42: lo dice il server, che ha la tabella delle cure)."""
        return bool(self.srd_index) and self.srd_index in SPELL_HEALING


class SpellCreate(BaseModel):
    name: str = Field(pattern=VISIBLE)
    level: int = Field(0, ge=0, le=9)  # livelli da 0 (trucchetti) a 9
    description: Optional[str] = None
    casting_time: Optional[str] = None
    range_area: Optional[str] = None
    components: Optional[str] = None
    duration: Optional[str] = None
    is_concentration: bool = False
    is_ritual: bool = False
    higher_level: Optional[str] = None
    attack_save: Optional[str] = None
    damage_dice: Optional[str] = None
    damage_type: Optional[str] = None
    is_pinned: bool = False
    is_prepared: bool = False
    school: Optional[str] = Field(default=None, max_length=30)
    srd_index: Optional[str] = Field(default=None, max_length=80)
    higher_levels_dice: Optional[str] = Field(default=None, pattern=_UPCAST_PATTERN)
    # Seconda parte del danno, di un altro tipo (Colpo Infuocato: 4d6 fuoco + 4d6 radiosi); limiti come nell'import
    extra_damage_dice: Optional[str] = Field(default=None, max_length=20)
    extra_damage_type: Optional[str] = Field(default=None, max_length=100)
    class_id: Optional[int] = None
    always_prepared: bool = False
    # Scelta di incantesimi in sospeso (Segreti Magici) che questo incantesimo risolve; non è una colonna.
    pick_id: Optional[str] = Field(default=None, max_length=64)


class SpellUpdate(BaseModel):
    name: Optional[str] = Field(None, pattern=VISIBLE)
    level: Optional[int] = Field(None, ge=0, le=9)
    description: Optional[str] = None
    casting_time: Optional[str] = None
    range_area: Optional[str] = None
    components: Optional[str] = None
    duration: Optional[str] = None
    is_concentration: Optional[bool] = None
    is_ritual: Optional[bool] = None
    higher_level: Optional[str] = None
    attack_save: Optional[str] = None
    damage_dice: Optional[str] = None
    damage_type: Optional[str] = None
    is_pinned: Optional[bool] = None
    is_prepared: Optional[bool] = None
    school: Optional[str] = Field(default=None, max_length=30)
    srd_index: Optional[str] = Field(default=None, max_length=80)
    higher_levels_dice: Optional[str] = Field(default=None, pattern=_UPCAST_PATTERN)
    # Seconda parte del danno, di un altro tipo (Colpo Infuocato: 4d6 fuoco + 4d6 radiosi); limiti come nell'import
    extra_damage_dice: Optional[str] = Field(default=None, max_length=20)
    extra_damage_type: Optional[str] = Field(default=None, max_length=100)
    class_id: Optional[int] = None
    always_prepared: Optional[bool] = None


class SpellCopyRequest(BaseModel):
    """Copia nel Libro del Mago: ``copy`` (incantesimo trovato), ``backup`` (copia di riserva di uno già nel libro),
    ``retranscribe`` (libro perso: si riscrive un incantesimo preparato)."""
    mode: Literal["copy", "backup", "retranscribe"] = "copy"


class SpellCopyCost(BaseModel):
    hours: float
    gold: int
    halved: bool = False  # un «Sapiente» della scuola ha dimezzato tempo e costo


class SpellRemovalBody(BaseModel):
    """Chi e cosa toglie il lancio (Task 48). ``targets``: ``"self"``, l'id di un PG della serata o ``"other"`` (una creatura
    fuori dalla serata: solo una nota). ``conditions``: la scelta, assente se l'incantesimo le toglie tutte."""
    targets: list[int | str] = Field(min_length=1, max_length=12)
    conditions: list[str] | None = Field(None, max_length=10)


class SpellEffectTarget(BaseModel):
    id: int
    name: str


class SpellEffectsRead(BaseModel):
    """Esito degli effetti di un incantesimo nel catalogo: i bersagli che hanno ricevuto lo stato e, fuori serata o per un
    effetto solo descrittivo, il testo (it/en) per il GM."""
    applied: list[SpellEffectTarget] = []
    text: dict[str, str] | None = None


class SpellUseRequest(RollOptionsBody):
    """Le opzioni sono quelle di ``roll="cast"``. ``slot_id`` sceglie il pool; ``slot_level`` da solo prende il primo
    con posto. Uno dei due è obbligatorio per un incantesimo di livello (400, non 422, come gli altri errori di
    dominio dell'endpoint). ``confirm``: avvisi di ``cast_warnings`` accettati dal giocatore."""
    slot_id: int | None = None
    slot_level: int | None = None
    as_ritual: bool = False
    free_cast: bool = False  # senza slot, autorizzato da uno stato attivo (Lettura del Pensiero, R43)
    ki: bool = False  # senza slot, coi punti ki di un privilegio (Arti dell'Ombra, discipline dei Quattro Elementi)
    ki_extra: int = Field(0, ge=0, le=9)  # punti ki in più: uno per livello dell'incantesimo in più
    confirm: list[str] = Field(default_factory=list, max_length=10)
    removal: SpellRemovalBody | None = None
    targets: list[int] | None = Field(None, max_length=20)  # id dei personaggi bersaglio; assente = chi lancia
    choices: dict[str, str] | None = None  # scelte dell'incantesimo (tipo di danno, ...)


class SpellAttackRequest(RollOptionsBody):
    """``options``: ``roll="attack"``; ``cast_options``: ``roll="cast"``. ``ray``: il raggio seguente del lancio già fatto
    (Deflagrazione Occulta, Raggio Rovente; D-037, D-045), senza un nuovo lancio."""
    ray: bool = False
    slot_id: int | None = None
    slot_level: int | None = None
    ritual: bool = False
    confirm: list[str] = Field(default_factory=list, max_length=10)
    cast_options: list[str] = Field(default_factory=list, max_length=30)
    cast_option_inputs: dict[str, dict[str, int]] = Field(default_factory=dict)
    targets: list[int] | None = Field(None, max_length=20)  # come in SpellUseRequest, per gli effetti del lancio
    choices: dict[str, str] | None = None
    die: int | None = Field(None, ge=1, le=20)
    with_inspiration: bool = False
    mode: RollMode = "normal"
    dice: D20Dice | None = None


class SpellSlotRead(BaseModel):
    id: int
    level: int
    total: int
    used: int
    available: int
    is_pact: bool = False
    # Homebrew rule notifications surfaced when a spell_cast event fired
    # (PATCH /spell_slots/{id} with an incremented `used`). Omitted/None on
    # POST/list responses to match CharacterFull's contract (Phase 2 pattern).
    homebrew_notifications: Optional[list[dict]] = None

    model_config = {"from_attributes": True}


class SpellSlotCreate(BaseModel):
    level: int = Field(ge=1, le=9)  # gli slot servono gli incantesimi dal 1° al 9° livello
    total: int
    used: int = 0
    is_pact: bool = False


class SpellSlotUpdate(BaseModel):
    total: Optional[int] = None
    used: Optional[int] = None


class ConcentrationUpdate(BaseModel):
    spell_id: Optional[int] = None  # null to drop concentration
    rounds: Optional[int] = Field(default=None, ge=0, le=9999)  # D-016


class RollDamageRequest(RollOptionsBody):
    casting_level: int | None = None
    extra_dice: str | None = None
    is_critical: bool = False
    # Optional client-supplied face values from 3D physics. When present, the
    # server validates count/range and uses them instead of random.randint.
    main_rolls: list[int] | None = None
    extra_rolls: list[int] | None = None  # prima i dadi della seconda parte dell'incantesimo, poi quelli a mano
    # Tipo della seconda parte, se l'incantesimo ne offre piu' d'uno (Onda distruttiva: radioso o necrotico)
    extra_damage_type: str | None = None
    # Tipo scelto al lancio (Sfera Cromatica...): il server lo riconvalida contro le scelte dell'incantesimo
    damage_type: str | None = None
    # Opzioni ``after_hit`` dell'attacco con incantesimo in sospeso: il tiro di danno dice che ha colpito
    hit_options: list[str] = Field(default_factory=list, max_length=30)
    hit_option_inputs: dict[str, dict[str, int]] = Field(default_factory=dict)
    # Il bersaglio ha già perso PF: il dado cambia (Rintocco di Morte: d12 al posto del d8)
    target_wounded: bool = False
    # Tiro di un turno dopo il lancio, senza slot: il dado cambia (Dardo Stregato: 1d12, 2024 pag. 343)
    later_turn: bool = False

    @field_validator("extra_dice")
    @classmethod
    def validate_extra_dice(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if not _EXTRA_DICE_RE.match(v.strip()):
            raise ValueError(
                f"extra_dice must match '<count>d<sides>[+/-bonus]' "
                f"(e.g. '2d6', '1d8+3'), got {v!r}"
            )
        return v.strip()


class LastDamageBody(RollOptionsBody):
    """``reroll``: posizioni dei dadi di danno (in ``main_rolls`` + ``extra_rolls``) da ritirare."""
    reroll: list[int] = Field(default_factory=list, max_length=30)


class RollHealingRequest(RollOptionsBody):
    """Cura di un incantesimo (R41): il server tira i dadi e somma; il client non manda totali né dadi.
    ``apply_to_self``: chi lancia è anche il bersaglio; ``target_character_ids``: PG seduti alla stessa serata attiva che
    ricevono la stessa cura (quanti, chi lancia compreso, lo dice ``HealingSpec.targets``). ``amounts``: i PF di ogni bersaglio
    (chi lancia compreso, per id) di una cura che si divide; con un bersaglio solo si può tacere: la riceve tutta."""
    casting_level: int | None = None
    apply_to_self: bool = False
    target_character_ids: list[int] = Field(default_factory=list, max_length=20)
    amounts: dict[int, Annotated[int, Field(ge=1)]] = Field(default_factory=dict, max_length=20)


class RollHealingResult(BaseModel):
    rolls: list[int]
    total: int
    breakdown: str
    casting_level: int
    main_kind: str | None = None
    main_rolls: list[int] = []
    modifier: int = 0           # modificatore da incantatore, più i fissi della cura
    bonus: int = 0              # fisso dei privilegi (Discepolo della Vita)
    maximized: bool = False
    healed: int = 0             # PF davvero aggiunti a chi lancia (``apply_to_self``)
    healed_allies: list[dict] = []  # {id, name, healed}: PF davvero aggiunti a ogni alleato scelto
    self_healed: int = 0        # PF che chi lancia recupera per un privilegio (Guaritore Benedetto)
    option_result: OptionResult | None = absent_when_none()
    model_config = {"from_attributes": True}


class DamagePart(BaseModel):
    label: str   # main, second, extra
    type: str | None = None
    kind: str    # d6
    rolls: list[int]


class RollDamageResult(BaseModel):
    rolls: list[int]
    total: int
    half_damage: int
    save_halves: bool = True  # False: chi supera il TS non subisce danni (trucchetti, Disintegrazione)
    damage_type: str | None
    breakdown: str
    casting_level: int
    is_critical: bool
    scaled_dice: str = ""    # base dice after cantrip scaling, e.g. "2d10"
    # --- new fields for 3D animation ---
    main_kind: str           # e.g. "d6"
    main_rolls: list[int]    # only main dice (not extras)
    extra_kind: str | None = None   # "d4" or None
    extra_rolls: list[int] = []     # [] if no extra_dice
    extra_damage_type: str | None = None  # tipo della seconda parte di danno dell'incantesimo, se c'è
    parts: list[DamagePart] = []  # i gruppi di dadi, ciascuno col suo tipo
    option_result: OptionResult | None = absent_when_none()
    reroll_dice: list[list[int]] | None = absent_when_none()  # [lati, valore] dei dadi ritirabili, con l'indice del server
    twinned_damage: dict | None = absent_when_none()  # Incantesimo Raddoppiato: {rolls, total} del secondo bersaglio
    save_success_damage: int | None = absent_when_none()  # Trucchetto Potente: il danno di chi supera il TS (metà del totale)
    miss_damage: int | None = absent_when_none()  # attacco mancato: metà del danno iniziale (Freccia Acida di Melf)
    later_damage: dict | None = absent_when_none()  # se colpisce, a fine del turno seguente del bersaglio: {rolls, total} (Freccia Acida di Melf)
    self_healed: int | None = absent_when_none()  # PF recuperati da chi lancia: metà del danno (Tocco del Vampiro)
    model_config = {"from_attributes": True}
