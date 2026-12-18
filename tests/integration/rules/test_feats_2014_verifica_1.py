"""Talenti 2014: verifica sulle carte (PHB 2014 pagg. 165-170), lotto 2014:feats/1."""
from __future__ import annotations

import pytest

from api.routers import items as items_router
from tests.integration.rules.test_2014_barbarian import _armor, _weapon
from tests.integration.rules.test_2014_bard import _full, _roll_keys, _use
from tests.integration.rules.test_2014_fighter_battle_master import _damage, _hit
from tests.integration.rules.test_feats_2014_choices import _row
from tests.integration.rules.test_feats_2014_selection import _char14, _score
from tests.integration.rules.test_feats_take_complete import _complete, _feat_rows, _spell, _take


async def test_abile_chiede_tre_scelte_senza_doppioni(client):
    ch = await _char14(client, "fighter")
    cid = ch["id"]
    row = await _row(client, cid, "skilled")
    assert (await _complete(client, cid, row["id"], {"picks": ["arcana", "history"]})).status_code == 422
    assert (await _complete(client, cid, row["id"], {"picks": ["arcana", "arcana", "history"]})).status_code == 422
    r = await _complete(client, cid, row["id"], {"picks": ["arcana", "tool:thieves_tools", "tool:disguise_kit"]})
    assert r.status_code == 200, r.text
    assert r.json()["skills"]["arcana"]
    assert len(_feat_rows(r.json(), "skilled")) == 1 and _feat_rows(r.json(), "skilled")[0]["feat_status"] == "active"


async def test_adepto_marziale_cd_con_forza_o_destrezza(client):
    ch = await _char14(client, "fighter", strength=10, dexterity=16)
    cid = ch["id"]
    row = await _row(client, cid, "martial_adept")
    r = await _complete(client, cid, row["id"], {"maneuvers": ["trip", "parry"]})
    assert r.status_code == 200, r.text
    used = await _use(client, cid, "feat.martial_adept")
    assert used.status_code == 200, used.text
    assert f"CD dei TS {8 + r.json()['proficiency_bonus'] + 3}" in used.text  # il migliore fra Forza (0) e Destrezza (+3)


async def test_aggressore_selvaggio_una_volta_per_turno_e_tiene_il_migliore(client, monkeypatch):
    ch = await _char14(client, "fighter", strength=10)
    cid = ch["id"]
    assert (await _take(client, cid, "savage_attacker")).status_code == 201
    sword = await _weapon(client, cid, "Spada", damage_dice="1d8", properties=[])
    seq = iter([([2], 0), ([7], 0), ([3], 0)])
    monkeypatch.setattr(items_router, "roll_dice", lambda notation: next(seq))
    r = await client.post(f"/characters/{cid}/items/{sword}/attack", json={"die": 15, "confirm_extra_attack": True})
    assert r.status_code == 200, r.text
    assert r.json()["damage_total"] == 7  # strength 10: modificatore 0; vale il migliore dei due tiri (2, 7)
    r2 = await client.post(f"/characters/{cid}/items/{sword}/attack", json={"die": 15, "confirm_extra_attack": True})
    assert r2.status_code == 200, r2.text
    assert next(seq, None) is None  # secondo attacco: un solo tiro (il terzo), nessun quarto


async def test_attore_vantaggio_su_inganno_e_intrattenere(client):
    ch = await _char14(client, "fighter")
    r = await _take(client, ch["id"], "actor", "charisma")
    assert r.status_code == 201, r.text
    assert _score(r.json(), "charisma") == 14
    for skill, atteso in (("deception", True), ("performance", True), ("persuasion", False)):
        assert ("feat.actor" in await _roll_keys(client, ch["id"], "skill", skill=skill)) is atteso


async def test_carica_somma_cinque_al_danno_solo_in_mischia(client):
    ch = await _char14(client, "fighter", strength=10)
    cid = ch["id"]
    assert (await _take(client, cid, "charger")).status_code == 201
    sword = await _weapon(client, cid, "Spada", damage_dice="0d8+3")
    hit = await _hit(client, cid, sword)
    plain = await _damage(client, cid, hit)
    assert plain.status_code == 200, plain.text
    hit2 = await _hit(client, cid, sword)
    boosted = await _damage(client, cid, hit2, "feat.charger")
    assert boosted.status_code == 200, boosted.text
    assert boosted.json()["damage_total"] == plain.json()["damage_total"] + 5


@pytest.mark.parametrize(("lista", "caratteristica"), [("wizard", "intelligence"), ("sorcerer", "charisma"), ("warlock", "charisma")])
async def test_cecchino_magico_caratteristica_della_lista(client, lista, caratteristica):
    ch = await _char14(client, "wizard")
    row = await _row(client, ch["id"], "spell_sniper")
    cantrip = {"wizard": ("Dardo di fuoco", "fire-bolt"), "sorcerer": ("Dardo di fuoco", "fire-bolt"),
               "warlock": ("Esplosione occulta", "eldritch-blast")}[lista]
    r = await _complete(client, ch["id"], row["id"], {"list": lista}, [_spell(cantrip[0], 0, cantrip[1])])
    assert r.status_code == 200, r.text
    assert _feat_rows(r.json(), "spell_sniper")[0]["options"]["ability"] == caratteristica


async def test_corazze_medie_danno_medie_e_scudi(client):
    ch = await _char14(client, "fighter")
    r = await _take(client, ch["id"], "moderately_armored", "strength")
    assert r.status_code == 201, r.text
    prof = r.json()["general_proficiencies"]["armor"]
    assert any("medi" in a.lower() for a in prof) and any("scud" in a.lower() for a in prof)


@pytest.mark.parametrize(("des", "bonus"), [(14, 0), (16, 1)])
async def test_maestro_armature_medie_piu_uno_solo_con_destrezza_16(client, des, bonus):
    plain = await _char14(client, "fighter", dexterity=des)
    feat = await _char14(client, "fighter", dexterity=des)
    assert (await _take(client, feat["id"], "medium_armor_master")).status_code == 201
    for cid in (plain["id"], feat["id"]):
        await _armor(client, cid, "medium", 14)
    assert (await _full(client, feat["id"]))["ac"] == (await _full(client, plain["id"]))["ac"] + bonus


async def test_mente_acuta_piu_uno_intelligenza_massimo_venti(client):
    ch = await _char14(client, "fighter", intelligence=13)
    r = await _take(client, ch["id"], "keen_mind", "intelligence")
    assert r.status_code == 201, r.text
    assert _score(r.json(), "intelligence") == 14
    top = await _char14(client, "fighter", intelligence=20)
    r = await _take(client, top["id"], "keen_mind", "intelligence")
    assert r.status_code == 201 and _score(r.json(), "intelligence") == 20


async def test_iniziato_alla_magia_un_uso_per_riposo_lungo(client):
    ch = await _char14(client, "fighter")
    row = await _row(client, ch["id"], "magic_initiate")
    spells = [_spell("Luce", 0, "light"), _spell("Mano magica", 0, "mage-hand"), _spell("Sonno", 1, "sleep")]
    r = await _complete(client, ch["id"], row["id"], {"list": "wizard"}, spells)
    assert r.status_code == 200, r.text
    mi = _feat_rows(r.json(), "magic_initiate")[0]
    assert (mi["max_uses"], mi["restoration_type"]) == (1, "long_rest")
