"""Controlli della zona regola:2024/incantesimi-L3 (Aura di Vitalità, Invocare il Fulmine, Evoca Animali, Evoca Raffica, Forma Gassosa, Fulmine, Rivificare)."""
import pytest

from core.rules.catalog.spells import spell_effect
from tests.caccia.test_cb_regola_2014_incantesimi_l7 import _pg_morto
from tests.caccia.test_cb_regola_2024_incantesimi_d_f import _SRD
from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _danno, _impara, _lancia, _pg, _scheda


async def _ts_salvezza(client, cid, caratteristica) -> str:
    r = await client.post(f"/characters/{cid}/saving_throws/{caratteristica}/roll", json={"die": 10})
    assert r.status_code == 200, r.text
    return r.json().get("mode")


@pytest.mark.caccia(id="CB-5082", fonte="2024 · Incantesimi · Aura di Vitalità (Emanazione 30 ft: 2d6 PF a una creatura alla creazione e a inizio di ogni tuo turno, Concentrazione 1 minuto) · pag. 244",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Aura di Vitalità", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_healing"])
async def test_aura_di_vitalita_2024_cura_2d6_a_ogni_turno_senza_l_azione_bonus_del_2014(client, dadi):
    cid = await _pg(client, "paladin", 9)
    sid = await _impara(client, cid, "aura-of-vitality")
    assert (await _lancia(client, cid, sid, 3))["concentrating_spell_id"] == sid
    for slot in (3, 5):  # alla creazione e a ogni inizio turno un nuovo 2d6, che non sale con lo slot
        dadi(4, 6)
        r = await client.post(f"/characters/{cid}/spells/{sid}/roll_healing", json={"casting_level": slot})
        assert r.status_code == 200, r.text
        assert (r.json()["rolls"], r.json()["total"]) == ([4, 6], 10)
    variante = spell_effect("2024", "aura-of-vitality")[1]
    assert (variante.concentration, variante.rounds) == (True, 10)
    # il testo del PG 2024 dice solo la regola 2024: niente azione bonus del 2014 (pag. 216)
    assert "azione bonus" not in variante.text["it"] and "bonus action" not in variante.text["en"], variante.text
    assert "inizio di ogni tuo turno" in variante.text["it"] and "start of each of your turns" in variante.text["en"]


@pytest.mark.caccia(id="CB-5083", fonte="2024 · Incantesimi · Invocare il Fulmine (3d10 fulmine, TS Destrezza per metà, +1d10 per slot oltre il 3°, Concentrazione 10 minuti) · pag. 248",
                    zona="regola:2024/incantesimi-G-L", voce="regola",
                    copre=["carta:2024/spells.md#Invocare il Fulmine", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(3, "3d10"), (5, "5d10")])
async def test_invocare_il_fulmine_2024_3d10_piu_1d10_per_slot_con_ts_destrezza_per_meta(client, slot, dadi_attesi):
    cid = await _pg(client, "druid", 9)
    sid = await _impara(client, cid, "call-lightning")
    assert (await _lancia(client, cid, sid, slot))["concentrating_spell_id"] == sid
    j = await _danno(client, cid, sid, slot)  # anche i fulmini dei turni dopo (azione Magia) si tirano allo slot del lancio
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "lightning", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5084", fonte="2024 · Incantesimi · Evoca Animali (branco spettrale: TS Destrezza o 3d10 taglienti, +1d10 per slot oltre il 3°, Concentrazione 10 minuti) · pag. 254",
                    zona="regola:2024/incantesimi-D-F", voce="regola",
                    copre=["carta:2024/spells.md#Evoca Animali", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(3, "3d10"), (4, "4d10")])
async def test_evoca_animali_2024_3d10_taglienti_solo_a_ts_fallito_piu_1d10_per_slot(client, slot, dadi_attesi):
    assert _SRD["2024"]["conjure-animals"]["save_ability"] == "dex"
    cid = await _pg(client, "druid", 9)
    sid = await _impara(client, cid, "conjure-animals")
    assert (await _lancia(client, cid, sid, slot))["concentrating_spell_id"] == sid
    j = await _danno(client, cid, sid, slot)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"]) == (dadi_attesi, "slashing", False)


