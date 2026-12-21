"""SQLAlchemy ORM models for D&D character management.

All models use async-compatible patterns.  The ``Base`` is shared across all
tables so ``init_db()`` can create everything in one call.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum as PyEnum
from typing import List, Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class SpellSlotsMode(str, PyEnum):
    AUTOMATIC = "automatic"
    MANUAL = "manual"


class RestorationType(str, PyEnum):
    LONG_REST = "long_rest"
    SHORT_REST = "short_rest"
    NONE = "none"
    MANUAL = "manual"


class FileType(str, PyEnum):
    PHOTO = "photo"
    DOCUMENT = "document"


class SessionRole(str, PyEnum):
    GAME_MASTER = "game_master"
    PLAYER = "player"


class SessionStatus(str, PyEnum):
    ACTIVE = "active"
    CLOSED = "closed"


class EquipmentSlot(str, PyEnum):
    HEAD = "head"
    NECK = "neck"
    CLOAK = "cloak"
    BODY = "body"
    HANDS = "hands"
    RING1 = "ring1"
    RING2 = "ring2"
    FEET = "feet"
    MAIN_HAND = "main_hand"
    OFF_HAND = "off_hand"
    AMMUNITION = "ammunition"


# ---------------------------------------------------------------------------
# Character (root entity)
# ---------------------------------------------------------------------------

class Character(Base):
    __tablename__ = "characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    # Optional lore fields
    race: Mapped[Optional[str]] = mapped_column(String(100))
    # Specie 2024 del motore (``core.rules.catalog.species_2024``, es. ``2024_dwarf``) e sue scelte (lignaggio, ...)
    species_key: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    species_options: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    gender: Mapped[Optional[str]] = mapped_column(String(50))

    # Hit points
    hit_points: Mapped[int] = mapped_column(Integer, default=0)
    current_hit_points: Mapped[int] = mapped_column(Integer, default=0)

    # Armor class components
    base_armor_class: Mapped[int] = mapped_column(Integer, default=10)
    shield_armor_class: Mapped[int] = mapped_column(Integer, default=0)
    magic_armor: Mapped[int] = mapped_column(Integer, default=0)
    # When True, equip/unequip events do NOT clobber the value — user manual override stays put.
    base_armor_class_override: Mapped[bool] = mapped_column(Boolean, default=False)
    shield_armor_class_override: Mapped[bool] = mapped_column(Boolean, default=False)
    # Unarmored Defense: when set ('wisdom' for Monk, 'constitution' for Barbarian), the
    # base AC is kept in sync as 10 + DEX mod + this ability's mod. NULL = disabled.
    unarmored_defense_ability: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Edizione delle regole seguita dal personaggio ("2014" | "2024")
    rules_edition: Mapped[str] = mapped_column(String(4), default="2014", server_default="2014")
    # Ultimo riposo lungo completo (ISO UTC): serve all'avviso sul limite di 24 h (2014) / 16 h (2024)
    last_long_rest_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Encumbrance
    carry_capacity: Mapped[int] = mapped_column(Integer, default=150)
    encumbrance: Mapped[float] = mapped_column(Float, default=0.0)
    # When True, Strength changes do NOT recompute carry_capacity — the user's
    # manual override stays put (mirrors base_armor_class_override).
    carry_capacity_override: Mapped[bool] = mapped_column(Boolean, default=False)

    # Spell slots
    spell_slots_mode: Mapped[str] = mapped_column(
        Enum(SpellSlotsMode), default=SpellSlotsMode.MANUAL
    )

    # Concentration tracking
    concentrating_spell_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("spells.id", ondelete="SET NULL"), nullable=True
    )

    # Custom paper-doll silhouette (E4)
    silhouette_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, default=None)

    # Flexible JSON fields
    rolls_history: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    notes: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    settings: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    # Stato del turno in corso (azione/bonus/reazione usate, attacchi fatti...): vedi api/services/rules_turn.py
    turn_state: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # Stati attivi dei privilegi (Ira...): lista di {key, feature_key, rounds_left, ends_on, data}; vedi api/services/rules_states.py
    active_states: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # Contatori cumulativi dei tiri: {"d20": {"1": 3, "20": 2}, ...} (faccia → conteggio)
    dice_stats: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    # Snapshot server-side dell'ultima operazione PF per l'annullamento:
    # {"op_id": str, "before": {...}, "after": {...}} (None = niente da annullare)
    hp_undo: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # Scelte di livello in sospeso: [{id, kind: "asi", class_key, level, created_at}]
    pending_choices: Mapped[Optional[list]] = mapped_column(JSON, nullable=True, default=list)

    # Active conditions (JSON dict: condition_slug → bool or int for exhaustion)
    conditions: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Skills proficiencies (JSON dict: skill_slug → bool; True = proficient)
    skills: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    # {chiave di core.data.tools: True | "expert"}: competenze negli strumenti
    tool_proficiencies: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Heroic Inspiration token (D&D 5e 2024)
    heroic_inspiration: Mapped[bool] = mapped_column(Boolean, default=False)

    # Saving throw proficiencies (JSON dict: ability_slug → bool; True = proficient)
    saving_throws: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Experience points (D&D 5e XP progression)
    experience_points: Mapped[int] = mapped_column(Integer, default=0)

    # Death saving throws (JSON: {"successes": 0, "failures": 0, "stable": false})
    death_saves: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Permanent death state — set by death rules (massive damage / 3 failures),
    # cleared only by POST /revive. Never reset by heal/rest/auto-reset.
    is_dead: Mapped[bool] = mapped_column(Boolean, default=False)

    # Temporary hit points (separate pool, absorb damage before regular HP)
    temp_hp: Mapped[int] = mapped_column(Integer, default=0)

    # Movement speed in feet (default 30)
    speed: Mapped[int] = mapped_column(Integer, default=30)

    # Expanded identity fields
    background: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    alignment: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # personality: {traits, ideals, bonds, flaws} all Optional[str]
    personality: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Languages known (JSON list of strings)
    languages: Mapped[Optional[list]] = mapped_column(JSON, default=list)

    # General proficiencies (armor, weapons, tools — JSON list of strings)
    general_proficiencies: Mapped[Optional[list]] = mapped_column(JSON, default=list)

    # Damage modifiers (JSON: {resistances: [], immunities: [], vulnerabilities: []})
    damage_modifiers: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Relationships
    classes: Mapped[List["CharacterClass"]] = relationship(
        back_populates="character", cascade="all, delete-orphan"
    )
    ability_scores: Mapped[List["AbilityScore"]] = relationship(
        back_populates="character", cascade="all, delete-orphan"
    )
    spells: Mapped[List["Spell"]] = relationship(
        back_populates="character", cascade="all, delete-orphan",
        foreign_keys="[Spell.character_id]",
    )
    spell_slots: Mapped[List["SpellSlot"]] = relationship(
        back_populates="character", cascade="all, delete-orphan"
    )
    items: Mapped[List["Item"]] = relationship(
        back_populates="character", cascade="all, delete-orphan"
    )
    currency: Mapped[Optional["Currency"]] = relationship(
        back_populates="character",
        cascade="all, delete-orphan",
        uselist=False,
    )
    abilities: Mapped[List["Ability"]] = relationship(
        back_populates="character", cascade="all, delete-orphan"
    )
    maps: Mapped[List["Map"]] = relationship(
        back_populates="character",
        cascade="all, delete-orphan",
        order_by="(Map.zone_name, Map.position, Map.id)",
    )
    homebrew_rules: Mapped[List["HomebrewRule"]] = relationship(
        back_populates="character", cascade="all, delete-orphan"
    )
    homebrew_resources: Mapped[List["HomebrewResource"]] = relationship(
        "HomebrewResource",
        primaryjoin="HomebrewResource.character_id == Character.id",
        cascade="all, delete-orphan",
        viewonly=False,
    )

    companions: Mapped[List["Companion"]] = relationship(
        back_populates="character", cascade="all, delete-orphan", order_by="Companion.id"
    )

    @property
    def ac(self) -> int:
        return self.base_armor_class + self.shield_armor_class + self.magic_armor

    @property
    def total_level(self) -> int:
        return sum(c.level for c in self.classes)

    @property
    def proficiency_bonus(self) -> int:
        """Return the proficiency bonus for the character's total level.

        Follows the standard D&D 5e table:
        Levels 1–4 → +2, 5–8 → +3, 9–12 → +4, 13–16 → +5, 17–20 → +6.
        Returns +2 for level 0 (no class assigned yet).
        """
        level = self.total_level
        if level <= 0:
            return 2
        return 2 + (level - 1) // 4

    @property
    def class_summary(self) -> str:
        if not self.classes:
            return "Nessuna classe"
        parts = []
        for c in self.classes:
            part = f"{c.class_name} {c.level}"
            if c.subclass:
                part += f" ({c.subclass})"
            parts.append(part)
        return " / ".join(parts)

    def recalculate_encumbrance(self) -> None:
        from core.game.containers import carried_weight
        self.encumbrance = carried_weight(self.items, {}, False)

    def recalculate_carry_capacity(self) -> None:
        if self.carry_capacity_override:
            return
        from core.game.stats import effective_ability_score  # import locale: stats conosce i modelli
        base = next((s.value for s in self.ability_scores if s.name == "strength"), 10)
        # La Forza che conta è quella della scheda, oggetti indossati compresi (Guanti del potere dell'ogre).
        self.carry_capacity = effective_ability_score("strength", base, [i for i in self.items if i.is_equipped])[0] * 15


# ---------------------------------------------------------------------------
# CharacterClass (multiclassing)
# ---------------------------------------------------------------------------

class CharacterClass(Base):
    __tablename__ = "character_classes"
    __table_args__ = (UniqueConstraint("character_id", "class_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False
    )
    class_name: Mapped[str] = mapped_column(String(100), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1)
    subclass: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # Chiave di catalogo (core/rules/subclasses.py) riconosciuta dal testo; None se testo libero
    subclass_key: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # Opzioni di classe scelte: {gruppo: [chiave_opzione]} (core/rules/types.py::ChoiceSpec)
    options: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, default=dict)
    # Spellcasting ability for this class (e.g. "intelligence", "wisdom", "charisma")
    spellcasting_ability: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # Hit die size for this class (e.g. 6, 8, 10, 12)
    hit_die: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # Dadi vita spesi (residui = level - hit_dice_used). Spec 2026-07-17.
    hit_dice_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")

    character: Mapped["Character"] = relationship(back_populates="classes")
    # NB: le ex-"risorse di classe" (Furia, Punti Ki, …) sono state assorbite in
    # Ability (is_class_feature=True, source_class_id=questa classe). La tabella
    # class_resources è stata ritirata; non esiste più alcuna relazione qui.


# ---------------------------------------------------------------------------
# AbilityScore (FOR, DES, COS, INT, SAG, CAR)
# ---------------------------------------------------------------------------

ABILITY_NAMES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")


class AbilityScore(Base):
    __tablename__ = "ability_scores"
    __table_args__ = (UniqueConstraint("character_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    value: Mapped[int] = mapped_column(Integer, default=10)

    character: Mapped["Character"] = relationship(back_populates="ability_scores")

    @property
    def modifier(self) -> int:
        return (self.value - 10) // 2


# ---------------------------------------------------------------------------
# Spell
# ---------------------------------------------------------------------------

class Spell(Base):
    __tablename__ = "spells"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[Optional[str]] = mapped_column(Text)

    # Extended D&D 5e properties
    casting_time: Mapped[Optional[str]] = mapped_column(String(100))
    range_area: Mapped[Optional[str]] = mapped_column(String(100))
    components: Mapped[Optional[str]] = mapped_column(String(200))
    duration: Mapped[Optional[str]] = mapped_column(String(100))
    is_concentration: Mapped[bool] = mapped_column(Boolean, default=False)
    is_ritual: Mapped[bool] = mapped_column(Boolean, default=False)
    higher_level: Mapped[Optional[str]] = mapped_column(Text)
    attack_save: Mapped[Optional[str]] = mapped_column(String(100))
    damage_dice: Mapped[Optional[str]] = mapped_column(String(100))
    damage_type: Mapped[Optional[str]] = mapped_column(String(100))
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    # Catalogo SRD: scuola, indice (match con gli oggetti) e dadi di upcast per livello.
    school: Mapped[Optional[str]] = mapped_column(String(30))
    srd_index: Mapped[Optional[str]] = mapped_column(String(80))
    higher_levels_dice: Mapped[Optional[str]] = mapped_column(String(20))
    # Seconda parte del danno, di un altro tipo (Colpo infuocato: fuoco e radioso); si tira insieme alla prima.
    extra_damage_dice: Mapped[Optional[str]] = mapped_column(String(20))
    extra_damage_type: Mapped[Optional[str]] = mapped_column(String(100))
    # Preparazione (solo classi che preparano: Chierico/Druido/Paladino/Mago).
    # Backfill legacy a True in _MIGRATIONS; i nuovi incantesimi nascono False
    # (default in SpellCreate). Ignorata per i known caster.
    is_prepared: Mapped[bool] = mapped_column(Boolean, default=False)
    # Classe di CD e attacco; NULL (tutti i personaggi esistenti) = la classe migliore.
    class_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("character_classes.id", ondelete="SET NULL"), nullable=True
    )
    # Fuori dal limite dei preparati e non togliibile con «non preparare».
    always_prepared: Mapped[bool] = mapped_column(Boolean, default=False)
    # Libro degli Incantesimi del Mago: nel libro, e nella copia di riserva (solo gli incantesimi di livello 1+ del Mago)
    in_spellbook: Mapped[bool] = mapped_column(Boolean, default=False)
    in_backup: Mapped[bool] = mapped_column(Boolean, default=False)

    character: Mapped["Character"] = relationship(
        back_populates="spells", foreign_keys=[character_id]
    )


# ---------------------------------------------------------------------------
# SpellSlot
# ---------------------------------------------------------------------------

class SpellSlot(Base):
    __tablename__ = "spell_slots"
    # is_pact is part of the unique key so a Warlock multiclass can hold both a
    # regular pool and a Pact Magic pool at the same spell level (RAW: the two
    # pools are separate, with different recovery — pact recovers on a short rest).
    __table_args__ = (UniqueConstraint("character_id", "level", "is_pact"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[int] = mapped_column(Integer, default=0)
    # True = Warlock Pact Magic slot (separate pool, short-rest recovery).
    is_pact: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    character: Mapped["Character"] = relationship(back_populates="spell_slots")

    @property
    def available(self) -> int:
        return max(0, self.total - self.used)

    def use_slot(self) -> None:
        if self.used >= self.total:
            raise ValueError(f"Nessuno slot disponibile al livello {self.level}.")
        self.used += 1

    def restore_slot(self) -> None:
        if self.used > 0:
            self.used -= 1

    def restore_all(self) -> None:
        self.used = 0


# ---------------------------------------------------------------------------
# Item (bag)
# ---------------------------------------------------------------------------

class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    ammo_spent: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # munizioni spese dall'ultimo recupero
    # Item typing: "generic" | "weapon" | "armor" | "shield" | "consumable"
    #            | "tool" | "accessory" | "gear" | "potion" | "scroll" | "other"
    item_type: Mapped[str] = mapped_column(String(20), default="generic")
    # JSON blob for type-specific metadata (damage_dice, ac_value, etc.)
    item_metadata: Mapped[Optional[str]] = mapped_column(Text)
    # Whether the item is currently equipped (relevant for weapon/armor/shield)
    is_equipped: Mapped[bool] = mapped_column(Boolean, default=False)
    # Paper-doll slot assignment (None = not slotted)
    equipment_slot: Mapped[Optional[EquipmentSlot]] = mapped_column(
        Enum(EquipmentSlot, native_enum=False, length=20),
        nullable=True,
        default=None,
    )
    # Parent container item (None = loose in the bag)
    container_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("items.id", ondelete="SET NULL"), nullable=True, default=None
    )

    character: Mapped["Character"] = relationship(back_populates="items")


# ---------------------------------------------------------------------------
# Currency
# ---------------------------------------------------------------------------

class Currency(Base):
    __tablename__ = "currencies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("characters.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    copper: Mapped[int] = mapped_column(Integer, default=0)
    silver: Mapped[int] = mapped_column(Integer, default=0)
    electrum: Mapped[int] = mapped_column(Integer, default=0)
    gold: Mapped[int] = mapped_column(Integer, default=0)
    platinum: Mapped[int] = mapped_column(Integer, default=0)

    character: Mapped["Character"] = relationship(back_populates="currency")

    # Conversion rates to copper
    RATES = {"copper": 1, "silver": 10, "electrum": 50, "gold": 100, "platinum": 1000}

    def total_in_copper(self) -> int:
        return sum(
            getattr(self, k) * v for k, v in self.RATES.items()
        )

    def convert(self, source: str, target: str, amount: int) -> bool:
        """Convert *amount* of *source* currency to *target*. Returns True on success."""
        source_copper = self.RATES[source] * amount
        target_amount = source_copper // self.RATES[target]
        remainder_copper = source_copper % self.RATES[target]
        if getattr(self, source) < amount:
            return False
        setattr(self, source, getattr(self, source) - amount)
        setattr(self, target, getattr(self, target) + target_amount)
        self.copper += remainder_copper
        return True


# ---------------------------------------------------------------------------
# Ability (special abilities / features)
# ---------------------------------------------------------------------------

class Ability(Base):
    __tablename__ = "abilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    max_uses: Mapped[Optional[int]] = mapped_column(Integer)
    uses: Mapped[Optional[int]] = mapped_column(Integer)
    is_passive: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    restoration_type: Mapped[str] = mapped_column(
        Enum(RestorationType), default=RestorationType.NONE
    )
    # Provenienza: feature auto-generata da una classe (Furia, Punti Ki, …).
    # source_class_id lega l'abilità alla CharacterClass che la genera; feature_key
    # è la chiave stabile di catalogo (es. "barbarian.rage") usata dal re-sync al
    # level-up. Entrambi NULL + is_class_feature False per le abilità manuali.
    source_class_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("character_classes.id", ondelete="CASCADE"), nullable=True
    )
    is_class_feature: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    feature_key: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # Costo in azioni: action | bonus_action | reaction | free | special (NULL = non indicato).
    action_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    # Usi recuperati a ogni riposo breve (NULL = la ricarica segue solo restoration_type).
    short_rest_recovers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # Scelte proprie di un talento (`feat.*`): abilità di Abile, lista di Iniziato alla magia, caratteristica del +1
    options: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    character: Mapped["Character"] = relationship(back_populates="abilities")

    def use(self) -> None:
        if self.max_uses is not None and self.uses is not None:
            if self.uses <= 0:
                raise ValueError(f"Nessun uso rimanente per '{self.name}'.")
            self.uses -= 1

    def restore(self) -> None:
        if self.max_uses is not None:
            self.uses = self.max_uses


# ---------------------------------------------------------------------------
# Map (zone → Telegram file_id)
# ---------------------------------------------------------------------------

class Map(Base):
    __tablename__ = "maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    zone_name: Mapped[str] = mapped_column(String(200), nullable=False)
    file_id: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    file_type: Mapped[str] = mapped_column(Enum(FileType), default=FileType.PHOTO)
    local_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    character: Mapped["Character"] = relationship(back_populates="maps")


# ---------------------------------------------------------------------------
# CharacterHistory (audit log of character changes)
# ---------------------------------------------------------------------------

class CharacterHistory(Base):
    """One entry in the character's modification history."""

    __tablename__ = "character_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timestamp: Mapped[str] = mapped_column(String(20), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    meta: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


