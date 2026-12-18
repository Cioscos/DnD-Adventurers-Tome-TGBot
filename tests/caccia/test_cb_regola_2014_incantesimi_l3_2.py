"""Controlli della zona regola:2014/incantesimi-L3, seconda parte (Tocco del Vampiro)."""
import pytest

from tests.caccia.test_cb_regola_2014_incantesimi_g_l import _impara, _pg
from tests.caccia.test_cb_regola_fix_decisioni import _scheda, _slot, _turno


@pytest.mark.caccia(id="CB-5031", fonte="2014 · Incantesimi · Tocco del Vampiro (attacco in mischia 3d6 necrotici, recuperi metà dei danni; ripetibile ogni turno con un'azione finché dura la concentrazione; +1d6 per slot oltre il 3°) · pag. 285; 2024 · Tocco Vampirico · pag. 337",
                    zona="regola:2014/incantesimi-S-Z", voce="regola",
                    copre=["carta:2014/spells.md#Tocco del Vampiro", "carta:2024/spells.md#Tocco Vampirico",
                           "POST /characters/{char_id}/spells/{spell_id}/attack", "POST /characters/{char_id}/spells/{spell_id}/roll_damage"])
@pytest.mark.parametrize("edizione", ["2014", "2024"])
async def test_tocco_del_vampiro_cura_meta_dei_danni_e_riattacca_con_l_azione_senza_slot(client, edizione):
    cid = await _pg(client, "warlock", 7, edizione=edizione)
    sid = await _impara(client, cid, "vampiric-touch", edizione)
    assert (await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 20})).status_code == 200
    url, slot = f"/characters/{cid}/spells/{sid}", await _slot(client, cid, 4)
    r = await client.post(f"{url}/attack", json={"die": 15, **slot})  # il lancio è il primo attacco
    assert r.status_code == 200, r.text[:300]
    libero = next(s for s in (await _scheda(client, cid))["spell_slots"] if s["id"] == slot["slot_id"])["available"]
    pf = (await _scheda(client, cid))["current_hit_points"]
    r = await client.post(f"{url}/roll_damage", json={"casting_level": 4, "main_rolls": [3, 3, 3, 4]})
    assert r.status_code == 200, r.text[:300]
    assert (r.json()["scaled_dice"], r.json()["total"], r.json()["self_healed"]) == ("4d6", 13, 6)
    scheda = await _scheda(client, cid)
    assert scheda["current_hit_points"] == pf + 6
    riga = next(s for s in scheda["spells"] if s["id"] == sid)
    assert (riga["effect"] or {}).get("lit") is True  # finché dura si riattacca: niente danni senza tiro per colpire
    await client.post(f"/characters/{cid}/turn/new")
    r = await client.post(f"{url}/attack", json={"die": 15})  # il turno dopo: un'azione, nessuno slot
    assert r.status_code == 200, r.text[:300]
    assert (await _turno(client, cid))["action_used"] is True
    scheda = await _scheda(client, cid)
    assert next(s for s in scheda["spell_slots"] if s["id"] == slot["slot_id"])["available"] == libero
    await client.patch(f"/characters/{cid}/concentration", json={"spell_id": None})
    riga = next(s for s in (await _scheda(client, cid))["spells"] if s["id"] == sid)
    assert "lit" not in (riga["effect"] or {})  # senza concentrazione si torna a lanciarlo con uno slot
