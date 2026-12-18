"""Controlli della zona regola:2014/incantesimi-L8 (Loquacità, Aura Sacra, Vuoto Mentale)."""
import pytest

from tests.integration._encounter_helpers import PLAYER_ID, as_user
from tests.integration.rules.test_spell_effects_defenses import _cast, _hit, _sheet, _table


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


@pytest.mark.caccia(id="CB-5053", fonte="2014 · Incantesimi · Aura Sacra (vantaggio a tutti i TS delle creature scelte entro 9 m) · pag. 216",
                    zona="regola:2014/incantesimi-A-C", voce="interazione",
                    copre=["carta:2014/spells.md#Aura Sacra", "POST /characters/{char_id}/saving_throws/{ability}/roll"])
async def test_aura_sacra_da_vantaggio_ai_ts_di_un_compagno_della_serata(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Holy Aura", "holy-aura", 8)
    await _cast(client, caster, spell, None, level=8)
    as_user(PLAYER_ID)
    for percorso in ("saving_throws/strength/roll", "saving_throws/wisdom/roll"):
        r = await client.post(f"/characters/{hero}/{percorso}", json={"die": 10})
        assert r.status_code == 200 and r.json().get("mode") == "advantage", (percorso, r.text)
    r = await client.post(f"/characters/{hero}/skills/athletics/roll", json={"die": 10})
    assert r.json().get("mode") != "advantage"  # solo i TS
    r = await client.post(f"/characters/{hero}/concentration/save", json={"damage": 10})
    assert r.status_code == 200 and r.json().get("mode") == "advantage", r.text  # anche il TS di concentrazione


@pytest.mark.caccia(id="CB-5054", fonte="2014 · Incantesimi · Vuoto Mentale (immune ai danni psichici e ad affascinato, 24 ore) · pag. 289",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Vuoto Mentale", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_vuoto_mentale_rende_immuni_a_psichico_e_affascinato(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Mind Blank", "mind-blank", 8)
    await _cast(client, caster, spell, [hero], level=8)
    assert await _hit(client, hero, 10, "psychic") == 0
    as_user(PLAYER_ID)
    await client.patch(f"/characters/{hero}/conditions", json={"conditions": {"charmed": True}})
    assert not (await _sheet(client, hero))["conditions"].get("charmed")
