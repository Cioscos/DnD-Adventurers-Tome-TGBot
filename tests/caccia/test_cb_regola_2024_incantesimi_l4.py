"""Controlli della zona regola:2024/incantesimi-L4 (Aura di Purezza, Vite Aggrappante, Tempesta di Ghiaccio, Sfera Vetriolica)."""
import pytest

from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _SRD24, _danno, _impara, _lancia, _pg, _scheda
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


@pytest.mark.caccia(id="CB-5146", fonte="2024 · Incantesimi · Insetto Gigante (centopiedi, ragno o vespa: CA 11 + livello, PF 30 + 10 per livello oltre il 4°, attacchi pari a metà livello; Puntura Velenosa 1d6 + 3 + livello perforanti + 1d4 veleno, Dardo di Ragnatela del ragno 1d10 + 3 + livello contundenti; concentrazione 10 minuti) · pag. 279; D-064",
                    zona="regola:2024/incantesimi-G-L", voce="regola",
                    copre=["carta:2024/spells.md#Insetto gigante", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "GET /characters/{char_id}/companions", "PATCH /characters/{char_id}/concentration"])
@pytest.mark.parametrize("forma, slot, atteso", [
    ("spider", 4, (15, 30, 2, [("Puntura Velenosa", 7, "1d6+7", "piercing"), ("Dardo di Ragnatela", 7, "1d10+7", "bludgeoning")])),
    ("wasp", 5, (16, 40, 2, [("Puntura Velenosa", 7, "1d6+8", "piercing")])),
])
async def test_insetto_gigante_crea_l_insetto_della_forma_dallo_slot_e_finisce_con_la_concentrazione(client, forma, slot, atteso):
    cid = await _pg(client, "druid", 9)
    r = await client.patch(f"/characters/{cid}/ability_scores/wisdom", json={"value": 16})  # +3 e competenza +4: attacco con incantesimi +7
    assert r.status_code == 200, r.text
    sid = await _impara(client, cid, "giant-insect")
    await _lancia(client, cid, sid, slot, choices={"form": forma})
    insetti = [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"]
    assert len(insetti) == 1, insetti
    azioni = insetti[0]["statblock"]["actions"]
    assert (insetti[0]["armor_class"], insetti[0]["max_hp"], insetti[0]["statblock"]["multiattack"],
            [(a["name"], a["attack_bonus"], a["damage_dice"], a["damage_type"]) for a in azioni]) == atteso
    assert "1d4" in azioni[0]["desc"]  # il veleno della Puntura lo aggiunge il GM
    assert (await client.patch(f"/characters/{cid}/concentration", json={"spell_id": None})).status_code == 200
    assert [c for c in (await client.get(f"/characters/{cid}/companions")).json() if c["kind"] == "summon"] == []


async def _metamorfosi(client, livello) -> tuple[int, int]:
    cid = await _pg(client, "druid", livello)
    return cid, await _impara(client, cid, "polymorph")


def _polimorfo(scheda) -> list[dict]:
    return [s for s in scheda["active_states"] or [] if s["key"] == "spell:polymorph"]


@pytest.mark.caccia(id="CB-5148", fonte="2024 · Incantesimi · Metamorfosi (Bestia con GS non oltre quello del bersaglio o il suo livello; PF temporanei pari ai PF della Bestia, che svaniscono a fine incantesimo; termina se li esaurisce) · pag. 306; D-065",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Metamorfosi", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "PATCH /characters/{char_id}/hp", "PATCH /characters/{char_id}/concentration"])
async def test_metamorfosi_2024_da_i_pf_della_bestia_scelta_e_finisce_quando_sono_esauriti(client):
    cid, sid = await _metamorfosi(client, 7)
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 4, "targets": [cid], "choices": {"beast": "tyrannosaurus-rex"}})
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "invalid_choice")  # GS 8 oltre il 7° livello
    await _lancia(client, cid, sid, 4, targets=[cid], choices={"beast": "brown-bear"})
    scheda = await _scheda(client, cid)
    assert (scheda["temp_hp"], len(_polimorfo(scheda)), scheda["concentrating_spell_id"]) == (22, 1, sid)  # Orso Bruno: 22 PF
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 22})).status_code == 200
    scheda = await _scheda(client, cid)
    assert (scheda["temp_hp"], _polimorfo(scheda), scheda["concentrating_spell_id"]) == (0, [], None)


@pytest.mark.caccia(id="CB-5150", fonte="2024 · Incantesimi · Metamorfosi · pag. 306; D-065", zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Metamorfosi", "PATCH /characters/{char_id}/concentration"])
async def test_metamorfosi_2024_i_pf_temporanei_rimasti_svaniscono_a_fine_incantesimo(client):
    cid, sid = await _metamorfosi(client, 9)
    await _lancia(client, cid, sid, 4, targets=[cid], choices={"beast": "giant-ape"})  # GS 7, 168 PF
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 18})).status_code == 200
    assert (await _scheda(client, cid))["temp_hp"] == 150
    assert (await client.patch(f"/characters/{cid}/concentration", json={"spell_id": None})).status_code == 200
    scheda = await _scheda(client, cid)
    assert (scheda["temp_hp"], _polimorfo(scheda)) == (0, [])
