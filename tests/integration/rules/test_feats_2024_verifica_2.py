"""Talenti generali, Stili di Combattimento e Doni epici 2024: verifica sulle carte (pagg. 207-211), lotto 2024:feats/2."""
from __future__ import annotations

from tests.integration.rules.test_2014_barbarian import _weapon
from tests.integration.rules.test_2014_bard import _full, _roll_keys, _spells, _use
from tests.integration.rules.test_2014_fighter import _turn
from tests.integration.rules.test_2014_fighter_styles import _item
from tests.integration.rules.test_feats_2024_general import STATS, _with
from tests.integration.rules.test_feats_2024_selection import _char
from tests.integration.rules.test_feats_take_complete import _complete, _feat_rows, _take


def _score(body, name) -> int:
    return next(s["value"] for s in body["ability_scores"] if s["name"] == name)


async def _shield(client, cid) -> int:
    return await _item(client, cid, "Scudo", item_type="shield", equip="off_hand")


async def _hp_after(client, cid, value, options=()):
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": value, "damage_type": "fire", "options": list(options)})
    return r


# --- Maestro di scudi (pag. 207) -------------------------------------------------------------------------------------



async def test_maestro_di_scudi_senza_scudo_in_mano_non_interpone(client):
    c = await _with(client, "shield_master", "strength")
    r = await _hp_after(client, c["id"], 10, ["feat.2024_shield_master_interpose"])
    assert r.status_code >= 400


# --- Esperto di abilità (pag. 207) -----------------------------------------------------------------------------------

