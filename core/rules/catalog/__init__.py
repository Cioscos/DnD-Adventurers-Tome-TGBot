"""Registro dei privilegi di classe per edizione; i Task 19-42 lo riempiono."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

from core.rules.edition import character_edition, class_key
from core.rules.types import FeatureSpec

# Aumenta ogni task che aggiunge o cambia un catalogo di classe (R33): all'avvio dell'API, se la versione salvata in
# `app_meta` è diversa, i personaggi esistenti passano una volta dal sync (`api/services/catalog_migration.py`).
CATALOG_VERSION = 101

_REGISTRY: dict[tuple[str, str], tuple[FeatureSpec, ...]] = {}


def features_for(edition: str, key: str | None) -> tuple[FeatureSpec, ...]:
    return _REGISTRY.get((edition, key), ())


def _applies(spec: FeatureSpec, row: Any) -> bool:
    if spec.level > row.level:
        return False
    if spec.subclass is not None and spec.subclass != row.subclass_key:
        return False
    if spec.option_group is not None:
        # la colonna `options` nasce al Task 5: fino ad allora nessuna opzione è scelta
        chosen = (getattr(row, "options", None) or {}).get(spec.option_group, [])
        return spec.option_key in chosen
    return True


_CACHE: ContextVar[dict[int, list] | None] = ContextVar("active_features_cache", default=None)


@contextmanager
def cached_features() -> Iterator[None]:
    """Nel blocco ``active_features`` si calcola una volta per personaggio (la scheda lo chiede più di cento volte).
    Solo dove classi, talenti e specie non cambiano: chi li modifica resta fuori dal blocco."""
    token = _CACHE.set({})
    try:
        yield
    finally:
        _CACHE.reset(token)


def active_features(char: Any) -> list[tuple[FeatureSpec, Any]]:
    """Privilegi attivi di tutte le classi (filtro su livello di classe, `subclass_key` e opzioni scelte) e dei talenti
    posseduti (``core.rules.catalog.feats``: la riga è un ``FeatSource``) e dei tratti di specie 2024 (``SpeciesSource``)."""
    cache = _CACHE.get()
    if cache is None:
        return _active_features(char)
    if id(char) not in cache:
        cache[id(char)] = _active_features(char)
    return list(cache[id(char)])  # copia: chi la riceve può modificarla


def _active_features(char: Any) -> list[tuple[FeatureSpec, Any]]:
    from core.rules.catalog.feats import owned_feats  # import locale: il registro dei talenti importa i tipi
    from core.rules.catalog.species_2024 import owned_species
    edition = character_edition(char)
    return [(spec, row) for row in char.classes
            for spec in features_for(edition, class_key(row)) if _applies(spec, row)] + owned_feats(char) + owned_species(char)


def _register() -> None:
    """Carica i cataloghi di classe a mano a mano che i Task 19-42 li scrivono."""
    from core.rules.catalog.y2014 import barbarian as barbarian_2014
    from core.rules.catalog.y2014 import bard as bard_2014
    from core.rules.catalog.y2014 import cleric as cleric_2014
    from core.rules.catalog.y2014 import druid as druid_2014
    from core.rules.catalog.y2014 import fighter as fighter_2014
    from core.rules.catalog.y2014 import monk as monk_2014
    from core.rules.catalog.y2014 import paladin as paladin_2014
    from core.rules.catalog.y2014 import ranger as ranger_2014
    from core.rules.catalog.y2014 import rogue as rogue_2014
    from core.rules.catalog.y2014 import sorcerer as sorcerer_2014
    from core.rules.catalog.y2014 import warlock as warlock_2014
    from core.rules.catalog.y2014 import wizard as wizard_2014
    from core.rules.catalog.y2024 import barbarian as barbarian_2024
    from core.rules.catalog.y2024 import bard as bard_2024
    from core.rules.catalog.y2024 import cleric as cleric_2024
    from core.rules.catalog.y2024 import druid as druid_2024
    from core.rules.catalog.y2024 import fighter as fighter_2024
    from core.rules.catalog.y2024 import monk as monk_2024
    from core.rules.catalog.y2024 import paladin as paladin_2024
    from core.rules.catalog.y2024 import ranger as ranger_2024
    from core.rules.catalog.y2024 import rogue as rogue_2024
    from core.rules.catalog.y2024 import sorcerer as sorcerer_2024
    from core.rules.catalog.y2024 import warlock as warlock_2024
    from core.rules.catalog.y2024 import wizard as wizard_2024

    for module in (barbarian_2014, bard_2014, cleric_2014, druid_2014, fighter_2014, monk_2014, paladin_2014, ranger_2014, rogue_2014, sorcerer_2014, warlock_2014, wizard_2014, barbarian_2024, bard_2024, cleric_2024, druid_2024, fighter_2024, monk_2024, paladin_2024, ranger_2024, rogue_2024, sorcerer_2024, warlock_2024, wizard_2024):
        for spec in module.FEATURES:
            _REGISTRY[(spec.edition, spec.class_key)] = _REGISTRY.get((spec.edition, spec.class_key), ()) + (spec,)


_register()
