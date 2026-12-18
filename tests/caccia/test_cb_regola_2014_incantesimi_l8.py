"""Controlli della zona regola:2014/incantesimi-L8 (Loquacità)."""
import pytest


@pytest.mark.caccia(id="CB-5052", fonte="2014 · Incantesimi · Loquacità (nelle prove di Carisma il tiro si può sostituire con 15) · pag. 245",
                    zona="regola:2014/incantesimi-G-L", voce="regola",
                    copre=["carta:2014/spells.md#Loquacità", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/skills/{skill_name}/roll", "POST /characters/{char_id}/ability_checks/{ability}/roll"])
async def test_loquacita_porta_a_quindici_il_dado_delle_prove_di_carisma(client):
    r = await client.post("/characters", json={"name": "Bardo", "rules_edition": "2014", "initial_class": {"class_name": "bard", "level": 15}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = await client.post(f"/characters/{cid}/spells", json={"name": "Glibness", "srd_index": "glibness", "level": 8})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 8})
    assert r.status_code == 200, r.text

    async def dado(percorso: str, valore: int) -> int:
        r = await client.post(f"/characters/{cid}/{percorso}", json={"die": valore})
        assert r.status_code == 200, r.text
        return r.json()["die"]

    assert await dado("skills/persuasion/roll", 3) == 15
    assert await dado("ability_checks/charisma/roll", 1) == 15
    assert await dado("skills/persuasion/roll", 18) == 18  # sopra 15 resta il tiro
    assert await dado("skills/athletics/roll", 3) == 3  # solo Carisma
    assert await dado("saving_throws/charisma/roll", 3) == 3  # una prova, non un TS

