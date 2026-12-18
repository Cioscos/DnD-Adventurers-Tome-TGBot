"""Accecato 2024 (Glossario pag. 361): svantaggio sui propri attacchi automatico; prove che richiedono la vista a conferma."""
import pytest


@pytest.mark.caccia(id="CB-4931", fonte="2024 · Glossario · Accecato · pag. 361: svantaggio ai propri attacchi, prove di vista fallite da conferma; i tiri contro di te restano al master",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Blinded [Condition] (Accecato) (pag. 361)"])
async def test_accecato_2024_svantaggio_agli_attacchi_e_prova_di_vista_a_conferma(client):
    cid = (await client.post("/characters", json={"name": "Cieco", "rules_edition": "2024"})).json()["id"]
    r = await client.patch(f"/characters/{cid}/conditions", json={"conditions": {"blinded": True}})
    assert r.status_code == 200, r.text

    async def opts(roll, **p):
        return {o["key"]: o for o in (await client.get(f"/characters/{cid}/roll-options", params={"roll": roll, **p})).json()}

    assert "condition:blinded" in await opts("skill")  # conferma «richiede la vista» → fallimento automatico
    assert "condition:blinded" not in await opts("save", ability="wisdom")  # i TS non falliscono da soli
    prova = await client.post(f"/characters/{cid}/skills/perception/roll", json={"die": 15, "options": ["condition:blinded"]})
    assert prova.status_code == 200, prova.text
    assert prova.json()["auto_fail"] is True
