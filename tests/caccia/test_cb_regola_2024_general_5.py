"""Controlli della zona regola:2024/general (parte 5: PF, condizioni, riposo, rituali, prove)."""
import pytest

from tests.caccia.test_cb_regola_2024_general_4 import _pf
from tests.caccia.test_cb_regola_2024_generali_c import _condizioni, _pg, _scheda



async def _tira(client, cid, percorso, **corpo) -> dict:
    r = await client.post(f"/characters/{cid}/{percorso}", json=corpo)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.caccia(id="CB-4936", fonte="2024 · Glossario · Punti Ferita · pag. 368 (non si superano i PF massimi e non si va sotto 0)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Hit Points (Punti Ferita) (pag. 368)", "PATCH /characters/{char_id}/hp"])
async def test_i_pf_non_superano_il_massimo_e_non_scendono_sotto_zero(client):
    cid = await _pg(client, "fighter", 3)
    await _pf(client, cid, 30, 20)
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "heal", "value": 99})
    assert r.json()["current_hit_points"] == 30
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "set_current", "value": 99})
    assert r.json()["current_hit_points"] == 30
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 29})
    assert r.json()["current_hit_points"] == 1
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 5})
    assert r.json()["current_hit_points"] == 0 and not r.json()["is_dead"]


@pytest.mark.caccia(id="CB-4937", fonte="2024 · Glossario · Immunità · pag. 369 (nessun effetto: danno o condizione)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Immunity (Immunità) (pag. 369)", "PATCH /characters/{char_id}/hp", "PATCH /characters/{char_id}/conditions"])
async def test_un_immunita_annulla_il_danno_di_quel_tipo_e_la_condizione(client):
    cid = await _pg(client, "fighter", 3)
    await _pf(client, cid, 40, 40)
    assert (await client.patch(f"/characters/{cid}", json={"damage_modifiers": {"immunities": ["fire"]}})).status_code == 200
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 15, "damage_type": "fire"})
    assert r.json()["current_hit_points"] == 40
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 15, "damage_type": "cold"})
    assert r.json()["current_hit_points"] == 25


@pytest.mark.caccia(id="CB-4938", fonte="2024 · Glossario · Mettere fuori combattimento · pag. 370 (l'attaccante lascia la creatura a 1 PF, priva di sensi)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Knocking Out a Creature (Mettere fuori combattimento) (pag. 370)", "PATCH /characters/{char_id}/hp",
                           "POST /characters/{char_id}/rest"])
async def test_il_tramortimento_lascia_a_1_pf_privo_di_sensi_e_finisce_con_la_cura(client):
    cid = await _pg(client, "fighter", 3)
    await _pf(client, cid, 20, 20)
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 25, "knock_out": True})
    j = r.json()
    assert j["current_hit_points"] == 1 and j["conditions"]["unconscious"] and not j["is_dead"]
    assert j["death_saves"]["failures"] == 0
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "heal", "value": 1})
    assert not r.json()["conditions"].get("unconscious")


@pytest.mark.caccia(id="CB-4939", fonte="2024 · Glossario · Paralizzato · pag. 371 (Incapacitato, Velocità 0, TS FOR e DES falliti, non CAR/COS)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Paralyzed [Condition] (Paralizzato) (pag. 371)", "PATCH /characters/{char_id}/conditions",
                           "POST /characters/{char_id}/saving_throws/{ability}/roll"])
async def test_paralizzato_incapacita_velocita_zero_e_fallisce_i_ts_di_forza_e_destrezza(client):
    cid = await _pg(client, "fighter", 3)
    j = await _condizioni(client, cid, paralyzed=True)
    assert j["computed"]["speed"] == 0
    for ab, auto in (("strength", True), ("dexterity", True), ("constitution", False), ("wisdom", False)):
        r = await _tira(client, cid, f"saving_throws/{ab}/roll", die=20)
        assert bool(r["auto_fail"]) is auto, ab
    r = await client.post(f"/characters/{cid}/attack/unarmed", json={"die": 10})
    assert r.status_code == 409, r.text  # incapacitato: nessuna azione


@pytest.mark.caccia(id="CB-4940", fonte="2024 · Glossario · Al giorno · pag. 372 (si ricarica con un Riposo Lungo)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Per Day (Al giorno) (pag. 372)", "POST /characters/{char_id}/rest", "POST /characters/{char_id}/abilities"])
async def test_un_uso_al_giorno_si_ricarica_solo_col_riposo_lungo(client):
    cid = await _pg(client, "fighter", 3)
    r = await client.post(f"/characters/{cid}/abilities", json={"name": "Dono", "max_uses": 2, "uses": 0, "restoration_type": "long_rest"})
    assert r.status_code in (200, 201), r.text
    aid = r.json()["id"]

    async def usi():
        return next(a for a in (await _scheda(client, cid))["abilities"] if a["id"] == aid)["uses"]

    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "short"})).status_code == 200
    assert await usi() == 0
    r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True, "ate_and_drank": True})
    assert r.status_code == 200, r.text
    assert await usi() == 2


@pytest.mark.caccia(id="CB-4941", fonte="2024 · Glossario · Competenza · pag. 372 (Bonus di Competenza alle prove d20 con abilità e TS)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Proficiency (Competenza) (pag. 372)", "POST /characters/{char_id}/skills/{skill_name}/roll",
                           "POST /characters/{char_id}/saving_throws/{ability}/roll", "PATCH /characters/{char_id}/skills"])
