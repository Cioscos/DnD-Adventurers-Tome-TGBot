"""Controlli della zona regola:2024/incantesimi-L2 (Alterare Se Stesso, Vigore Arcano, Potenziamento Caratteristica, Lama Infuocata, Freccia Acida di Melf)."""
import pytest

from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _danno, _impara, _lancia, _pg, _scheda
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID, as_user
from tests.integration.rules.test_spell_effects_defenses import _cast, _sheet, _table


async def _punteggio(client, cid, caratteristica, valore) -> None:
    r = await client.patch(f"/characters/{cid}/ability_scores/{caratteristica}", json={"value": valore})
    assert r.status_code == 200, r.text


@pytest.mark.caccia(id="CB-5076", fonte="2024 · Incantesimi · Alterare Se Stesso (Armi Naturali: Colpo Senz'Armi 1d6 del tipo scelto con il modificatore da incantatore per colpire e danni; Adattamento Acquatico: Velocità di Nuoto pari alla Velocità) · pag. 239",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Alterare Se Stesso", "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/attack/unarmed"])
async def test_alterare_se_stesso_armi_naturali_e_adattamento_acquatico(client, dadi):
    cid = await _pg(client, "sorcerer", 3)
    await _punteggio(client, cid, "charisma", 16)  # +3
    await _punteggio(client, cid, "strength", 8)  # -1: le armi naturali non la usano
    sid = await _impara(client, cid, "alter-self")
    await _lancia(client, cid, sid, 2, choices={"form": "natural_weapons", "natural_weapon": "slashing"})
    dadi(4)
    r = await client.post(f"/characters/{cid}/attack/unarmed", json={"die": 15})
    assert r.status_code == 200, r.text
    j = r.json()
    assert (j["damage_dice"], j["damage_rolls"], j["damage_total"], j["damage_type"]) == ("1d6", [4], 4 + 3, "slashing")
    assert j["to_hit_bonus"] == 3 + 2  # Carisma e competenza, non la Forza
    assert (await _scheda(client, cid))["computed"]["swim_speed"] is None
    cid = await _pg(client, "sorcerer", 3)  # un altro incantatore: Adattamento Acquatico
    sid = await _impara(client, cid, "alter-self")
    await _lancia(client, cid, sid, 2, choices={"form": "aquatic"})
    calcolo = (await _scheda(client, cid))["computed"]
    assert calcolo["swim_speed"] == calcolo["speed"] and calcolo["swim_speed"]
    j = (await client.post(f"/characters/{cid}/attack/unarmed", json={"die": 15})).json()
    assert (j["damage_dice"], j["damage_type"]) == ("1", "bludgeoning")  # senza armi naturali il colpo torna normale


@pytest.mark.caccia(id="CB-5077", fonte="2024 · Incantesimi · Vigore Arcano (spendi 1 o 2 Dadi Vita e recuperi il totale più il modificatore da incantatore; +1 Dado Vita per slot oltre il 2°) · pag. 242",
                    zona="regola:2024/incantesimi-S-Z", voce="regola",
                    copre=["carta:2024/spells.md#Vigore Arcano", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_vigore_arcano_spende_dadi_vita_e_cura_il_totale_piu_il_modificatore(client, dadi):
    cid = await _pg(client, "sorcerer", 5)
    await _punteggio(client, cid, "charisma", 16)  # +3
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "set_current", "value": 1})).status_code == 200
    sid = await _impara(client, cid, "arcane-vigor")
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 2, "choices": {"hit_dice": "3"}})
    assert r.status_code == 422, r.text  # con uno slot di 2° al massimo 2 dadi
    dadi(4, 5)
    scheda = await _lancia(client, cid, sid, 2, choices={"hit_dice": "2"})
    assert scheda["current_hit_points"] == 1 + 4 + 5 + 3
    assert scheda["classes"][0]["hit_dice_used"] == 2
    dadi(1, 1, 1)
    scheda = await _lancia(client, cid, sid, 3, choices={"hit_dice": "3"}, confirm=["one_slot_per_turn"])  # slot di 3°: un dado in più
    assert (scheda["current_hit_points"], scheda["classes"][0]["hit_dice_used"]) == (1 + 12 + 3 + 3, 5)
    slot = lambda s: next(x for x in s["spell_slots"] if x["level"] == 2)["used"]  # noqa: E731
    prima = slot(scheda)
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 2, "choices": {"hit_dice": "1"}, "confirm": ["one_slot_per_turn"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "hit_dice_exhausted", r.text
    assert slot(await _scheda(client, cid)) == prima  # rifiutato prima di spendere lo slot


@pytest.mark.caccia(id="CB-5078", fonte="2024 · Incantesimi · Potenziamento Caratteristica (vantaggio alle prove della caratteristica scelta, un bersaglio in più per slot, ciascuno con la sua caratteristica; niente PF temporanei né carico doppio) · pag. 268",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Potenziamento caratteristica", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_potenziamento_caratteristica_2024_ogni_bersaglio_la_sua_caratteristica(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Potenziamento caratteristica", "enhance-ability", 3, caster_edition="2024")
    carico = (await _sheet(client, hero))["carry_capacity"]
    await _cast(client, caster, spell, [hero, caster], level=3, choices={"ability": "constitution", f"ability@{hero}": "strength"})

    async def modi(cid, user):
        as_user(user)
        return [(await client.post(f"/characters/{cid}/skills/{s}/roll", json={"die": 10})).json().get("mode") for s in ("athletics", "acrobatics")]

    assert await modi(hero, PLAYER_ID) == ["advantage", "normal"]
    assert await modi(caster, GM_ID) == ["normal", "normal"]
    as_user(GM_ID)
    assert (await client.post(f"/characters/{caster}/ability_checks/constitution/roll", json={"die": 10})).json().get("mode") == "advantage"
    scheda = await _sheet(client, hero)
    assert (scheda["carry_capacity"], scheda["temp_hp"]) == (carico, 0)  # 2024: niente carico doppio né PF temporanei
    assert (await _sheet(client, caster, GM_ID))["temp_hp"] == 0
    as_user(GM_ID)
    r = await client.post(f"/characters/{caster}/spells/{spell}/use",
                          json={"targets": [hero], "slot_level": 3, "choices": {"ability": "strength", "ability@999": "wisdom"}})
    assert r.status_code == 422, r.text  # la scelta per bersaglio vale solo per un bersaglio del lancio


@pytest.mark.caccia(id="CB-5079", fonte="2024 · Incantesimi · Lama Infuocata (3d6 + modificatore, +1d6 per slot oltre il 2°) · pag. 275; Freccia Acida di Melf (4d4 acido, 2d4 dopo, metà a vuoto, +1d4 per slot) · pag. 297",
                    zona="regola:2024/incantesimi-G-L", voce="regola",
                    copre=["carta:2024/spells.md#Lama infuocata", "carta:2024/spells.md#Freccia Acida di Melf",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
async def test_lama_infuocata_e_freccia_acida_2024_scalano_di_un_dado_per_slot(client, dadi):
    cid = await _pg(client, "sorcerer", 9)
    lama = await _impara(client, cid, "flame-blade")
    assert (await _danno(client, cid, lama, 4))["scaled_dice"] == "5d6"  # non +1d6 ogni due slot come nel 2014
    freccia = await _impara(client, cid, "acid-arrow")
    dadi(*([1] * 5), *([2] * 3))  # 5d4 subito, poi 3d4 dopo
    esito = await _danno(client, cid, freccia, 3)
    assert (esito["scaled_dice"], esito["damage_type"], esito["total"], esito["miss_damage"]) == ("5d4", "acid", 5, 2)
    assert esito["later_damage"] == {"rolls": [2, 2, 2], "total": 6}


@pytest.mark.caccia(id="CB-5140", fonte="2024 · Incantesimi · Evocare Bestia (spirito Aria/Terra/Acqua: CA 11 + livello, PF 20 Aria o 30 Terra e Acqua + 5 per livello oltre il 2°, Rend pari a metà livello, 1d8 + 4 + livello perforanti; concentrazione) · pag. 322; D-063",
                    zona="regola:2024/incantesimi-S-Z", voce="regola",
                    copre=["carta:2024/spells.md#Evocare Bestia", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "GET /characters/{char_id}/companions", "PATCH /characters/{char_id}/concentration"])
async def test_evocare_bestia_crea_lo_spirito_dallo_slot_e_dalla_forma_e_finisce_con_la_concentrazione(client):
    cid = await _pg(client, "druid", 5)
    await _punteggio(client, cid, "wisdom", 16)  # +3: attacco con incantesimi +6
    sid = await _impara(client, cid, "summon-beast")
    await _lancia(client, cid, sid, 3, choices={"form": "air"})
    spiriti = [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"]
    assert len(spiriti) == 1, spiriti
    s = spiriti[0]
    assert (s["armor_class"], s["max_hp"], s["current_hp"]) == (14, 25, 25)  # 11 + 3; 20 + 5 per lo slot oltre il 2°
    rend = s["statblock"]["actions"][0]
    assert (rend["attack_bonus"], rend["damage_dice"], rend["damage_type"]) == (6, "1d8+7", "piercing")
    assert s["statblock"]["multiattack"] == 1  # metà del livello dello slot, per difetto
    await _lancia(client, cid, sid, 2, choices={"form": "land"}, confirm=["one_slot_per_turn"])  # un nuovo lancio sostituisce lo spirito
    spiriti = [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"]
    assert [(c["armor_class"], c["max_hp"]) for c in spiriti] == [(13, 30)], spiriti
    assert (await client.patch(f"/characters/{cid}/concentration", json={"spell_id": None})).status_code == 200
    assert [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"] == []
