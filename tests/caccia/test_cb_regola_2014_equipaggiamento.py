"""Controlli della zona regola:2014/equipaggiamento."""
import pytest

from core.rules.starting_equipment import resolve

_COSTI = {"dungeoneer-pack": 12, "diplomat-pack": 39, "explorer-pack": 10, "entertainer-pack": 40, "priest-pack": 19,
          "burglar-pack": 16, "scholar-pack": 40}


@pytest.mark.caccia(id="CB-5113", fonte="2014 · Equipaggiamento · Dotazioni · pag. 151", zona="regola:2014/equipaggiamento",
                    voce="regola", copre=["carta:2014/equipment.md#Dotazioni / Equipment Packs (pag. 151)"])
@pytest.mark.parametrize("chiave", sorted(_COSTI))
def test_dotazione_2014_mostra_costo_e_contenuto(chiave):
    from core.rules import starting_equipment as se
    for lang in ("it", "en"):
        row = se._item(chiave, 1, lang, "2014")
        assert row["description"].startswith(f"{_COSTI[chiave]} ")
        assert "," in row["description"]
    assert "description" not in se._item(chiave, 1, "it", "2024")  # il 2024 ha il suo peso stampato