# ---------------------------------------------------------------------------
# Game session (invite-code based, managed by the webapp)
# ---------------------------------------------------------------------------

class Campaign(Base):
    """Persistent campaign; the party stash is a hidden Character (user_id=0)."""

    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    invite_code: Mapped[str] = mapped_column(String(8), unique=True, index=True, nullable=False)
    gm_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    stash_character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id"), nullable=False
    )
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)

    members: Mapped[List["CampaignMember"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class CampaignMember(Base):
    """A character enrolled in a campaign (one campaign per character)."""

    __tablename__ = "campaign_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id"), nullable=False, unique=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    player_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="active", nullable=False)  # active|reserve|dead
    joined_at: Mapped[str] = mapped_column(String(50), nullable=False)

    campaign: Mapped["Campaign"] = relationship(back_populates="members")


class CampaignLore(Base):
    """Master-authored lore entry; draft while revealed_at is NULL."""

    __tablename__ = "campaign_lore"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    image_path: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    audio_path: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    revealed_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # Compendium: kind lore|npc|organization|place|quest|loot; parent_id/place_id/entry_id
    # are plain integers (no FK) so the service layer owns cascade and orphan handling.
    kind: Mapped[str] = mapped_column(String(20), default="lore", nullable=False)
    parent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    quest_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    quest_status: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)
    quest_reward: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    checklist_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False)


