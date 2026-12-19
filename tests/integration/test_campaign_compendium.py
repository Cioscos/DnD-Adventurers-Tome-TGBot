"""Campaign compendium: schema migration of the legacy lore/atlas tables."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from core.db.engine import _migrate_schema
from core.db.models import Base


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
