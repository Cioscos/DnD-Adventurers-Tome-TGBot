"""Controlli della zona regola:2024/incantesimi (lotto 2024:spells:L0): i trucchetti del 2024 (docs/superpowers/rules/2024/spells.md)."""
import pytest

from core.rules.catalog.spells import spell_effect
from tests.caccia.test_cb_regola_2014_incantesimi_d_f import _danni
from tests.caccia.test_cb_regola_2024_incantesimi_s_z import _impara, _pg, _scheda
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID, as_user, seed_session
from tests.integration.rules.test_2014_bard_inspiration import _seat
from tests.integration.rules.test_2014_fighter_eldritch_knight import _sword

_LIVELLI = [(1, 1), (4, 1), (5, 2), (10, 2), (11, 3), (16, 3), (17, 4), (20, 4)]  # livello del personaggio -> dadi (5°, 11°, 17°)
async def _trucchetto(client, indice, classe, livello, dadi, dado, tipo, *, salvezza):
    """Dado, tipo e scalata del danno; un TS superato non lascia metà danni (i trucchetti a TS del 2024)."""
    cid = await _pg(client, classe, livello)
    sid = await _impara(client, cid, indice)
    esito = await _danni(client, cid, sid)
    assert (len(esito["main_rolls"]), esito["main_kind"], esito["damage_type"]) == (dadi, dado, tipo)
    if salvezza:
        assert esito["save_halves"] is False
    riga = next(s for s in (await client.get(f"/characters/{cid}/spells")).json() if s["id"] == sid)
    assert riga["attack_save"] == ("SAVE" if salvezza else "ATK")


