"""Campaign compendium: schema migration and typed entries in the lore router."""
from __future__ import annotations

import json

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine

from core.db.engine import _migrate_schema
from core.db.models import (
    Base, CampaignLore, CampaignLoreLink, CampaignMap, CampaignMapMarker, CampaignQuestStep, GameSession,
    SessionMessage, SessionStatus,
)
from tests.integration._encounter_helpers import GM_ID, PLAYER_ID
from tests.integration.test_campaigns_api import _enrolled, act


async def _cols(conn, table):
    return {r[1] for r in await conn.execute(text(f"PRAGMA table_info({table})"))}


async def test_migration_adds_compendium_columns(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'old.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for table, cols in {
            "campaign_lore": ["kind", "parent_id", "quest_number", "quest_status", "quest_reward", "checklist_public"],
            "campaign_maps": ["place_id"],
            "campaign_map_markers": ["entry_id"],
        }.items():
            for c in cols:
                await conn.execute(text(f"ALTER TABLE {table} DROP COLUMN {c}"))
        await conn.execute(text(
            "INSERT INTO campaign_lore (id, campaign_id, title, body, tags, created_at, updated_at) "
            "VALUES (1, 1, 't', '', '[]', 'x', 'x')"))
        await conn.run_sync(_migrate_schema)
        await conn.run_sync(_migrate_schema)  # idempotent
        lore = await _cols(conn, "campaign_lore")
        row = (await conn.execute(text("SELECT kind, checklist_public FROM campaign_lore"))).one()
        assert {"kind", "parent_id", "quest_number", "quest_status", "quest_reward", "checklist_public"} <= lore
        assert tuple(row) == ("lore", 0)
        assert "place_id" in await _cols(conn, "campaign_maps")
        assert "entry_id" in await _cols(conn, "campaign_map_markers")
        assert {"campaign_quest_steps", "campaign_lore_links"} <= {
            r[0] for r in await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
    await engine.dispose()


# --- Task 3: typed entries in the lore router ---------------------------------

NOW = "2026-12-19T10:00:00"


def _url(camp, lore_id=None, tail=""):
    return f"/campaigns/{camp['id']}/lore" + (f"/{lore_id}" if lore_id else "") + tail


async def _mk(client, camp, **data):
    r = await client.post(_url(camp), data=data)
    assert r.status_code == 201, r.text
    return r.json()


async def _get(client, camp, lid):
    return next(e for e in (await client.get(_url(camp))).json() if e["id"] == lid)


async def _active_session(factory, camp):
    async with factory() as s:
        s.add(GameSession(
            code="COMP01", gm_user_id=GM_ID, status=SessionStatus.ACTIVE, campaign_id=camp["id"],
            created_at=NOW, last_activity_at=NOW,
        ))
        await s.commit()


async def _feed(factory, kind):
    async with factory() as s:
        rows = (await s.execute(select(SessionMessage).order_by(SessionMessage.id))).scalars().all()
    payloads = [json.loads(r.trade_payload) for r in rows if r.trade_payload]
    return [p for p in payloads if p["kind"] == kind]


async def _add(factory, *objs):
    async with factory() as s:
        s.add_all(objs)
        await s.commit()
        return [o.id for o in objs]


def _link(camp, from_id, to_id, kind, revealed=None):
    return CampaignLoreLink(campaign_id=camp["id"], from_id=from_id, to_id=to_id, kind=kind,
                            revealed_at=revealed, created_at=NOW, updated_at=NOW)


def _map(camp, place_id, revealed=None):
    return CampaignMap(campaign_id=camp["id"], name="m", image_path="x.png", place_id=place_id,
                       revealed_at=revealed, created_at=NOW, updated_at=NOW)


async def test_create_typed_entries_defaults(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    assert (await _mk(client, camp, title="A"))["kind"] == "lore"
    assert (await _mk(client, camp, title="B", kind="npc"))["kind"] == "npc"
    assert (await client.post(_url(camp), data={"title": "C", "kind": "bogus"})).status_code == 422


async def test_quest_title_auto_and_number(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    q1 = await _mk(client, camp, kind="quest", body="Trova il drago")
    q2 = await _mk(client, camp, kind="quest", body="Salva il re", title="")
    assert (q1["title"], q1["quest_number"], q1["quest_status"]) == ("Quest #1", 1, "open")
    assert (q2["title"], q2["quest_number"]) == ("Quest #2", 2)
    r = await client.post(_url(camp), data={"kind": "quest"})
    assert r.status_code == 422 and r.json()["detail"] == "invalid_body"
    assert (await client.patch(_url(camp, q1["id"]), data={"title": "Il drago"})).json()["title"] == "Il drago"
    assert (await client.patch(_url(camp, q1["id"]), data={"title": ""})).json()["title"] == "Quest #1"
    r = await client.post(_url(camp), data={"body": "x"})
    assert r.status_code == 422 and r.json()["detail"] == "invalid_title"


async def test_patch_empty_field_clears(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    lore = await _mk(client, camp, title="L", body="Antico")
    assert (await client.patch(_url(camp, lore["id"]), data={"body": ""})).json()["body"] == ""
    quest = await _mk(client, camp, kind="quest", body="Q", quest_reward="oro")
    r = await client.patch(_url(camp, quest["id"]), data={"body": ""})
    assert r.status_code == 422 and r.json()["detail"] == "invalid_body"
    place = await _mk(client, camp, title="P", kind="place")
    npc = await _mk(client, camp, title="N", kind="npc", parent_id=str(place["id"]))
    assert npc["parent_id"] == place["id"]
    # untouched fields stay as they are
    assert (await client.patch(_url(camp, quest["id"]), data={"tags": "[]"})).json()["quest_reward"] == "oro"
    assert (await client.patch(_url(camp, npc["id"]), data={"tags": "[]"})).json()["parent_id"] == place["id"]
    assert (await client.patch(_url(camp, quest["id"]), data={"quest_reward": ""})).json()["quest_reward"] is None
    assert (await client.patch(_url(camp, npc["id"]), data={"parent_id": ""})).json()["parent_id"] is None


async def test_parent_rules(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    a = await _mk(client, camp, title="A", kind="place")
    b = await _mk(client, camp, title="B", kind="place", parent_id=str(a["id"]))
    npc = await _mk(client, camp, title="N", kind="npc")
    assert b["parent_id"] == a["id"]
    r = await client.post(_url(camp), data={"title": "C", "kind": "place", "parent_id": str(npc["id"])})
    assert r.status_code == 422 and r.json()["detail"] == "invalid_parent"
    r = await client.patch(_url(camp, a["id"]), data={"parent_id": str(b["id"])})
    assert r.status_code == 422 and r.json()["detail"] == "invalid_parent"
    q = await _mk(client, camp, kind="quest", body="x", parent_id=str(a["id"]))
    lo = await _mk(client, camp, title="L", parent_id=str(a["id"]))
    assert q["parent_id"] is None and lo["parent_id"] is None


async def _chain(client, camp):
    ids, parent = [], None
    for name in ("Continente", "Regione", "Citta", "Taverna"):
        data = {"title": name, "kind": "place"} | ({"parent_id": str(parent)} if parent else {})
        parent = (await _mk(client, camp, **data))["id"]
        ids.append(parent)
    return ids


async def test_reveal_place_reveals_ancestors_only_for_places(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    await _active_session(test_session_factory, camp)
    act(GM_ID)
    ids = await _chain(client, camp)
    await client.post(_url(camp, ids[-1], "/reveal"))
    assert all([(await _get(client, camp, i))["revealed"] for i in ids])
    reveals = await _feed(test_session_factory, "lore_reveal")
    assert sorted(p["lore_id"] for p in reveals) == sorted(ids)
    assert {p["entry_kind"] for p in reveals} == {"place"}
    city = await _mk(client, camp, title="Citta2", kind="place")
    npc = await _mk(client, camp, title="N", kind="npc", parent_id=str(city["id"]))
    await client.post(_url(camp, npc["id"], "/reveal"))
    assert (await _get(client, camp, city["id"]))["revealed"] is False
    assert (await _feed(test_session_factory, "lore_reveal"))[-1]["entry_kind"] == "npc"


async def test_hidden_ancestor_breaks_path_not_child(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    cont, reg, city, tav = await _chain(client, camp)
    await client.post(_url(camp, tav, "/reveal"))
    await client.post(_url(camp, city, "/hide"))
    act(PLAYER_ID)
    r = await client.get(_url(camp))
    assert r.status_code == 200
    by_id = {e["id"]: e for e in r.json()}
    assert city not in by_id
    assert by_id[tav]["parent_id"] is None and by_id[reg]["parent_id"] == cont


async def test_kind_change_from_place_cleans_references(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    place = await _mk(client, camp, title="Luogo", kind="place")
    child = await _mk(client, camp, title="Figlio", kind="npc", parent_id=str(place["id"]))
    quest = await _mk(client, camp, kind="quest", body="Q", quest_reward="oro", checklist_public="true")
    [map_id, link_id, _] = await _add(
        test_session_factory, _map(camp, place["id"]), _link(camp, quest["id"], place["id"], "location"),
        CampaignQuestStep(lore_id=quest["id"], position=0, text="passo", created_at=NOW),
    )
    assert (await client.patch(_url(camp, place["id"]), data={"kind": "npc"})).status_code == 200
    assert (await _get(client, camp, child["id"]))["parent_id"] is None
    async with test_session_factory() as s:
        assert (await s.get(CampaignMap, map_id)).place_id is None
        assert await s.get(CampaignLoreLink, link_id) is None

    r = (await client.patch(_url(camp, quest["id"]), data={"kind": "lore"})).json()
    assert (r["quest_status"], r["quest_reward"], r["checklist_public"]) == (None, None, False)
    assert r["quest_number"] == 1 and r["steps"] is None
    async with test_session_factory() as s:
        assert len((await s.execute(select(CampaignQuestStep))).scalars().all()) == 1
    r = (await client.patch(_url(camp, quest["id"]), data={"kind": "quest"})).json()
    assert (r["quest_number"], r["quest_status"]) == (1, "open")
    assert [st["text"] for st in r["steps"]] == ["passo"]

    npc = await _mk(client, camp, title="Torvald", kind="npc")
    org = await _mk(client, camp, title="Gilda", kind="organization")
    [member_id] = await _add(test_session_factory, _link(camp, npc["id"], org["id"], "member"))
    assert (await client.patch(_url(camp, npc["id"]), data={"kind": "organization"})).status_code == 200
    async with test_session_factory() as s:
        assert await s.get(CampaignLoreLink, member_id) is None


async def test_quest_status_feed(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    await _active_session(test_session_factory, camp)
    act(GM_ID)
    q = await _mk(client, camp, kind="quest", body="Q")
    hidden = await _mk(client, camp, kind="quest", body="H")
    await client.post(_url(camp, q["id"], "/reveal"))
    for st in ("completed", "completed", "open"):
        assert (await client.patch(_url(camp, q["id"]), data={"quest_status": st})).json()["quest_status"] == st
    await client.patch(_url(camp, hidden["id"]), data={"quest_status": "failed"})
    assert await _feed(test_session_factory, "quest_status") == [
        {"kind": "quest_status", "lore_id": q["id"], "title": "Quest #1", "status": "completed"},
        {"kind": "quest_status", "lore_id": q["id"], "title": "Quest #1", "status": "open"},
    ]
    r = await client.patch(_url(camp, q["id"]), data={"quest_status": "bogus"})
    assert r.status_code == 422


async def test_player_payload_never_contains_hidden_titles(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    secret = "SEGRETO-XYZ"
    h_place = await _mk(client, camp, title=secret, kind="place")
    h_npc = await _mk(client, camp, title=secret, kind="npc")
    h_org = await _mk(client, camp, title=secret, kind="organization")
    npc = await _mk(client, camp, title="Torvald", kind="npc", parent_id=str(h_place["id"]))
    quest = await _mk(client, camp, kind="quest", body="Q")
    place = await _mk(client, camp, title="Porto", kind="place")
    for e in (npc, quest, place):
        await client.post(_url(camp, e["id"], "/reveal"))
    [map_id, *_] = await _add(
        test_session_factory, _map(camp, place["id"]),
        _link(camp, quest["id"], h_npc["id"], "giver"), _link(camp, quest["id"], h_place["id"], "location"),
        _link(camp, npc["id"], h_org["id"], "member", revealed=NOW),
        CampaignQuestStep(lore_id=quest["id"], position=0, text="PASSO-SEGRETO", created_at=NOW),
    )
    hidden_ids = {h_place["id"], h_npc["id"], h_org["id"]}

    act(PLAYER_ID)
    r = await client.get(_url(camp))
    assert secret not in r.text and "PASSO-SEGRETO" not in r.text
    entries = {e["id"]: e for e in r.json()}
    assert set(entries) == {npc["id"], quest["id"], place["id"]}
    for e in entries.values():
        assert e["parent_id"] not in hidden_ids
        assert not {lk["from_id"] for lk in e["links"]} & hidden_ids
        assert not {lk["to_id"] for lk in e["links"]} & hidden_ids
    assert entries[quest["id"]]["steps"] is None and entries[place["id"]]["map_id"] is None

    act(GM_ID)
    r = await client.get(_url(camp))
    assert secret in r.text and "PASSO-SEGRETO" in r.text
    entries = {e["id"]: e for e in r.json()}
    assert entries[place["id"]]["map_id"] == map_id and entries[npc["id"]]["parent_id"] == h_place["id"]
    assert len(entries[quest["id"]]["links"]) == 2
    member = entries[npc["id"]]["links"][0]
    assert (member["kind"], member["revealed"]) == ("member", True)


def _steps(q):
    return [(s["text"], s["done"]) for s in q["steps"]]


async def test_steps_crud_and_reorder(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    q = await _mk(client, camp, kind="quest", body="Q")
    for t in ("uno", "due", "tre"):
        r = await client.post(_url(camp, q["id"], "/steps"), json={"text": t})
        assert r.status_code == 200, r.text
    ids = [s["id"] for s in r.json()["steps"]]
    assert [s["position"] for s in r.json()["steps"]] == [0, 1, 2]
    r = await client.patch(_url(camp, q["id"], f"/steps/{ids[1]}"), json={"done": True})
    assert _steps(r.json()) == [("uno", False), ("due", True), ("tre", False)]
    r = await client.patch(_url(camp, q["id"], f"/steps/{ids[1]}"), json={"text": "DUE", "done": False})
    assert _steps(r.json())[1] == ("DUE", False)
    r = await client.post(_url(camp, q["id"], "/steps/reorder"), json={"ids": [ids[2], ids[0], ids[1]]})
    assert [s["text"] for s in r.json()["steps"]] == ["tre", "uno", "DUE"]
    for bad in ([ids[0]], [*ids, 999], [ids[0], ids[0], ids[1]]):
        r = await client.post(_url(camp, q["id"], "/steps/reorder"), json={"ids": bad})
        assert r.status_code == 422 and r.json()["detail"] == "invalid_order"
    r = await client.delete(_url(camp, q["id"], f"/steps/{ids[0]}"))
    assert [s["text"] for s in r.json()["steps"]] == ["tre", "DUE"]
    assert (await client.delete(_url(camp, q["id"], f"/steps/{ids[0]}"))).status_code == 404


async def test_steps_player_visibility(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    q = await _mk(client, camp, kind="quest", body="Q")
    await client.post(_url(camp, q["id"], "/steps"), json={"text": "uno"})
    await client.post(_url(camp, q["id"], "/reveal"))

    async def player_view():
        act(PLAYER_ID)
        e = await _get(client, camp, q["id"])
        act(GM_ID)
        return e["steps"]

    assert await player_view() is None
    await client.patch(_url(camp, q["id"]), data={"checklist_public": "true"})
    assert [s["text"] for s in await player_view()] == ["uno"]
    await client.patch(_url(camp, q["id"]), data={"checklist_public": "false", "quest_status": "failed"})
    assert [s["text"] for s in await player_view()] == ["uno"]


async def test_steps_on_non_quest_422(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="N", kind="npc")
    r = await client.post(_url(camp, npc["id"], "/steps"), json={"text": "x"})
    assert r.status_code == 422 and r.json()["detail"] == "not_a_quest"


async def test_steps_player_403(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    q = await _mk(client, camp, kind="quest", body="Q")
    act(PLAYER_ID)
    r = await client.post(_url(camp, q["id"], "/steps"), json={"text": "x"})
    assert r.status_code == 403


async def _lk(client, camp, frm, **body):
    return await client.post(_url(camp, frm, "/links"), json=body)


async def test_link_create_rules(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    org = await _mk(client, camp, title="Gilda dei Ladri", kind="organization")
    place = await _mk(client, camp, title="Porto", kind="place")
    q = await _mk(client, camp, kind="quest", body="Q")
    other = await _mk(client, camp, title="Altro", kind="npc")
    r = await _lk(client, camp, npc["id"], kind="member", to_id=org["id"], role="informatore")
    assert r.status_code == 200 and r.json()["links"][0]["role"] == "informatore"
    assert (await _lk(client, camp, npc["id"], kind="member", to_id=org["id"])).json()["detail"] == "link_exists"
    for frm, kw in (
        (npc["id"], dict(kind="member", to_id=place["id"])),  # wrong shape
        (npc["id"], dict(kind="member")),  # member needs a target
        (npc["id"], dict(kind="attitude", to_id=org["id"])),  # attitude missing
        (npc["id"], dict(kind="giver", to_id=other["id"])),  # npc cannot have a giver
        (npc["id"], dict(kind="attitude", to_id=org["id"], attitude="ally", role="x")),
        (org["id"], dict(kind="member", to_id=org["id"], attitude="ally")),
        (q["id"], dict(kind="giver", to_id=other["id"], attitude="ally")),  # attitude only for attitude links
        (npc["id"], dict(kind="attitude", to_id=999999, attitude="ally")),
        (org["id"], dict(kind="attitude", to_id=org["id"], attitude="ally")),  # self-link
    ):
        r = await _lk(client, camp, frm, **kw)
        assert r.status_code == 422, (kw, r.text)
    assert (await _lk(client, camp, npc["id"], kind="attitude", to_id=org["id"], attitude="ally")).status_code == 200
    assert (await _lk(client, camp, npc["id"], kind="attitude", attitude="wary")).status_code == 200
    r = await _lk(client, camp, npc["id"], kind="attitude", attitude="hostile")
    assert r.status_code == 409 and r.json()["detail"] == "link_exists"
    r = await _lk(client, camp, q["id"], kind="giver", to_id=npc["id"])
    assert r.status_code == 200
    r = await _lk(client, camp, q["id"], kind="giver", to_id=other["id"])
    givers = [lk for lk in r.json()["links"] if lk["kind"] == "giver"]
    assert [g["to_id"] for g in givers] == [other["id"]]
    assert (await _lk(client, camp, q["id"], kind="location", to_id=place["id"])).status_code == 200
    # PATCH / DELETE
    lid = next(lk["id"] for lk in (await _get(client, camp, npc["id"]))["links"] if lk["kind"] == "member")
    r = await client.patch(_url(camp, npc["id"], f"/links/{lid}"), json={"role": "capo"})
    assert next(lk for lk in r.json()["links"] if lk["id"] == lid)["role"] == "capo"
    r = await client.patch(_url(camp, npc["id"], f"/links/{lid}"), json={"attitude": "ally"})
    assert r.status_code == 422
    r = await client.delete(_url(camp, npc["id"], f"/links/{lid}"))
    assert all(lk["id"] != lid for lk in r.json()["links"])
    act(PLAYER_ID)
    assert (await _lk(client, camp, npc["id"], kind="member", to_id=org["id"])).status_code == 403


async def test_link_reveal_requires_visible_endpoints(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    await _active_session(test_session_factory, camp)
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    org = await _mk(client, camp, title="Gilda dei Ladri", kind="organization")
    await client.post(_url(camp, npc["id"], "/reveal"))
    r = await _lk(client, camp, npc["id"], kind="member", to_id=org["id"], role="informatore")
    lid = r.json()["links"][0]["id"]
    r = await client.post(_url(camp, npc["id"], f"/links/{lid}/reveal"))
    assert r.status_code == 409 and r.json()["detail"] == "link_endpoint_hidden"
    await client.post(_url(camp, org["id"], "/reveal"))
    r = await client.post(_url(camp, npc["id"], f"/links/{lid}/reveal"))
    assert r.status_code == 200 and r.json()["links"][0]["revealed"] is True
    [p] = await _feed(test_session_factory, "link_reveal")
    assert (p["from_title"], p["to_title"], p["role"], p["lore_id"], p["link_kind"]) == (
        "Torvald", "Gilda dei Ladri", "informatore", npc["id"], "member")
    async with test_session_factory() as s:
        bodies = [m.body for m in (await s.execute(select(SessionMessage))).scalars() if m.trade_payload and "link_reveal" in m.trade_payload]
    assert bodies == ["Torvald — informatore di Gilda dei Ladri"]
    # attitude toward the party needs only the source revealed
    r = await _lk(client, camp, npc["id"], kind="attitude", attitude="wary")
    aid = next(lk["id"] for lk in r.json()["links"] if lk["kind"] == "attitude")
    assert (await client.post(_url(camp, npc["id"], f"/links/{aid}/reveal"))).status_code == 200
    assert [p["to_title"] for p in await _feed(test_session_factory, "link_reveal")][-1] is None
    await client.post(_url(camp, npc["id"], f"/links/{aid}/hide"))
    assert (await _get(client, camp, npc["id"]))["links"][-1]["revealed"] is False


async def test_link_visible_from_both_sides(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    org = await _mk(client, camp, title="Gilda", kind="organization")
    for e in (npc, org):
        await client.post(_url(camp, e["id"], "/reveal"))
    lid = (await _lk(client, camp, npc["id"], kind="member", to_id=org["id"])).json()["links"][0]["id"]
    await client.post(_url(camp, npc["id"], f"/links/{lid}/reveal"))
    act(PLAYER_ID)
    for e in (npc, org):
        assert [lk["id"] for lk in (await _get(client, camp, e["id"]))["links"]] == [lid]


async def test_link_hidden_again_when_endpoint_hidden(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    org = await _mk(client, camp, title="Gilda", kind="organization")
    for e in (npc, org):
        await client.post(_url(camp, e["id"], "/reveal"))
    lid = (await _lk(client, camp, npc["id"], kind="member", to_id=org["id"])).json()["links"][0]["id"]
    await client.post(_url(camp, npc["id"], f"/links/{lid}/reveal"))
    await client.post(_url(camp, org["id"], "/hide"))
    act(PLAYER_ID)
    assert (await _get(client, camp, npc["id"]))["links"] == []


async def test_giver_same_target_twice(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="Mandante", kind="npc")
    q = await _mk(client, camp, kind="quest", body="Q")
    for _ in range(2):
        r = await _lk(client, camp, q["id"], kind="giver", to_id=npc["id"])
        assert r.status_code == 200, r.text
    assert [lk["to_id"] for lk in r.json()["links"] if lk["kind"] == "giver"] == [npc["id"]]


async def test_link_reveal_dangling_target_409(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    await client.post(_url(camp, npc["id"], "/reveal"))
    [lid] = await _add(test_session_factory, _link(camp, npc["id"], 999999, "member"))
    r = await client.post(_url(camp, npc["id"], f"/links/{lid}/reveal"))
    assert r.status_code == 409 and r.json()["detail"] == "link_endpoint_hidden"


# --- Task 6: atlas links and deletion -----------------------------------------


def _marker(camp, map_id, entry_id=None):
    return CampaignMapMarker(
        campaign_id=camp["id"], map_id=map_id, author_user_id=GM_ID, type_key="poi", name="k", x=0.1, y=0.1,
        visibility="public", revealed_at=NOW, entry_id=entry_id, created_at=NOW, updated_at=NOW)


def _atlas(camp, tail=""):
    return f"/campaigns/{camp['id']}/atlas{tail}"


async def test_map_place_link(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    place = await _mk(client, camp, title="Rocca", kind="place")
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    [m1, m2] = await _add(test_session_factory, _map(camp, None), _map(camp, None))
    url = lambda m: _atlas(camp, f"/maps/{m}/place")
    r = await client.patch(url(m1), json={"place_id": place["id"]})
    assert r.status_code == 200 and r.json()["place_id"] == place["id"]
    assert (await client.patch(url(m1), json={"place_id": npc["id"]})).json()["detail"] == "invalid_place"
    assert (await client.patch(url(m1), json={"place_id": 99999})).status_code == 422
    # one map per place: assigning it elsewhere unlinks the previous map
    assert (await client.patch(url(m2), json={"place_id": place["id"]})).status_code == 200
    async with test_session_factory() as s:
        assert (await s.get(CampaignMap, m1)).place_id is None
    assert (await client.patch(url(m2), json={"place_id": None})).json()["place_id"] is None
    act(PLAYER_ID)
    assert (await client.patch(url(m2), json={"place_id": place["id"]})).status_code == 403


async def test_marker_entry_link_gm_only(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    await client.post(_url(camp, npc["id"], "/reveal"))
    [mid] = await _add(test_session_factory, _map(camp, None, revealed=NOW))
    base = _atlas(camp, f"/maps/{mid}/markers")
    body = {"name": "k", "x": 0.2, "y": 0.2, "type_key": "poi", "visibility": "public"}
    assert (await client.post(base, json={**body, "entry_id": 99999})).json()["detail"] == "invalid_entry"
    r = await client.post(base, json={**body, "entry_id": npc["id"]})
    assert r.status_code == 201 and r.json()["entry_id"] == npc["id"]
    k = r.json()["id"]
    r = await client.patch(_atlas(camp, f"/markers/{k}"), json={"entry_id": None})
    assert r.status_code == 200 and r.json()["entry_id"] is None
    act(PLAYER_ID)
    r = await client.post(base, json={**body, "visibility": "private", "entry_id": npc["id"]})
    assert r.status_code == 403 and r.json()["detail"] == "gm_only"
    r = await client.post(base, json={**body, "visibility": "private", "entry_id": None})
    assert r.status_code == 201


async def test_atlas_hides_entry_and_place_of_hidden_entries(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    hidden = await _mk(client, camp, title="Segreto", kind="place")
    shown = await _mk(client, camp, title="Piazza", kind="place")
    await client.post(_url(camp, shown["id"], "/reveal"))
    [m1, m2] = await _add(test_session_factory, _map(camp, hidden["id"], revealed=NOW),
                          _map(camp, shown["id"], revealed=NOW))
    [k1, k2] = await _add(test_session_factory, _marker(camp, m1, hidden["id"]), _marker(camp, m2, shown["id"]))
    maps = lambda: client.get(_atlas(camp, "/maps"))
    places = {m["id"]: m["place_id"] for m in (await maps()).json()}
    assert places == {m1: hidden["id"], m2: shown["id"]}
    act(PLAYER_ID)
    places = {m["id"]: m["place_id"] for m in (await maps()).json()}
    assert places == {m1: None, m2: shown["id"]}
    for m, k, want in ((m1, k1, None), (m2, k2, shown["id"])):
        ks = (await client.get(_atlas(camp, f"/maps/{m}/markers"))).json()
        assert [x["entry_id"] for x in ks] == [want]


async def test_delete_entry_clears_all_references(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    place = await _mk(client, camp, title="Rocca", kind="place")
    child = await _mk(client, camp, title="Figlio", kind="place", parent_id=str(place["id"]))
    quest = await _mk(client, camp, kind="quest", body="Q")
    [mid, link_to, link_from, step] = await _add(
        test_session_factory, _map(camp, place["id"]), _link(camp, quest["id"], place["id"], "location"),
        _link(camp, place["id"], child["id"], "location"),
        CampaignQuestStep(lore_id=quest["id"], position=0, text="p", created_at=NOW),
    )
    [mk] = await _add(test_session_factory, _marker(camp, mid, place["id"]))
    assert (await client.delete(_url(camp, place["id"]))).status_code == 204
    async with test_session_factory() as s:
        assert (await s.get(CampaignLore, child["id"])).parent_id is None
        assert (await s.get(CampaignMap, mid)).place_id is None
        assert (await s.get(CampaignMapMarker, mk)).entry_id is None
        assert await s.get(CampaignLoreLink, link_to) is None and await s.get(CampaignLoreLink, link_from) is None
        assert await s.get(CampaignQuestStep, step) is not None
    assert (await client.delete(_url(camp, quest["id"]))).status_code == 204
    async with test_session_factory() as s:
        assert await s.get(CampaignQuestStep, step) is None


async def test_delete_campaign_removes_links_and_steps(client, test_session_factory):
    camp, _ = await _enrolled(client, test_session_factory)
    act(GM_ID)
    npc = await _mk(client, camp, title="Torvald", kind="npc")
    org = await _mk(client, camp, title="Gilda", kind="organization")
    quest = await _mk(client, camp, kind="quest", body="Q")
    await _add(test_session_factory, _link(camp, npc["id"], org["id"], "member"),
               CampaignQuestStep(lore_id=quest["id"], position=0, text="p", created_at=NOW))
    assert (await client.delete(f"/campaigns/{camp['id']}")).status_code == 204
    async with test_session_factory() as s:
        assert (await s.execute(select(CampaignLoreLink))).first() is None
        assert (await s.execute(select(CampaignQuestStep))).first() is None
        assert (await s.execute(select(CampaignLore))).first() is None