@pytest.mark.caccia(id="CB-5085", fonte="2024 · Incantesimi · Evoca Raffica (Cono 60 ft: TS Destrezza o 5d8 forza, metà se superato, +1d8 per slot oltre il 3°) · pag. 254",
                    zona="regola:2024/incantesimi-D-F", voce="regola",
                    copre=["carta:2024/spells.md#Evoca Raffica", "GET /characters/{char_id}/spells",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(3, "5d8"), (4, "6d8")])
async def test_evoca_raffica_2024_5d8_forza_per_meta_senza_il_testo_2014(client, slot, dadi_attesi):
    assert spell_effect("2024", "conjure-barrage") is None  # il testo 2014 (3d8 del tipo dell'arma) non arriva a un PG 2024
    cid = await _pg(client, "ranger", 9)
    sid = await _impara(client, cid, "conjure-barrage")
    riga = next(s for s in (await client.get(f"/characters/{cid}/spells")).json() if s["id"] == sid)
    assert not riga.get("effect"), riga.get("effect")
    j = await _danno(client, cid, sid, slot)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "force", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5086", fonte="2024 · Incantesimi · Forma gassosa (Volo 10 ft, Resistenza a contundenti/perforanti/taglienti, Immunità a Prono, Vantaggio ai TS di Forza, Destrezza e Costituzione; nessun TS) · pag. 277",
                    zona="regola:2024/incantesimi-D-F", voce="regola",
                    copre=["carta:2024/spells.md#Forma gassosa", "POST /characters/{char_id}/spells/{spell_id}/use", "GET /characters/{char_id}",
                           "POST /characters/{char_id}/saving_throws/{ability}/roll"])
async def test_forma_gassosa_2024_resistenze_prono_vantaggio_ai_ts_e_volo_nella_scheda(client):
    assert _SRD["2024"]["gaseous-form"]["attack_type"] is None  # una creatura consenziente: nessun tiro salvezza
    cid = await _pg(client, "sorcerer", 5)
    sid = await _impara(client, cid, "gaseous-form")
    await _lancia(client, cid, sid, 3, targets=[cid])
    scheda = await _scheda(client, cid)
    assert {"bludgeoning", "piercing", "slashing"} <= set(scheda["computed"]["resistances"]), scheda["computed"]["resistances"]
    assert scheda["computed"]["fly_speed"] == 10
    stato = next(s for s in scheda["active_states"] if s["key"] == "spell:gaseous_form")
    assert stato["immune_conditions"] == ["prone"]
    modi = {c: await _ts_salvezza(client, cid, c) for c in ("strength", "dexterity", "constitution", "wisdom")}
    assert modi == {"strength": "advantage", "dexterity": "advantage", "constitution": "advantage", "wisdom": "normal"}, modi


@pytest.mark.caccia(id="CB-5087", fonte="2024 · Incantesimi · Fulmine (Linea 100 ft: TS Destrezza, 8d6 fulmine, metà se superato, +1d6 per slot oltre il 3°) · pag. 292",
                    zona="regola:2024/incantesimi-D-F", voce="regola",
                    copre=["carta:2024/spells.md#Fulmine", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(3, "8d6"), (5, "10d6")])
async def test_fulmine_2024_8d6_piu_1d6_per_slot_con_ts_destrezza_per_meta(client, slot, dadi_attesi):
    cid = await _pg(client, "sorcerer", 9)
    sid = await _impara(client, cid, "lightning-bolt")
    j = await _danno(client, cid, sid, slot)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "lightning", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5088", fonte="2024 · Incantesimi · Rivificare (una creatura morta da meno di 1 minuto torna con 1 PF, senza penalità) · pag. 312",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Rivificare", "POST /characters/{char_id}/revive"])
async def test_rivificare_2024_riporta_in_vita_con_un_pf_senza_penalita(client):
    cid = await _pg_morto(client, "2024")
    corpo = (await client.post(f"/characters/{cid}/revive")).json()  # «Altro» nella pagina PF: 1 PF, nessuna penalità ai d20
    assert (corpo["is_dead"], corpo["current_hit_points"]) == (False, 1)
    assert corpo["death_saves"] == {"successes": 0, "failures": 0, "stable": False}
    assert not any(s["key"] == "returned_from_death" for s in corpo["active_states"] or [])


