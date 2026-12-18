"""Controlli della zona regola:2024/general (parte 2: danni, PF temporanei, condizioni, CA, lancio)."""
import pytest

from tests.caccia.test_cb_regola_2024_generali_c import _pg, _scheda
from tests.integration.rules.test_2024_sorcerer_subclasses import _make


async def _hp(client, cid, op, value):
    r = await client.patch(f"/characters/{cid}/hp", json={"op": op, "value": value})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.caccia(id="CB-4927", fonte="2024 · Punti Ferita Temporanei · pag. 29 (durano fino al Riposo Lungo; la guarigione non li ripristina; si hanno a PF pieni)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Punti Ferita Temporanei / Temporary Hit Points (pag. 29)", "PATCH /characters/{char_id}/hp",
                           "POST /characters/{char_id}/rest"])
async def test_i_pf_temporanei_non_si_curano_stanno_a_pf_pieni_e_finiscono_col_riposo_lungo(client):
    cid = await _pg(client, "fighter", 3)
    await _hp(client, cid, "set_max", 30)
    await _hp(client, cid, "set_current", 30)
    assert (await _hp(client, cid, "set_temp", 8))["temp_hp"] == 8  # a PF pieni
    scheda = await _hp(client, cid, "damage", 10)  # prima i temporanei, l'eccesso ai PF
    assert (scheda["temp_hp"], scheda["current_hit_points"]) == (0, 28)
    await _hp(client, cid, "set_temp", 5)
    scheda = await _hp(client, cid, "heal", 2)  # la guarigione non li ripristina né li tocca
    assert (scheda["temp_hp"], scheda["current_hit_points"]) == (5, 30)
    r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "short"})
    assert r.status_code == 200, r.text
    assert (await _scheda(client, cid))["temp_hp"] == 5  # il riposo breve non li toglie
    r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})
    assert r.status_code == 200, r.text
    assert (await _scheda(client, cid))["temp_hp"] == 0


@pytest.mark.caccia(id="CB-4928", fonte="2024 · Immunità · pag. 28 (a una condizione: non se ne è influenzati); Aura di Coraggio · Paladino 10, pag. 111",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Immunità / Immunity (pag. 28; glossario pag. 369)", "PATCH /characters/{char_id}/conditions"])
async def test_chi_e_immune_a_una_condizione_non_la_riceve(client):
    cid = await _pg(client, "paladin", 10)
    await client.patch(f"/characters/{cid}/hp", json={"op": "set_max", "value": 40})
    await client.patch(f"/characters/{cid}/hp", json={"op": "set_current", "value": 40})
    r = await client.patch(f"/characters/{cid}/conditions", json={"conditions": {"frightened": True, "poisoned": True}})
    assert r.status_code == 200, r.text
    condizioni = (await _scheda(client, cid))["conditions"]
    assert not condizioni.get("frightened") and condizioni.get("poisoned")


@pytest.mark.caccia(id="CB-4929", fonte="2024 · Classe Armatura · pag. 44 (più modi di calcolare la CA: se ne usa uno solo)", zona="regola:2024/generali",
                    voce="interazione", copre=["carta:2024/general.md#Classe Armatura (pag. 44)", "POST /characters/{char_id}/classes"])
async def test_con_due_formule_di_ca_senza_armatura_ne_vale_una_sola(client):
    cid = await _make(client, "draconic", 3, constitution=10, dexterity=14, charisma=12)
    assert (await client.post(f"/characters/{cid}/classes", json={"class_name": "monk", "level": 3})).status_code == 201
    r = await client.patch(f"/characters/{cid}/ability_scores/wisdom", json={"value": 18})
    assert r.status_code == 200, r.text
    scheda = await _scheda(client, cid)
    assert scheda["ac_breakdown"]["base"] == 10 + 2 + 4 and scheda["unarmored_formula"] == ["dexterity", "wisdom"]  # la migliore, non la somma


@pytest.mark.caccia(id="CB-4930", fonte="2024 · Usare uno slot di livello superiore · pag. 236 (l'incantesimo assume il livello dello slot); Colpi Critici · pag. 28",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Usare uno slot di livello superiore / Using a Higher-Level Spell Slot (pag. 236)",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
async def test_con_uno_slot_piu_alto_l_incantesimo_assume_il_livello_dello_slot(client):
    cid = await _pg(client, "wizard", 5)
    r = await client.post(f"/characters/{cid}/spells", json={"name": "Prova", "level": 1, "damage_dice": "2d6", "damage_type": "fire",
                                                              "higher_levels_dice": "1d6"})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_damage", json={"casting_level": 3})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["casting_level"] == 3 and len(j["main_rolls"]) == 4, j  # 2d6 + 1d6 per ogni livello oltre il 1°
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_damage", json={"casting_level": 3, "is_critical": True})
    assert len(r.json()["main_rolls"]) == 8
