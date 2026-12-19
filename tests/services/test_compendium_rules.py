from types import SimpleNamespace as NS

import pytest
from fastapi import HTTPException

from api.services.compendium import (
    check_parent,
    entry_visible,
    link_shape_ok,
    link_visible,
    quest_title,
    steps_visible,
    visible_parent_id,
)

REV = "2026-01-01T00:00:00"


def E(id, kind="place", parent_id=None, revealed=True, **kw):
    return NS(id=id, kind=kind, parent_id=parent_id, revealed_at=REV if revealed else None, **kw)


def by(*entries):
    return {e.id: e for e in entries}


def test_quest_title():
    assert quest_title(3) == "Quest #3"


@pytest.mark.parametrize(
    "kind,f,t,ok",
    [
        ("member", "npc", "organization", True),
        ("member", "organization", "npc", False),
        ("attitude", "npc", None, True),
        ("attitude", "organization", "organization", True),
        ("attitude", "npc", "npc", False),
        ("giver", "quest", "npc", True),
        ("location", "quest", "place", True),
        ("location", "quest", "npc", False),
        ("member", "npc", None, False),
    ],
)
def test_link_shapes(kind, f, t, ok):
    assert link_shape_ok(kind, f, t) is ok


def test_check_parent_rejects_cycle_self_non_place():
    a = E(1)
    b = E(2, parent_id=1)
    c = E(3, parent_id=2)
    n = E(4, kind="npc")
    m = by(a, b, c, n)
    for entry_id, parent in [(1, 3), (1, 1), (1, 4), (1, 99)]:
        with pytest.raises(HTTPException) as ei:
            check_parent(entry_id, parent, m)
        assert ei.value.status_code == 422 and ei.value.detail == "invalid_parent"
    check_parent(None, 1, m)
    check_parent(3, 1, m)


def test_link_visibility():
    npc, org = E(1, "npc"), E(2, "organization", revealed=False)
    m = by(npc, org)
    member = NS(kind="member", from_id=1, to_id=2, revealed_at=REV)
    assert link_visible(member, m, False) is False
    assert link_visible(member, m, True) is True
    party = NS(kind="attitude", from_id=1, to_id=None, revealed_at=REV)
    assert link_visible(party, m, False) is True
    q, n2 = E(3, "quest"), E(4, "npc")
    giver = NS(kind="giver", from_id=3, to_id=4, revealed_at=None)
    assert link_visible(giver, by(q, n2), False) is True
    unrevealed = NS(kind="member", from_id=1, to_id=4, revealed_at=None)
    assert link_visible(unrevealed, by(npc, n2), False) is False


def test_steps_visibility():
    def q(revealed=True, public=False, status="open"):
        return E(1, "quest", revealed=revealed, checklist_public=public, quest_status=status)

    assert steps_visible(q(), False) is False
    assert steps_visible(q(public=True), False) is True
    assert steps_visible(q(status="completed"), False) is True
    assert steps_visible(q(revealed=False, status="completed"), False) is False
    assert steps_visible(q(revealed=False), True) is True


def test_visible_parent():
    p = E(1, revealed=False)
    c = E(2, parent_id=1)
    m = by(p, c)
    assert visible_parent_id(c, m, False) is None
    assert visible_parent_id(c, m, True) == 1
