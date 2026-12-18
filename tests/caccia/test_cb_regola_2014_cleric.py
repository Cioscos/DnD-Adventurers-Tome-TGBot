"""Controlli della zona regola:2014/cleric."""
import pytest

DOMINI = {
    "knowledge": "Dominio della Conoscenza", "war": "Dominio della Guerra", "trickery": "Dominio dell'Inganno",
    "light": "Dominio della Luce", "nature": "Dominio della Natura", "tempest": "Dominio della Tempesta",
    "life": "Dominio della Vita",
}
RISERVA = "cleric.channel_divinity"


async def _chierico(client, livello, dominio=None, **punteggi) -> int:
    r = await client.post("/characters", json={"name": "Chierico", "rules_edition": "2014", "initial_class": {
        "class_name": "cleric", "level": livello, "subclass": DOMINI.get(dominio)}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    for caratteristica, valore in punteggi.items():
        r = await client.patch(f"/characters/{cid}/ability_scores/{caratteristica}", json={"value": valore})
        assert r.status_code == 200, r.text
    return cid


async def _classe(client, cid, nome, livello, dado, sottoclasse=None) -> None:
    r = await client.post(f"/characters/{cid}/classes", json={
        "class_name": nome, "level": livello, "hit_die": dado, "subclass": sottoclasse})
    assert r.status_code == 201, r.text


async def _scheda(client, cid) -> dict:
    return (await client.get(f"/characters/{cid}")).json()


async def _riga(client, cid, chiave) -> dict | None:
    return next((a for a in (await _scheda(client, cid))["abilities"] if a["feature_key"] == chiave), None)


async def _usa(client, cid, chiave, **parametri):
    return await client.post(f"/characters/{cid}/features/{chiave}/use", json={"params": parametri})


async def _arma(client, cid) -> int:
    meta = {"damage_dice": "1d6", "damage_type": "bludgeoning", "weapon_type": "melee", "properties": []}
    r = await client.post(f"/characters/{cid}/items", json={"name": "Mazza", "item_type": "weapon", "item_metadata": meta})
    assert r.status_code == 201, r.text
    wid = max(i["id"] for i in r.json()["items"] if i["name"] == "Mazza")
    r = await client.patch(f"/characters/{cid}/items/{wid}", json={"is_equipped": True, "equipment_slot": "main_hand"})
    assert r.status_code == 200, r.text
    return wid


# ---------------------------------------------------------------------------
# Difformità
# ---------------------------------------------------------------------------

@pytest.mark.caccia(id="CB-1661", fonte="2014 · Chierico · Avatar della Battaglia · pag. 61", zona="regola:2014/cleric",
                    voce="interazione",
                    copre=["carta:2014/classes/cleric.md#Avatar della Battaglia / Avatar of Battle (Guerra 17, pag. 61)",
                           "PATCH /characters/{char_id}/hp"])
async def test_avatar_della_battaglia_non_si_somma_a_una_resistenza_gia_presente(client):
    cid = await _chierico(client, 17, "war")
    r = await client.patch(f"/characters/{cid}", json={"damage_modifiers": {"resistances": ["slashing"]}})
    assert r.status_code == 200, r.text
    prima = (await _scheda(client, cid))["current_hit_points"]
    r = await client.patch(f"/characters/{cid}/hp", json={
        "op": "damage", "value": 20, "damage_type": "slashing", "options": ["cleric.avatar_of_battle"]})
    assert r.status_code == 200, r.text
    # resistenza: il danno si dimezza una volta sola, anche con due fonti
    assert (await _scheda(client, cid))["current_hit_points"] == prima - 10


@pytest.mark.caccia(id="CB-1662", fonte="2014 · Chierico · Mitigare Elementi · pag. 62", zona="regola:2014/cleric",
                    voce="interazione",
                    copre=["carta:2014/classes/cleric.md#Mitigare Elementi / Dampen Elements (Natura 6, pag. 62)",
                           "PATCH /characters/{char_id}/hp"])
async def test_mitigare_elementi_non_si_somma_a_una_resistenza_gia_presente(client):
    cid = await _chierico(client, 6, "nature")
    r = await client.patch(f"/characters/{cid}", json={"damage_modifiers": {"resistances": ["fire"]}})
    assert r.status_code == 200, r.text
    prima = (await _scheda(client, cid))["current_hit_points"]
    r = await client.patch(f"/characters/{cid}/hp", json={
        "op": "damage", "value": 20, "damage_type": "fire", "options": ["cleric.dampen_elements"]})
    assert r.status_code == 200, r.text
    assert (await _scheda(client, cid))["current_hit_points"] == prima - 10


@pytest.mark.caccia(id="CB-1663", fonte="2014 · Chierico · Incanalare Divinità: Conoscenze Secolari · pag. 60",
                    zona="regola:2014/cleric", voce="interazione",
                    copre=["carta:2014/classes/cleric.md#Incanalare Divinità: Conoscenze Secolari / Channel Divinity: Knowledge of the Ages (Conoscenza 2, pag. 60)",
                           "POST /characters/{char_id}/features/{feature_key}/use",
                           "POST /characters/{char_id}/skills/{skill_name}/roll"])
async def test_conoscenze_secolari_sostituisce_il_factotum_invece_di_sommarsi(client):
    r = await client.post("/characters", json={"name": "Bardo", "rules_edition": "2014",
                                               "initial_class": {"class_name": "bard", "level": 2}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    await _classe(client, cid, "cleric", 2, 8, "Dominio della Conoscenza")  # livello 4: competenza +2, Destrezza 10
    tiro = await client.post(f"/characters/{cid}/skills/stealth/roll", json={"die": 10})
    assert tiro.json()["total"] == 11  # Factotum: metà competenza senza competenza
    assert (await _usa(client, cid, "cleric.knowledge_of_the_ages", skill="stealth")).status_code == 200
    tiro = await client.post(f"/characters/{cid}/skills/stealth/roll", json={"die": 10})
    assert tiro.json()["total"] == 12  # ora competente: +2, il Factotum non vale più


@pytest.mark.caccia(id="CB-1664", fonte="2014 · Chierico · Colpo Divino (Vita, Inganno, Tempesta, Natura) · pag. 61-63",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Colpo Divino / Divine Strike (Vita 8, pag. 63)",
                           "carta:2014/classes/cleric.md#Colpo Divino / Divine Strike (Inganno 8, pag. 61)",
                           "carta:2014/classes/cleric.md#Colpo Divino / Divine Strike (Tempesta 8, pag. 63)",
                           "carta:2014/classes/cleric.md#Colpo Divino / Divine Strike (Natura 8, pag. 62)",
                           "POST /characters/{char_id}/attack/{attack_id}/damage"])
@pytest.mark.parametrize("dominio, opzione, tipo", [
    ("life", "cleric.divine_strike_life", "radiant"),
    ("trickery", "cleric.divine_strike_trickery", "poison"),
    ("tempest", "cleric.divine_strike_tempest", "thunder"),
    ("nature", "cleric.divine_strike_nature_cold", "cold"),
])
async def test_i_dadi_del_colpo_divino_hanno_il_tipo_del_dominio(client, dominio, opzione, tipo):
    cid = await _chierico(client, 8, dominio, strength=14)
    wid = await _arma(client, cid)
    attacco = (await client.post(f"/characters/{cid}/items/{wid}/attack", json={"die": 15, "defer_damage": True})).json()
    r = await client.post(f"/characters/{cid}/attack/{attacco['attack_id']}/damage", json={"options": [opzione]})
    assert r.status_code == 200, r.text
    esito = r.json()["option_result"]
    assert len(esito["extra_rolls"]) == 1
    assert esito["extra_types"] == [tipo]  # non contundente come la mazza


@pytest.mark.caccia(id="CB-1665", fonte="2014 · Chierico · Incanalare Divinità · pag. 59", zona="regola:2014/cleric",
                    voce="regola",
                    copre=["carta:2014/classes/cleric.md#Incanalare Divinità / Channel Divinity (Chierico 2, pag. 59)",
                           "carta:2014/classes/cleric.md#Incanalare Divinità: Scacciare Non Morti / Channel Divinity: Turn Undead (Chierico 2, pag. 59)",
                           "POST /characters/{char_id}/features/{feature_key}/use"])
async def test_la_cd_di_incanalare_divinita_e_quella_degli_incantesimi_del_chierico(client):
    cid = await _chierico(client, 2, wisdom=16)  # 8 + 2 + 3 = 13
    r = await client.post(f"/characters/{cid}/items", json={"name": "Amuleto", "item_type": "accessory",
                                                            "item_metadata": {"bonuses": [{"target": "spell_dc", "value": 1}]}})
    assert r.status_code == 201, r.text
    iid = next(i["id"] for i in r.json()["items"] if i["name"] == "Amuleto")
    r = await client.patch(f"/characters/{cid}/items/{iid}", json={"is_equipped": True, "equipment_slot": "neck"})
    assert r.status_code == 200, r.text
    (cd_incantesimi,) = [c["save_dc"] for c in (await _scheda(client, cid))["spellcasting"]["casters"]]
    assert cd_incantesimi == 14
    r = await _usa(client, cid, "cleric.turn_undead")
    assert r.status_code == 200, r.text
    assert r.json()["state"]["data"]["dc"] == cd_incantesimi


@pytest.mark.caccia(id="CB-1671", fonte="2014 · Chierico · Guaritore Benedetto · pag. 63", zona="regola:2014/cleric",
                    voce="regola",
                    copre=["carta:2014/classes/cleric.md#Guaritore Benedetto / Blessed Healer (Vita 6, pag. 63)",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_healing"])
async def test_guaritore_benedetto_non_vale_se_l_unico_bersaglio_e_il_chierico(client, dadi):
    cid = await _chierico(client, 6, "life")  # Saggezza 10
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 20})).status_code == 200
    prima = (await _scheda(client, cid))["current_hit_points"]
    cura = next(s["id"] for s in (await client.get(f"/characters/{cid}/spells")).json() if s["srd_index"] == "cure-wounds")
    dadi(3)
    r = await client.post(f"/characters/{cid}/spells/{cura}/roll_healing", json={
        "casting_level": 1, "apply_to_self": True, "options": ["cleric.blessed_healer"]})
    # Cura ferite ha un solo bersaglio e qui è il chierico: niente PF in più per sé
    assert r.status_code != 200 or r.json()["self_healed"] == 0
    assert (await _scheda(client, cid))["current_hit_points"] in (prima, prima + 3 + 3)


# ---------------------------------------------------------------------------
# Regole che restano giuste
# ---------------------------------------------------------------------------

@pytest.mark.caccia(id="CB-1666", fonte="2014 · Chierico · Incanalare Divinità · pag. 59", zona="regola:2014/cleric",
                    voce="limiti",
                    copre=["carta:2014/classes/cleric.md#Incanalare Divinità / Channel Divinity (Chierico 2, pag. 59)",
                           "GET /characters/{char_id}"])
@pytest.mark.parametrize("livello, usi", [(1, None), (2, 1), (5, 1), (6, 2), (17, 2), (18, 3), (20, 3)])
async def test_usi_di_incanalare_divinita_per_livello(client, livello, usi):
    riga = await _riga(client, await _chierico(client, livello), RISERVA)
    if usi is None:
        assert riga is None
    else:
        assert (riga["max_uses"], riga["restoration_type"]) == (usi, "short_rest")


@pytest.mark.caccia(id="CB-1672", fonte="2014 · Chierico · Lampo di Interdizione · pag. 62", zona="regola:2014/cleric",
                    voce="regola",
                    copre=["carta:2014/classes/cleric.md#Lampo di Interdizione / Warding Flare (Luce 1, pag. 62)",
                           "POST /characters/{char_id}/rest"])
async def test_lampo_di_interdizione_torna_solo_col_riposo_lungo(client):
    cid = await _chierico(client, 1, "light", wisdom=14)  # Saggezza +2: due usi
    assert (await _riga(client, cid, "cleric.warding_flare"))["max_uses"] == 2
    assert (await _usa(client, cid, "cleric.warding_flare")).status_code == 200
    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "short"})).status_code == 200
    assert (await _riga(client, cid, "cleric.warding_flare"))["uses"] == 1
    r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})
    assert r.status_code == 200, r.text
    assert (await _riga(client, cid, "cleric.warding_flare"))["uses"] == 2


