"""Controlli della zona regola:2024/incantesimi-L7 (Palla di Fuoco Ritardata; Resurrezione è in CB-5049)."""
import pytest

from tests.caccia.test_cb_regola_2024_incantesimi_l6 import _lancio, _testo


@pytest.mark.caccia(id="CB-5106", fonte="2024 · Incantesimi · Palla di Fuoco Ritardata (TS Destrezza, 12d6 fuoco, metà se superato, +1d6 per slot oltre il 7°; +1d6 a ogni fine turno resta al master) · pag. 261",
                    zona="regola:2024/incantesimi-M-R", voce="regola", copre=["carta:2024/spells.md#Palla di Fuoco Ritardata",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(7, "12d6"), (9, "14d6")])
async def test_palla_di_fuoco_ritardata_2024_tira_12d6_fuoco_piu_1d6_per_slot(client, slot, dadi_attesi):
    riga, (j, _) = await _lancio(client, "wizard", "delayed-blast-fireball", slot, livello=17)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "fire", True, j["total"] // 2)
    _testo("delayed-blast-fireball", ("aumentano di 1d6 ogni volta che il tuo turno termina", "increases by 1d6 whenever your turn ends"))
