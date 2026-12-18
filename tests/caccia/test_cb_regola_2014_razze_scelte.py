"""Controlli della zona regola:2014/razze (terza parte): le scelte della razza nel passo della razza (D-067) e il livello del lancio
gratuito di Intimorire Infernale del Tiefling (D-066), PHB 2014 pag. 28, 31, 43."""
import pytest

from tests.caccia.test_cb_regola_2014_razze import _crea, _scheda, _specie

_PUNTEGGI = {a: 10 for a in ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")}


async def _pg(client, specie: dict, livello: int = 1, classe: str = "fighter", **extra) -> dict:
    return await _crea(client, species=specie, ability_scores=_PUNTEGGI, initial_class={"class_name": classe, "level": livello}, **extra)


async def _rifiuta(client, specie: dict) -> None:
    r = await client.post("/characters", json={"name": "R", "rules_edition": "2014", "species": specie, "ability_scores": _PUNTEGGI})
    assert (r.status_code, r.json()["detail"]) == (422, "race_choice_invalid"), r.text


@pytest.mark.caccia(id="CB-5155", fonte="2014 · Razze · Nano, Competenza negli Strumenti: uno fra strumenti da fabbro, scorte da mescitore, strumenti da costruttore · pag. 28",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Nano / Dwarf (pag. 26-28)", "POST /characters"])
@pytest.mark.parametrize("sotto", [None, "hill-dwarf", "mountain-dwarf"])
async def test_il_nano_ha_lo_strumento_scelto_e_il_server_rifiuta_gli_altri(client, sotto):
    specie = {**_specie("dwarf", sotto), "tool_choice": "masons_tools"}
    pg = await _pg(client, specie)
    assert [k for k, v in pg["tool_proficiencies"].items() if v] == ["masons_tools"]
    await _rifiuta(client, {**specie, "tool_choice": "thieves_tools"})  # non è fra i tre della carta
    await _rifiuta(client, {**_specie("elf"), "tool_choice": "masons_tools"})  # un'altra razza non ha la scelta


@pytest.mark.caccia(id="CB-5156", fonte="2014 · Razze · Elfo alto, Trucchetto: un trucchetto a scelta dalla lista del mago, Intelligenza · pag. 21",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Elfo Alto / High Elf (pag. 21)", "POST /characters"])
async def test_l_elfo_alto_ha_il_trucchetto_scelto_dalla_lista_del_mago(client):
    specie = {**_specie("elf", "high-elf"), "cantrip": "mage-hand"}
    pg = await _pg(client, specie, classe="wizard")
    spell = next(s for s in (await client.get(f"/characters/{pg['id']}/spells")).json() if s["srd_index"] == "mage-hand")
    assert (spell["level"], spell["always_prepared"]) == (0, True)
    await _rifiuta(client, {**specie, "cantrip": "druidcraft"})  # non è del mago
    await _rifiuta(client, {**specie, "cantrip": "fireball"})  # non è un trucchetto
    await _rifiuta(client, {**_specie("elf", "wood-elf"), "cantrip": "mage-hand"})


@pytest.mark.caccia(id="CB-5157", fonte="2014 · Razze · Tratti Umani Alternativi: un talento a scelta · pag. 31", zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Tratti Umani Alternativi / Variant Human Traits (pag. 31)", "POST /characters"])
async def test_l_umano_variante_ha_il_talento_scelto_e_il_server_lo_valida(client):
    specie = {**_specie("variant-human"), "feat": "alert"}
    pg = await _pg(client, specie)
    assert any(a["feature_key"] == "feat.alert" for a in (await _scheda(client, pg["id"]))["abilities"])
    await _rifiuta(client, {**specie, "feat": "2024_alert"})  # talento dell'altra edizione
    await _rifiuta(client, {**specie, "feat": "inventato"})
    await _rifiuta(client, {**_specie("human"), "feat": "alert"})


@pytest.mark.caccia(id="CB-5158", fonte="2014 · Razze · Tiefling, Eredità Infernale: intimorire infernale come incantesimo di 2° livello, una volta per riposo lungo · pag. 43",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Tiefling / Tiefling (pag. 43)", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_il_tiefling_lancia_intimorire_infernale_gratis_al_secondo_livello(client):
    pg = await _pg(client, _specie("tiefling"), livello=3)
    spell = next(s for s in (await client.get(f"/characters/{pg['id']}/spells")).json() if s["srd_index"] == "hellish-rebuke")
    assert (spell["level"], spell["pact_cast"]["level"]) == (1, 2)
    r = await client.post(f"/characters/{pg['id']}/spells/{spell['id']}/use", json={"free_cast": True})
    assert r.status_code == 200, r.text
    r = await client.post(f"/characters/{pg['id']}/spells/{spell['id']}/roll_damage", json={"casting_level": 2, "main_rolls": [1, 1, 1], "free_cast": True})
    assert r.status_code == 200, r.text
    assert len(r.json()["main_rolls"]) == 3  # 2d10 + 1d10 al 2° livello
