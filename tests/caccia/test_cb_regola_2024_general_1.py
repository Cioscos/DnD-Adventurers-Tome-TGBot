"""Controlli della zona regola:2024/general (azioni, azione bonus: parte 1)."""
import pytest

from tests.caccia.test_cb_regola_2024_generali_c import _pg


@pytest.mark.caccia(id="CB-4926", fonte="2024 · Azione Bonus · pag. 15 (chi non può agire non può usarla; una per turno); Azioni · pag. 15",
                    zona="regola:2024/generali", voce="limiti",
                    copre=["carta:2024/general.md#Azione Bonus / Bonus Actions (pag. 15)", "POST /characters/{char_id}/turn/use"])
async def test_incapacitato_non_puo_segnare_azione_bonus_azione_o_reazione(client):
    cid = await _pg(client, "monk", 1)
    assert (await client.post(f"/characters/{cid}/turn/use", json={"slot": "bonus"})).status_code == 200
    assert (await client.post(f"/characters/{cid}/turn/use", json={"slot": "bonus"})).status_code == 409  # una per turno
    await client.post(f"/characters/{cid}/turn/new")
    r = await client.patch(f"/characters/{cid}/conditions", json={"conditions": {"incapacitated": True}})
    assert r.status_code == 200, r.text
    for slot in ("action", "bonus", "reaction", "attack"):
        r = await client.post(f"/characters/{cid}/turn/use", json={"slot": slot})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "incapacitated", (slot, r.text)
    # la correzione manuale (annulla) resta possibile
    assert (await client.post(f"/characters/{cid}/turn/use", json={"slot": "bonus", "used": False})).status_code == 200
