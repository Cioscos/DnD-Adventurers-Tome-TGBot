"""Sottoclasse impostata dopo il livello in cui si sceglie: le sue opzioni di classe nascono lo stesso (zona regola:2014/fighter)."""
import pytest


async def _guerriero_senza_sottoclasse(client) -> tuple[int, int]:
    r = await client.post("/characters", json={"name": "Guerriero", "initial_class": {"class_name": "fighter", "level": 5}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = await client.patch(f"/characters/{cid}", json={"rules_edition": "2014", "settings": {"advancement": "milestone"}})
    assert r.status_code == 200, r.text
    return cid, r.json()["classes"][0]["id"]


def _manovre(scheda: dict) -> list[dict]:
    return [c for c in scheda["pending_choices"] if c.get("kind") == "class_option" and c.get("group") == "maneuvers"]


@pytest.mark.caccia(id="CB-4923", fonte="2014 · Guerriero · Superiorità in Combattimento · pag. 73", zona="regola:2014/fighter", voce="regola",
                    copre=["PATCH /characters/{char_id}/classes/{class_id}", "PATCH /characters/{char_id}/classes/distribute"])
@pytest.mark.parametrize("via", ["patch", "distribute"])
async def test_la_sottoclasse_scelta_dopo_il_suo_livello_chiede_le_sue_opzioni(client, via):
    cid, classe = await _guerriero_senza_sottoclasse(client)
    if via == "patch":
        r = await client.patch(f"/characters/{cid}/classes/{classe}", json={"subclass": "Maestro di Battaglia"})
    else:
        r = await client.patch(f"/characters/{cid}/classes/distribute",
                               json={"classes": [{"class_id": classe, "level": 5, "subclass": "Maestro di Battaglia"}]})
    assert r.status_code == 200, r.text
    assert [c["count"] for c in _manovre(r.json())] == [3]