class CampaignQuestStep(Base):
    """Checklist step of a quest entry."""

    __tablename__ = "campaign_quest_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lore_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaign_lore.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(String(300), nullable=False)
    done_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)


class CampaignLoreLink(Base):
    """Bond between compendium entries (or a free-text target when to_id is NULL)."""

    __tablename__ = "campaign_lore_links"
    __table_args__ = (UniqueConstraint("from_id", "to_id", "kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaign_lore.id", ondelete="CASCADE"), nullable=False, index=True
    )
    to_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("campaign_lore.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    attitude: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    revealed_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False)


class CampaignSchedule(Base):
    """A planned evening; starts_at is naive-UTC ISO (YYYY-MM-DDTHH:MM:SS)."""

    __tablename__ = "campaign_schedule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    starts_at: Mapped[str] = mapped_column(String(50), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    reminded_day_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reminded_hour_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    session_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)


class CampaignMap(Base):
    """Atlas map uploaded by the GM; hidden while revealed_at is NULL."""

    __tablename__ = "campaign_maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    image_path: Mapped[str] = mapped_column(String(300), nullable=False)
    place_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    revealed_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False)


class CampaignMarkerType(Base):
    """Custom marker type of a campaign (builtin types live in api/services/atlas.py)."""

    __tablename__ = "campaign_marker_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    icon: Mapped[str] = mapped_column(String(40), nullable=False)
    color: Mapped[str] = mapped_column(String(20), nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)