@pytest.mark.caccia(id="CB-5142", fonte="2024 · Incantesimi · Evocare Fey (spirito Furioso, Gioioso o Burlone: CA 12 + livello, PF 30 + 10 per livello oltre il 3°, Lama Fatata 2d6 + 3 + livello Forza; concentrazione) · pag. 326; D-063",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Evocare Fey", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "GET /characters/{char_id}/companions", "PATCH /characters/{char_id}/concentration"])
async def test_evocare_fey_crea_lo_spirito_fatato_dallo_slot_e_finisce_con_la_concentrazione(client):
    cid = await _pg(client, "druid", 7)
    r = await client.patch(f"/characters/{cid}/ability_scores/wisdom", json={"value": 16})  # +3: attacco con incantesimi +6
    assert r.status_code == 200, r.text
    sid = await _impara(client, cid, "summon-fey")
    await _lancia(client, cid, sid, 3, choices={"form": "tricksy"})
    spiriti = [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"]
    assert [(c["armor_class"], c["max_hp"], c["current_hp"]) for c in spiriti] == [(15, 30, 30)], spiriti  # 12 + 3; 30 allo slot base
    lama = spiriti[0]["statblock"]["actions"][0]
    assert (lama["attack_bonus"], lama["damage_dice"], lama["damage_type"]) == (6, "2d6+6", "force")
    await _lancia(client, cid, sid, 4, choices={"form": "fuming"}, confirm=["one_slot_per_turn"])  # un nuovo lancio sostituisce lo spirito
    spiriti = [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"]
    assert [(c["armor_class"], c["max_hp"], c["statblock"]["multiattack"]) for c in spiriti] == [(16, 40, 2)], spiriti
    assert (await client.patch(f"/characters/{cid}/concentration", json={"spell_id": None})).status_code == 200
    assert [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"] == []


@pytest.mark.caccia(id="CB-5144", fonte="2024 · Incantesimi · Evocare Non Morto (spirito Spettrale, Putrido o Scheletrico: CA 11 + livello, PF 30 o 20 (Scheletrico) + 10 per livello oltre il 3°; Tocco Mortale 1d8 necrotici, Artiglio Putrescente 1d6 taglienti, Dardo Sepolcrale 2d4 necrotici a distanza, + 3 + livello; concentrazione) · pag. 328; D-068",
                    zona="regola:2024/incantesimi-S-Z", voce="regola",
                    copre=["carta:2024/spells.md#Evocare Non Morto", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "GET /characters/{char_id}/companions", "PATCH /characters/{char_id}/concentration"])
@pytest.mark.parametrize("forma, livello, slot, atteso", [
    ("ghostly", 5, 3, (14, 30, 1, "Tocco Mortale", 6, "1d8+6", "necrotic")),
    ("putrid", 5, 3, (14, 30, 1, "Artiglio Putrescente", 6, "1d6+6", "slashing")),
    ("skeletal", 7, 4, (15, 30, 2, "Dardo Sepolcrale", 6, "2d4+7", "necrotic")),  # 20 + 10 per il 4° livello
])
async def test_evocare_non_morto_crea_lo_spirito_della_forma_con_il_suo_attacco(client, forma, livello, slot, atteso):
    cid = await _pg(client, "warlock", livello)
    r = await client.patch(f"/characters/{cid}/ability_scores/charisma", json={"value": 16})  # +3: attacco con incantesimi +6
    assert r.status_code == 200, r.text
    sid = await _impara(client, cid, "summon-undead")
    await _lancia(client, cid, sid, slot, choices={"form": forma})
    spiriti = [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"]
    assert len(spiriti) == 1, spiriti
    a = spiriti[0]["statblock"]["actions"][0]
    assert (spiriti[0]["armor_class"], spiriti[0]["max_hp"], spiriti[0]["statblock"]["multiattack"],
            a["name"], a["attack_bonus"], a["damage_dice"], a["damage_type"]) == atteso
    assert (await client.patch(f"/characters/{cid}/concentration", json={"spell_id": None})).status_code == 200
    assert [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"] == []