async def test_la_competenza_si_aggiunge_a_abilita_e_tiri_salvezza(client):
    cid = await _pg(client, "fighter", 5, strength=14, wisdom=10)  # PB +3, il guerriero è competente in FOR e COS
    assert (await client.patch(f"/characters/{cid}/skills", json={"skills": {"athletics": "proficient", "history": "expert"}})).status_code == 200
    assert (await _tira(client, cid, "skills/athletics/roll", die=10))["bonus"] == 2 + 3
    assert (await _tira(client, cid, "skills/history/roll", die=10))["bonus"] == 0 + 6
    assert (await _tira(client, cid, "skills/stealth/roll", die=10))["bonus"] == 0
    assert (await _tira(client, cid, "saving_throws/strength/roll", die=10))["bonus"] == 2 + 3
    assert (await _tira(client, cid, "saving_throws/wisdom/roll", die=10))["bonus"] == 0


@pytest.mark.caccia(id="CB-4942", fonte="2024 · Glossario · Prono · pag. 372 (svantaggio ai tuoi tiri per colpire; velocità 0 = non ci si rialza)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Prone [Condition] (Prono) (pag. 372)", "PATCH /characters/{char_id}/conditions"])
async def test_prono_da_svantaggio_agli_attacchi_propri_non_alle_prove(client):
    cid = await _pg(client, "fighter", 3)
    await _condizioni(client, cid, prone=True)
    assert (await _tira(client, cid, "ability_checks/strength/roll", die=10))["mode_applied"] == "normal"
    assert (await _tira(client, cid, "attack/unarmed", die=10))["mode_applied"] == "disadvantage"
    # attacchi contro il PG e alzarsi a metà Velocità: posizioni e distanze sono del master (classe 3)


@pytest.mark.caccia(id="CB-4943", fonte="2024 · Glossario · Trattenuto · pag. 373 (Velocità 0; attacchi propri in svantaggio; TS DES in svantaggio)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Restrained [Condition] (Trattenuto) (pag. 373)", "PATCH /characters/{char_id}/conditions",
                           "POST /characters/{char_id}/saving_throws/{ability}/roll"])
async def test_trattenuto_velocita_zero_e_svantaggio_ai_ts_di_destrezza(client):
    cid = await _pg(client, "fighter", 3)
    j = await _condizioni(client, cid, restrained=True)
    assert j["computed"]["speed"] == 0
    assert (await _tira(client, cid, "saving_throws/dexterity/roll", die=10))["mode_applied"] == "disadvantage"
    assert (await _tira(client, cid, "saving_throws/strength/roll", die=10))["mode_applied"] == "normal"
    assert (await _tira(client, cid, "attack/unarmed", die=10))["mode_applied"] == "disadvantage"


@pytest.mark.caccia(id="CB-4944", fonte="2024 · Glossario · Rituale · pag. 373 (senza slot, non a livello superiore); Round Down · pag. 373",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Ritual (Rituale) (pag. 373)", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_un_rituale_non_consuma_slot_e_non_sale_di_livello(client):
    cid = await _pg(client, "paladin", 5, charisma=16)
    r = await client.post(f"/characters/{cid}/spells", json={"name": "Individuazione", "level": 1, "is_prepared": True,
                                                              "is_ritual": True, "casting_time": "1 azione"})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    prima = (await _scheda(client, cid))["spell_slots"]
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"as_ritual": True, "slot_level": 3})
    assert r.status_code == 200, r.text
    assert (await _scheda(client, cid))["spell_slots"] == prima


@pytest.mark.caccia(id="CB-4945", fonte="2024 · Glossario · Arrotondare per difetto · pag. 373; Resistenza · pag. 373",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Round Down (pag. 373)", "PATCH /characters/{char_id}/hp"])
@pytest.mark.parametrize("danno,persi", [(1, 0), (7, 3), (23, 11)])
async def test_la_resistenza_arrotonda_per_difetto(client, danno, persi):
    cid = await _pg(client, "fighter", 3)
    await _pf(client, cid, 100, 100)
    assert (await client.patch(f"/characters/{cid}", json={"damage_modifiers": {"resistances": ["fire"]}})).status_code == 200
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": danno, "damage_type": "fire"})
    assert 100 - r.json()["current_hit_points"] == persi


@pytest.mark.caccia(id="CB-4946", fonte="2024 · Glossario · Tiro salvezza · pag. 373 (fallimento automatico); Cercare · pag. 373 (prova di Saggezza)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Save, Saving Throw (Tiro salvezza) (pag. 373)", "carta:2024/general.md#Search [Action] (Cercare) (pag. 373)",
                           "POST /characters/{char_id}/saving_throws/{ability}/roll", "POST /characters/{char_id}/skills/{skill_name}/roll"])
async def test_il_fallimento_automatico_non_tira_e_cercare_usa_la_saggezza(client):
    cid = await _pg(client, "fighter", 3, wisdom=16, strength=8)
    await _condizioni(client, cid, paralyzed=True)
    r = await _tira(client, cid, "saving_throws/strength/roll", die=20)
    assert r["auto_fail"]
    await _condizioni(client, cid, paralyzed=False)
    for abilita in ("insight", "medicine", "perception", "survival"):
        assert (await _tira(client, cid, f"skills/{abilita}/roll", die=10))["bonus"] == 3, abilita