class CampaignMapMarker(Base):
    """Marker on an atlas map; x/y are fractions in [0, 1]; visibility private|public."""

    __tablename__ = "campaign_map_markers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    map_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaign_maps.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    author_character_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    author_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)  # NULL for the GM
    type_key: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    custom_type_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("campaign_marker_types.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    visibility: Mapped[str] = mapped_column(String(10), default="private", nullable=False)
    link_map_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("campaign_maps.id", ondelete="SET NULL"), nullable=True
    )
    entry_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    revealed_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False)


class GameSession(Base):
    """A live game session hosted by a Game Master with invite-code access."""

    __tablename__ = "game_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(6), unique=True, index=True, nullable=False)
    gm_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        Enum(SessionStatus), default=SessionStatus.ACTIVE, index=True, nullable=False
    )
    title: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    gm_display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    last_activity_at: Mapped[str] = mapped_column(String(50), nullable=False)
    closed_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    campaign_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # Fotografia del riepilogo di fine serata (api/services/recap.py); NULL = nessuno.
    recap: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # Giocatori usciti prima della chiusura: [{user_id, character_id, dice_stats_start}].
    departed: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    participants: Mapped[List["SessionParticipant"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    messages: Mapped[List["SessionMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class SessionParticipant(Base):
    """A participant in a game session — either the GM or a Player with a PG."""

    __tablename__ = "session_participants"
    __table_args__ = (UniqueConstraint("session_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    role: Mapped[str] = mapped_column(Enum(SessionRole), nullable=False)
    character_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="SET NULL"), nullable=True, index=True
    )
    display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    joined_at: Mapped[str] = mapped_column(String(50), nullable=False)
    # Copia di Character.dice_stats all'ingresso: il riepilogo fa la differenza alla chiusura.
    dice_stats_start: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # Ultima voce di cronologia precedente all'ingresso: il riepilogo della serata conta da lì in poi (NULL: dall'inizio)
    history_start_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    session: Mapped["GameSession"] = relationship(back_populates="participants")
    character: Mapped[Optional["Character"]] = relationship()

    @property
    def character_name(self) -> Optional[str]:
        # Richiede `character` già caricato (selectinload) negli endpoint async.
        return self.character.name if self.character is not None else None


class SessionMessage(Base):
    """A chat message exchanged inside a game session."""

    __tablename__ = "session_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    role: Mapped[str] = mapped_column(Enum(SessionRole), nullable=False)
    body: Mapped[str] = mapped_column(String(1000), nullable=False)
    sent_at: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    recipient_user_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True, index=True
    )
    # PG che ha ricevuto l'oggetto: il giocatore può cambiarlo a serata aperta
    recipient_character_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sender_display_name: Mapped[Optional[str]] = mapped_column(
        String(120), nullable=True
    )
    item_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True, index=False
    )
    item_name: Mapped[Optional[str]] = mapped_column(
        String(120), nullable=True
    )
    item_quantity: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )
    # JSON snapshot of a PG-to-PG trade (public feed row); NULL for ordinary messages
    trade_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    session: Mapped["GameSession"] = relationship(back_populates="messages")


# ---------------------------------------------------------------------------
# Combat tracker (encounters inside game sessions)
# ---------------------------------------------------------------------------

class Encounter(Base):
    """A combat encounter inside a game session.

    ``mode``/``status`` are plain strings validated by Pydantic at the API
    boundary (Literal) — NOT SQLAlchemy Enum, to avoid the known
    write-accepts/read-crashes Enum pitfall.
    At most one encounter with status != 'ended' per session (enforced in
    the router, not by a DB constraint).
    """

    __tablename__ = "encounters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(String(10), nullable=False)  # light | full
    status: Mapped[str] = mapped_column(
        String(10), default="setup", index=True, nullable=False
    )  # setup | active | ended
    round: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # No FK: avoids the encounters<->combatants circular dependency.
    active_combatant_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    ended_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # Snapshot per annullare l'ultimo avanzamento di turno
    last_advance_undo: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    combatants: Mapped[List["Combatant"]] = relationship(
        back_populates="encounter", cascade="all, delete-orphan"
    )


class Combatant(Base):
    """One row in an encounter's initiative order — a PC or a monster.

    PC rows carry character_id/owner_user_id and never store HP/AC here
    (the sheet is the source of truth). Monster HP/AC are populated only
    in 'full' mode.
    """

    __tablename__ = "combatants"
    __table_args__ = (UniqueConstraint("encounter_id", "character_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    encounter_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("encounters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # pc | monster
    character_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="SET NULL"), nullable=True, index=True
    )
    owner_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    initiative: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    initiative_die: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    initiative_mod: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_hp: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    current_hp: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ac: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    conditions: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    is_dead: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Colto di sorpresa nel primo turno: lo segna il GM; cade a fine del primo turno del combattente.
    surprised: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    # Secondo turno del primo round (Riflessi da Furfante): id del personaggio di cui è il turno. Ha ``character_id`` nullo
    # (la coppia incontro-personaggio è unica) e dopo il primo round l'ordine di turno lo salta.
    extra_turn_of: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    encounter: Mapped["Encounter"] = relationship(back_populates="combatants")


class ConditionEffect(Base):
    """Metadati di UNA condizione attiva su UN bersaglio (PG o mostro).

    Esiste solo finché la condizione è attiva nella mappa ``conditions`` del
    bersaglio. Enum come stringhe (validate da Pydantic Literal).
    """

    __tablename__ = "condition_effects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=True, index=True
    )
    combatant_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("combatants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    expiry_anchor: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # owner | source
    expiry_edge: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # start | end
    expiry_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    save_ability: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    save_dc: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    save_edge: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # start | end
    # Se True il prossimo bordo save_edge non crea TS e azzera il flag
    save_skip_once: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_combatant_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("combatants.id", ondelete="SET NULL"), nullable=True
    )
    source_character_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="SET NULL"), nullable=True
    )
    ends_with_concentration: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_spell_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("spells.id", ondelete="SET NULL"), nullable=True
    )
    # Concentrazione su un incantesimo di un oggetto o privilegio: chiave di ``item_concentration``
    source_item_spell: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    applied_by_gm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Fonte scritta dal GM ("Ragnatela"), oltre o al posto della creatura (U35)
    source_note: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    encounter_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True
    )
    # True: effetto di un privilegio in attesa del TS del bersaglio. La condizione non è sulla scheda e la durata non
    # decorre; un TS fallito lo attiva, uno superato lo elimina.
    pending: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Chiave dell'effetto di un privilegio (`TargetEffect.immune_on_success`): un TS superato rende il bersaglio immune a
    # quell'effetto per chi l'ha usato (`source_character_id`) fino al suo prossimo riposo lungo.
    immunity_key: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # Altre condizioni dello stesso effetto (`TargetEffect.also`), separate da virgola: arrivano insieme alla prima col TS fallito.
    also_slugs: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    # Seconda caratteristica del TS fra cui sceglie il bersaglio (Collera della Natura 2014: Forza o Destrezza)
    save_alt_ability: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)


