"""Controlli della zona regola:2024/incantesimi-L4 (Aura di Purezza, Vite Aggrappante, Tempesta di Ghiaccio, Sfera Vetriolica)."""
import pytest

from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _SRD24, _danno, _impara, _lancia, _pg
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID, as_user
from tests.integration.rules.test_2014_bard import _roll_keys
from tests.integration.rules.test_spell_effects_defenses import _cast, _hit, _sheet, _table


@pytest.mark.caccia(id="CB-5089", fonte="2024 · Incantesimi · Aura di Purezza (Emanazione 30 ft: Resistenza al veleno e Vantaggio ai TS contro Accecato, Affascinato, Assordato, Spaventato, Paralizzato, Avvelenato, Stordito) · pag. 244",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Aura di Purezza", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "GET /characters/{char_id}/roll-options", "PATCH /characters/{char_id}/hp"])
async def test_aura_di_purezza_2024_da_resistenza_al_veleno_e_vantaggio_confermato_ai_ts_a_chi_siede(client, test_session_factory):
    hero, caster, spell = await _table(client, test_session_factory, "Aura of Purity", "aura-of-purity", 4,
                                       hero_edition="2024", caster_edition="2024")
    as_user(PLAYER_ID)
    assert "spell:aura_of_purity:save" not in await _roll_keys(client, hero, "save")
    assert await _hit(client, hero, 10, "poison") == 10
    await _cast(client, caster, spell, [hero], level=4)
    assert "poison" in (await _sheet(client, hero))["computed"]["resistances"]
    assert await _hit(client, hero, 10, "poison") == 5
    assert await _hit(client, hero, 10, "fire") == 10
    as_user(PLAYER_ID)
    assert "spell:aura_of_purity:save" in await _roll_keys(client, hero, "save")
    assert "spell:aura_of_purity:save" not in await _roll_keys(client, hero, "skill")  # solo i TS
    as_user(GM_ID)
    await client.patch(f"/characters/{caster}/concentration", json={"spell_id": None})
    assert await _hit(client, hero, 10, "poison") == 10  # finisce con la concentrazione


@pytest.mark.caccia(id="CB-5090", fonte="2024 · Incantesimi · Vite Aggrappante (attacco in mischia con incantesimo, 4d8 contundenti; lo slot più alto afferra una creatura in più, non aggiunge dadi) · pag. 280",
                    zona="regola:2024/incantesimi-S-Z", voce="regola",
                    copre=["carta:2024/spells.md#Vite aggrappante", "POST /characters/{char_id}/spells",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [4, 5])
async def test_vite_aggrappante_2024_tira_4d8_contundenti_con_attacco_a_ogni_slot(client, slot):
    cid = await _pg(client, "druid", 9)
    sid = await _impara(client, cid, "grasping-vine")
    riga = next(s for s in (await _lancia(client, cid, sid, slot))["spells"] if s["id"] == sid)
    assert (riga["attack_save"], riga["is_concentration"]) == ("ATK", True)
    corpo = await _danno(client, cid, sid, slot)
    assert (corpo["scaled_dice"], corpo["damage_type"]) == ("4d8", "bludgeoning")


@pytest.mark.caccia(id="CB-5091", fonte="2024 · Incantesimi · Tempesta di Ghiaccio (TS Destrezza, 2d10 contundenti + 4d6 freddo, metà se superato, +1d10 contundenti per livello oltre il 4°) · pag. 287",
                    zona="regola:2024/incantesimi-S-Z", voce="limiti",
                    copre=["carta:2024/spells.md#Tempesta di ghiaccio", "POST /characters/{char_id}/spells",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(4, "2d10"), (5, "3d10")])
async def test_tempesta_di_ghiaccio_2024_dal_catalogo_scala_solo_i_d10_e_dimezza_col_ts(client, slot, dadi_attesi):
    cid = await _pg(client, "druid", 9)
    sid = await _impara(client, cid, "ice-storm")
    riga = next(s for s in (await _lancia(client, cid, sid, slot))["spells"] if s["id"] == sid)
    assert riga["attack_save"] == "SAVE"
    corpo = await _danno(client, cid, sid, slot)
    assert (corpo["scaled_dice"], corpo["damage_type"], corpo["save_halves"]) == (dadi_attesi, "bludgeoning", True)
    assert (len(corpo["extra_rolls"]), corpo["extra_kind"], corpo["extra_damage_type"]) == (4, "d6", "cold")  # il freddo non scala


@pytest.mark.caccia(id="CB-5092", fonte="2024 · Incantesimi · Sfera Vetriolica (TS Destrezza, 10d4 acido, metà se superato; +2d4 iniziali per livello oltre il 4°; i 5d4 a fine turno seguente restano testo) · pag. 337-338",
                    zona="regola:2024/incantesimi-S-Z", voce="limiti",
                    copre=["carta:2024/spells.md#Sfera Vetriolica", "POST /characters/{char_id}/spells",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(4, "10d4"), (5, "12d4")])
async def test_sfera_vetriolica_2024_tira_10d4_acido_piu_2d4_per_slot_con_ts_per_meta(client, slot, dadi_attesi):
    cid = await _pg(client, "sorcerer", 9)
    sid = await _impara(client, cid, "vitriolic-sphere")
    riga = next(s for s in (await _lancia(client, cid, sid, slot))["spells"] if s["id"] == sid)
    assert riga["attack_save"] == "SAVE"
    # il danno ritardato è nella descrizione che la webapp copia dal catalogo (spellToForm), in entrambe le lingue
    assert all("5d4" in _SRD24["vitriolic-sphere"]["desc"][lang] for lang in ("it", "en"))
    corpo = await _danno(client, cid, sid, slot)
    assert (corpo["scaled_dice"], corpo["damage_type"], corpo["save_halves"]) == (dadi_attesi, "acid", True)
    assert not corpo.get("extra_rolls")  # i 5d4 dopo non si sommano al tiro iniziale
