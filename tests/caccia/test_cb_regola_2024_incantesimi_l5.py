"""Controlli della zona regola:2024/incantesimi-L5 (Cerchio di Potere, Nube Mortale, Cono di Freddo, Evoca Salva, Sogno, Piaga di
Insetti, Rianimare Morti, Colpo del Vento d'Acciaio)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_l7 import _bonus, _pg_morto
from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _danno, _impara, _lancia, _pg
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID, as_user
from tests.integration.rules.test_2014_bard import _roll_keys
from tests.integration.rules.test_spell_effects_defenses import _cast, _hit, _table


@pytest.mark.caccia(id="CB-5093", fonte="2024 · Incantesimi · Cerchio di Potere (Emanazione 30 ft: Vantaggio ai TS contro incantesimi ed effetti magici; un TS riuscito che dimezza i danni non ne fa subire) · pag. 250",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Cerchio di Potere", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "GET /characters/{char_id}/roll-options", "POST /characters/{char_id}/saving_throws/{ability}/roll",
                           "PATCH /characters/{char_id}/hp"])
async def test_cerchio_di_potere_2024_vantaggio_confermato_ai_ts_e_nessun_danno_col_ts_per_meta_riuscito(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Circle of Power", "circle-of-power", 5,
                                       hero_edition="2024", caster_edition="2024")
    as_user(PLAYER_ID)
    assert "spell:circle_of_power:half_save" not in await _roll_keys(client, hero, "damage_taken", damage_type="fire")
    await _cast(client, caster, spell, [], level=5)
    as_user(PLAYER_ID)
    r = await client.post(f"/characters/{hero}/saving_throws/dexterity/roll", json={"die": 10, "options": ["spell:circle_of_power:save"]})
    assert r.status_code == 200 and r.json().get("mode") == "advantage", r.text
    r = await client.post(f"/characters/{hero}/saving_throws/dexterity/roll", json={"die": 10})
    assert r.json().get("mode") != "advantage"  # senza conferma il TS può non essere contro la magia
    assert "spell:circle_of_power:half_save" in await _roll_keys(client, hero, "damage_taken", damage_type="fire")
    assert await _hit(client, hero, 14, "fire") == 14
    assert await _hit(client, hero, 14, "fire", options=["spell:circle_of_power:half_save"]) == 0
    as_user(GM_ID)
    await client.patch(f"/characters/{caster}/concentration", json={"spell_id": None})
    as_user(PLAYER_ID)
    assert "spell:circle_of_power:half_save" not in await _roll_keys(client, hero, "damage_taken", damage_type="fire")


@pytest.mark.caccia(id="CB-5094", fonte="2024 · Incantesimi · Nube Mortale (TS Cos, 5d8 veleno, metà se superato, +1d8 per livello oltre il 5°) · pag. 251; Cono di Freddo (TS Cos, 8d8 freddo, metà, +1d8) · pag. 253; Piaga di insetti (TS Cos, 4d10 perforanti, metà, +1d10) · pag. 289",
                    zona="regola:2024/incantesimi-S-Z", voce="limiti",
                    copre=["carta:2024/spells.md#Nube Mortale", "carta:2024/spells.md#Cono di Freddo", "carta:2024/spells.md#Piaga di insetti",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("classe, indice, tipo, conc, base, slot6", [
    ("sorcerer", "cloudkill", "poison", True, "5d8", "6d8"),
    ("sorcerer", "cone-of-cold", "cold", False, "8d8", "9d8"),
    ("druid", "insect-plague", "piercing", True, "4d10", "5d10")])
async def test_incantesimi_di_5_a_ts_2024_dimezzano_e_scalano_come_la_carta(client, classe, indice, tipo, conc, base, slot6):
    cid = await _pg(client, classe, 11)
    sid = await _impara(client, cid, indice)
    riga = next(s for s in (await _lancia(client, cid, sid, 5))["spells"] if s["id"] == sid)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", conc)
    for slot, dadi in ((5, base), (6, slot6)):
        corpo = await _danno(client, cid, sid, slot)
        assert (corpo["scaled_dice"], corpo["damage_type"], corpo["save_halves"]) == (dadi, tipo, True)


@pytest.mark.caccia(id="CB-5095", fonte="2024 · Incantesimi · Evoca Salva (TS Des, 8d8 forza, metà se superato, nessuna scalata) · pag. 255; Sogno (TS Sag fallito: 3d6 psichici, nessun danno se superato) · pag. 266",
                    zona="regola:2024/incantesimi-S-Z", voce="limiti",
                    copre=["carta:2024/spells.md#Evoca Salva", "carta:2024/spells.md#Sogno", "POST /characters/{char_id}/spells",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("classe, indice, dadi, tipo, dimezza", [("ranger", "conjure-volley", "8d8", "force", True),
                                                                  ("bard", "dream", "3d6", "psychic", False)])
async def test_evoca_salva_e_sogno_2024_tirano_i_dadi_della_carta_senza_scalare(client, classe, indice, dadi, tipo, dimezza):
    cid = await _pg(client, classe, 17)
    sid = await _impara(client, cid, indice)
    await _lancia(client, cid, sid, 5)
    for slot in (5, 6):
        corpo = await _danno(client, cid, sid, slot)
        assert (corpo["scaled_dice"], corpo["damage_type"], corpo["save_halves"]) == (dadi, tipo, dimezza)


@pytest.mark.caccia(id="CB-5096", fonte="2024 · Incantesimi · Rianimare Morti (1 PF, -4 ai Test di d20, ridotta di 1 a ogni Riposo Lungo) · pag. 310",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Rianimare Morti", "POST /characters/{char_id}/revive", "POST /characters/{char_id}/rest"])
async def test_rianimare_morti_2024_torna_a_un_pf_con_meno_quattro_ai_d20_che_cala_coi_riposi_lunghi(client):
    vivo = await client.post("/characters", json={"name": "Vivo", "rules_edition": "2024", "ability_scores": {"strength": 14, "dexterity": 10},
                                                  "initial_class": {"class_name": "fighter", "level": 5}})
    sano = await _bonus(client, vivo.json()["id"])
    cid = await _pg_morto(client, "2024")
    r = await client.post(f"/characters/{cid}/revive", json={"spell": "raise-dead"})
    assert r.status_code == 200, r.text
    assert not r.json()["is_dead"] and r.json()["current_hit_points"] == 1
    for penalita in (4, 3, 2, 1, 0):
        assert await _bonus(client, cid) == tuple(b - penalita for b in sano), penalita
        r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})
        assert r.status_code == 200, r.text
    assert not any(s["key"] == "returned_from_death" for s in (await client.get(f"/characters/{cid}")).json()["active_states"] or [])


@pytest.mark.caccia(id="CB-5097", fonte="2024 · Incantesimi · Colpo del Vento d'Acciaio (fino a 5 creature: un attacco in mischia con incantesimo ciascuna, 6d10 forza) · pag. 320; classe 2 (un tiro per bersaglio)",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Colpo del Vento d'Acciaio", "POST /characters/{char_id}/spells/{spell_id}/attack",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
async def test_colpo_del_vento_d_acciaio_2024_un_tiro_per_colpire_per_ognuna_delle_cinque_creature(client):
    cid = await _pg(client, "ranger", 17)
    sid = await _impara(client, cid, "steel-wind-strike")
    riga = next(s for s in (await client.get(f"/characters/{cid}/spells")).json() if s["id"] == sid)
    assert riga["rays"] == 5
    r = await client.post(f"/characters/{cid}/spells/{sid}/attack", json={"die": 12, "slot_level": 5})
    assert r.status_code == 200, r.text
    assert (r.json()["ray"], r.json()["rays"]) == (1, 5)
    for n in range(2, 6):
        r = await client.post(f"/characters/{cid}/spells/{sid}/attack", json={"die": 12, "ray": True})
        assert r.status_code == 200 and r.json()["ray"] == n, r.text
        corpo = await _danno(client, cid, sid, 5)
        assert (corpo["scaled_dice"], corpo["damage_type"]) == ("6d10", "force")  # lo slot più alto non aggiunge dadi
    r = await client.post(f"/characters/{cid}/spells/{sid}/attack", json={"die": 12, "ray": True})
    assert r.status_code == 409  # cinque bersagli al massimo
