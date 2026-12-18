"""Controlli della zona regola:2014/incantesimi-L4 (Aura di Purezza, Inaridire, Tentacoli Neri di Evard, Rampicante Afferrante, Guardiano della Fede, Muro di Fuoco)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_g_l import _dal_catalogo, _impara, _pg
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID, as_user
from tests.integration.rules.test_2014_bard import _roll_keys
from tests.integration.rules.test_spell_effects_defenses import _cast, _hit, _sheet, _table


@pytest.mark.caccia(id="CB-5033", fonte="2014 · Incantesimi · Aura di Purezza (resistenza al veleno e vantaggio ai TS contro accecato, affascinato, assordato, avvelenato, paralizzato, spaventato, stordito) · pag. 215",
                    zona="regola:2014/incantesimi-A-C", voce="regola",
                    copre=["carta:2014/spells.md#Aura di Purezza", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "GET /characters/{char_id}/roll-options", "PATCH /characters/{char_id}/hp"])
async def test_aura_di_purezza_2014_da_resistenza_al_veleno_e_vantaggio_confermato_ai_ts_a_chi_siede(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Aura of Purity", "aura-of-purity", 4)
    as_user(PLAYER_ID)
    assert "spell:aura_of_purity:save" not in await _roll_keys(client, hero, "save")
    assert await _hit(client, hero, 10, "poison") == 10
    await _cast(client, caster, spell, [hero], level=4)
    assert "poison" in (await _sheet(client, hero))["computed"]["resistances"]
    assert await _hit(client, hero, 10, "poison") == 5
    assert await _hit(client, hero, 10, "fire") == 10
    as_user(PLAYER_ID)
    assert "spell:aura_of_purity:save" in await _roll_keys(client, hero, "save")
    as_user(GM_ID)
    await client.patch(f"/characters/{caster}/concentration", json={"spell_id": None})
    assert await _hit(client, hero, 10, "poison") == 10  # finisce con la concentrazione


async def _danno(client, classe, nome_classe, indice, slot):
    cid = await _pg(client, classe, 9, nome_classe)
    if classe == "wizard":  # nel libro, come lo aggiunge la webapp al Mago
        r = await client.post(f"/characters/{cid}/spells", json={**_dal_catalogo(indice), "is_prepared": False})
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        assert (await client.patch(f"/characters/{cid}/currency", json={"gold": 1000})).status_code == 200  # la copia costa oro
        r = await client.post(f"/characters/{cid}/spells/{sid}/copy", json={"mode": "copy"})
        assert r.status_code == 200, r.text
        r = await client.patch(f"/characters/{cid}/spells/{sid}", json={"is_prepared": True})
        assert r.status_code == 200, r.text
    else:
        sid = await _impara(client, cid, indice)
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": slot})
    assert r.status_code == 200, r.text
    assert r.json()["damage_unrollable"] is False  # la UI non dice «correggi i dadi»
    riga = next(s for s in r.json()["spells"] if s["id"] == sid)
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_damage", json={"casting_level": slot})
    assert r.status_code == 200, r.text
    return riga, r.json()


@pytest.mark.caccia(id="CB-5034", fonte="2014 · Incantesimi · Inaridire (TS Costituzione, 8d8 necrotici, metà se superato, +1d8 per slot oltre il 4°) · pag. 244",
                    zona="regola:2014/incantesimi-G-L", voce="regola",
                    copre=["carta:2014/spells.md#Inaridire", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(4, "8d8"), (5, "9d8")])
async def test_inaridire_2014_tira_8d8_necrotici_piu_1d8_per_slot_con_ts_costituzione_per_meta(client, slot, dadi_attesi):
    riga, j = await _danno(client, "druid", "Druido", "blight", slot)
    assert riga["attack_save"] == "SAVE"
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "necrotic", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5035", fonte="2014 · Incantesimi · Tentacoli Neri di Evard (TS Destrezza o 3d6 contundenti e trattenuto, nessuna scala per slot) · pag. 285",
                    zona="regola:2014/incantesimi-S-Z", voce="regola",
                    copre=["carta:2014/spells.md#Tentacoli Neri di Evard", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [4, 5])
async def test_tentacoli_neri_2014_tirano_3d6_contundenti_con_ts_destrezza_a_ogni_slot(client, slot):
    riga, j = await _danno(client, "wizard", "Mago", "black-tentacles", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    assert (j["scaled_dice"], j["damage_type"]) == ("3d6", "bludgeoning")


@pytest.mark.caccia(id="CB-5036", fonte="2014 · Incantesimi · Rampicante Afferrante (TS Destrezza o tirata di 6 m: nessun danno nel 2014) · pag. 267",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Rampicante Afferrante", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
async def test_rampicante_afferrante_2014_chiede_ts_destrezza_e_non_infligge_danni(client):
    cid = await _pg(client, "druid", 9, "Druido")
    sid = await _impara(client, cid, "grasping-vine")
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 4})
    assert r.status_code == 200, r.text
    riga = next(s for s in r.json()["spells"] if s["id"] == sid)
    assert (riga["attack_save"], riga["damage_dice"]) == ("SAVE", None)
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_damage", json={"casting_level": 4})
    assert r.status_code != 200  # i 4d8 sono della 2024: il 2014 tira solo il rampicante


@pytest.mark.caccia(id="CB-5037", fonte="2014 · Incantesimi · Guardiano della Fede (TS Destrezza, 20 radiosi fissi, metà se superato) · pag. 240",
                    zona="regola:2014/incantesimi-G-L", voce="regola",
                    copre=["carta:2014/spells.md#Guardiano della Fede", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
async def test_guardiano_della_fede_2014_infligge_20_radiosi_fissi_con_ts_destrezza_per_meta(client):
    riga, j = await _danno(client, "cleric", "Chierico", "guardian-of-faith", 5)
    assert riga["attack_save"] == "SAVE"
    assert (j["total"], j["damage_type"], j["save_halves"], j["half_damage"]) == (20, "radiant", True, 10)
    assert (j["rolls"], j["scaled_dice"]) == ([], "20")  # un danno fisso: niente da tirare, non «correggi i dadi»


@pytest.mark.caccia(id="CB-5038", fonte="2014 · Incantesimi · Muro di Fuoco (TS Destrezza, 5d8 fuoco, metà se superato, +1d8 per slot oltre il 4°) · pag. 253",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Muro di Fuoco", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(4, "5d8"), (5, "6d8")])
async def test_muro_di_fuoco_2014_tira_5d8_fuoco_piu_1d8_per_slot_con_ts_destrezza_per_meta(client, slot, dadi_attesi):
    riga, j = await _danno(client, "sorcerer", "Stregone", "wall-of-fire", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "fire", True, j["total"] // 2)
