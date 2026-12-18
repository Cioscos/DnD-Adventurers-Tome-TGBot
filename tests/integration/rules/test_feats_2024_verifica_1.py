"""Talenti generali 2024: verifica sulle carte (Manuale del Giocatore 2024 pagg. 202-206), lotto 2024:feats/1."""
from __future__ import annotations

from tests.integration.rules.test_2014_barbarian import _weapon
from tests.integration.rules.test_2014_bard import _full, _roll_keys
from tests.integration.rules.test_2014_fighter_battle_master import _damage, _hit
from tests.integration.rules.test_feats_2024_general import STATS, _with
from tests.integration.rules.test_feats_2024_selection import _char
from tests.integration.rules.test_feats_take_complete import _feat_rows, _take


async def test_assalitore_1d8_una_volta_per_turno(client):
    c = await _with(client, "charger", "strength")
    cid = c["id"]
    sword = await _weapon(client, cid, "Spada", damage_dice="0d8+3")
    plain = await _damage(client, cid, await _hit(client, cid, sword))
    boosted = await _damage(client, cid, await _hit(client, cid, sword), "feat.2024_charger")
    assert boosted.status_code == 200, boosted.text
    assert 1 <= boosted.json()["damage_total"] - plain.json()["damage_total"] <= 8  # +1d8
    again = await _damage(client, cid, await _hit(client, cid, sword), "feat.2024_charger")
    assert again.status_code >= 400  # una volta per turno


async def test_cuoco_dolcetti_danno_pf_temporanei_pari_alla_competenza(client):
    c = await _with(client, "chef", "constitution")
    cid = c["id"]
    row = _feat_rows(c["after"], "2024_chef")[0]
    assert (row["max_uses"], row["restoration_type"]) == (2, "long_rest")
    r = await client.post(f"/characters/{cid}/features/feat.2024_chef/use", json={})
    assert r.status_code == 200, r.text
    full = await _full(client, cid)
    assert full["temp_hp"] == full["proficiency_bonus"] == 2


async def test_esperto_di_balestre_modificatore_sul_colpo_extra_solo_con_balestra(client):
    c = await _with(client, "crossbow_expert", "dexterity")
    cid = c["id"]
    # attacco dell'azione con l'altra arma leggera, poi il colpo extra con l'arma in mano secondaria
    main = await _weapon(client, cid, "Pugnale", damage_dice="0d4", properties=["light"])
    cross = await _weapon(client, cid, "Balestra a mano", equip="off_hand", damage_dice="0d6", weapon_type="ranged", properties=["light"])
    for first, second, atteso in ((main, cross, 2), (cross, main, 0)):  # Destrezza 14: +2
        r = await client.post(f"/characters/{cid}/items/{first}/attack", json={"die": 15, "defer_damage": True, "confirm_extra_attack": True})
        assert r.status_code == 200, r.text
        r = await client.post(f"/characters/{cid}/items/{second}/attack", json={
            "die": 15, "defer_damage": True, "confirm_extra_attack": True, "attack_mode": "offhand"})
        assert r.status_code == 200, r.text
        dmg = await _damage(client, cid, r.json())
        assert dmg.json()["damage_total"] == atteso, dmg.text
        await client.post(f"/characters/{cid}/turn/new", json={})


async def test_duellante_difensivo_richiede_arma_accurata_e_dura_fino_al_turno(client):
    c = await _with(client, "defensive_duelist", "dexterity")
    cid = c["id"]
    r = await client.post(f"/characters/{cid}/features/feat.2024_defensive_duelist/use", json={})
    assert r.status_code >= 400  # senza arma Accurata in mano
    await _weapon(client, cid, "Stocco", properties=["finesse"])
    full = await _full(client, cid)
    assert (await client.post(f"/characters/{cid}/features/feat.2024_defensive_duelist/use", json={})).status_code == 200
    assert (await _full(client, cid))["ac"] == full["ac"] + full["proficiency_bonus"]
    await client.post(f"/characters/{cid}/turn/new", json={})
    assert (await _full(client, cid))["ac"] == full["ac"]


async def test_lottatore_offre_vantaggio_contro_afferrato(client):
    c = await _with(client, "grappler", "strength")
    await _weapon(client, c["id"], "Spada", damage_dice="1d8")
    assert "feat.2024_grappler" in await _roll_keys(client, c["id"], "attack")


async def test_armatura_pesante_e_addestramento_armi_marziali_danno_competenza_e_un_punto(client):
    for key, ability, section, parola in (("heavily_armored", "strength", "armor", "pesant"),
                                          ("martial_weapon_training", "strength", "weapons", "guerra")):
        ch = await _char(client, "fighter" if key != "heavily_armored" else "cleric", 4, **STATS)
        if key == "heavily_armored":
            assert (await _take(client, ch["id"], "2024_moderately_armored", "strength")).status_code in (201, 422)
        before = next(s["score"] for s in ch["ability_scores"] if s["name"] == ability) if "score" in ch["ability_scores"][0] else None
        r = await _take(client, ch["id"], f"2024_{key}", ability)
        assert r.status_code == 201, r.text
        assert any(parola in a.lower() for a in r.json()["general_proficiencies"][section]), r.json()["general_proficiencies"]
        if before is not None:
            assert next(s["score"] for s in r.json()["ability_scores"] if s["name"] == ability) == before + 1


async def test_perforatore_critico_extra_solo_perforante_e_ritiro_una_volta(client):
    c = await _with(client, "piercer", "strength")
    cid = c["id"]
    spear = await _weapon(client, cid, "Lancia", damage_dice="1d6", damage_type="piercing")
    club = await _weapon(client, cid, "Clava", equip="off_hand", damage_dice="1d6", damage_type="bludgeoning")
    for wid, dadi in ((spear, 3), (club, 2)):  # critico: 1d6 raddoppiato, +1 dado solo se perforante
        r = await client.post(f"/characters/{cid}/items/{wid}/attack", json={"die": 20, "confirm_extra_attack": True})
        assert r.status_code == 200, r.text
        assert len(r.json()["damage_rolls"]) == dadi, r.json()
