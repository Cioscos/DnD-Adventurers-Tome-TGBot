"""Controlli della zone regola:2014/incantesimi-M-R e -S-Z (lotto 2014:spells:L0): Spruzzo Velenoso, Produrre Fiamma, Stretta Folgorante, Salvare i Morenti."""
import pytest

from core.rules.catalog.spells import spell_effect
from tests.caccia.test_cb_regola_2014_incantesimi_d_f import _danni, _impara, _pg, _scheda, _serata
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID, as_user

_LIVELLI = [(1, 1), (4, 1), (5, 2), (10, 2), (11, 3), (16, 3), (17, 4), (20, 4)]  # livello del personaggio -> dadi (5°, 11°, 17°)


@pytest.mark.caccia(id="CB-5009", fonte="2014 · Incantesimi · Spruzzo Velenoso (1d12 veleno, TS Costituzione senza metà danni, 2d12/3d12/4d12 al 5°/11°/17°) · pag. 282",
                    zona="regola:2014/incantesimi-S-Z", voce="regola",
                    copre=["carta:2014/spells.md#Spruzzo Velenoso", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_spruzzo_velenoso_d12_veleno_cresce_coi_livelli_e_il_ts_non_dimezza(client, livello, dadi):
    cid = await _pg(client, "druid", livello)
    sid = await _impara(client, cid, "poison-spray")
    esito = await _danni(client, cid, sid)
    assert (len(esito["main_rolls"]), esito["main_kind"], esito["damage_type"], esito["save_halves"]) == (dadi, "d12", "poison", False)


@pytest.mark.caccia(id="CB-5010", fonte="2014 · Incantesimi · Produrre Fiamma (scagliata: 1d8 fuoco, 2d8/3d8/4d8 al 5°/11°/17°) · pag. 264",
                    zona="regola:2014/incantesimi-M-R", voce="regola",
                    copre=["carta:2014/spells.md#Produrre Fiamma", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_produrre_fiamma_2014_d8_fuoco_cresce_coi_livelli(client, livello, dadi):
    # la variante 2024 (azione bonus, fiamma che resta dopo il lancio) non vale per un PG 2014: scagliarla chiude l'incantesimo
    assert spell_effect("2014", "produce-flame") is None
    cid = await _pg(client, "druid", livello)
    sid = await _impara(client, cid, "produce-flame")
    esito = await _danni(client, cid, sid)
    assert (len(esito["main_rolls"]), esito["main_kind"], esito["damage_type"]) == (dadi, "d8", "fire")


@pytest.mark.caccia(id="CB-5011", fonte="2014 · Incantesimi · Stretta Folgorante (1d8 fulmine, 2d8/3d8/4d8 al 5°/11°/17°) · pag. 282",
                    zona="regola:2014/incantesimi-S-Z", voce="regola",
                    copre=["carta:2014/spells.md#Stretta Folgorante", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("livello, dadi", _LIVELLI)
async def test_stretta_folgorante_d8_fulmine_cresce_coi_livelli(client, livello, dadi):
    cid = await _pg(client, "sorcerer", livello)
    sid = await _impara(client, cid, "shocking-grasp")
    esito = await _danni(client, cid, sid)
    assert (len(esito["main_rolls"]), esito["main_kind"], esito["damage_type"]) == (dadi, "d8", "lightning")


@pytest.mark.caccia(id="CB-5012", fonte="2014 · Incantesimi · Salvare i Morenti (una creatura vivente a 0 PF diventa stabile) · pag. 272",
                    zona="regola:2014/incantesimi-S-Z", voce="regola",
                    copre=["carta:2014/spells.md#Salvare i Morenti", "POST /characters/{char_id}/spells/{spell_id}/use"])
async def test_salvare_i_morenti_stabilizza_un_alleato_a_zero_pf_senza_curarlo(client, test_session_factory):
    eroe, cid, sid = await _serata(client, test_session_factory, "cleric", 1, "spare-the-dying")
    assert (await client.patch(f"/characters/{eroe}/hp", json={"op": "damage", "value": 20})).status_code == 200
    assert (await client.patch(f"/characters/{eroe}/death_saves", json={"action": "failure"})).status_code == 200
    as_user(GM_ID)
    r = await client.post(f"/characters/{cid}/spells/{sid}/use", json={"targets": [eroe]})
    assert r.status_code == 200, r.text
    as_user(PLAYER_ID)
    scheda = await _scheda(client, eroe)
    assert scheda["current_hit_points"] == 0
    assert scheda["death_saves"] == {"successes": 0, "failures": 0, "stable": True}
