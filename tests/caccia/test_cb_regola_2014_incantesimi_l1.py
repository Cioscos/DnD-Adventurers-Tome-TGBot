"""Controlli della zona regola:2014/incantesimi-L1 (Braccia di Hadar, Mani Brucianti, Trova Famiglio, Intimorire Infernale, Infliggi Ferite,
Raggio di Infermità, Onda Tonante, Dardo Stregato, Risata Incontenibile di Tasha)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_d_f import _dal_catalogo, _danni, _impara, _pg
from tests.integration.rules.test_2014_warlock import _resolve, _warlock

_ATTACCO = {"actions": [{"name": "Artigli", "attack_bonus": 4, "damage_dice": "1d4", "damage_type": "slashing"}]}


@pytest.mark.caccia(id="CB-5013", fonte="2014 · Incantesimi · Braccia di Hadar (2d6 necrotici, TS For), Mani Brucianti (3d6 fuoco, TS Des), Intimorire Infernale (2d10 fuoco, TS Des): metà a TS superato, +1 dado per slot oltre il 1° · pag. 218, 246, 249",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Braccia di Hadar", "carta:2014/spells.md#Mani Brucianti", "carta:2014/spells.md#Intimorire Infernale",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("classe, indice, dadi, lati, tipo", [
    ("warlock", "arms-of-hadar", 2, 6, "necrotic"), ("sorcerer", "burning-hands", 3, 6, "fire"), ("warlock", "hellish-rebuke", 2, 10, "fire"),
])
@pytest.mark.parametrize("slot", [1, 3])
async def test_danno_dei_tiri_salvezza_di_primo_livello(client, classe, indice, dadi, lati, tipo, slot):
    cid = await _pg(client, classe, 5)
    sid = await _impara(client, cid, indice)
    n = dadi + slot - 1
    esito = await _danni(client, cid, sid, casting_level=slot, main_rolls=[1] * n)
    assert (esito["main_kind"], len(esito["main_rolls"]), esito["total"]) == (f"d{lati}", n, n)
    assert (esito["damage_type"], esito["save_halves"]) == (tipo, True)


@pytest.mark.caccia(id="CB-5014", fonte="2014 · Incantesimi · Intimorire Infernale (1 reazione) · pag. 246", zona="regola:2014/incantesimi-G-L", voce="limiti",
                    copre=["carta:2014/spells.md#Intimorire Infernale", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_intimorire_infernale_spende_la_reazione(client):
    cid = await _pg(client, "warlock", 5)
    sid = await _impara(client, cid, "hellish-rebuke")
    assert (await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 3})).status_code == 200
    turno = (await client.get(f"/characters/{cid}/turn-state")).json()["turn"]
    assert (turno["reaction_used"], turno["action_used"]) == (True, False)


@pytest.mark.caccia(id="CB-5015", fonte="2014 · Incantesimi · Trova Famiglio (rituale; il famiglio non attacca) · pag. 287", zona="regola:2014/incantesimi-S-Z", voce="regola",
                    copre=["carta:2014/spells.md#Trova Famiglio", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/companions/{comp_id}/attack"])
async def test_trova_famiglio_rituale_e_famiglio_che_non_attacca(client):
    cid = await _pg(client, "wizard", 3)
    r = await client.post(f"/characters/{cid}/spells", json={**_dal_catalogo("find-familiar"), "is_prepared": False})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    prima = (await client.get(f"/characters/{cid}")).json()["spell_slots"]
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"as_ritual": True, "confirm": ["material_consumed", "ritual_unprepared"]})  # libro non copiato: avviso superabile
    assert r.status_code == 200, r.text
    assert (await client.get(f"/characters/{cid}")).json()["spell_slots"] == prima  # come rituale non spende slot
    fam = (await client.post(f"/characters/{cid}/companions", json={"kind": "familiar", "name": "Gufo", "statblock": _ATTACCO, "max_hp": 1})).json()["id"]
    r = await client.post(f"/characters/{cid}/companions/{fam}/attack", json={"action_index": 0, "dice": [10], "damage_rolls": [2]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "familiar_cannot_attack"


@pytest.mark.caccia(id="CB-5016", fonte="2014 · Warlock · Patto della Catena (il famiglio attacca rinunciando a un attacco del warlock) · pag. 115",
                    zona="regola:2014/warlock", voce="regola",
                    copre=["carta:2014/classes/warlock.md#Patto della Catena / Pact of the Chain (Warlock 3, pag. 115)",
                           "POST /characters/{char_id}/companions/{comp_id}/attack"])
async def test_col_patto_della_catena_il_famiglio_attacca(client):
    cid = await _warlock(client, 3)
    assert (await _resolve(client, cid, "pact_boon", ["chain"])).status_code == 200
    fam = (await client.post(f"/characters/{cid}/companions", json={"kind": "familiar", "name": "Imp", "statblock": _ATTACCO, "max_hp": 10})).json()["id"]
    r = await client.post(f"/characters/{cid}/companions/{fam}/attack", json={"action_index": 0, "dice": [10], "damage_rolls": [2]})
    assert r.status_code == 200, r.text


@pytest.mark.caccia(id="CB-5018", fonte="2014 · Incantesimi · Infliggi Ferite (3d10 necrotici, attacco in mischia), Raggio di Infermità (2d8 veleno, attacco a distanza), Onda Tonante (2d8 tuono, TS Cos dimezza), Dardo Stregato (1d12 fulmine, attacco): +1 dado per slot oltre il 1° · pag. 245, 266, 257, 228",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Infliggi Ferite", "carta:2014/spells.md#Raggio di Infermità", "carta:2014/spells.md#Onda Tonante",
                           "carta:2014/spells.md#Dardo Stregato", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("classe, indice, dadi, lati, tipo, tiro", [
    ("cleric", "inflict-wounds", 3, 10, "necrotic", "ATK"), ("sorcerer", "ray-of-sickness", 2, 8, "poison", "ATK"),
    ("sorcerer", "thunderwave", 2, 8, "thunder", "SAVE"), ("sorcerer", "witch-bolt", 1, 12, "lightning", "ATK"),
])
@pytest.mark.parametrize("slot", [1, 3])
async def test_danno_degli_incantesimi_di_primo_livello_l1_2(client, classe, indice, dadi, lati, tipo, tiro, slot):
    cid = await _pg(client, classe, 5)
    sid = await _impara(client, cid, indice)
    assert _dal_catalogo(indice)["attack_save"] == tiro  # attacco: niente metà (la UI la nasconde); TS: metà se superato
    n = dadi + slot - 1
    esito = await _danni(client, cid, sid, casting_level=slot, main_rolls=[1] * n)
    assert (esito["main_kind"], len(esito["main_rolls"]), esito["total"], esito["damage_type"]) == (f"d{lati}", n, n, tipo)
    if tiro == "SAVE":
        assert esito["save_halves"] is True


@pytest.mark.caccia(id="CB-5019", fonte="2014 · Incantesimi · Dardo Stregato e Risata Incontenibile di Tasha (concentrazione, fino a 1 minuto) · pag. 228, 271",
                    zona="regola:2014/incantesimi-M-R", voce="limiti",
                    copre=["carta:2014/spells.md#Dardo Stregato", "carta:2014/spells.md#Risata Incontenibile di Tasha",
                           "POST /characters/{char_id}/spells/{spell_id}/use"])
@pytest.mark.parametrize("classe, indice", [("sorcerer", "witch-bolt"), ("bard", "hideous-laughter")])
async def test_il_lancio_avvia_la_concentrazione(client, classe, indice):
    cid = await _pg(client, classe, 5)
    sid = await _impara(client, cid, indice)
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 1})
    assert r.status_code == 200, r.text
    assert r.json()["concentrating_spell_id"] == sid
