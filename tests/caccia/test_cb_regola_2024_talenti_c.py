"""Controlli della zona regola:2024/talenti (lotto verifica manuali 2024:feats/2)."""
import pytest

from tests.caccia.test_cb_regola_2024_talenti import _completa, _pg, _preso, _righe, _scheda, _prendi


@pytest.mark.caccia(id="CB-5110", fonte="2024 · Talenti · Maestro d'armi · pag. 209", zona="regola:2024/talenti", voce="regola",
                    copre=["carta:2024/feats.md#Maestro d'armi / Weapon Master (pag. 209) - Generale (livello 4+)",
                           "PUT /characters/{char_id}/feats/{ability_id}/options"])
async def test_maestro_d_armi_cambia_il_tipo_di_arma_dopo_un_riposo_lungo(client):
    ch = await _pg(client, "wizard", 4)
    cid = ch["id"]
    riga = _righe(await _preso(client, cid, "2024_weapon_master", "strength"), "2024_weapon_master")[0]
    assert (await _completa(client, cid, riga["id"], {"weapon_mastery": ["dagger"]})).status_code == 200
    subito = await _completa(client, cid, riga["id"], {"weapon_mastery": ["mace"]})
    assert subito.status_code == 409 and subito.json()["detail"]["code"] == "replace_after_long_rest", subito.text  # nessun riposo dopo la scelta
    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})).status_code == 200
    dopo = await _completa(client, cid, riga["id"], {"weapon_mastery": ["mace"]})
    assert dopo.status_code == 200, dopo.text
    assert next(a for a in _righe(await _scheda(client, cid), "2024_weapon_master"))["options"]["weapon_mastery"] == ["mace"]
    ancora = await _completa(client, cid, riga["id"], {"weapon_mastery": ["club"]})
    assert ancora.status_code == 409, ancora.text  # uno per riposo lungo


@pytest.mark.caccia(id="CB-5111", fonte="2024 · Talenti · Maestro di scudi · pag. 207", zona="regola:2024/talenti", voce="regola",
                    copre=["carta:2024/feats.md#Maestro di scudi / Shield Master (pag. 207) - Generale (livello 4+, Addestramento con scudi)",
                           "PATCH /characters/{char_id}/hp"])
async def test_maestro_di_scudi_interpone_lo_scudo_con_la_reazione_e_non_ha_il_bonus_alla_ca_del_2014(client):
    mago = await _pg(client, "wizard", 4)
    assert (await _prendi(client, mago["id"], "2024_shield_master", "strength")).status_code == 422  # senza addestramento con gli scudi
    ch = await _pg(client, "fighter", 4)
    cid = ch["id"]
    await _preso(client, cid, "2024_shield_master", "strength")
    scudo = await client.post(f"/characters/{cid}/items", json={"name": "Scudo", "item_type": "shield", "item_metadata": {"ac_value": 2}})
    iid = next(i["id"] for i in scudo.json()["items"] if i["name"] == "Scudo")
    danno = {"op": "damage", "value": 10, "damage_type": "fire", "options": ["feat.2024_shield_master_interpose"]}
    assert (await client.patch(f"/characters/{cid}/hp", json=danno)).status_code == 409  # senza lo scudo in mano
    await client.patch(f"/characters/{cid}/items/{iid}", json={"is_equipped": True, "equipment_slot": "off_hand"})
    prima = (await _scheda(client, cid))["current_hit_points"]
    r = await client.patch(f"/characters/{cid}/hp", json=danno)
    assert r.status_code == 200, r.text
    assert r.json()["current_hit_points"] == prima  # TS di Destrezza riuscito: nessun danno
    assert (await client.patch(f"/characters/{cid}/hp", json=danno)).status_code >= 400  # la reazione è spesa
    opzioni = await client.get(f"/characters/{cid}/roll-options", params={"roll": "save", "ability": "dexterity"})
    assert "feat.shield_master" not in [o["key"] for o in opzioni.json()]  # la CA dello scudo ai TS è del 2014


@pytest.mark.caccia(id="CB-5112", fonte="2024 · Talenti · Dono della Velocità · pag. 211", zona="regola:2024/talenti", voce="regola",
                    copre=["carta:2024/feats.md#Dono della Velocità / Boon of Speed (pag. 211) - Dono epico",
                           "POST /characters/{char_id}/features/{feature_key}/use"])
async def test_il_dono_della_velocita_disimpegna_a_bonus_e_toglie_afferrato(client):
    ch = await _pg(client, "fighter", 19)
    cid = ch["id"]
    riga = _righe(await _preso(client, cid, "2024_boon_speed", "dexterity"), "2024_boon_speed")[0]
    assert riga["action_type"] == "bonus_action" and riga["has_on_use"]
    await client.patch(f"/characters/{cid}/conditions", json={"conditions": {"grappled": True}})
    uso = {"params": {"removal": {"targets": ["self"], "conditions": ["grappled"]}}}
    r = await client.post(f"/characters/{cid}/features/feat.2024_boon_speed/use", json=uso)
    assert r.status_code == 200, r.text
    assert not (await _scheda(client, cid))["conditions"].get("grappled")
    assert (await client.post(f"/characters/{cid}/features/feat.2024_boon_speed/use", json={})).status_code == 409  # un'azione bonus a turno
