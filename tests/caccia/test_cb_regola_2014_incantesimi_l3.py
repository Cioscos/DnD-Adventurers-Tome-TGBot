"""Controlli della zona regola:2014/incantesimi-L3 (Aura di Vitalità, Punizione Accecante, Glifo di Interdizione)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_g_l import _impara, _pg
from tests.integration.rules.test_2014_fighter_eldritch_knight import _sword
from tests.integration.rules.test_spell_effects_marks import _confirm, _hero_smite, _in_encounter


@pytest.mark.caccia(id="CB-5027", fonte="2014 · Incantesimi · Aura di Vitalità (2d6 PF a una creatura nell'aura, a ogni turno con un'azione bonus, concentrazione 1 minuto) · pag. 216",
                    zona="regola:2014/incantesimi-A-C", voce="regola",
                    copre=["carta:2014/spells.md#Aura di Vitalità", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_healing"])
async def test_aura_di_vitalita_tira_2d6_senza_modificatore_anche_nei_turni_dopo(client, dadi):
    cid = await _pg(client, "paladin", 9, "Paladino")
    sid = await _impara(client, cid, "aura-of-vitality")
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 3})
    assert r.status_code == 200, r.text
    assert r.json()["concentrating_spell_id"] == sid
    for slot in (3, 5):  # ogni turno un nuovo 2d6, che non sale con lo slot
        dadi(4, 6)
        r = await client.post(f"/characters/{cid}/spells/{sid}/roll_healing", json={"casting_level": slot})
        assert r.status_code == 200, r.text  # oggi 400 not_a_healing_spell: la cura è solo testo
        assert (r.json()["rolls"], r.json()["total"]) == ([4, 6], 10)


@pytest.mark.caccia(id="CB-5028", fonte="2014 · Incantesimi · Punizione Accecante (TS Costituzione o accecato finché dura, ripetuto a fine di ogni suo turno) · pag. 265",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Punizione Accecante", "GET /characters/{char_id}/target-effects/{effect_key}",
                           "POST /characters/{char_id}/target-effects"])
async def test_punizione_accecante_acceca_il_bersaglio_con_ts_costituzione_ripetuto_a_fine_turno(client, test_session_factory, monkeypatch):
    _, cid = await _in_encounter(client, test_session_factory, monkeypatch)
    spell = await _hero_smite(client, cid, "Punizione Accecante", "blinding-smite", 3)
    key = "spell:blinding_smite:hit"
    assert (await _confirm(client, cid, await _sword(client, cid), key)).status_code == 200
    effect = (await client.get(f"/characters/{cid}/target-effects/{key}")).json()
    res = effect["result"]
    assert (res["condition"], res["save_ability"], res["repeat_save"], res["on_failure_only"], res["ends_with_concentration"]) == (
        "blinded", "constitution", "end", True, True)
    goblin = next(c["id"] for c in effect["combatants"] if c["kind"] == "monster")
    r = await client.post(f"/characters/{cid}/target-effects", json={"combatant_id": goblin, "effect_key": key})
    assert r.status_code == 200 and r.json()["pending_save_id"] is not None  # il TS iniziale c'è nel 2014
    from sqlalchemy import select
    from core.db.models import ConditionEffect
    async with test_session_factory() as s:
        eff = (await s.execute(select(ConditionEffect).where(ConditionEffect.combatant_id == goblin))).scalar_one()
        assert (eff.slug, eff.save_ability, eff.save_edge, eff.source_spell_id) == ("blinded", "constitution", "end", spell)


@pytest.mark.caccia(id="CB-5029", fonte="2014 · Incantesimi · Glifo di Interdizione (rune esplosive: 5d8 del tipo scelto, TS Destrezza per metà, +1d8 per slot oltre il 3°) · pag. 239",
                    zona="regola:2014/incantesimi-G-L", voce="regola",
                    copre=["carta:2014/spells.md#Glifo di Interdizione", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(3, "5d8"), (4, "6d8")])
async def test_le_rune_esplosive_del_glifo_2014_tirano_5d8_piu_1d8_per_slot_con_ts_destrezza_per_meta(client, slot, dadi_attesi):
    cid = await _pg(client, "cleric", 9, "Chierico")
    sid = await _impara(client, cid, "glyph-of-warding")
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={
        "slot_level": slot, "choices": {"glyph": "explosive", "damage_type": "thunder"}, "confirm": ["material_consumed"]})
    assert r.status_code == 200, r.text
    assert next(s for s in r.json()["spells"] if s["id"] == sid)["attack_save"] == "SAVE"
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_damage", json={"casting_level": slot})
    assert r.status_code == 200, r.text
    j = r.json()
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "thunder", True, j["total"] // 2)
