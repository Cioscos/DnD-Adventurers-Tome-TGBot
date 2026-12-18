"""Controlli della zona regola:2024/incantesimi-L8 (Parlantina, Mente Vuota, Forme Animali)."""
import pytest

from tests.integration._encounter_helpers import GM_ID, PLAYER_ID, as_user
from tests.integration.rules.test_spell_effects_cast import _states
from tests.integration.rules.test_spell_effects_defenses import _cast, _hit, _sheet, _table


@pytest.mark.caccia(id="CB-5107", fonte="2024 · Incantesimi · Parlantina (1 ora; nelle prove di Carisma il tiro si può sostituire con 15; la magia che determina la sincerità ti indica sincero) · pag. 279",
                    zona="regola:2024/incantesimi-G-L", voce="regola",
                    copre=["carta:2024/spells.md#Parlantina", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/skills/{skill_name}/roll", "POST /characters/{char_id}/ability_checks/{ability}/roll"])
async def test_parlantina_2024_porta_a_quindici_le_prove_di_carisma_e_dice_della_sincerita(client):
    r = await client.post("/characters", json={"name": "Bardo", "rules_edition": "2024", "initial_class": {"class_name": "bard", "level": 15}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = await client.post(f"/characters/{cid}/spells", json={"name": "Parlantina", "srd_index": "glibness", "level": 8})
    assert r.status_code == 201, r.text
    r = await client.post(f"/characters/{cid}/spells/{r.json()['id']}/use", json={"slot_level": 8})
    assert r.status_code == 200, r.text
    testo = r.json()["spell_effects"]["text"]
    assert "sincero" in testo["it"] and "truthful" in testo["en"], testo  # la parte sulla magia della verità resta al master
    stati = (await client.get(f"/characters/{cid}")).json()["active_states"]
    assert [s["rounds_left"] for s in stati if s["key"] == "spell_cast:glibness"] == [600]  # 1 ora

    async def dado(percorso: str, valore: int) -> int:
        r = await client.post(f"/characters/{cid}/{percorso}", json={"die": valore})
        assert r.status_code == 200, r.text
        return r.json()["die"]

    assert await dado("skills/deception/roll", 2) == 15
    assert await dado("ability_checks/charisma/roll", 1) == 15
    assert await dado("skills/persuasion/roll", 19) == 19
    assert await dado("skills/insight/roll", 2) == 2  # solo Carisma
    assert await dado("saving_throws/charisma/roll", 2) == 2  # una prova, non un TS


@pytest.mark.caccia(id="CB-5108", fonte="2024 · Incantesimi · Mente Vuota (immune ai danni Psichici e alla condizione Affascinato, 24 ore) · pag. 298",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Mente Vuota", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "PATCH /characters/{char_id}/conditions", "PATCH /characters/{char_id}/hp"])
async def test_mente_vuota_2024_immune_a_psichico_e_affascinato_per_24_ore(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Mente Vuota", "mind-blank", 8, hero_edition="2024", caster_edition="2024")
    await _cast(client, caster, spell, [hero], level=8)
    assert await _states(client, hero, PLAYER_ID, "spell:mind_blank")
    (orologio,) = await _states(client, caster, GM_ID, "spell_cast:mind_blank")  # la durata la tiene l'orologio del lanciatore
    assert orologio["rounds_left"] == 14400  # 24 ore
    assert await _hit(client, hero, 10, "psychic") == 0
    as_user(PLAYER_ID)
    await client.patch(f"/characters/{hero}/conditions", json={"conditions": {"charmed": True}})
    assert not (await _sheet(client, hero))["conditions"].get("charmed")


@pytest.mark.caccia(id="CB-5153", fonte="2024 · Incantesimi · Forme Animali (per ciascuna creatura una Bestia Grande o più piccola con GS 4 o meno; PF temporanei pari ai PF della forma; finisce a 0 PF temporanei; senza concentrazione) · pag. 240; D-065",
                    zona="regola:2024/incantesimi-D-F", voce="regola",
                    copre=["carta:2024/spells.md#Forme Animali", "POST /characters/{char_id}/spells/{spell_id}/use", "PATCH /characters/{char_id}/hp"])
async def test_forme_animali_2024_ognuno_la_sua_bestia_con_i_suoi_pf_temporanei(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Forme Animali", "animal-shapes", 8, hero_edition="2024", caster_edition="2024")
    as_user(GM_ID)
    for vietata in ("elephant", "giant-ape"):  # Enorme; GS 7
        r = await client.post(f"/characters/{caster}/spells/{spell}/use", json={"slot_level": 8, "targets": [hero, caster], "choices": {"beast": vietata}})
        assert (r.status_code, r.json()["detail"]["code"]) == (422, "invalid_choice"), vietata
    await _cast(client, caster, spell, [hero, caster], 8, choices={"beast": "wolf", f"beast@{hero}": "polar-bear"})
    eroe, chierico = await _sheet(client, hero), await _sheet(client, caster, GM_ID)
    assert (eroe["temp_hp"], chierico["temp_hp"]) == (42, 11)  # Orso Polare 42, Lupo 11
    assert await _hit(client, hero, 42, "slashing") == 0
    assert await _states(client, hero, PLAYER_ID, "spell:animal_shapes") == []
    assert len(await _states(client, caster, GM_ID, "spell:animal_shapes")) == 1  # la forma del lupo resta