class PendingSave(Base):
    """TS ripetuto in attesa (o esito recente) per un ConditionEffect."""

    __tablename__ = "pending_saves"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    effect_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("condition_effects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    character_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=True, index=True
    )
    combatant_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("combatants.id", ondelete="CASCADE"), nullable=True
    )
    ability: Mapped[str] = mapped_column(String(20), nullable=False)
    dc: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="pending", nullable=False)  # pending | failed | passed
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    resolved_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    last_roll: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ---------------------------------------------------------------------------
# Homebrew rules engine
# ---------------------------------------------------------------------------

class HomebrewRule(Base):
    """A user-authored homebrew rule attached to a character.

    The DSL field stores the full rule definition (subject, properties, tables,
    passive_modifiers, triggers) as a JSON document. See spec
    `docs/superpowers/specs/2026-05-27-homebrew-rules-engine-design.md`.
    """
    __tablename__ = "homebrew_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    dsl: Mapped[dict] = mapped_column(JSON, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    template_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False)

    character: Mapped["Character"] = relationship(back_populates="homebrew_rules")
    resources: Mapped[List["HomebrewResource"]] = relationship(
        back_populates="rule", cascade="all, delete-orphan"
    )


class HomebrewResource(Base):
    """Runtime resource owned by a homebrew rule (e.g. Luck Points)."""
    __tablename__ = "homebrew_resources"
    __table_args__ = (UniqueConstraint("character_id", "key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("homebrew_rules.id", ondelete="CASCADE"), index=True, nullable=False
    )
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    key: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    current: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    restoration_type: Mapped[str] = mapped_column(
        Enum(RestorationType), default=RestorationType.NONE, nullable=False
    )

    rule: Mapped["HomebrewRule"] = relationship(back_populates="resources")


# ---------------------------------------------------------------------------
# Content sharing (snapshot di item/note condivisi via deep link Telegram)
# ---------------------------------------------------------------------------

class ContentShare(Base):
    """Snapshot condivisibile di un item o una nota (deep link ``shr_<token>``).

    Il payload è congelato alla condivisione: il destinatario importa una
    copia indipendente anche se il mittente poi cancella l'originale.
    ``created_at``/``expires_at`` sono ISO-8601 UTC (String, come le altre
    tabelle recenti) — il confronto lessicografico equivale a quello temporale.
    """

    __tablename__ = "content_shares"

    token: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # "item" | "note"
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    # Solo note vocali: copia dell'audio in data/shared_voice/{token}.{ext}
    voice_file_path: Mapped[Optional[str]] = mapped_column(String(500))
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sender_char_name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    expires_at: Mapped[str] = mapped_column(String(50), nullable=False)


class Companion(Base):
    """Familiar, companion, mount, summon or wild-shape form with a minimal statblock."""
    __tablename__ = "companions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    srd_index: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    statblock: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    max_hp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_hp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    temp_hp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    armor_class: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    feature_key: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)

    character: Mapped["Character"] = relationship(back_populates="companions")


class BotUser(Base):
    """Utente che ha premuto /start (o si è (dis)iscritto agli annunci).

    Unica tabella scritta dal bot. ``announcements`` = riceve gli annunci delle
    nuove versioni; /start non lo riattiva, solo /subscribe.
    """

    __tablename__ = "bot_users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    language_code: Mapped[Optional[str]] = mapped_column(String(16))
    announcements: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)