@pytest.mark.caccia(id="CB-1673", fonte="2014 · Chierico · Incanalare Divinità · pag. 59 / 2024 · Chierico · Incanalare Divinità · pag. 70",
                    zona="regola:2014/cleric", voce="edizioni",
                    copre=["carta:2014/classes/cleric.md#Incanalare Divinità / Channel Divinity (Chierico 2, pag. 59)",
                           "carta:2024/classes/cleric.md#Incanalare Divinità / Channel Divinity (Chierico 2, pag. 70)",
                           "POST /characters/{char_id}/rest"])
@pytest.mark.parametrize("edizione, usi, dopo_breve", [("2014", 2, 2), ("2024", 3, 1)])
async def test_incanalare_divinita_al_sesto_livello_per_edizione(client, edizione, usi, dopo_breve):
    r = await client.post("/characters", json={"name": "Chierico", "rules_edition": edizione,
                                               "initial_class": {"class_name": "cleric", "level": 6}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert (await _riga(client, cid, RISERVA))["max_uses"] == usi
    for _ in range(usi):
        assert (await _usa(client, cid, "cleric.turn_undead")).status_code == 200
        await client.post(f"/characters/{cid}/turn/new")
    assert (await _riga(client, cid, RISERVA))["uses"] == 0
    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "short"})).status_code == 200
    assert (await _riga(client, cid, RISERVA))["uses"] == dopo_breve


