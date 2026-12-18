"""Controlli della zona regola:2024/incantesimi-L9 (Parola del Potere: Guarire)."""
import pytest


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
