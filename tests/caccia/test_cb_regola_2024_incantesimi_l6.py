"""Controlli della zona regola:2024/incantesimi-L6 (Catena di Fulmini, Cerchio della Morte, Ferire, Sfera Congelante di Otiluke,
Raggio di Sole, Muro di Ghiaccio, Muro di Spine; Morso degli occhi, Carne in pietra, Danza Irresistibile di Otto e Calderone
Gorgogliante di Tasha restano al master)."""
import pytest

from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _SRD24, _danno, _impara as _impara_classe, _lancia, _pg


async def _impara(client, cid, indice) -> int:
    """Il Mago lo copia prima nel libro (oro per l'inchiostro), come la webapp; le altre classi lo aggiungono e basta."""
    if (await client.get(f"/characters/{cid}")).json()["classes"][0]["class_name"] != "wizard":
        return await _impara_classe(client, cid, indice)
    sid = await _impara_classe(client, cid, indice, is_prepared=False)
    assert (await client.patch(f"/characters/{cid}/currency", json={"gold": 1000})).status_code == 200
    assert (await client.post(f"/characters/{cid}/spells/{sid}/copy", json={"mode": "copy"})).status_code == 200
    assert (await client.patch(f"/characters/{cid}/spells/{sid}", json={"is_prepared": True})).status_code == 200
    return sid


def _testo(indice: str, *pezzi: tuple[str, str]) -> None:
    """La parte lasciata al master è nella descrizione che la webapp salva con l'incantesimo, in italiano e in inglese."""
    desc = _SRD24[indice]["desc"]
    for it, en in pezzi:
        assert it in desc["it"] and en in desc["en"], (it, en)


async def _lancio(client, classe, indice, slot, livello=13):
    """Lancia allo slot e tira il danno due volte (la seconda come nei turni dopo): lo slot si spende una volta sola."""
    cid = await _pg(client, classe, livello)
    sid = await _impara(client, cid, indice)
    riga = next(s for s in (await _lancia(client, cid, sid, slot))["spells"] if s["id"] == sid)
    slots = (await client.get(f"/characters/{cid}")).json()["spell_slots"]
    tiri = [await _danno(client, cid, sid, slot) for _ in range(2)]
    assert (await client.get(f"/characters/{cid}")).json()["spell_slots"] == slots
    return riga, tiri