class AppMeta(Base):
    """Key/value di stato dell'app (es. ``last_announced_version``)."""

    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(64), nullable=False)


class AllyReactionRequest(Base):
    """Richiesta di reazione agli alleati per un danno che un PG sta per subire (Intercettazione, Parole Taglienti).

    ``answers``: ``[{donor_id, feature_key, status: waiting|used|declined, reduction, rolls, spent}]``; ``spent`` dice cosa
    ha pagato il donatore (slot di turno, riga ``Ability`` e usi) per poterlo rimborsare. Le transizioni sono UPDATE
    condizionati: ``rev`` sale a ogni scrittura di ``answers``. I tempi sono UTC senza fuso.
    """

    __tablename__ = "ally_reaction_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    receiver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    damage: Mapped[int] = mapped_column(Integer, nullable=False)
    damage_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    refunded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    answers: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    rev: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class VttLink(Base):
    """Collegamento di una campagna al tavolo virtuale (VTT): uno per campagna.

    Il VTT chiama ``/vtt/link/*`` con ``Bearer <linkToken>``, salvato solo come hash; il bot firma gli avvisi con
    ``webhook_secret`` (in chiaro: serve per firmare). ``seq`` numera i batch inviati e sopravvive ai riavvii."""

    __tablename__ = "vtt_links"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    vtt_campaign_id: Mapped[str] = mapped_column(String(200), nullable=False)
    events_url: Mapped[str] = mapped_column(String(500), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    webhook_secret: Mapped[str] = mapped_column(String(64), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False)
    last_ok_at: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
