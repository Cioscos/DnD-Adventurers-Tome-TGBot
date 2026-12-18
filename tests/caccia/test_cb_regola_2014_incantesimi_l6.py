"""Controlli della zona regola:2014/incantesimi-L6 (Barriera di Lame, Catena di Fulmini, Cerchio di Morte, Ferire, Bagliore Solare,
Muro di Ghiaccio, Muro di Spine)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_g_l import _SRD, _dal_catalogo, _pg
from tests.caccia.test_cb_regola_2014_incantesimi_l5 import _zona

def _testo(indice: str, *pezzi: tuple[str, str]) -> None:
    """La parte lasciata al master è nella descrizione che la webapp salva con l'incantesimo, in italiano e in inglese."""
    desc = _SRD["2014"][indice]["desc"]
    for it, en in pezzi:
        assert it in desc["it"] and en in desc["en"]


@pytest.mark.caccia(id="CB-5042", fonte="2014 · Incantesimi · Barriera di Lame (concentrazione 10 minuti, chi entra o inizia il turno: TS Destrezza, 6d10 taglienti, metà se superato) · pag. 217",
                    zona="regola:2014/incantesimi-A-C", voce="regola", copre=["carta:2014/spells.md#Barriera di Lame",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
async def test_barriera_di_lame_2014_tira_6d10_taglienti_con_ts_per_meta_e_si_ritira_senza_slot(client):
    riga, tiri = await _zona(client, "cleric", "Chierico", "blade-barrier", 6)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    for j in tiri:
        assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == ("6d10", "slashing", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5043", fonte="2014 · Incantesimi · Catena di Fulmini (TS Destrezza, 10d8 fulmine, metà se superato; lo slot più alto dà un fulmine in più, non dadi) · pag. 220; un tiro per tutti i bersagli · pag. 196",
                    zona="regola:2014/incantesimi-A-C", voce="regola", copre=["carta:2014/spells.md#Catena di Fulmini",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [6, 7])
async def test_catena_di_fulmini_2014_tira_10d8_fulmine_anche_con_slot_piu_alto(client, slot):
    riga, (j, _) = await _zona(client, "sorcerer", "Stregone", "chain-lightning", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", False)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == ("10d8", "lightning", True, j["total"] // 2)
    _testo("chain-lightning", ("altri tre bersagli", "three other targets"))


@pytest.mark.caccia(id="CB-5044", fonte="2014 · Incantesimi · Cerchio di Morte (TS Costituzione, 8d6 necrotici, metà se superato, +2d6 per slot oltre il 6°) · pag. 220-221",
                    zona="regola:2014/incantesimi-A-C", voce="regola", copre=["carta:2014/spells.md#Cerchio di Morte",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(6, "8d6"), (7, "10d6")])
async def test_cerchio_di_morte_2014_tira_8d6_necrotici_piu_2d6_per_slot(client, slot, dadi_attesi):
    riga, (j, _) = await _zona(client, "sorcerer", "Stregone", "circle-of-death", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", False)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "necrotic", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5045", fonte="2014 · Incantesimi · Ferire (TS Costituzione, 14d6 necrotici, metà se superato; non sotto 1 PF e PF massimi ridotti per 1 ora: li applica il master al bersaglio) · pag. 235",
                    zona="regola:2014/incantesimi-D-F", voce="regola", copre=["carta:2014/spells.md#Ferire",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [6, 7])
async def test_ferire_2014_tira_14d6_necrotici_e_lascia_al_master_il_limite_di_1_pf_e_i_pf_massimi(client, slot):
    riga, (j, _) = await _zona(client, "cleric", "Chierico", "harm", slot)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == ("14d6", "necrotic", True, j["total"] // 2)
    _testo("harm", ("al di sotto di 1", "below 1"), ("massimo di punti ferita è ridotto", "hit point maximum is reduced"))


@pytest.mark.caccia(id="CB-5046", fonte="2014 · Incantesimi · Bagliore Solare (concentrazione 1 minuto, TS Costituzione, 6d8 radiosi, metà se superato, nuova linea con un'azione a ogni turno) · pag. 217",
                    zona="regola:2014/incantesimi-A-C", voce="regola", copre=["carta:2014/spells.md#Bagliore Solare",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
async def test_bagliore_solare_2014_tira_6d8_radiosi_e_ogni_nuova_linea_senza_slot(client):
    riga, tiri = await _zona(client, "druid", "Druido", "sunbeam", 6)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    for j in tiri:
        assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == ("6d8", "radiant", True, j["total"] // 2)
    _testo("sunbeam", ("accecata", "blinded"))


@pytest.mark.caccia(id="CB-5047", fonte="2014 · Incantesimi · Muro di Ghiaccio (concentrazione, alla comparsa TS Destrezza, 10d6 freddo, metà se superato, +2d6 per slot oltre il 6°; aria gelida 5d6 al master) · pag. 253",
                    zona="regola:2014/incantesimi-M-R", voce="regola", copre=["carta:2014/spells.md#Muro di Ghiaccio",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(6, "10d6"), (7, "12d6")])
async def test_muro_di_ghiaccio_2014_tira_10d6_freddo_piu_2d6_per_slot(client, slot, dadi_attesi):
    cid = await _pg(client, "wizard", 13, "Mago")  # 13°: slot fino al 7°
    r = await client.post(f"/characters/{cid}/spells", json={**_dal_catalogo("wall-of-ice"), "is_prepared": False})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert (await client.patch(f"/characters/{cid}/currency", json={"gold": 1000})).status_code == 200  # nel libro, come la webapp
    assert (await client.post(f"/characters/{cid}/spells/{sid}/copy", json={"mode": "copy"})).status_code == 200
    assert (await client.patch(f"/characters/{cid}/spells/{sid}", json={"is_prepared": True})).status_code == 200
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": slot})
    assert r.status_code == 200, r.text
    riga = next(s for s in r.json()["spells"] if s["id"] == sid)
    r = await client.post(f"/characters/{cid}/spells/{sid}/roll_damage", json={"casting_level": slot})
    assert r.status_code == 200, r.text
    j = r.json()
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "cold", True, j["total"] // 2)
    _testo("wall-of-ice", ("5d6", "5d6"))


@pytest.mark.caccia(id="CB-5048", fonte="2014 · Incantesimi · Muro di Spine (concentrazione, alla comparsa TS Destrezza, 7d8 perforanti, metà se superato, +1d8 per slot oltre il 6°; all'ingresso 7d8 taglienti, stessi dadi) · pag. 254",
                    zona="regola:2014/incantesimi-M-R", voce="regola", copre=["carta:2014/spells.md#Muro di Spine",
                           "POST /characters/{char_id}/spells/{spell_id}/use", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(6, "7d8"), (7, "8d8")])
async def test_muro_di_spine_2014_tira_7d8_piu_1d8_per_slot_e_si_ritira_senza_slot(client, slot, dadi_attesi):
    riga, tiri = await _zona(client, "druid", "Druido", "wall-of-thorns", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    for j in tiri:
        assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "piercing", True, j["total"] // 2)
    _testo("wall-of-thorns", ("danni da taglio", "slashing"))