@pytest.mark.caccia(id="CB-1674", fonte="2014 · Chierico · Mitigare Elementi · pag. 62", zona="regola:2014/cleric",
                    voce="annullamento",
                    copre=["carta:2014/classes/cleric.md#Mitigare Elementi / Dampen Elements (Natura 6, pag. 62)",
                           "POST /characters/{char_id}/hp/undo"])
async def test_annullare_il_danno_rende_la_reazione_di_mitigare_elementi(client):
    cid = await _chierico(client, 6, "nature")
    prima = (await _scheda(client, cid))["current_hit_points"]
    r = await client.patch(f"/characters/{cid}/hp", json={
        "op": "damage", "value": 9, "damage_type": "fire", "options": ["cleric.dampen_elements"]})
    assert r.status_code == 200, r.text
    assert r.json()["current_hit_points"] == prima - 4
    annullo = await client.post(f"/characters/{cid}/hp/undo", json={"op_id": r.json()["hp_undo_id"]})
    assert annullo.status_code == 200, annullo.text
    assert annullo.json()["current_hit_points"] == prima
    turno = (await client.get(f"/characters/{cid}/turn-state")).json()["turn"]
    assert turno["reaction_used"] is False


@pytest.mark.caccia(id="CB-1667", fonte="2014 · Chierico · Tabella di classe (slot incantesimo) · pag. 57", zona="regola:2014/cleric",
                    voce="limiti",
                    copre=["carta:2014/classes/cleric.md#Incantesimi / Spellcasting (Chierico 1, pag. 58)",
                           "GET /characters/{char_id}"])
