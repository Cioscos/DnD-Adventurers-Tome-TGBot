"""Controlli della zona regola:2024/incantesimi-L1 (Colpo Intrappolante, Trova Famiglio, Scudo, Dardo Stregato)."""
import pytest

from tests.caccia.test_cb_regola_2024_incantesimi_d_f import _dal_catalogo, _danno, _impara, _pg, _scheda
from tests.integration.rules.test_2014_fighter_eldritch_knight import _sword
from tests.integration.rules.test_2014_paladin_combat import _damage, _deferred
from tests.integration.rules.test_spell_effects_marks import _in_encounter

ENSNARE = "spell:ensnaring_strike:hit"
_ATTACCO = {"actions": [{"name": "Artigli", "attack_bonus": 4, "damage_dice": "1d4", "damage_type": "slashing"}]}


@pytest.mark.caccia(id="CB-5071", fonte="2024 · Incantesimi · Colpo Intrappolante (TS Forza o Trattenuto, concentrazione; 1d6 perforanti a inizio turno +1d6 per slot; liberarsi: prova di Forza (Atletica), anche di chi gli è vicino) · pag. 268",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Colpo intrappolante", "POST /characters/{char_id}/attack/{attack_id}/damage",
                           "GET /characters/{char_id}/target-effects/{effect_key}", "POST /characters/{char_id}/target-effects"])
async def test_colpo_intrappolante_2024_trattiene_il_bersaglio_con_ts_forza_e_testo_2024(client, test_session_factory, monkeypatch):
    _sid, cid = await _in_encounter(client, test_session_factory, monkeypatch)
    assert (await client.patch(f"/characters/{cid}", json={"rules_edition": "2024"})).status_code == 200
    r = await client.post(f"/characters/{cid}/spells", json={"name": "Colpo Intrappolante", "srd_index": "ensnaring-strike", "level": 1, "is_concentration": True})
    assert r.status_code == 201, r.text
    for lvl in (1, 2):
        await client.post(f"/characters/{cid}/spell_slots", json={"level": lvl, "total": 1})
    arco = await _sword(client, cid, weapon_type="ranged")  # qualunque arma: anche a distanza
    r = await _damage(client, cid, await _deferred(client, cid, arco), [ENSNARE], **{ENSNARE: {"slot_level": 2}})
    assert r.status_code == 200, r.text
    testo = r.json()["option_result"]["effects"][0]
    assert "2d6" in testo["it"] and "Atletica" in testo["it"] and "Athletics" in testo["en"]  # +1d6 per slot; prova 2024
    effetto = (await client.get(f"/characters/{cid}/target-effects/{ENSNARE}")).json()
    assert (effetto["result"]["condition"], effetto["result"]["save_ability"], effetto["result"]["ends_with_concentration"]) == ("restrained", "strength", True)
    goblin = next(c["id"] for c in effetto["combatants"] if c["kind"] == "monster")
    r = await client.post(f"/characters/{cid}/target-effects", json={"combatant_id": goblin, "effect_key": ENSNARE})
    assert r.status_code == 200 and r.json()["applied"] is True and r.json()["pending_save_id"] is not None


@pytest.mark.caccia(id="CB-5072", fonte="2024 · Incantesimi · Trova Famiglio (rituale; non attacca; un solo famiglio per volta) · pag. 272",
                    zona="regola:2024/incantesimi-S-Z", voce="regola",
                    copre=["carta:2024/spells.md#Trova famiglio", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/companions", "POST /characters/{char_id}/companions/{comp_id}/attack"])
async def test_trova_famiglio_2024_rituale_non_attacca_e_uno_solo(client):
    cid = await _pg(client, "wizard", 3)
    r = await client.post(f"/characters/{cid}/spells", json={**_dal_catalogo("find-familiar"), "is_prepared": False})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    prima = (await client.get(f"/characters/{cid}")).json()["spell_slots"]
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"as_ritual": True, "confirm": ["material_consumed", "ritual_unprepared"]})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/characters/{cid}")).json()["spell_slots"] == prima
    fam = await client.post(f"/characters/{cid}/companions", json={"kind": "familiar", "name": "Gufo", "statblock": _ATTACCO, "max_hp": 1})
    assert fam.status_code == 201, fam.text
    r = await client.post(f"/characters/{cid}/companions/{fam.json()['id']}/attack", json={"action_index": 0, "dice": [10], "damage_rolls": [2]})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "familiar_cannot_attack", r.text
    r = await client.post(f"/characters/{cid}/companions", json={"kind": "familiar", "name": "Gatto", "statblock": {}, "max_hp": 2})
    assert r.status_code == 422 and r.json()["detail"] == "familiar_exists", r.text
    # a 0 PF il famiglio sparisce: un nuovo lancio ne evoca un altro
    await client.patch(f"/characters/{cid}/companions/{fam.json()['id']}/hp", json={"op": "damage", "value": 5})
    r = await client.post(f"/characters/{cid}/companions", json={"kind": "familiar", "name": "Gatto", "statblock": {}, "max_hp": 2})
    assert r.status_code == 201, r.text


@pytest.mark.caccia(id="CB-5073", fonte="2024 · Incantesimi · Scudo (reazione; +5 CA fino all'inizio del tuo prossimo turno) · pag. 316",
                    zona="regola:2024/incantesimi-S-Z", voce="regola",
                    copre=["carta:2024/spells.md#Scudo", "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/rounds/tick"])
async def test_scudo_2024_spende_la_reazione_e_finisce_all_inizio_del_prossimo_turno(client):
    cid = await _pg(client, "sorcerer", 5)
    sid = await _impara(client, cid, "shield")
    base = (await _scheda(client, cid))["ac"]
    assert (await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 1})).status_code == 200
    assert (await _scheda(client, cid))["ac"] == base + 5
    turno = (await client.get(f"/characters/{cid}/turn-state")).json()["turn"]
    assert (turno["reaction_used"], turno["action_used"]) == (True, False)
    assert (await client.post(f"/characters/{cid}/rounds/tick")).status_code == 200  # inizia il suo turno: lo Scudo finisce
    assert (await _scheda(client, cid))["ac"] == base


@pytest.mark.caccia(id="CB-5074", fonte="2024 · Incantesimi · Dardo Stregato (2d12 fulmine al colpo, +1d12 per slot oltre il 1°; nei turni dopo 1d12 automatici) · pag. 343",
                    zona="regola:2024/incantesimi-D-F", voce="regola",
                    copre=["carta:2024/spells.md#Dardo Stregato", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi", [(1, 2), (3, 4)])
async def test_dardo_stregato_2024_2d12_al_colpo_e_1d12_nei_turni_dopo(client, slot, dadi):
    cid = await _pg(client, "sorcerer", 5)
    sid = await _impara(client, cid, "witch-bolt")
    esito = await _danno(client, cid, sid, casting_level=slot, main_rolls=[1] * dadi)
    assert (esito["main_kind"], len(esito["main_rolls"]), esito["damage_type"]) == ("d12", dadi, "lightning")
    dopo = await _danno(client, cid, sid, casting_level=slot, later_turn=True, main_rolls=[1])  # lo slot più alto conta solo all'inizio
    assert (dopo["main_kind"], len(dopo["main_rolls"]), dopo["total"]) == ("d12", 1, 1)
