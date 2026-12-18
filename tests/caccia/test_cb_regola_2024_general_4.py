"""Controlli della zona regola:2024/general (parte 4: tipi di danno, Assordato, Spaventato, Afferrato, Guarigione)."""
import pytest

from core.data.damage_types import DAMAGE_TYPES
from tests.caccia.test_cb_regola_2024_generali_c import _condizioni, _opzioni, _pg, _scheda


async def _pf(client, cid, massimo, attuali):
    for op, v in (("set_max", massimo), ("set_current", attuali)):
        r = await client.patch(f"/characters/{cid}/hp", json={"op": op, "value": v})
        assert r.status_code == 200, r.text


@pytest.mark.caccia(id="CB-4932", fonte="2024 · Glossario · Tipi di danno · pag. 365 (i 13 tipi); Resistenza e Vulnerabilità · pag. 28",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Damage Types (Tipi di danno) (pag. 365)", "PATCH /characters/{char_id}/hp"])
@pytest.mark.parametrize("tipo", DAMAGE_TYPES)
@pytest.mark.parametrize("campo,persi", [("resistances", 11), ("vulnerabilities", 46), ("immunities", 0)])
async def test_resistenza_vulnerabilita_e_immunita_valgono_per_tutti_i_13_tipi(client, tipo, campo, persi):
    assert len(DAMAGE_TYPES) == 13
    cid = await _pg(client, "fighter", 3)
    await _pf(client, cid, 100, 100)
    assert (await client.patch(f"/characters/{cid}", json={"damage_modifiers": {campo: [tipo]}})).status_code == 200
    altro = next(t for t in DAMAGE_TYPES if t != tipo)
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 23, "damage_type": tipo})
    assert 100 - r.json()["current_hit_points"] == persi
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 10, "damage_type": altro})
    assert r.json()["current_hit_points"] == 100 - persi - 10  # un altro tipo non cambia


@pytest.mark.caccia(id="CB-4933", fonte="2024 · Assordato · pag. 365 (fallisci le prove che richiedono l'udito, nessun altro effetto); Spaventato · pag. 367 (svantaggio a prove e attacchi)",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Deafened [Condition] (Assordato) (pag. 365)",
                           "carta:2024/general.md#Frightened [Condition] (Spaventato) (pag. 367)", "GET /characters/{char_id}/roll-options"])
async def test_assordato_e_spaventato_offrono_la_conferma_solo_dove_la_carta_li_fa_contare(client):
    cid = await _pg(client, "fighter", 3)
    await _condizioni(client, cid, deafened=True)
    assert "condition:deafened" in await _opzioni(client, cid, "skill", skill="perception")
    assert "condition:deafened" in await _opzioni(client, cid, "ability", ability="wisdom")
    for tiro in ("attack", "save", "initiative"):  # nessun altro effetto
        assert "condition:deafened" not in await _opzioni(client, cid, tiro, ability="strength"), tiro
    await _condizioni(client, cid, deafened=False, frightened=True)
    for tiro in ("attack", "skill", "ability", "initiative"):
        assert "condition:frightened" in await _opzioni(client, cid, tiro, ability="strength", skill="athletics"), tiro
    assert "condition:frightened" not in await _opzioni(client, cid, "save", ability="wisdom")  # i TS non sono toccati


@pytest.mark.caccia(id="CB-4934", fonte="2024 · Afferrato · pag. 367 (Velocità 0; svantaggio agli attacchi contro chi non ti afferra); 2014 pag. 290 (solo Velocità 0)",
                    zona="regola:2024/generali", voce="interazione",
                    copre=["carta:2024/general.md#Grappled [Condition] (Afferrato) (pag. 367)", "GET /characters/{char_id}/roll-options"])
@pytest.mark.parametrize("edizione,svantaggio", [("2024", True), ("2014", False)])
async def test_afferrato_velocita_zero_e_svantaggio_solo_nel_2024(client, edizione, svantaggio):
    cid = await _pg(client, "fighter", 3, edizione)
    await _condizioni(client, cid, grappled=True)
    assert (await _scheda(client, cid))["computed"]["speed"] == 0
    assert ("condition:grappled" in await _opzioni(client, cid, "attack")) is svantaggio


@pytest.mark.caccia(id="CB-4935", fonte="2024 · Guarigione · pag. 368 (recupero PF); Morto · pag. 365 (non recupera PF se non rianimato); Tiri salvezza contro morte · pag. 365",
                    zona="regola:2024/generali", voce="regola",
                    copre=["carta:2024/general.md#Healing (Guarigione) (pag. 368)", "carta:2024/general.md#Dead (Morto) (pag. 365)",
                           "PATCH /characters/{char_id}/hp"])
async def test_la_guarigione_ha_il_tetto_azzera_i_tiri_morte_e_non_cura_i_morti(client, test_session_factory):
    from api.services.effects import apply_heal
    from api.services.character_load import get_owned_full
    cid = await _pg(client, "fighter", 3)
    await _pf(client, cid, 30, 10)
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "heal", "value": 50})).json()["current_hit_points"] == 30  # tetto
    await client.patch(f"/characters/{cid}/hp", json={"op": "set_current", "value": 0})
    await client.post(f"/characters/{cid}/death_saves/roll", json={"die": 5})
    scheda = (await client.patch(f"/characters/{cid}/hp", json={"op": "heal", "value": 3})).json()
    assert scheda["current_hit_points"] == 3 and scheda["death_saves"]["failures"] == 0 and scheda["death_saves"]["successes"] == 0
    async with test_session_factory() as s:  # ogni percorso di cura passa da apply_heal: un morto resta a 0
        from sqlalchemy import select
        from core.db.models import Character
        uid = await s.scalar(select(Character.user_id).where(Character.id == cid))
        char = await get_owned_full(cid, uid, s)
        char.is_dead, char.current_hit_points = True, 0
        assert (await apply_heal(s, char, 10))["healed"] == 0 and char.current_hit_points == 0