@pytest.mark.parametrize("livello, slot", [
    (1, {1: 2}),
    (17, {1: 4, 2: 3, 3: 3, 4: 3, 5: 2, 6: 1, 7: 1, 8: 1, 9: 1}),
    (18, {1: 4, 2: 3, 3: 3, 4: 3, 5: 3, 6: 1, 7: 1, 8: 1, 9: 1}),
    (19, {1: 4, 2: 3, 3: 3, 4: 3, 5: 3, 6: 2, 7: 1, 8: 1, 9: 1}),
    (20, {1: 4, 2: 3, 3: 3, 4: 3, 5: 3, 6: 2, 7: 2, 8: 1, 9: 1}),
])
async def test_slot_del_chierico_dalla_tabella(client, livello, slot):
    scheda = await _scheda(client, await _chierico(client, livello))
    assert {s["level"]: s["total"] for s in scheda["spell_slots"]} == slot


@pytest.mark.caccia(id="CB-1668", fonte="2014 · Chierico · Incantesimi (preparati) · pag. 58", zona="regola:2014/cleric",
                    voce="limiti",
                    copre=["carta:2014/classes/cleric.md#Incantesimi / Spellcasting (Chierico 1, pag. 58)",
                           "GET /characters/{char_id}"])
@pytest.mark.parametrize("livello, saggezza, preparati", [(1, 8, 1), (1, 16, 4), (20, 20, 25)])
async def test_preparati_saggezza_piu_livello_minimo_uno(client, livello, saggezza, preparati):
    scheda = await _scheda(client, await _chierico(client, livello, wisdom=saggezza))
    assert scheda["spellcasting"]["prepared_cap"] == preparati


@pytest.mark.caccia(id="CB-1669", fonte="2014 · Chierico · Intervento Divino · pag. 59", zona="regola:2014/cleric",
                    voce="interazione",
                    copre=["carta:2014/classes/cleric.md#Intervento Divino / Divine Intervention (Chierico 10, pag. 59)",
                           "POST /characters/{char_id}/features/{feature_key}/use"])
