"""Controlli della zona regola:2014/incantesimi-L7 (Resurrezione)."""
import pytest


async def _pg_morto(client, edizione="2014") -> int:
    r = await client.post("/characters", json={"name": "Prova", "rules_edition": edizione, "ability_scores": {"strength": 14, "dexterity": 10},
                                               "initial_class": {"class_name": "fighter", "level": 5}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 500})
    assert r.status_code == 200 and r.json()["is_dead"], r.text
    return cid


async def _bonus(client, cid) -> tuple[int, int, int, int, int]:
    """Bonus di prova (abilità e caratteristica), TS, iniziativa e attacco senz'armi, col d20 fissato a 10."""
    out = []
    for percorso in ("skills/athletics/roll", "ability_checks/strength/roll", "saving_throws/strength/roll"):
        r = await client.post(f"/characters/{cid}/{percorso}", json={"die": 10})
        assert r.status_code == 200, r.text
        out.append(r.json()["bonus"])
    r = await client.post(f"/characters/{cid}/dice/initiative", json={"die": 10})
    out.append(r.json()["total"] - 10)
    r = await client.post(f"/characters/{cid}/attack/unarmed", json={"die": 10})
    assert r.status_code == 200, r.text
    out.append(r.json()["to_hit_total"] - 10)
    return tuple(out)


@pytest.mark.caccia(id="CB-5049", fonte="2014 · Incantesimi · Resurrezione (tutti i PF; -4 a tiri per colpire, TS e prove, ridotta di 1 per riposo lungo) · pag. 270",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Resurrezione", "POST /characters/{char_id}/revive", "POST /characters/{char_id}/rest"])
@pytest.mark.parametrize("edizione", ["2014", "2024"])  # 2024 pag. 312: stessa penalità ai Test di d20
async def test_resurrezione_torna_con_tutti_i_pf_e_meno_quattro_ai_d20_che_cala_coi_riposi_lunghi(client, edizione):
    vivo = await client.post("/characters", json={"name": "Vivo", "rules_edition": edizione, "ability_scores": {"strength": 14, "dexterity": 10},
                                                  "initial_class": {"class_name": "fighter", "level": 5}})
    sano = await _bonus(client, vivo.json()["id"])
    cid = await _pg_morto(client, edizione)
    r = await client.post(f"/characters/{cid}/revive", json={"spell": "resurrection"})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert not corpo["is_dead"] and corpo["current_hit_points"] == corpo["hit_points"]
    assert corpo["death_saves"] == {"successes": 0, "failures": 0, "stable": False}
    for penalita in (4, 3, 2, 1, 0):
        assert await _bonus(client, cid) == tuple(b - penalita for b in sano), penalita
        r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})
        assert r.status_code == 200, r.text
    assert not any(s["key"] == "returned_from_death" for s in (await client.get(f"/characters/{cid}")).json()["active_states"] or [])


@pytest.mark.caccia(id="CB-5050", fonte="2014 · Incantesimi · Resurrezione · pag. 270; Rianimare Morti (1 PF, -4) · pag. 270",
                    zona="regola:2014/incantesimi-M-R", voce="contratto",
                    copre=["carta:2014/spells.md#Rianimare Morti", "POST /characters/{char_id}/revive"])
async def test_rianimare_senza_incantesimo_resta_a_un_pf_senza_penalita_e_rianimare_morti_a_un_pf_con_penalita(client):
    cid = await _pg_morto(client)
    corpo = (await client.post(f"/characters/{cid}/revive")).json()
    assert corpo["current_hit_points"] == 1 and not (corpo["active_states"] or [])
    cid = await _pg_morto(client)
    corpo = (await client.post(f"/characters/{cid}/revive", json={"spell": "raise-dead"})).json()
    assert corpo["current_hit_points"] == 1
    assert [s["data"]["d20_penalty"] for s in corpo["active_states"] or [] if s["key"] == "returned_from_death"] == [4]
    assert (await client.post(f"/characters/{cid}/revive", json={"spell": "wish"})).status_code == 422
