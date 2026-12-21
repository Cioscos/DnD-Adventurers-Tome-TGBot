"""FastAPI application for the D&D Bot Mini App backend.

Exposes REST endpoints for all character management features.
Authentication is done via Telegram WebApp initData HMAC verification
(see api/auth.py). Shares the same SQLite database as the Telegram bot.

Run with:
    uvicorn api.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from api.locks import character_write_lock
from fastapi.middleware.cors import CORSMiddleware

# Load .env before importing routers — auth.py reads BOT_TOKEN at module level.
load_dotenv()

from api.database import engine
from api.routers import (
    abilities,
    ally_reactions,
    atlas,
    campaigns,
    lore,
    characters,
    choices,
    classes,
    rules,
    companions,
    currency,
    dice,
    encounters,
    history,
    homebrew,
    hp,
    items,
    maps,
    notes,
    sessions,
    share,
    shares,
    silhouette,
    species,
    spell_slots,
    spells,
    stats,
    transfer,
    vtt,
)
from api.tasks.campaign_reminders import run_campaign_reminders
from api.tasks.session_cleanup import run_session_cleanup

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)  # a INFO stampa le URL di Telegram, che contengono il token del bot


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Create all tables on startup so the API works on a fresh local DB
    # without needing to run the bot first. Also run migrations to add
    # columns that were added after table creation.
    if os.environ.get("DEV_USER_ID") and "1" in (os.environ.get("ANNOUNCE_RELEASES"), os.environ.get("SEND_CAMPAIGN_MESSAGES")):
        raise RuntimeError("DEV_USER_ID spegne l'autenticazione: va tolto dal .env di produzione")
    from core.db.models import Base
    from core.db.engine import _migrate_schema
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_migrate_schema)

    # Data backfill: legacy potion/scroll items -> consumable + subtype.
    from sqlalchemy.ext.asyncio import AsyncSession
    from core.db.migrations_data import backfill_consumable_types
    try:
        async with AsyncSession(engine) as _s:
            await backfill_consumable_types(_s)
    except Exception as exc:  # non-fatal: never block startup on a data backfill
        logger.warning("backfill_consumable_types failed (non-fatal): %s", exc)

    # Data backfill: action_type delle feature di classe esistenti.
    from core.db.engine import _backfill_ability_action_types
    try:
        async with engine.begin() as conn:
            await conn.run_sync(_backfill_ability_action_types)
    except Exception as exc:  # non-fatal: never block startup on a data backfill
        logger.warning("backfill_ability_action_types failed (non-fatal): %s", exc)

    # Passaggio una tantum dei personaggi esistenti ai cataloghi di classe (R33): errori registrati, mai bloccanti.
    from api.database import AsyncSessionLocal as _CatalogSessions
    from api.services.catalog_migration import migrate_catalog
    try:
        migrated = await migrate_catalog(_CatalogSessions)
        if migrated:
            logger.info("Catalog migration: %d character(s) synced", migrated)
    except Exception as exc:  # non-fatal: l'avvio non dipende dal sync
        logger.warning("catalog migration failed (non-fatal): %s", exc)

    # Cleanup best-effort delle condivisioni scadute (snapshot + file audio)
    from api.services.content_shares import cleanup_expired
    try:
        async with AsyncSession(engine) as _s:
            removed = await cleanup_expired(_s)
            await _s.commit()
            if removed:
                logger.info("Removed %d expired content share(s)", removed)
    except Exception as exc:  # non-fatal: mai bloccare l'avvio per il cleanup
        logger.warning("content share cleanup failed (non-fatal): %s", exc)

    cleanup_task = asyncio.create_task(run_session_cleanup())
    reminders_task = asyncio.create_task(run_campaign_reminders())

    # Collegamenti al VTT: chi è collegato e il battito durante le serate
    from api.services import vtt_link
    try:
        await vtt_link.load_links()
    except Exception as exc:  # non-fatal: senza elenco gli avvisi partono dal primo riscatto
        logger.warning("vtt load_links failed (non-fatal): %s", exc)
    heartbeat_task = asyncio.create_task(vtt_link.run_heartbeats())

    # Annuncio Telegram della nuova versione (background, non blocca l'avvio)
    from api.database import AsyncSessionLocal
    from api.services.release_announce import announce_latest_release, announcements_enabled
    announce_task = (
        asyncio.create_task(announce_latest_release(AsyncSessionLocal))
        if announcements_enabled() else None
    )
    try:
        yield
    finally:
        if announce_task is not None:
            announce_task.cancel()
        cleanup_task.cancel()
        reminders_task.cancel()
        heartbeat_task.cancel()
        for t in (cleanup_task, reminders_task, heartbeat_task):
            try:
                await t
            except asyncio.CancelledError:
                pass


# ---------------------------------------------------------------------------
# CORS: allow only the GitHub Pages origin (add localhost for dev)
# ---------------------------------------------------------------------------

_ALLOWED_ORIGINS = [
    "https://cioscos.github.io",
    "http://localhost:5173",   # Vite dev server
    "http://localhost:4173",   # Vite preview
]

app = FastAPI(
    title="D&D Bot API",
    description="REST backend for the D&D Bot Telegram Mini App",
    version="1.0.0",
    lifespan=lifespan,
    dependencies=[Depends(character_write_lock)],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["X-Telegram-Init-Data", "X-Dev-User-Id", "Content-Type", "Accept"],
)

# ---------------------------------------------------------------------------
# Health check (no auth)
# ---------------------------------------------------------------------------

from api.version import APP_VERSION  # noqa: E402


@app.get("/health", tags=["meta"])
async def health() -> dict:
    return {"status": "ok", "version": APP_VERSION}


from typing import Annotated
from api.auth import get_current_user


@app.get("/auth/me", tags=["meta"])
async def auth_me(user_id: Annotated[int, Depends(get_current_user)]) -> dict:
    return {"user_id": user_id}

# ---------------------------------------------------------------------------
# Register all routers
# ---------------------------------------------------------------------------

app.include_router(characters.router)
app.include_router(hp.router)
app.include_router(stats.router)
app.include_router(classes.router)
app.include_router(rules.router)
app.include_router(rules.turn_router)
app.include_router(choices.router)
app.include_router(species.router)
app.include_router(spells.router)
app.include_router(spell_slots.router)
app.include_router(items.router)
app.include_router(currency.router)
app.include_router(abilities.router)
app.include_router(notes.router)
app.include_router(maps.router)
app.include_router(silhouette.router)
app.include_router(dice.router)
app.include_router(history.router)
app.include_router(campaigns.router)
app.include_router(lore.router)
app.include_router(atlas.router)
app.include_router(sessions.router)
app.include_router(sessions.character_turn_router)
app.include_router(encounters.router)
app.include_router(share.router)
app.include_router(shares.router)
app.include_router(homebrew.router)
app.include_router(transfer.router)
app.include_router(companions.router)
app.include_router(ally_reactions.router)
app.include_router(vtt.router)
app.include_router(vtt.campaign_router)