@pytest.mark.parametrize("d100, riesce", [(10, True), (11, False), (15, False)])
async def test_intervento_divino_confronta_il_d100_col_livello_da_chierico(client, dadi, d100, riesce):
    cid = await _chierico(client, 10)
    await _classe(client, cid, "fighter", 5, 10)  # livello del personaggio 15
    dadi(d100)
    r = await _usa(client, cid, "cleric.divine_intervention")
    assert r.status_code == 200, r.text
    assert r.json()["state"]["data"]["success"] is riesce


@pytest.mark.caccia(id="CB-1670", fonte="2014 · Chierico · Incanalare Divinità: Preservare Vita · pag. 63",
                    zona="regola:2014/cleric", voce="interazione",
                    copre=["carta:2014/classes/cleric.md#Incanalare Divinità: Preservare Vita / Channel Divinity: Preserve Life (Vita 2, pag. 63)",
                           "POST /characters/{char_id}/preserve-life"])
async def test_preservare_vita_usa_cinque_volte_il_livello_da_chierico(client):
    cid = await _chierico(client, 2, "life")
    await _classe(client, cid, "fighter", 5, 10)  # livello del personaggio 7: la riserva resta 10
    for corpo in ({"op": "set_max", "value": 80}, {"op": "set_current", "value": 1}):
        assert (await client.patch(f"/characters/{cid}/hp", json=corpo)).status_code == 200
    troppo = await client.post(f"/characters/{cid}/preserve-life", json={
        "allocations": [{"character_id": cid, "amount": 11}], "confirm_living": True})
    assert troppo.status_code == 422 and troppo.json()["detail"]["code"] == "over_pool"
    r = await client.post(f"/characters/{cid}/preserve-life", json={
        "allocations": [{"character_id": cid, "amount": 10}], "confirm_living": True})
    assert r.status_code == 200, r.text
    assert r.json()["pool"] == 10 and (await _scheda(client, cid))["current_hit_points"] == 11


@pytest.mark.caccia(id="CB-4889", fonte="2014 · Chierico · Incanalare Divinità: Conoscenze Secolari · pag. 60", zona="regola:2014/cleric",
                    voce="regola",
                    copre=["carta:2014/classes/cleric.md#Incanalare Divinità: Conoscenze Secolari / Channel Divinity: Knowledge of the Ages (Conoscenza 2, pag. 60)",
                           "POST /characters/{char_id}/features/{feature_key}/use",
                           "POST /characters/{char_id}/tool_checks/{tool}/roll"])
async def test_conoscenze_secolari_puo_dare_la_competenza_in_uno_strumento(client):
    cid = await _chierico(client, 2, "knowledge")  # competenza +2, Intelligenza 10
    assert (await client.post(f"/characters/{cid}/tool_checks/thieves_tools/roll",
                              json={"die": 10, "ability": "intelligence"})).status_code == 409  # non competente
    assert (await _usa(client, cid, "cleric.knowledge_of_the_ages", skill="tool:thieves_tools")).status_code == 200
    tiro = await client.post(f"/characters/{cid}/tool_checks/thieves_tools/roll", json={"die": 10, "ability": "intelligence"})
    assert tiro.status_code == 200, tiro.text
    assert tiro.json()["total"] == 12  # competente per 10 minuti: +2



# ---------------------------------------------------------------------------
# Verifica manuali (lotto 2014:cleric/1)
# ---------------------------------------------------------------------------

@pytest.mark.caccia(id="CB-4947", fonte="2014 · Chierico · Punti Ferita · pag. 57 (8 + COS al 1°, poi 5 + COS; multiclasse pag. 163)",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Punti Ferita / Hit Points (Chierico 1, pag. 57)",
                           "POST /characters", "POST /characters/{char_id}/classes"])
async def test_pf_del_chierico_seguono_la_costituzione_e_il_primo_livello_solo_per_la_prima_classe(client):
    cid = await _chierico(client, 3, constitution=14)  # COS +2
    assert (await _scheda(client, cid))["hit_points"] == (8 + 2) + 2 * (5 + 2)
    r = await client.post("/characters", json={"name": "Guerriero", "rules_edition": "2014",
                                               "initial_class": {"class_name": "fighter", "level": 1}})
    gid = r.json()["id"]
    assert (await client.patch(f"/characters/{gid}/ability_scores/constitution", json={"value": 14})).status_code == 200
    await _classe(client, gid, "cleric", 2, 8)
    # il chierico come seconda classe non dà gli 8 del 1° livello: 5 + COS per ognuno dei due livelli
    assert (await _scheda(client, gid))["hit_points"] == (10 + 2) + 2 * (5 + 2)