async def test_esperto_di_abilita_aggiunge_un_punto_competenza_e_maestria(client):
    ch = await _char(client, "fighter", 4, **STATS)
    forza = _score(ch, "strength")
    r = await _take(client, ch["id"], "2024_skill_expert", "strength")
    assert r.status_code == 201, r.text
    assert _score(r.json(), "strength") == forza + 1
    row = next(a for a in _feat_rows(r.json(), "2024_skill_expert") if a["feat_status"] == "incomplete")
    # la Maestria va su un'abilità in cui si è competenti: una non posseduta né presa ora non vale
    assert (await _complete(client, ch["id"], row["id"], {"skill": "stealth", "expertise": "arcana"})).status_code == 422
    ok = await _complete(client, ch["id"], row["id"], {"skill": "stealth", "expertise": "stealth"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["skills"]["stealth"] == "expert"


# --- Veloce (pag. 208) -----------------------------------------------------------------------------------------------

async def test_veloce_richiede_destrezza_o_costituzione_13_e_da_dieci_piedi(client):
    basso = await _char(client, "fighter", 4, dexterity=12, constitution=12)
    assert (await _take(client, basso["id"], "2024_speedy", "dexterity")).status_code == 422
    solo_cos = await _char(client, "fighter", 4, dexterity=12, constitution=13)
    r = await _take(client, solo_cos["id"], "2024_speedy", "constitution")
    assert r.status_code == 201, r.text
    assert r.json()["computed"]["speed"] == solo_cos["computed"]["speed"] + 10


# --- Cecchino magico (pag. 208) --------------------------------------------------------------------------------------

async def test_cecchino_magico_richiede_incantesimi_e_non_chiede_scelte(client):
    guerriero = await _char(client, "fighter", 4, **STATS)
    assert (await _take(client, guerriero["id"], "2024_spell_sniper", "intelligence")).status_code == 422
    mago = await _char(client, "wizard", 4, **STATS)
    r = await _take(client, mago["id"], "2024_spell_sniper", "intelligence")
    assert r.status_code == 201, r.text
    assert _score(r.json(), "intelligence") == _score(mago, "intelligence") + 1
    assert all(a["feat_status"] != "incomplete" for a in _feat_rows(r.json(), "2024_spell_sniper"))  # nessun trucchetto in più nel 2024
    forza = await _take(client, mago["id"], "2024_spell_sniper", "strength")
    assert forza.status_code == 422  # solo Intelligenza, Saggezza o Carisma


# --- Telecinetico (pag. 208) -----------------------------------------------------------------------------------------

async def test_telecinetico_mano_magica_con_la_caratteristica_scelta_e_spinta_a_uso_libero(client):
    c = await _with(client, "telekinetic", "wisdom", "fighter")
    cid = c["id"]
    mano = (await _spells(client, cid))["Mano magica"]
    assert mano["always_prepared"]
    scheda = await _full(client, cid)
    wis = (_score(scheda, "wisdom") - 10) // 2
    for _ in range(2):  # azione bonus a uso illimitato: nessun conteggio di usi, un nuovo turno la riapre
        r = await _use(client, cid, "feat.2024_telekinetic")
        assert r.status_code == 200, r.text
        assert f"CD {8 + 2 + wis}" in r.text or f"DC {8 + 2 + wis}" in r.text, r.text
        await client.post(f"/characters/{cid}/turn/new")


# --- Telepatico (pagg. 208-209) --------------------------------------------------------------------------------------

async def test_telepatico_individuazione_dei_pensieri_gratis_una_volta_per_riposo_lungo(client):
    c = await _with(client, "telepathic", "charisma", "fighter")
    cid = c["id"]
    spell = (await _spells(client, cid))["Individuazione dei pensieri"]
    assert spell["always_prepared"] and spell["pact_cast"]["uses_left"] == 1
    row = _feat_rows(c["after"], "2024_telepathic")[0]
    assert (row["max_uses"], row["restoration_type"]) == (1, "long_rest")


# --- Stili di Combattimento come talento (pagg. 209-210) -------------------------------------------------------------

async def _style(client, key, **scores):
    ch = await _char(client, "fighter", 4, **{**STATS, **scores})
    r = await _take(client, ch["id"], f"2024_fs_{key}")
    assert r.status_code == 201, r.text
    return ch["id"]


async def _bonus(client, cid, wid, **body) -> int:
    r = await client.post(f"/characters/{cid}/items/{wid}/attack", json={"die": 10, "confirm_extra_attack": True, **body})
    assert r.status_code == 200, r.text
    return r.json()


async def test_tiro_con_l_arco_come_talento_vale_solo_per_le_armi_a_distanza(client):
    cid = await _style(client, "archery", dexterity=14)
    arco = await _item(client, cid, "Arco lungo", damage_dice="1d8", weapon_type="ranged", properties=["ammunition"])
    spada = await _item(client, cid, "Spada", damage_dice="1d8", weapon_type="melee", properties=[])
    assert "feature:feat.2024_fs_archery" in (await _bonus(client, cid, arco))["notes"]
    assert "feature:feat.2024_fs_archery" not in (await _bonus(client, cid, spada))["notes"]


async def test_combattere_alla_cieca_come_talento_da_vista_cieca_a_dieci_piedi(client):
    cid = await _style(client, "blind_fighting")
    assert {"type": "blindsight", "range_ft": 10} in (await _full(client, cid))["computed"]["senses"]


async def test_duello_come_talento_vale_a_una_mano_senza_altre_armi(client):
    plain = await _char(client, "fighter", 4, **STATS)
    cid = await _style(client, "dueling")
    base = (await _bonus(client, plain["id"], await _item(client, plain["id"], "Spada", damage_dice="1d8", weapon_type="melee", properties=[], equip="main_hand")))["damage_bonus"]
    spada = await _item(client, cid, "Spada", damage_dice="1d8", weapon_type="melee", properties=[], equip="main_hand")
    assert (await _bonus(client, cid, spada))["damage_bonus"] == base + 2
    await _shield(client, cid)
    assert (await _bonus(client, cid, spada))["damage_bonus"] == base + 2  # lo scudo non conta come arma
    await _item(client, cid, "Pugnale", damage_dice="1d4", weapon_type="melee", properties=["light"], equip="off_hand")
    assert (await _bonus(client, cid, spada))["damage_bonus"] == base  # un'altra arma impugnata


async def test_armi_a_due_mani_come_talento_porta_a_tre_gli_uno_e_i_due(client, monkeypatch):
    cid = await _style(client, "great_weapon")
    wid = await _item(client, cid, "Spadone", damage_dice="2d6", weapon_type="melee", properties=["two-handed"])
    dice = iter((1, 2))
    monkeypatch.setattr("api.routers.items.random.randint", lambda a, b: next(dice))
    assert (await _bonus(client, cid, wid))["damage_rolls"] == [3, 3]


async def test_intercettazione_come_talento_riduce_di_1d10_piu_competenza_con_scudo_o_arma(client, monkeypatch):
    cid = await _style(client, "interception")
    monkeypatch.setattr("api.services.rules_states.random.randint", lambda a, b: 7)
    r = await _use(client, cid, "feat.2024_fs_interception")
    assert r.status_code == 409  # senza scudo né arma in mano
    await _item(client, cid, "Spada", damage_dice="1d8", weapon_type="melee", properties=[], equip="main_hand")
    r = await _use(client, cid, "feat.2024_fs_interception")
    assert r.status_code == 200, r.text
    assert r.json()["given"] == 7 + 2


async def test_protezione_come_talento_chiede_lo_scudo_ed_e_una_reazione(client):
    cid = await _style(client, "protection")
    assert (await _use(client, cid, "feat.2024_fs_protection")).status_code == 409  # senza scudo
    await _shield(client, cid)
    r = await _use(client, cid, "feat.2024_fs_protection")
    assert r.status_code == 200, r.text
    assert (await _turn(client, cid))["reaction_used"] is True


async def test_armi_da_lancio_come_talento_aggiunge_due_solo_al_lancio(client):
    cid = await _style(client, "thrown_weapon", strength=10)
    plain = await _char(client, "fighter", 4, **{**STATS, "strength": 10})
    got = []
    for who in (plain["id"], cid):
        axe = await _item(client, who, "Accetta", damage_dice="1d6", weapon_type="melee", properties=["thrown"])
        got.append(((await _bonus(client, who, axe, attack_mode="thrown"))["damage_bonus"], (await _bonus(client, who, axe))["damage_bonus"]))
    assert got[1][0] == got[0][0] + 2 and got[1][1] == got[0][1]  # solo il lancio

async def test_due_armi_come_talento_aggiunge_il_modificatore_al_danno_della_seconda(client):
    cid = await _style(client, "two_weapon", dexterity=16)
    plain = await _char(client, "fighter", 4, **{**STATS, "dexterity": 16})
    out = []
    for who in (plain["id"], cid):
        main = await _item(client, who, "Spada corta", damage_dice="1d6", weapon_type="melee", properties=["light", "finesse"], equip="main_hand")
        off = await _item(client, who, "Pugnale", damage_dice="1d4", weapon_type="melee", properties=["light", "finesse"], equip="off_hand")
        await _bonus(client, who, main)
        out.append((await _bonus(client, who, off, attack_mode="offhand"))["damage_bonus"])
    assert out[0] == 0 and out[1] == 3  # Destrezza 16: +3


# --- Doni epici (pagg. 210-211) --------------------------------------------------------------------------------------

async def test_dono_del_prodigio_trasforma_il_mancato_in_colpo_una_volta_fino_al_turno_dopo(client):
    ch = await _char(client, "fighter", 19, **STATS)
    cid = ch["id"]
    assert (await _take(client, cid, "2024_boon_combat_prowess", "strength")).status_code == 201
    wid = await _weapon(client, cid, "Mazza", damage_dice="1d6")
    for expected in (200, 409):
        hit = await client.post(f"/characters/{cid}/items/{wid}/attack", json={"die": 2, "defer_damage": True, "confirm_extra_attack": True})
        assert hit.status_code == 200, hit.text
        r = await client.post(f"/characters/{cid}/last-roll/options", json={"options": ["feat.2024_boon_combat_prowess"]})
        assert r.status_code == expected, r.text
        if expected == 200:
            assert r.json()["attack"]["forced_hit"] is True and r.json()["attack"]["damage_total"] > 0
    await client.post(f"/characters/{cid}/turn/new")
    assert "feat.2024_boon_combat_prowess" in await _roll_keys(client, cid, "attack")