@pytest.mark.caccia(id="CB-5098", fonte="2024 · Incantesimi · Catena di Fulmini (TS Destrezza, 10d8 fulmine, metà se superato; lo slot più alto dà un fulmine in più, non dadi) · pag. 249",
                    zona="regola:2024/incantesimi-A-C", voce="regola", copre=["carta:2024/spells.md#Catena di Fulmini",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [6, 7])
async def test_catena_di_fulmini_2024_tira_10d8_fulmine_anche_con_slot_piu_alto(client, slot):
    riga, (j, _) = await _lancio(client, "sorcerer", "chain-lightning", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", False)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == ("10d8", "lightning", True, j["total"] // 2)
    _testo("chain-lightning", ("altri tre bersagli", "three other targets"))


@pytest.mark.caccia(id="CB-5099", fonte="2024 · Incantesimi · Cerchio della Morte (TS Costituzione, 8d8 necrotici, metà se superato, +2d8 per slot oltre il 6°) · pag. 250",
                    zona="regola:2024/incantesimi-A-C", voce="regola", copre=["carta:2024/spells.md#Cerchio della Morte",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(6, "8d8"), (7, "10d8")])
async def test_cerchio_della_morte_2024_tira_8d8_necrotici_piu_2d8_per_slot(client, slot, dadi_attesi):
    riga, (j, _) = await _lancio(client, "sorcerer", "circle-of-death", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", False)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "necrotic", True, j["total"] // 2)


@pytest.mark.caccia(id="CB-5100", fonte="2024 · Incantesimi · Ferire (TS Costituzione, 14d6 necrotici, metà se superato; PF massimi del bersaglio ridotti dei danni, minimo 1: li applica il master) · pag. 283",
                    zona="regola:2024/incantesimi-D-F", voce="regola", copre=["carta:2024/spells.md#Ferire",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [6, 7])
async def test_ferire_2024_tira_14d6_necrotici_e_lascia_al_master_i_pf_massimi(client, slot):
    riga, (j, _) = await _lancio(client, "cleric", "harm", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", False)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == ("14d6", "necrotic", True, j["total"] // 2)
    _testo("harm", ("massimo dei Punti Ferita si riduce", "Hit Point maximum is reduced"), ("sotto 1", "below 1"))


@pytest.mark.caccia(id="CB-5101", fonte="2024 · Incantesimi · Sfera Congelante di Otiluke (TS Costituzione, 10d6 freddo, metà se superato, +1d6 per slot oltre il 6°; acqua ghiacciata e globo trattenuto al master) · pag. 302-303",
                    zona="regola:2024/incantesimi-S-Z", voce="regola", copre=["carta:2024/spells.md#Sfera Congelante di Otiluke",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(6, "10d6"), (7, "11d6")])
async def test_sfera_congelante_2024_tira_10d6_freddo_piu_1d6_per_slot(client, slot, dadi_attesi):
    riga, (j, _) = await _lancio(client, "wizard", "freezing-sphere", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", False)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "cold", True, j["total"] // 2)
    _testo("freezing-sphere", ("Trattenuto", "Restrained"))


@pytest.mark.caccia(id="CB-5102", fonte="2024 · Incantesimi · Raggio di Sole (concentrazione 1 minuto, TS Costituzione, 6d8 radiosi e Accecato, metà se superato, nuova Linea con azione Magia, nessuna scalata) · pag. 329",
                    zona="regola:2024/incantesimi-M-R", voce="regola", copre=["carta:2024/spells.md#Raggio di Sole",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot", [6, 7])
async def test_raggio_di_sole_2024_tira_6d8_radiosi_e_ogni_nuova_linea_senza_slot(client, slot):
    riga, tiri = await _lancio(client, "cleric", "sunbeam", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    for j in tiri:
        assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == ("6d8", "radiant", True, j["total"] // 2)
    _testo("sunbeam", ("Accecato", "Blinded"), ("luce solare", "sunlight"))


@pytest.mark.caccia(id="CB-5103", fonte="2024 · Incantesimi · Muro di Ghiaccio (concentrazione, alla comparsa TS Destrezza, 10d6 freddo, metà se superato, +2d6 per slot oltre il 6°; aria gelida 5d6 al master) · pag. 339",
                    zona="regola:2024/incantesimi-M-R", voce="regola", copre=["carta:2024/spells.md#Muro di Ghiaccio",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(6, "10d6"), (7, "12d6")])
async def test_muro_di_ghiaccio_2024_tira_10d6_freddo_piu_2d6_per_slot(client, slot, dadi_attesi):
    riga, (j, _) = await _lancio(client, "wizard", "wall-of-ice", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "cold", True, j["total"] // 2)
    _testo("wall-of-ice", ("5d6", "5d6"))


@pytest.mark.caccia(id="CB-5104", fonte="2024 · Incantesimi · Muro di Spine (concentrazione, alla comparsa TS Destrezza, 7d8 perforanti, metà se superato; all'ingresso 7d8 taglienti; +1d8 a entrambi per slot oltre il 6°) · pag. 339",
                    zona="regola:2024/incantesimi-M-R", voce="regola", copre=["carta:2024/spells.md#Muro di Spine",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use",
                           "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("slot, dadi_attesi", [(6, "7d8"), (7, "8d8")])
async def test_muro_di_spine_2024_tira_7d8_piu_1d8_per_slot_e_si_ritira_senza_slot(client, slot, dadi_attesi):
    riga, tiri = await _lancio(client, "druid", "wall-of-thorns", slot)
    assert (riga["attack_save"], riga["is_concentration"]) == ("SAVE", True)
    for j in tiri:
        assert (j["scaled_dice"], j["damage_type"], j["save_halves"], j["half_damage"]) == (dadi_attesi, "piercing", True, j["total"] // 2)
    _testo("wall-of-thorns", ("Taglienti", "Slashing"))


@pytest.mark.caccia(id="CB-5105", fonte="2024 · Incantesimi · Morso degli occhi (Inconscio/Spaventato/Avvelenato) · pag. 270; Carne in pietra (Trattenuto, tre TS, Pietrificato) · pag. 275; Danza Irresistibile di Otto (Affascinato) · pag. 303; Calderone Gorgogliante di Tasha (pozioni) · pag. 330: condizioni e oggetti su creature fuori dalla scheda, al master",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Morso degli occhi", "carta:2024/spells.md#Carne in pietra",
                           "carta:2024/spells.md#Danza Irresistibile di Otto", "carta:2024/spells.md#Calderone Gorgogliante di Tasha",
                           "POST /characters/{char_id}/spells", "POST /characters/{char_id}/spells/{spell_id}/use"])
@pytest.mark.parametrize("classe, indice, tiro, conc, pezzi", [
    ("sorcerer", "eyebite", "SAVE", True, (("Inconscio", "Unconscious"), ("Spaventato", "Frightened"), ("Avvelenato", "Poisoned"))),
    ("sorcerer", "flesh-to-stone", "SAVE", True, (("Trattenuto", "Restrained"), ("Pietrificato", "Petrified"), ("tre", "three"))),
    ("bard", "irresistible-dance", "SAVE", True, (("Affascinato", "Charmed"), ("Svantaggio", "Disadvantage"))),
    ("wizard", "tashas-bubbling-cauldron", None, False, (("pozione", "potion"), ("azione bonus", "Bonus Action")))])
async def test_incantesimi_di_6_a_testo_2024_spendono_lo_slot_e_portano_la_carta_nella_descrizione(client, classe, indice, tiro, conc, pezzi):
    cid = await _pg(client, classe, 13)
    sid = await _impara(client, cid, indice)
    prima = (await client.get(f"/characters/{cid}")).json()["spell_slots"]
    corpo = await _lancia(client, cid, sid, 6)
    riga = next(s for s in corpo["spells"] if s["id"] == sid)
    assert (riga["attack_save"], riga["is_concentration"], riga.get("damage_dice")) == (tiro, conc, None)
    assert (await client.get(f"/characters/{cid}")).json()["spell_slots"] != prima
    _testo(indice, *pezzi)
