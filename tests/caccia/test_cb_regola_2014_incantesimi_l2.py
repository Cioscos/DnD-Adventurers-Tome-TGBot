"""Controlli della zona regola:2014/incantesimi-L2 (Ingrandire/Ridurre, Trova Cavalcatura, Freccia Acida di Melf)."""
import pytest

from core.rules.catalog.spells import SPELL_EFFECTS

from tests.caccia.test_cb_flusso_attacco_danno import _arma
from tests.caccia.test_cb_regola_2014_incantesimi_d_f import _danni, _impara


async def _pg(client, edizione: str, classe: str = "sorcerer", livello: int = 7) -> int:
    r = await client.post("/characters", json={"name": "Incantatore", "rules_edition": edizione,
                                               "initial_class": {"class_name": classe, "level": livello}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _ingrandito(client, edizione: str, effetto: str) -> int:
    """Chi lancia Ingrandire/Ridurre su sé stesso, con l'effetto scelto."""
    cid = await _pg(client, edizione)
    sid = await _impara(client, cid, "enlarge-reduce")
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 2, "choices": {"size": effetto}})
    assert r.status_code == 200, r.text
    return cid


@pytest.mark.caccia(id="CB-5020", fonte="2014 · Incantesimi · Ingrandire/Ridurre (ingrandito: vantaggio a prove e TS di Forza, +1d4 ai danni delle armi) · pag. 245; 2024 · pag. 268 (anche il Colpo Senz'Armi)",
                    zona="regola:2014/incantesimi-G-L", voce="regola",
                    copre=["carta:2014/spells.md#Ingrandire/Ridurre", "carta:2024/spells.md#Ingrandire/Ridurre",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/items/{item_id}/attack", "POST /characters/{char_id}/attack/unarmed"])
@pytest.mark.parametrize("edizione, senz_armi", [("2014", False), ("2024", True)])
async def test_ingrandire_vantaggio_di_forza_e_un_d4_ai_danni(client, dadi, edizione, senz_armi):
    cid = await _ingrandito(client, edizione, "enlarge")
    ts = (await client.post(f"/characters/{cid}/saving_throws/strength/roll", json={"dice": [10, 12]})).json()
    prova = (await client.post(f"/characters/{cid}/ability_checks/strength/roll", json={"dice": [10, 12]})).json()
    altra = (await client.post(f"/characters/{cid}/saving_throws/dexterity/roll", json={"dice": [10, 12]})).json()
    assert (ts["mode_applied"], prova["mode_applied"], altra["mode_applied"]) == ("advantage", "advantage", "normal")
    iid = await _arma(client, cid, "Spada", "1d8", equip=True)
    dadi(5, 3)  # il d8 dell'arma, poi il d4 di Ingrandire
    j = (await client.post(f"/characters/{cid}/items/{iid}/attack", json={"die": 15})).json()
    assert (j["option_result"]["extra_rolls"], j["damage_total"]) == ([3], 5 + j["damage_bonus"] + 3)
    assert (await client.post(f"/characters/{cid}/turn/new")).status_code == 200
    dadi(*((2,) if senz_armi else ()))  # 2014: crescono le armi, il colpo senz'armi non ha il d4
    r = await client.post(f"/characters/{cid}/attack/unarmed", json={"die": 15})
    assert r.status_code == 200, r.text
    j = r.json()
    assert (j.get("option_result") or {}).get("extra_rolls", []) == ([2] if senz_armi else [])


@pytest.mark.caccia(id="CB-5021", fonte="2014 · Incantesimi · Ingrandire/Ridurre (ridotto: svantaggio a prove e TS di Forza, 1d4 danni in meno, minimo 1) · pag. 245",
                    zona="regola:2014/incantesimi-G-L", voce="regola",
                    copre=["carta:2014/spells.md#Ingrandire/Ridurre", "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/items/{item_id}/attack"])
async def test_ridurre_svantaggio_di_forza_e_un_d4_in_meno_minimo_uno(client, dadi):
    cid = await _pg(client, "2014")
    iid = await _arma(client, cid, "Spada", "1d8", equip=True)
    dadi(8)
    prima = (await client.post(f"/characters/{cid}/items/{iid}/attack", json={"die": 15})).json()["damage_bonus"]
    sid = await _impara(client, cid, "enlarge-reduce")
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 2, "choices": {"size": "reduce"}})
    assert r.status_code == 200, r.text
    ts = (await client.post(f"/characters/{cid}/saving_throws/strength/roll", json={"dice": [10, 12]})).json()
    assert ts["mode_applied"] == "disadvantage"
    assert (await client.post(f"/characters/{cid}/turn/new")).status_code == 200
    dadi(8, 3)
    j = (await client.post(f"/characters/{cid}/items/{iid}/attack", json={"die": 15})).json()
    assert (j["damage_rolls"], j["damage_total"]) == ([8], 8 + prima - 3)
    assert (await client.post(f"/characters/{cid}/turn/new")).status_code == 200
    dadi(1, 4)  # 1 sul d8, -4: il danno resta 1
    j = (await client.post(f"/characters/{cid}/items/{iid}/attack", json={"die": 15})).json()
    assert j["damage_total"] == 1


