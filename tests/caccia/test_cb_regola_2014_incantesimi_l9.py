"""Controlli della zona regola:2014/incantesimi-L9 (Parola del Potere Guarire, Resurrezione Pura)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_g_l import _impara, _pg
from tests.caccia.test_cb_regola_2014_incantesimi_l7 import _bonus, _pg_morto


@pytest.mark.caccia(id="CB-5055", fonte="2014 · Incantesimi · Parola del Potere Guarire (il bersaglio recupera tutti i suoi PF) · pag. 258",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Parola del Potere Guarire",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_healing"])
async def test_parola_del_potere_guarire_ridona_tutti_i_pf(client):
    cid = await _pg(client, "bard", 17)
    sid = await _impara(client, cid, "power-word-heal")
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 60})
    assert r.status_code == 200, r.text
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_healing", json={"casting_level": 9, "apply_to_self": True})
    assert r.status_code == 200, r.text  # prima 400 not_a_healing_spell: la cura era solo testo
    assert r.json()["healed"] == 60
    corpo = (await client.get(f"/characters/{cid}")).json()
    assert corpo["current_hit_points"] == corpo["hit_points"]


@pytest.mark.caccia(id="CB-5056", fonte="2014 · Incantesimi · Resurrezione Pura (tutti i PF, neutralizza i veleni, nessuna penalità) · pag. 270",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Resurrezione Pura", "POST /characters/{char_id}/revive"])
@pytest.mark.parametrize("edizione", ["2014", "2024"])  # 2024: stessa carta, tutti i PF e nessuna penalità
async def test_resurrezione_pura_torna_con_tutti_i_pf_senza_penalita_e_senza_veleno(client, edizione):
    vivo = await client.post("/characters", json={"name": "Vivo", "rules_edition": edizione, "ability_scores": {"strength": 14, "dexterity": 10},
                                                  "initial_class": {"class_name": "fighter", "level": 5}})
    sano = await _bonus(client, vivo.json()["id"])
    cid = await _pg_morto(client, edizione)
    await client.patch(f"/characters/{cid}/conditions", json={"conditions": {"poisoned": True}})
    r = await client.post(f"/characters/{cid}/revive", json={"spell": "true-resurrection"})
    assert r.status_code == 200, r.text  # prima 422: il server conosceva solo Rianimare Morti e Resurrezione
    corpo = r.json()
    assert not corpo["is_dead"] and corpo["current_hit_points"] == corpo["hit_points"]
    assert not (corpo["conditions"] or {}).get("poisoned")
    assert not any(s["key"] == "returned_from_death" for s in corpo["active_states"] or [])
    assert await _bonus(client, cid) == sano
