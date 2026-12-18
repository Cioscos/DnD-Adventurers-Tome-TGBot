"""Controlli della zona regola:2014/incantesimi-L5 (Nube Mortale, Cono di Freddo, Piaga degli Insetti)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_g_l import _impara, _pg


async def _zona(client, classe, nome_classe, indice, slot):
    """Lancia la zona e ne ritira il danno come nei turni dopo (ingresso o turno nella zona): lo slot si spende una volta sola."""
    cid = await _pg(client, classe, 13, nome_classe)  # 13°: slot fino al 7°
    sid = await _impara(client, cid, indice)
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": slot})
    assert r.status_code == 200, r.text
    riga = next(s for s in r.json()["spells"] if s["id"] == sid)
    slots = (await client.get(f"/characters/{cid}")).json()["spell_slots"]
    tiri = []
    for _ in range(2):
        r = await client.post(f"/characters/{cid}/spells/{sid}/roll_damage", json={"casting_level": slot})
        assert r.status_code == 200, r.text
        tiri.append(r.json())
    assert (await client.get(f"/characters/{cid}")).json()["spell_slots"] == slots
    return riga, tiri


@pytest.mark.caccia(id="CB-5039", fonte="2014 · Incantesimi · Nube Mortale (concentrazione, TS Costituzione, 5d8 veleno, metà se superato, all'ingresso o a inizio turno, +1d8 per slot oltre il 5°) · pag. 256",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Nube Mortale", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(5, "5d8"), (6, "6d8")])
async def test_nube_mortale_2014_tira_5d8_veleno_piu_1d8_per_slot_e_si_ritira_senza_slot(client, slot, dadi_attesi):
    riga, tiri = await _zona(client, "sorcerer", "Stregone", "cloudkill", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    for j in tiri:
        assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "poison", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5040", fonte="2014 · Incantesimi · Cono di Freddo (istantaneo, TS Costituzione, 8d8 freddo, metà se superato, +1d8 per slot oltre il 5°) · pag. 224",
                    zona="regola:2014/incantesimi-A-C", voce="regola",
                    copre=["carta:2014/spells.md#Cono di Freddo", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(5, "8d8"), (7, "10d8")])
async def test_cono_di_freddo_2014_tira_8d8_freddo_piu_1d8_per_slot_con_ts_per_meta(client, slot, dadi_attesi):
    riga, (j, _) = await _zona(client, "sorcerer", "Stregone", "cone-of-cold", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", False)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "cold", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5041", fonte="2014 · Incantesimi · Piaga degli Insetti (concentrazione, TS Costituzione, 4d10 perforanti, metà se superato, alla comparsa, all'ingresso o a fine turno, +1d10 per slot oltre il 5°) · pag. 261",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Piaga degli Insetti", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(5, "4d10"), (6, "5d10")])
async def test_piaga_degli_insetti_2014_tira_4d10_perforanti_piu_1d10_per_slot_e_si_ritira_senza_slot(client, slot, dadi_attesi):
    riga, tiri = await _zona(client, "druid", "Druido", "insect-plague", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    for j in tiri:
        assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "piercing", True, j["total"] // 2)