@pytest.mark.caccia(id="CB-4948", fonte="2014 · Chierico · Competenze · pag. 57 (due abilità fra Intuizione, Medicina, Persuasione, Religione, Storia)",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Competenze / Proficiencies (Chierico 1, pag. 57)"])
def test_le_abilita_del_chierico_sono_quelle_della_carta():
    from core.rules.proficiencies import class_proficiencies, validate_skill_choices
    grant = class_proficiencies("2014", "cleric", False)
    assert set(grant.skills_from) == {"insight", "medicine", "persuasion", "religion", "history"}
    assert validate_skill_choices(grant, ["insight", "religion"]) is None
    assert validate_skill_choices(grant, ["insight", "arcana"]) == "Skill not allowed for this class"
    assert validate_skill_choices(grant, ["insight", "religion", "history"]) == "At most 2 skills"
    assert not class_proficiencies("2014", "cleric", True).skills_count  # da multiclasse nessuna abilità


@pytest.mark.caccia(id="CB-4949", fonte="2014 · Chierico · Equipaggiamento · pag. 57 (martello e cotta solo se competente; niente in multiclasse pag. 164)",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Equipaggiamento / Equipment (Chierico 1, pag. 57)",
                           "GET /rules/starting-equipment", "POST /characters/{char_id}/classes"])
async def test_equipaggiamento_del_chierico_avvisa_della_competenza_e_non_arriva_in_multiclasse(client):
    r = await client.get("/rules/starting-equipment", params={"edition": "2014", "class_key": "cleric"})
    gruppi = r.json()["groups"]
    assert len(gruppi) == 5
    assert gruppi[0][1].endswith("(solo se competente)") and gruppi[1][2].endswith("(solo se competente)")
    assert not gruppi[0][0].endswith("(solo se competente)") and not gruppi[1][0].endswith("(solo se competente)")
    r = await client.post("/characters", json={"name": "Guerriero", "rules_edition": "2014",
                                               "initial_class": {"class_name": "fighter", "level": 1}})
    gid = r.json()["id"]
    await _classe(client, gid, "cleric", 1, 8, "Dominio della Vita")
    assert (await _scheda(client, gid))["items"] == []


@pytest.mark.caccia(id="CB-4950", fonte="2014 · Chierico · Aumento dei Punteggi di Caratteristica · pag. 59 (+2 o +1/+1, massimo 20)",
                    zona="regola:2014/cleric", voce="limiti",
                    copre=["carta:2014/classes/cleric.md#Aumento dei Punteggi di Caratteristica / Ability Score Improvement (Chierico 4, pag. 59)",
                           "POST /characters/{char_id}/choices/{choice_id}/resolve"])
async def test_aumento_del_chierico_due_punti_e_tetto_venti(client):
    cid = await _chierico(client, 4, wisdom=19, constitution=12)
    scelta = next(c for c in (await _scheda(client, cid))["pending_choices"] if c["kind"] == "asi")
    url = f"/characters/{cid}/choices/{scelta['id']}/resolve"
    assert (await client.post(url, json={"kind": "asi", "increases": {"wisdom": 2}})).status_code == 422  # oltre 20
    assert (await client.post(url, json={"kind": "asi", "increases": {"wisdom": 1}})).status_code == 422  # serve +2 in tutto
    r = await client.post(url, json={"kind": "asi", "increases": {"wisdom": 1, "constitution": 1}})
    assert r.status_code == 200, r.text
    punteggi = {s["name"]: s["value"] for s in r.json()["ability_scores"]}
    assert (punteggi["wisdom"], punteggi["constitution"]) == (20, 13)


@pytest.mark.caccia(id="CB-4951", fonte="2014 · Chierico · Intervento Divino Migliorato · pag. 59 (riesce sempre; 7 giorni di attesa)",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Intervento Divino Migliorato / Divine Intervention Improvement (Chierico 20, pag. 59)",
                           "POST /characters/{char_id}/features/{feature_key}/use", "POST /characters/{char_id}/rest"])
