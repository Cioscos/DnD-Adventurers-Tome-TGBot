"""Controlli della zona regola:2014/generali (azioni in combattimento)."""
import pytest

from tests.integration.rules.test_2014_monk import _monk


async def _tiro_dex(client, cid) -> dict:
    r = await client.post(f"/characters/{cid}/saving_throws/dexterity/roll", json={})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.caccia(id="CB-4925", fonte="2014 · Azioni in Combattimento · Schivata · pag. 193 (TS su Destrezza con vantaggio fino al turno dopo)",
                    zona="regola:2014/generali", voce="regola",
                    copre=["carta:2014/general.md#Azioni in Combattimento / Actions in Combat (pag. 192-194)",
                           "POST /characters/{char_id}/dodge", "POST /characters/{char_id}/saving_throws/{ability}/roll"])
async def test_l_azione_schivata_da_vantaggio_ai_ts_su_destrezza_fino_al_turno_dopo(client, dadi):
    cid = await _monk(client, 1)
    dadi(4)
    assert (await _tiro_dex(client, cid))["mode"] == "normal"
    r = await client.post(f"/characters/{cid}/dodge")
    assert r.status_code == 200, r.text
    assert r.json()["action_used"] is True
    assert (await client.post(f"/characters/{cid}/dodge")).status_code == 409  # l'azione è spesa
    dadi(4, 16)
    assert (await _tiro_dex(client, cid))["mode"] == "advantage"
    # solo la Destrezza: un TS su Forza resta normale
    dadi(9)
    r = await client.post(f"/characters/{cid}/saving_throws/strength/roll", json={})
    assert r.json()["mode"] == "normal"
    # velocità 0 (afferrato): si perde il beneficio
    await client.patch(f"/characters/{cid}/conditions", json={"conditions": {"grappled": True}})
    dadi(4)
    assert (await _tiro_dex(client, cid))["mode"] == "normal"
    await client.patch(f"/characters/{cid}/conditions", json={"conditions": {"grappled": False}})
    # nuovo turno: finisce
    assert (await client.post(f"/characters/{cid}/turn/new")).status_code == 200
    dadi(4)
    assert (await _tiro_dex(client, cid))["mode"] == "normal"
