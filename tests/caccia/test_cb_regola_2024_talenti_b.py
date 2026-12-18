"""Controlli della zona regola:2024/talenti: addestramento dei talenti di armatura applicato alle armature indossate."""
import pytest

from tests.caccia.test_cb_regola_fix_talenti import _scudo
from tests.integration.rules.test_2014_bard import _full
from tests.integration.rules.test_2014_barbarian import _armor
from tests.integration.rules.test_feats_2024_general import STATS
from tests.integration.rules.test_feats_2024_selection import _char
from tests.integration.rules.test_feats_take_complete import _take


async def _ts_destrezza(client, cid: int) -> str:
    r = await client.post(f"/characters/{cid}/saving_throws/dexterity/roll", json={"die": 10})
    assert r.status_code == 200, r.text
    return r.json()["mode_applied"]


@pytest.mark.caccia(id="CB-4924", fonte="2024 · Talenti · Armatura leggera, Armatura media · pag. 205; Glossario · Addestramento con le armature · pag. 361",
                    zona="regola:2024/talenti", voce="regola",
                    copre=["carta:2024/feats.md#Armatura leggera / Lightly Armored (pag. 205) - Generale (livello 4+)",
                           "carta:2024/feats.md#Armatura media / Moderately Armored (pag. 205) - Generale (livello 4+, Addestramento con armature leggere)",
                           "POST /characters/{char_id}/feats", "POST /characters/{char_id}/saving_throws/{ability}/roll"])
async def test_i_talenti_di_armatura_tolgono_le_penalita_dell_armatura_senza_addestramento(client):
    senza, mago = (await _char(client, "wizard", 8, **STATS))["id"], (await _char(client, "wizard", 8, **STATS))["id"]
    assert (await _take(client, mago, "2024_lightly_armored", "dexterity")).status_code == 201
    for cid in (senza, mago):
        await _scudo(client, cid)
    assert (await _full(client, mago))["ac"] == (await _full(client, senza))["ac"] + 2  # lo scudo conta solo con l'addestramento
    for cid in (senza, mago):
        await _armor(client, cid, "light", 11)
    assert await _ts_destrezza(client, senza) == "disadvantage"
    assert await _ts_destrezza(client, mago) == "normal"
    assert (await _take(client, mago, "2024_moderately_armored", "dexterity")).status_code == 201
    await _armor(client, mago, "medium", 14)
    assert await _ts_destrezza(client, mago) == "normal"