@pytest.mark.caccia(id="CB-5022", fonte="2014 · Incantesimi · Freccia Acida di Melf (4d4 acido subito e 2d4 alla fine del turno seguente; mancato: metà del danno iniziale; +1d4 a entrambi per slot oltre il 2°) · pag. 237",
                    zona="regola:2014/incantesimi-D-F", voce="regola",
                    copre=["carta:2014/spells.md#Freccia Acida di Melf", "POST /characters/{char_id}/spells/{spell_id}/attack",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [2, 4])
async def test_freccia_acida_danno_subito_dopo_e_a_vuoto(client, dadi, slot):
    cid = await _pg(client, "2014")
    sid = await _impara(client, cid, "acid-arrow")
    r = await client.post(f"/characters/{cid}/spells/{sid}/attack", json={"slot_level": slot, "die": 1})
    assert r.status_code == 200, r.text
    assert (r.json()["is_fumble"], r.json()["half_on_miss"]) == (True, True)  # anche il 1 naturale fa la metà
    n = 4 + slot - 2
    dadi(*([2] * slot))  # i dadi dopo: 2d4, +1d4 per slot oltre il 2°
    esito = await _danni(client, cid, sid, casting_level=slot, main_rolls=[3] * n)
    assert (esito["main_kind"], esito["total"], esito["damage_type"]) == ("d4", 3 * n, "acid")
    assert esito["miss_damage"] == 3 * n // 2
    assert esito["later_damage"] == {"rolls": [2] * slot, "total": 2 * slot}


@pytest.mark.caccia(id="CB-5025", fonte="2014 · Incantesimi · Bagliore Lunare (2d10 radiosi, TS Costituzione per metà, +1d10 per slot oltre il 2°) · pag. 216; Frantumare (3d8 tuono, TS Costituzione per metà, +1d8 per slot oltre il 2°) · pag. 237",
                    zona="regola:2014/incantesimi-D-F", voce="regola",
                    copre=["carta:2014/spells.md#Bagliore Lunare", "carta:2014/spells.md#Frantumare", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("classe, indice, lati, base, tipo", [("druid", "moonbeam", 10, 2, "radiant"), ("sorcerer", "shatter", 8, 3, "thunder")])
@pytest.mark.parametrize("slot", [2, 4])
async def test_bagliore_lunare_e_frantumare_dadi_tipo_e_scalata(client, classe, indice, lati, base, tipo, slot):
    cid = await _pg(client, "2014", classe, 9)
    sid = await _impara(client, cid, indice)
    esito = await _danni(client, cid, sid, casting_level=slot, main_rolls=[1] * (base + slot - 2))
    assert (esito["main_kind"], esito["damage_type"], esito["save_halves"], esito["total"]) == (f"d{lati}", tipo, True, base + slot - 2)


@pytest.mark.caccia(id="CB-5026", fonte="2014 · Incantesimi · Movimenti del Ragno (velocità di scalare pari alla velocità, concentrazione fino a 1 ora, un bersaglio) · pag. 252; 2024 · pag. 319 (+1 bersaglio per slot oltre il 2°)",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Movimenti del Ragno", "carta:2024/spells.md#Arrampicarsi come un Ragno", "POST /characters/{char_id}/spells/{spell_id}/use"])
@pytest.mark.parametrize("edizione", ["2014", "2024"])
async def test_movimenti_del_ragno_da_velocita_di_scalare_pari_alla_velocita(client, edizione):
    cid = await _pg(client, edizione)
    sid = await _impara(client, cid, "spider-climb")
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 2})
    assert r.status_code == 200, r.text
    assert r.json()["concentrating_spell_id"] == sid
    calcolo = (await client.get(f"/characters/{cid}")).json()["computed"]
    assert calcolo["climb_speed"] == calcolo["speed"] and calcolo["climb_speed"]
    ragno = SPELL_EFFECTS["spider_climb"]
    assert [ragno.max_targets(edizione, s) for s in (2, 4)] == ([1, 1] if edizione == "2014" else [1, 3])
    assert ragno.variants[edizione].rounds == 600
