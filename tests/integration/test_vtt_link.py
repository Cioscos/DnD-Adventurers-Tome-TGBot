"""Collegamento al VTT: codice, riscatto, avvisi firmati in background, seq persistente, 410, comandi di turno (Fase B)."""
from __future__ import annotations

import hashlib
import hmac
import json

import httpx
import pytest
from sqlalchemy import select

from api.routers import vtt as vtt_router
from api.services import vtt_link as vtt
from core.db.models import VttLink
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID
from tests.integration.test_campaigns_api import _enrolled, act

EVENTS_URL = "https://vtt.example/api/campaigns/c1/bot/events"


@pytest.fixture
def vtt_net(monkeypatch, test_session_factory):
    """Il VTT finto: verifica la firma come farà quello vero e risponde con ``status`` (modificabile dal test)."""
    state = {"status": [200], "batches": [], "secret": None}

    def handler(request: httpx.Request) -> httpx.Response:
        raw = request.content
        t, v1 = (p.split("=", 1)[1] for p in request.headers["X-VTT-Signature"].split(","))
        if state["secret"] is not None:
            expected = hmac.new(state["secret"].encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
            assert hmac.compare_digest(expected, v1), "firma errata"
        state["batches"].append(json.loads(raw))
        code = state["status"].pop(0) if len(state["status"]) > 1 else state["status"][0]
        return httpx.Response(code)

    monkeypatch.setattr(vtt, "sessions", test_session_factory)
    monkeypatch.setattr(vtt, "transport", httpx.MockTransport(handler))
    monkeypatch.setattr(vtt, "RETRY_DELAYS", (0, 0, 0))
    monkeypatch.setenv("DEV_USER_ID", "")
    vtt.LINKED.clear()
    vtt._queue.clear()
    vtt_router._codes.clear()
    vtt_router._fails.clear()
    yield state
    vtt.LINKED.clear()


async def _link(client, factory, state):
    camp, cid = await _enrolled(client, factory)
    act(GM_ID)
    code = (await client.post(f"/campaigns/{camp['id']}/vtt-link/code")).json()["code"]
    assert len(code) == 8 and set(code) <= set(vtt_router.CODE_ALPHABET)
    r = await client.post("/vtt/link/redeem", json={"code": code, "vttCampaignId": "c1", "eventsUrl": EVENTS_URL})
    assert r.status_code == 200, r.text
    body = r.json()
    state["secret"] = body["webhookSecret"]
    return camp, cid, body


def _events(state, kind):
    return [e for b in state["batches"] for e in b["events"] if e["type"] == kind]


async def test_redeem_gives_credentials_and_snapshot(client, test_session_factory, vtt_net):
    camp, cid, body = await _link(client, test_session_factory, vtt_net)
    assert body["botCampaignName"] == "Saga" and body["linkId"].startswith("lk_")
    snap = body["snapshot"]
    assert snap["seq"] == 0 and snap["session"] is None and snap["encounter"] is None
    assert [c["characterId"] for c in snap["characters"]] == [cid]
    assert snap["characters"][0]["hp"] == {"current": 0, "max": 0, "temp": 0} and snap["characters"][0]["portraitVersion"] is None
    async with test_session_factory() as s:
        link = await s.scalar(select(VttLink))
        assert link.token_hash == hashlib.sha256(body["linkToken"].encode()).hexdigest()  # solo l'hash
    auth = {"Authorization": f"Bearer {body['linkToken']}"}
    assert (await client.get("/vtt/link/snapshot", headers=auth)).json()["characters"][0]["characterId"] == cid
    assert (await client.get("/vtt/link/snapshot", headers={"Authorization": "Bearer sbagliato"})).status_code == 401
    assert (await client.get(f"/vtt/link/characters/{cid}/portrait", headers=auth)).status_code == 404
    status = (await client.get(f"/campaigns/{camp['id']}/vtt-link")).json()
    assert status["linked"] is True and status["linked_at"]


async def test_code_is_single_use_and_wrong_codes_lock(client, test_session_factory, vtt_net):
    camp, _cid, _body = await _link(client, test_session_factory, vtt_net)
    for _ in range(5):
        r = await client.post("/vtt/link/redeem", json={"code": "AAAAAAAA", "vttCampaignId": "c9", "eventsUrl": EVENTS_URL})
        assert r.status_code == 400
    code = (await client.post(f"/campaigns/{camp['id']}/vtt-link/code")).json()["code"]
    r = await client.post("/vtt/link/redeem", json={"code": code, "vttCampaignId": "c9", "eventsUrl": EVENTS_URL})
    assert r.status_code == 429  # bloccata la campagna del VTT, anche con il codice giusto


async def test_only_gm_and_https(client, test_session_factory, vtt_net):
    camp, _cid = await _enrolled(client, test_session_factory)
    act(PLAYER_ID)
    assert (await client.post(f"/campaigns/{camp['id']}/vtt-link/code")).status_code == 403
    act(GM_ID)
    code = (await client.post(f"/campaigns/{camp['id']}/vtt-link/code")).json()["code"]
    r = await client.post("/vtt/link/redeem", json={"code": code, "vttCampaignId": "c1", "eventsUrl": "http://evil.example/x"})
    assert r.status_code == 400


async def test_roll_is_pushed_signed_with_persistent_seq(client, test_session_factory, vtt_net):
    _camp, cid, body = await _link(client, test_session_factory, vtt_net)
    act(PLAYER_ID)
    r = await client.post(f"/characters/{cid}/dice/result", json={
        "rolls": [{"kind": "d20", "value": 7}, {"kind": "d20", "value": 15}], "modifier": 5, "mode": "advantage",
        "label": "Prova di Atletica", "notation": "2d20kh1+5"})
    assert r.status_code == 200, r.text
    await vtt.drain()
    batch = vtt_net["batches"][-1]
    assert batch["linkId"] == body["linkId"] and batch["seq"] == 1
    roll = _events(vtt_net, "roll")[0]
    assert roll["characterId"] == cid and roll["actor"] == "Eroe" and roll["label"] == "Prova di Atletica"
    assert roll["total"] == 20 and roll["visibility"] == "public"
    assert {"type": "character.public"} .items() <= next(e for e in batch["events"] if e["type"] == "character.public").items()
    r = await client.post(f"/characters/{cid}/dice/result", json={"rolls": [{"kind": "d6", "value": 4}]})
    await vtt.drain()
    assert vtt_net["batches"][-1]["seq"] == 2
    async with test_session_factory() as s:
        assert (await s.scalar(select(VttLink))).seq == 2


async def test_advantage_keeps_the_higher_d20(client, test_session_factory, vtt_net):
    _camp, cid, _body = await _link(client, test_session_factory, vtt_net)
    act(PLAYER_ID)
    r = await client.post(f"/characters/{cid}/skills/athletics/roll", json={"mode": "advantage", "dice": [7, 15]})
    assert r.status_code == 200, r.text
    await vtt.drain()
    roll = _events(vtt_net, "roll")[-1]
    assert [(d["value"], d["kept"]) for d in roll["dice"]] == [(7, False), (15, True)]
    assert roll["notation"].startswith("2d20kh1") and roll["total"] == r.json()["total"]
    assert roll["modifier"] == r.json()["total"] - 15


async def test_unlinked_campaign_sends_nothing(client, test_session_factory, vtt_net):
    _camp, cid = await _enrolled(client, test_session_factory)
    act(PLAYER_ID)
    await client.post(f"/characters/{cid}/dice/result", json={"rolls": [{"kind": "d6", "value": 4}]})
    await vtt.drain()
    assert vtt_net["batches"] == []


async def test_410_deletes_link(client, test_session_factory, vtt_net):
    _camp, cid, _body = await _link(client, test_session_factory, vtt_net)
    vtt_net["status"] = [410]
    act(PLAYER_ID)
    await client.post(f"/characters/{cid}/dice/result", json={"rolls": [{"kind": "d6", "value": 4}]})
    await vtt.drain()
    async with test_session_factory() as s:
        assert await s.scalar(select(VttLink)) is None
    assert not vtt.LINKED


async def test_5xx_is_retried_then_ok(client, test_session_factory, vtt_net):
    camp, cid, _body = await _link(client, test_session_factory, vtt_net)
    vtt_net["status"] = [503, 503, 200]
    act(PLAYER_ID)
    await client.post(f"/characters/{cid}/dice/result", json={"rolls": [{"kind": "d6", "value": 4}]})
    await vtt.drain()
    assert len(vtt_net["batches"]) == 3 and len({b["seq"] for b in vtt_net["batches"]}) == 1
    act(GM_ID)
    status = (await client.get(f"/campaigns/{camp['id']}/vtt-link")).json()
    assert status["last_ok_at"] and status["last_error"] is None


async def test_session_open_close_and_member_removed(client, test_session_factory, vtt_net):
    camp, cid, _body = await _link(client, test_session_factory, vtt_net)
    act(GM_ID)
    sid = (await client.post("/sessions", json={"campaign_id": camp["id"]})).json()["id"]
    await vtt.drain()
    assert _events(vtt_net, "session.state")[-1] == {"type": "session.state", "sessionId": sid, "status": "active", "title": "Saga"}
    await vtt.heartbeat_once()
    await vtt.drain()
    assert vtt_net["batches"][-1]["events"] == [{"type": "heartbeat"}]
    assert vtt_net["batches"][-1]["seq"] == vtt_net["batches"][-2]["seq"]  # il battito non incrementa
    assert (await client.post(f"/sessions/{sid}/close")).status_code == 204
    await vtt.drain()
    assert _events(vtt_net, "session.state")[-1]["status"] == "closed"
    assert (await client.delete(f"/campaigns/{camp['id']}/members/{cid}")).status_code == 204
    await vtt.drain()
    assert _events(vtt_net, "character.removed") == [{"type": "character.removed", "characterId": cid}]


async def test_unlink_from_miniapp_sends_revoked(client, test_session_factory, vtt_net):
    camp, _cid, body = await _link(client, test_session_factory, vtt_net)
    assert (await client.delete(f"/campaigns/{camp['id']}/vtt-link")).status_code == 204
    await vtt.drain()
    assert vtt_net["batches"][-1]["events"] == [{"type": "link.revoked"}]
    auth = {"Authorization": f"Bearer {body['linkToken']}"}
    assert (await client.get("/vtt/link/snapshot", headers=auth)).status_code == 401


async def test_vtt_delete_does_not_send_revoked(client, test_session_factory, vtt_net):
    _camp, _cid, body = await _link(client, test_session_factory, vtt_net)
    auth = {"Authorization": f"Bearer {body['linkToken']}"}
    assert (await client.delete("/vtt/link", headers=auth)).status_code == 204
    await vtt.drain()
    assert _events(vtt_net, "link.revoked") == []
    assert (await client.get("/vtt/link/snapshot", headers=auth)).status_code == 401


async def test_relink_replaces_previous(client, test_session_factory, vtt_net):
    camp, _cid, first = await _link(client, test_session_factory, vtt_net)
    code = (await client.post(f"/campaigns/{camp['id']}/vtt-link/code")).json()["code"]
    r = await client.post("/vtt/link/redeem", json={"code": code, "vttCampaignId": "c2", "eventsUrl": EVENTS_URL})
    assert r.status_code == 200
    vtt_net["secret"] = None  # il revoked è firmato con il segreto del vecchio collegamento
    await vtt.drain()
    assert any(b["linkId"] == first["linkId"] and b["events"] == [{"type": "link.revoked"}] for b in vtt_net["batches"])
    async with test_session_factory() as s:
        assert len((await s.scalars(select(VttLink))).all()) == 1


async def test_turn_commands_from_vtt(client, test_session_factory, vtt_net):
    camp, cid, body = await _link(client, test_session_factory, vtt_net)
    auth = {"Authorization": f"Bearer {body['linkToken']}"}
    assert (await client.post("/vtt/link/encounter/next-turn", headers=auth)).status_code == 409
    act(GM_ID)
    sid = (await client.post("/sessions", json={"campaign_id": camp["id"]})).json()["id"]
    act(PLAYER_ID)
    assert (await client.post(f"/campaigns/{camp['id']}/session/join", json={"character_id": cid})).status_code == 200
    act(GM_ID)
    assert (await client.post(f"/sessions/{sid}/encounter", json={"mode": "full"})).status_code == 201
    enc = (await client.post(f"/sessions/{sid}/encounter/combatants",
                             json={"name": "Goblin", "initiative_mod": 2, "max_hp": 7, "ac": 15})).json()
    await vtt.drain()
    state = _events(vtt_net, "encounter.state")[-1]
    assert state["status"] == "preparing"
    gob = next(c for c in state["combatants"] if c["kind"] == "monster")
    assert gob["hp"] is None and gob["ac"] is None and gob["hpBucket"]  # vista giocatori
    assert next(c for c in state["gmCombatants"] if c["kind"] == "monster")["hp"] == {"current": 7, "max": 7}
    r = await client.post(f"/sessions/{sid}/encounter/start", json={"auto_roll_missing": True})
    assert r.status_code == 200, r.text
    first = r.json()["active_combatant_id"]
    r = await client.post("/vtt/link/encounter/next-turn", headers=auth)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["events"][0]["type"] == "encounter.state" and out["events"][0]["activeCombatantId"] != first
    await vtt.drain()
    assert any(b["seq"] == out["seq"] and b["events"] == out["events"] for b in vtt_net["batches"])
    r = await client.post("/vtt/link/encounter/prev-turn", headers=auth)
    assert r.json()["events"][0]["activeCombatantId"] == first
    assert (await client.post(f"/sessions/{sid}/encounter/end")).status_code == 200
    await vtt.drain()
    assert _events(vtt_net, "encounter.ended")[-1]["encounterId"] == enc["id"]