async def test_intervento_divino_al_20_riesce_e_blocca_per_sette_giorni(client):
    cid = await _chierico(client, 20)
    r = await _usa(client, cid, "cleric.divine_intervention")
    assert r.status_code == 200, r.text
    assert r.json()["state"]["data"]["success"] is True and r.json()["state"]["ends_on"] == ["manual"]
    await client.post(f"/characters/{cid}/turn/new")
    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})).status_code == 200
    di = await _usa(client, cid, "cleric.divine_intervention")
    assert di.status_code == 409 and di.json()["detail"]["code"] == "feature_unavailable"


@pytest.mark.caccia(id="CB-4952", fonte="2014 · Chierico · Incantesimi di dominio (Conoscenza, Guerra, Inganno, Luce) · pag. 59-61",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Incantesimi del Dominio della Conoscenza / Knowledge Domain Spells (Conoscenza 1, pag. 59)",
                           "carta:2014/classes/cleric.md#Incantesimi del Dominio della Guerra / War Domain Spells (Guerra 1, pag. 60)",
                           "carta:2014/classes/cleric.md#Incantesimi del Dominio dell'Inganno / Trickery Domain Spells (Inganno 1, pag. 61)",
                           "carta:2014/classes/cleric.md#Incantesimi del Dominio della Luce / Light Domain Spells (Luce 1, pag. 61)",
                           "GET /characters/{char_id}"])
@pytest.mark.parametrize("dominio, tabella", [
    ("knowledge", [{"command", "identify"}, {"augury", "suggestion"}, {"nondetection", "speak-with-dead"},
                   {"arcane-eye", "confusion"}, {"legend-lore", "scrying"}]),
    ("war", [{"divine-favor", "shield-of-faith"}, {"magic-weapon", "spiritual-weapon"}, {"crusaders-mantle", "spirit-guardians"},
             {"freedom-of-movement", "stoneskin"}, {"flame-strike", "hold-monster"}]),
    ("trickery", [{"charm-person", "disguise-self"}, {"mirror-image", "pass-without-trace"}, {"blink", "dispel-magic"},
                  {"dimension-door", "polymorph"}, {"dominate-person", "modify-memory"}]),
    ("light", [{"burning-hands", "faerie-fire"}, {"flaming-sphere", "scorching-ray"}, {"daylight", "fireball"},
               {"guardian-of-faith", "wall-of-fire"}, {"flame-strike", "scrying"}]),
])
async def test_incantesimi_di_dominio_come_la_tabella_e_sempre_preparati_al_nono(client, dominio, tabella):
    from core.rules.catalog.y2014.cleric import DOMAIN_SPELLS
    assert [set(p) for p in DOMAIN_SPELLS[dominio]] == tabella
    for livello, livelli in ((8, 4), (9, 5)):
        cid = await _chierico(client, livello, dominio)
        sempre = {s["srd_index"] for s in (await _scheda(client, cid))["spells"] if s.get("always_prepared") and s["level"]}
        assert sempre == set().union(*tabella[:livelli])  # il trucchetto luce della Luce è a parte


@pytest.mark.caccia(id="CB-4953", fonte="2014 · Chierico · Sacerdote di Guerra · pag. 60 (usi = mod. Saggezza, al riposo lungo)",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Sacerdote di Guerra / War Priest (Guerra 1, pag. 60)",
                           "POST /characters/{char_id}/rest"])
async def test_sacerdote_di_guerra_torna_solo_col_riposo_lungo(client):
    cid = await _chierico(client, 1, "war", wisdom=14)  # Saggezza +2: due usi
    riga = await _riga(client, cid, "cleric.war_priest")
    assert (riga["max_uses"], riga["restoration_type"]) == (2, "long_rest")
    assert (await client.patch(f"/characters/{cid}/abilities/{riga['id']}", json={"uses": 0})).status_code == 200
    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "short"})).status_code == 200
    assert (await _riga(client, cid, "cleric.war_priest"))["uses"] == 0
    r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})
    assert r.status_code == 200, r.text
    assert (await _riga(client, cid, "cleric.war_priest"))["uses"] == 2



# ---------------------------------------------------------------------------
# Verifica manuali (lotto 2014:cleric/2)
# ---------------------------------------------------------------------------

def _ha(voci: list[str], *parole: str) -> bool:
    return any(all(p in v.lower() for p in parole) for v in voci)