# Le clausole sul bersaglio (malus al TS, velocità, niente reazioni, luce, trazione, svantaggio) toccano creature che l'app non
# modella: restano nel testo della carta mostrato con l'incantesimo, per il GM (classe 3).
@pytest.mark.caccia(id="CB-5058", fonte="2024 · Incantesimi · Scheggia Mentale (TS, 1d6 psychic, scalata al 5°/11°/17°) · pag. 298", zona="regola:2024/incantesimi-S-Z",
                    voce="regola", copre=["carta:2024/spells.md#Scheggia Mentale", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_mind_sliver_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "mind-sliver", "wizard", livello, dadi, "d6", "psychic", salvezza=True)


@pytest.mark.caccia(id="CB-5059", fonte="2024 · Incantesimi · Spruzzo Velenoso (attacco, 1d12 poison, scalata al 5°/11°/17°) · pag. 306", zona="regola:2024/incantesimi-S-Z",
                    voce="regola", copre=["carta:2024/spells.md#Spruzzo Velenoso", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_poison_spray_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "poison-spray", "wizard", livello, dadi, "d12", "poison", salvezza=False)


@pytest.mark.caccia(id="CB-5060", fonte="2024 · Incantesimi · Raggio di Gelo (attacco, 1d8 cold, scalata al 5°/11°/17°) · pag. 311", zona="regola:2024/incantesimi-M-R",
                    voce="regola", copre=["carta:2024/spells.md#Raggio di Gelo", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_ray_of_frost_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "ray-of-frost", "wizard", livello, dadi, "d8", "cold", salvezza=False)


@pytest.mark.caccia(id="CB-5061", fonte="2024 · Incantesimi · Stretta Folgorante (attacco, 1d8 lightning, scalata al 5°/11°/17°) · pag. 316", zona="regola:2024/incantesimi-S-Z",
                    voce="regola", copre=["carta:2024/spells.md#Stretta Folgorante", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_shocking_grasp_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "shocking-grasp", "sorcerer", livello, dadi, "d8", "lightning", salvezza=False)


@pytest.mark.caccia(id="CB-5062", fonte="2024 · Incantesimi · Fuoco Fatuo Stellare (attacco, 1d8 radiant, scalata al 5°/11°/17°) · pag. 320", zona="regola:2024/incantesimi-D-F",
                    voce="regola", copre=["carta:2024/spells.md#Fuoco Fatuo Stellare", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_starry_wisp_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "starry-wisp", "druid", livello, dadi, "d8", "radiant", salvezza=False)


@pytest.mark.caccia(id="CB-5063", fonte="2024 · Incantesimi · Frusta di Spine (attacco, 1d6 piercing, scalata al 5°/11°/17°) · pag. 333", zona="regola:2024/incantesimi-D-F",
                    voce="regola", copre=["carta:2024/spells.md#Frusta di Spine", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_thorn_whip_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "thorn-whip", "druid", livello, dadi, "d6", "piercing", salvezza=False)


@pytest.mark.caccia(id="CB-5064", fonte="2024 · Incantesimi · Fragore di Tuono (TS, 1d6 thunder, scalata al 5°/11°/17°) · pag. 333", zona="regola:2024/incantesimi-D-F",
                    voce="regola", copre=["carta:2024/spells.md#Fragore di Tuono", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_thunderclap_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "thunderclap", "wizard", livello, dadi, "d6", "thunder", salvezza=True)


@pytest.mark.caccia(id="CB-5065", fonte="2024 · Incantesimi · Derisione Malefica (TS, 1d6 psychic, scalata al 5°/11°/17°) · pag. 337", zona="regola:2024/incantesimi-D-F",
                    voce="regola", copre=["carta:2024/spells.md#Derisione Malefica", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_vicious_mockery_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "vicious-mockery", "bard", livello, dadi, "d6", "psychic", salvezza=True)


@pytest.mark.caccia(id="CB-5066", fonte="2024 · Incantesimi · Parola di Radiosità (TS, 1d6 radiant, scalata al 5°/11°/17°) · pag. 343", zona="regola:2024/incantesimi-M-R",
                    voce="regola", copre=["carta:2024/spells.md#Parola di Radiosità", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_word_of_radiance_2024_danno_e_scalata(client, livello, dadi):
    await _trucchetto(client, "word-of-radiance", "cleric", livello, dadi, "d6", "radiant", salvezza=True)


@pytest.mark.caccia(id="CB-5067", fonte="2024 · Incantesimi · Rintocco di Morte (1d8 necrotici, 1d12 se il bersaglio ha perso PF) · pag. 334",
                    zona="regola:2024/incantesimi-M-R", voce="regola", copre=["carta:2024/spells.md#Rintocco di Morte", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_rintocco_di_morte_tira_d12_contro_un_bersaglio_ferito(client, livello, dadi):
    cid = await _pg(client, "cleric", livello)
    sid = await _impara(client, cid, "toll-the-dead")
    illeso, ferito = await _danni(client, cid, sid), await _danni(client, cid, sid, target_wounded=True)
    assert (len(illeso["main_rolls"]), illeso["main_kind"], illeso["damage_type"]) == (dadi, "d8", "necrotic")
    assert (len(ferito["main_rolls"]), ferito["main_kind"], ferito["save_halves"]) == (dadi, "d12", False)
    altro = await _impara(client, cid, "word-of-radiance")  # il dado cambia solo per il Rintocco
    assert (await _danni(client, cid, altro, target_wounded=True))["main_kind"] == "d6"


@pytest.mark.caccia(id="CB-5068", fonte="2024 · Incantesimi · Risparmiare i Morenti (una creatura a 0 PF non morta diventa Stabile) · pag. 318",
                    zona="regola:2024/incantesimi-M-R", voce="regola",
                    copre=["carta:2024/spells.md#Risparmiare i Morenti", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_risparmiare_i_morenti_2024_stabilizza_un_alleato_a_zero_pf_senza_curarlo(client, test_session_factory):
    _, eroe = await seed_session(test_session_factory)
    as_user(GM_ID)
    cid = await _pg(client, "cleric", 1)
    sid = await _impara(client, cid, "spare-the-dying")
    await _seat(test_session_factory, cid, GM_ID)
    as_user(PLAYER_ID)
    for op, valore in (("set_max", 20), ("set_current", 20), ("damage", 20)):
        assert (await client.patch(f"/characters/{eroe}/hp", json={"op": op, "value": valore})).status_code == 200
    assert (await client.patch(f"/characters/{eroe}/death_saves", json={"action": "failure"})).status_code == 200
    as_user(GM_ID)
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"targets": [eroe]})
    assert r.status_code == 200, r.text
    as_user(PLAYER_ID)
    scheda = await _scheda(client, eroe)
    assert scheda["current_hit_points"] == 0
    assert scheda["death_saves"] == {"successes": 0, "failures": 0, "stable": True}


@pytest.mark.caccia(id="CB-5069", fonte="2024 · Incantesimi · Colpo Accurato (l'attacco con l'arma usa la caratteristica da incantatore) · pag. 336",
                    zona="regola:2024/incantesimi-A-C", voce="regola",
                    copre=["carta:2024/spells.md#Colpo Accurato", "POST /characters/{char_id}/items/{item_id}/attack"])
async def test_colpo_accurato_2024_attacca_e_ferisce_con_la_caratteristica_da_incantatore(client):
    assert spell_effect("2014", "true-strike")[1].weapon_ability is False  # nel 2014 dà solo vantaggio
    cid = await _pg(client, "wizard", 5)
    for car, valore in (("strength", 10), ("dexterity", 10), ("intelligence", 18)):
        assert (await client.patch(f"/characters/{cid}/ability_scores/{car}", json={"value": valore})).status_code == 200
    sid = await _impara(client, cid, "true-strike")
    wid = await _sword(client, cid)

    async def attacco(opzioni=()):
        r = await client.post(f"/characters/{cid}/items/{wid}/attack", json={"die": 10, "confirm_extra_attack": True, "options": list(opzioni)})
        assert r.status_code == 200, r.text
        return r.json()

    prima = await attacco()
    assert (await client.post(f"/characters/{cid}/spells/{sid}/use", json={"slot_level": 0})).status_code == 200
    colpo = await attacco(["spell:true_strike:damage"])
    assert colpo["to_hit_bonus"] - prima["to_hit_bonus"] == 4  # Intelligenza +4 al posto di Forza +0
    assert colpo["damage_bonus"] - prima["damage_bonus"] == 4
    assert colpo["option_result"]["extra_rolls"] and len(colpo["option_result"]["extra_rolls"]) == 1  # 1d6 radiosi al 5°
    assert (await attacco())["to_hit_bonus"] == prima["to_hit_bonus"]  # lo stato è speso: l'attacco dopo torna a Forza
