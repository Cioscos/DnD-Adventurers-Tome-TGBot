"""Pure compendium rules: kinds, link shapes, parent checks, player visibility."""
from fastapi import HTTPException

KINDS = ("lore", "npc", "organization", "place", "quest", "loot")
PARENT_KINDS = {"npc", "organization", "place", "loot"}
ATTITUDES = ("ally", "friendly", "neutral", "wary", "hostile")
QUEST_STATUSES = ("open", "completed", "failed")

# link kind -> (allowed from kinds, allowed to kinds)
_SHAPES = {
    "member": ({"npc"}, {"organization"}),
    "attitude": ({"npc", "organization"}, {"organization"}),
    "giver": ({"quest"}, {"npc"}),
    "location": ({"quest"}, {"place"}),
}


def quest_title(number: int) -> str:
    return f"Quest #{number}"


def link_shape_ok(kind: str, from_kind: str, to_kind: str | None) -> bool:
    """to_kind None means the party, allowed only for attitude."""
    shape = _SHAPES.get(kind)
    if shape is None or from_kind not in shape[0]:
        return False
    return kind == "attitude" if to_kind is None else to_kind in shape[1]


def ancestors(entry, by_id: dict) -> list:
    """Parents from the nearest up; stops on a missing id or a cycle."""
    out, seen = [], {entry.id}
    pid = entry.parent_id
    while pid is not None and pid in by_id and pid not in seen:
        seen.add(pid)
        out.append(by_id[pid])
        pid = by_id[pid].parent_id
    return out


def check_parent(entry_id: int | None, parent_id: int, by_id: dict) -> None:
    parent = by_id.get(parent_id)
    bad = (
        parent is None
        or parent.kind != "place"
        or parent_id == entry_id
        or (entry_id is not None and any(a.id == entry_id for a in ancestors(parent, by_id)))
    )
    if bad:
        raise HTTPException(status_code=422, detail="invalid_parent")


def entry_visible(e, is_gm: bool) -> bool:
    return is_gm or e.revealed_at is not None


def link_visible(link, by_id: dict, is_gm: bool) -> bool:
    if is_gm:
        return True
    src = by_id.get(link.from_id)
    dst = by_id.get(link.to_id) if link.to_id is not None else None
    if src is None or not entry_visible(src, False):
        return False
    if link.to_id is not None and (dst is None or not entry_visible(dst, False)):
        return False
    if link.kind in ("member", "attitude"):
        return link.revealed_at is not None
    return True


def steps_visible(quest, is_gm: bool) -> bool:
    return is_gm or (
        quest.revealed_at is not None and (quest.checklist_public or quest.quest_status != "open")
    )


def visible_parent_id(e, by_id: dict, is_gm: bool) -> int | None:
    parent = by_id.get(e.parent_id) if e.parent_id is not None else None
    return parent.id if parent is not None and entry_visible(parent, is_gm) else None