@pytest.mark.caccia(id="CB-4955", fonte="2014 · Chierico · Competenze Bonus (Guerra, Natura, Tempesta, Vita) · pag. 60-63; D-062",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Competenze Bonus / Bonus Proficiencies (Guerra 1, pag. 60)",
                           "carta:2014/classes/cleric.md#Competenza Bonus / Bonus Proficiency (Natura 1, pag. 62)",
                           "carta:2014/classes/cleric.md#Competenze Bonus / Bonus Proficiencies (Tempesta 1, pag. 63)",
                           "carta:2014/classes/cleric.md#Competenza Bonus / Bonus Proficiency (Vita 1, pag. 63)",
                           "POST /characters", "POST /characters/{char_id}/classes"])
@pytest.mark.parametrize("dominio, guerra", [("war", True), ("nature", False), ("tempest", True), ("life", False)])
async def test_le_competenze_di_dominio_arrivano_alla_scheda(client, dominio, guerra):
    base = (await _scheda(client, await _chierico(client, 1)))["general_proficiencies"]
    assert not _ha(base["armor"], "pesant") and not _ha(base["weapons"], "guerra")  # il chierico senza dominio no
    for cid in (await _chierico(client, 1, dominio), None):
        if cid is None:  # anche da seconda classe: il privilegio di dominio vale comunque (D-062)
            r = await client.post("/characters", json={"name": "Ladro", "rules_edition": "2014",
                                                       "initial_class": {"class_name": "rogue", "level": 1}})
            cid = r.json()["id"]
            await _classe(client, cid, "cleric", 1, 8, DOMINI[dominio])
        comp = (await _scheda(client, cid))["general_proficiencies"]
        assert _ha(comp["armor"], "pesant")
        assert _ha(comp["weapons"], "guerra") is guerra


@pytest.mark.caccia(id="CB-4956", fonte="2014 · Chierico · Incanalare Divinità: Charme su Animali e Vegetali · pag. 62 (1 minuto, un uso)",
                    zona="regola:2014/cleric", voce="regola",
                    copre=["carta:2014/classes/cleric.md#Incanalare Divinità: Charme su Animali e Vegetali / Channel Divinity: Charm Animals and Plants (Natura 2, pag. 62)",
                           "POST /characters/{char_id}/features/{feature_key}/use"])
async def test_charme_su_animali_dura_un_minuto_e_spende_un_uso_della_riserva(client):
    cid = await _chierico(client, 2, "nature", wisdom=14)  # una sola Incanalare Divinità
    r = await _usa(client, cid, "cleric.charm_animals_and_plants")
    assert r.status_code == 200, r.text
    stato = r.json()["state"]
    assert stato["rounds_left"] == 10 and (stato["data"]["dc"], stato["data"]["save"]) == (8 + 2 + 2, "wisdom")
    assert (await _riga(client, cid, RISERVA))["uses"] == 0
    await client.post(f"/characters/{cid}/turn/new")
    di = await _usa(client, cid, "cleric.charm_animals_and_plants")
    assert di.status_code == 409 and di.json()["detail"]["code"] == "no_uses"


@pytest.mark.caccia(id="CB-4957", fonte="2014 · Chierico · Collera della Tempesta · pag. 63 (usi = Saggezza, minimo 1, al riposo lungo)",
                    zona="regola:2014/cleric", voce="limiti",
                    copre=["carta:2014/classes/cleric.md#Collera della Tempesta / Wrath of the Storm (Tempesta 1, pag. 63)",
                           "POST /characters/{char_id}/rest"])
async def test_collera_della_tempesta_minimo_un_uso_e_torna_col_riposo_lungo(client):
    cid = await _chierico(client, 1, "tempest", wisdom=8)  # Saggezza -1: comunque un uso
    chiave = "cleric.wrath_of_the_storm"
    riga = await _riga(client, cid, chiave)
    assert (riga["max_uses"], riga["restoration_type"]) == (1, "long_rest")
    assert (await _usa(client, cid, chiave, damage_type="lightning")).status_code == 200
    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "short"})).status_code == 200
    assert (await _riga(client, cid, chiave))["uses"] == 0
    r = await client.post(f"/characters/{cid}/rest", json={"rest_type": "long", "confirm_early": True})
    assert r.status_code == 200, r.text
    assert (await _riga(client, cid, chiave))["uses"] == 1
