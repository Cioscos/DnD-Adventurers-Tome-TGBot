"""Controlli della zona regola:2024/incantesimi-L9 (Parola del Potere: Guarire, Metamorfosi Suprema)."""
import pytest

from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _impara, _lancia, _pg, _scheda


@pytest.mark.caccia(id="CB-5109", fonte="2024 · Incantesimi · Parola del Potere: Guarire (recupera tutti i PF; termina Affascinato, Spaventato, Paralizzato, Avvelenato, Stordito; Prono resta, si alza con la Reazione) · pag. 306",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Parola del Potere: Guarire", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_healing"])
async def test_parola_del_potere_guarire_2024_tutti_i_pf_e_le_condizioni(client):
    r = await client.post("/characters", json={"name": "Bardo", "rules_edition": "2024", "initial_class": {"class_name": "bard", "level": 17}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = await client.post(f"/characters/{cid}/spells", json={"name": "Parola del Potere: Guarire", "srd_index": "power-word-heal", "level": 9})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 60})).status_code == 200
    tolte = ["charmed", "frightened", "poisoned"]  # Paralizzato e Stordito impediscono di lanciare su sé stessi: sull'alleato li copre test_task48_condition_removal
    r = await client.patch(f"/characters/{cid}/conditions", json={"conditions": {**dict.fromkeys(tolte, True), "prone": True}})
    assert r.status_code == 200, r.text
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 9, "removal": {"targets": ["self"]}})
    assert r.status_code == 200, r.text
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_healing", json={"casting_level": 9, "apply_to_self": True})
    assert r.status_code == 200, r.text
    corpo = (await client.get(f"/characters/{cid}")).json()
    assert corpo["current_hit_points"] == corpo["hit_points"]
    attive = {k for k, v in (corpo["conditions"] or {}).items() if v}
    assert not attive & set(tolte) and "prone" in attive  # Prono non si toglie: si alza con la Reazione


def _forma(scheda, chiave) -> list[dict]:
    return [s for s in scheda["active_states"] or [] if s["key"] == f"spell:{chiave}"]


@pytest.mark.caccia(id="CB-5151", fonte="2024 · Incantesimi · Metamorfosi Suprema (creatura con GS non oltre il tuo livello, non Costrutto né Non Morto; PF temporanei pari ai PF della forma, termina se esauriti) · pag. 315-316; D-065",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Metamorfosi Suprema", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "PATCH /characters/{char_id}/hp", "PATCH /characters/{char_id}/concentration"])
async def test_metamorfosi_suprema_2024_da_i_pf_della_creatura_scelta_e_finisce_quando_sono_esauriti(client):
    cid = await _pg(client, "druid", 17)
    sid = await _impara(client, cid, "shapechange")
    for vietata in ("ancient-red-dragon", "zombie"):  # GS 24 oltre il 17° livello; un Non Morto
        r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 9, "choices": {"creature": vietata}})
        assert (r.status_code, r.json()["detail"]["code"]) == (422, "invalid_choice"), vietata
    await _lancia(client, cid, sid, 9, choices={"creature": "adult-red-dragon"})  # GS 17, 256 PF
    scheda = await _scheda(client, cid)
    assert (scheda["temp_hp"], len(_forma(scheda, "shapechange")), scheda["concentrating_spell_id"]) == (256, 1, sid)
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 256})).status_code == 200
    scheda = await _scheda(client, cid)
    assert (scheda["temp_hp"], _forma(scheda, "shapechange"), scheda["concentrating_spell_id"]) == (0, [], None)


@pytest.mark.caccia(id="CB-5152", fonte="2024 · Incantesimi · Metamorfosi Suprema · pag. 315-316; D-065", zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Metamorfosi Suprema", "PATCH /characters/{char_id}/concentration"])
async def test_metamorfosi_suprema_2024_i_pf_temporanei_rimasti_svaniscono_a_fine_incantesimo(client):
    cid = await _pg(client, "druid", 18)
    sid = await _impara(client, cid, "shapechange")
    await _lancia(client, cid, sid, 9, choices={"creature": "giant-elk"})  # un Celestiale, 42 PF
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 2})).status_code == 200
    assert (await _scheda(client, cid))["temp_hp"] == 40
    assert (await client.patch(f"/characters/{cid}/concentration", json={"spell_id": None})).status_code == 200
    scheda = await _scheda(client, cid)
    assert (scheda["temp_hp"], _forma(scheda, "shapechange")) == (0, [])
