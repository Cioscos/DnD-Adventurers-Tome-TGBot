# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Environment rule — NEVER run `uv sync` from WSL

The repository lives on a Windows drive (`C:\Users\Claudio\PycharmProjects\dnd_bot_revamped`). The user runs Python commands from **Windows** (PowerShell / native `uv`), so the `.venv` must be created by the Windows `uv`. If you run `uv sync` from inside WSL, the resulting `.venv` contains Linux-only symlinks (e.g. `lib64`) that Windows `uv` cannot remove or reuse — the next `uv run` from Windows fails with:

```
error: failed to remove file `...\.venv\lib64`: Accesso negato. (os error 5)
```

**Rules for Claude Code running inside WSL:**

- Do **NOT** run `uv sync`, `uv run`, `uv venv`, or any command that creates/modifies `.venv` (includes `uv run python ...`, `uv run pytest`, `uv run uvicorn ...`).
- For Python verification, ask the user to run the command in their Windows shell instead — or use an ephemeral throwaway path (e.g. `UV_PROJECT_ENVIRONMENT=/tmp/venv uv sync`) that never touches the repo's `.venv`.
- If `.venv` already got corrupted from a WSL sync, tell the user to clean it with `wsl rm -rf .venv` (or `Remove-Item -Recurse -Force .venv` in PowerShell) and re-run `uv sync` from Windows.

## Running the Bot

```bash
# Uses uv (not pip). Install uv: https://docs.astral.sh/uv/
uv sync
# Create .env with BOT_TOKEN (required), DEV_CHAT_ID (optional), DB_PATH (optional)
uv run python -m bot.main
```

## Running the API

```bash
# From repo root (same venv as bot — all deps in pyproject.toml)
uv sync
uv run uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

## Running the Frontend (dev)

```bash
cd webapp
npm install
# Create webapp/.env.local with VITE_API_BASE_URL=http://localhost:8000
# (use printf to avoid UTF-16 encoding issues on Windows: printf 'VITE_API_BASE_URL=http://localhost:8000\n' > .env.local)
npm run dev
```

## Local Development (no Raspberry Pi)

### First-time setup
Make sure `.env` contains `DEV_USER_ID=<your_telegram_id>` and `webapp/.env.local` points to localhost:

```
# .env
DEV_USER_ID=<userID>   # bypasses Telegram auth — your Telegram user ID

# webapp/.env.local
VITE_API_BASE_URL=http://localhost:8000
```

Both files are already configured this way if you cloned the repo and haven't changed them.

### Starting the stack
```bash
# Terminal 1 — FastAPI (port 8000, auto-reload)
uv run uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — React dev server (port 5173, HMR)
cd webapp && npm run dev
```

Then open **http://localhost:5173/** in any browser. No Telegram required.

The API creates `data/dnd_bot.db` automatically on first startup (tables are created via `Base.metadata.create_all` **and** schema migrations run via `_migrate_schema`). The bot is optional — you only need it if you're working on bot commands.

---

## Before Committing webapp Changes

When you edit files under `webapp/src/` you must rebuild `docs/app/` before committing, otherwise GitHub Pages will serve a broken or stale build.

**Use the helper script — it handles everything automatically:**

```bash
cd webapp && npm run build:prod
# then:
git add webapp/src/          # (and any other changed source files)
git commit -m "feat: ..."
```

`npm run build:prod` (`webapp/scripts/build-prod.mjs`) does in one shot:
1. Switches `.env.local` to the production API URL (`https://api.cischi.dev`)
2. Runs `tsc && vite build` (fails fast on TypeScript errors)
3. Restores `.env.local` to `http://127.0.0.1:8000` (even on error, via `try/finally`)
4. Runs `git add docs/app/` so the build output is staged and ready

Do **not** commit `.env.local` — it is gitignored.

The script restores `.env.local` to `http://127.0.0.1:8000` (the host literal the local dev setup expects — important for FastAPI bind on `127.0.0.1`), so no manual rewrite is needed after `build:prod`.

Open a PR from your feature branch → merge → Pages redeploys automatically.

---

## Deploy (Raspberry Pi)

```bash
# One-shot deploy — stops 3 services, git pull, uv sync, restarts
./deploy/deploy.sh
```

Services managed: `dnd_bot.service`, `dnd-api.service`, `cloudflared.service`

Service files: `api/dnd-api.service`, `deploy/cloudflared.service`
Pi user: `cioscospi` | Project path: `/home/cioscospi/Programs/dnd_bot_revamped`

### Cloudflare Tunnel
Persistent named tunnel `dnd-api` → exposed at **`https://api.cischi.dev`**
One-time setup script: `deploy/setup-cloudflare-tunnel.sh`

## Testing & Linting

A partial test suite **and** a frontend linter are configured. Coverage is currently focused on the **homebrew rules engine**, not the whole app — treat green tests as a safety net for that area, not full-app assurance.

- **Backend (pytest)** — configured in `pyproject.toml` (`[tool.pytest.ini_options]`: `asyncio_mode = "auto"`, `testpaths = ["tests"]`; deps `pytest`, `pytest-asyncio`, `pytest-xdist`). Tests live under `tests/` (`integration/`, `e2e/`, `services/`), mostly covering the homebrew engine. **Run from Windows only** — never `uv` from WSL (see the rule at the top): full suite in parallel with `uv run pytest -n auto`; single files without `-n` (e.g. `uv run pytest tests/integration/test_x.py -q`). The integration DB fixture copies a schema built once per process instead of running `create_all` per test.
- **Bug catalog (`caccia-bug` skill)** — permanent checks with ids `CB-…` in `tests/caccia/` (pytest, inventory script `uv run python -m tests.caccia.inventario verifica`), `webapp/tests/unit/caccia/` (Vitest) and `webapp/tests/e2e-playwright/caccia/` (`npm run test:caccia`). Every confirmed bug becomes a check; user decisions on ambiguous behavior go in `tests/caccia/decisioni.md`.
- **Frontend E2E (Playwright)** — `webapp/playwright.homebrew.config.ts` + specs in `webapp/tests/e2e-playwright/homebrew/`. Runnable from WSL or Windows: `cd webapp && npm run test:homebrew:audit` (alias for `playwright test --config=playwright.homebrew.config.ts` with a custom audit reporter), or `npx playwright test -c playwright.homebrew.config.ts`.
- **Frontend layout check (Playwright, MANDATORY for any UI change)** — with the dev stack running (API + `npm run dev`): `cd webapp && npm run check:layout` (all routes) or `npm run check:layout -- /char/4/currency`. Runs at 360 and 412 px in dark theme and fails on elements spilling out of their box (`SFORA`), controls from different groups closer than 4 px (`ATTACCATI`), touch targets under 44×44 (`PICCOLO`) and controls still under the dice FAB at the end of the page, with a simulated Telegram inset (`COPERTO`). jsdom tests can't see layout: this is what catches what only showed up on the phone. Test with realistic data (4-digit coins, long names) and mark intentional exceptions in the code with `data-layout-ok="reason"`. `SHOTS=<dir>` also saves screenshots.
- **Frontend lint (ESLint)** — `cd webapp && npm run lint` (`eslint . --ext ts,tsx --report-unused-disable-directives --max-warnings 0`).
- No backend linter/formatter (ruff/black/mypy) is configured.

## Code Navigation (LSP)

Language servers are configured for this project: Pyright for `.py` and typescript-language-server for `.ts`/`.tsx`/`.js`/`.jsx`. Use the `LSP` tool for code intelligence instead of grep when the question is about symbols: `goToDefinition`, `findReferences` (every caller before changing a function), `hover` (types and signatures), `documentSymbol`, `workspaceSymbol`, `incomingCalls`/`outgoingCalls`. Use grep for text, strings, i18n keys and config. Subagents should do the same.

Local setup (Windows): the plugins are `pyright-node-lsp@local-lsp` and `typescript-node-lsp@local-lsp` (local marketplace in `~/.claude-personal/local-lsp`), which start the servers through `node` because Claude Code cannot launch npm's `.cmd` shims. The official `pyright-lsp` and `typescript-lsp` are disabled for that reason. The TypeScript server uses its own TypeScript 5.9 copy in `local-lsp/tsserver`, since the global TypeScript 7 has no `tsserver.js`. If the `LSP` tool says "not found or is in an unsafe location", check that these plugins are enabled and run `/reload-plugins`.

## Architecture Overview

Four-package system:

1. **Telegram Bot** (`bot/`) — pure D&D 5e wiki navigator over the public GraphQL API. Handles `/start`, `/about`, `/stop`, `/unsubscribe`, `/subscribe`. Only writes the `bot_users` table. Entry point: `bot/main.py`.
2. **FastAPI Backend** (`api/`) — REST API for all character CRUD and game sessions. Owns the SQLite DB lifecycle (create + migrate in `lifespan`). Runs on the Raspberry Pi, exposed via Cloudflare Tunnel.
3. **React Mini App** (`webapp/`) — Telegram Mini App (WebApp) for full character sheet management. Builds to `docs/app/`, served by GitHub Pages.
4. **Shared core** (`core/`) — SQLAlchemy models/engine, static D&D data tables, and helpers used by both `api/` and the bot's deploy scripts. No Telegram- or FastAPI-specific code here.

### Bot commands
- `/start` — private chat; welcome message with an inline button into the wiki (Mini App is opened via the BotFather menu button)
- `/about` — private chat; bot info + website link
- `/stop` — no-op response (kept for UX symmetry when users type it mid-interaction)
- `/unsubscribe` / `/subscribe` — private chat; turn new-version announcements off/on (`bot_users.announcements`). `/start` never re-enables them
- Wiki navigation — inline `CallbackQueryHandler` over `NavAction` payloads; no `/wiki` command, the user enters via the `/start` button

### Mini App URL
`https://cioscos.github.io/DnD-Adventurers-Tome-TGBot/app/` (HashRouter, built to `docs/app/`)

## Character Menu (Mini App)

The character hub at `/char/:id` is a **3-screen swipeable carousel** rendered by `<CharacterSwiper>` (`webapp/src/components/character/`):

1. **HeroScreen** — info snapshot (name, class/race, AC, HP, XP, stats, conditions, passive abilities, spell slots summary, class progression preview)
2. **EquipmentScreen** — Vitruvian paper-doll with 11 D&D 5e equipment slots (head, neck, cloak, body, hands, ring1, ring2, feet, main_hand, off_hand, ammunition)
3. **MenuScreen** — sub-page navigation grid (Combat / Magic / Skills / Equipment / Character / Tools)

`CharacterMain.tsx` is a thin wrapper: data fetch + Suspense + header + `<CharacterSwiper>`. The swiper uses framer-motion `drag="x"` on a `motion.div` track with `useMotionValue` for finger-1:1 tracking and snap-on-release. Requires `LazyMotion features={domMax}` (see Frontend conventions).

### Equipment slot system

- Backend: `EquipmentSlot` enum (`core/db/models.py`), `Item.equipment_slot` column, `EQUIPMENT_SLOT_COMPAT` mapping in `api/services/equipment.py` (item_type → allowed slots).
- The `PATCH /characters/{id}/items/{item_id}` endpoint is slot-aware: when an item is equipped with a slot, `swap_slot_occupant()` atomically displaces any prior occupant (clearing its `is_equipped` and `equipment_slot`). The displaced item's AC contribution (armor base AC, shield bonus) is also reset.
- Frontend mirror: `webapp/src/lib/equipmentSlots.ts` contains `ITEM_TYPE_TO_SLOTS` (must stay in sync with backend) plus per-slot lucide placeholder icons.
- Items with `is_equipped=true, equipment_slot=NULL` are legacy data (created before the slot column existed). They don't render on the paper-doll; user re-equips them via the slot picker.

### Class progression key bridge

`webapp/src/data/class-progression.json` keys are Italian title-case (`Barbaro`, `Mago`, ...), but `CharacterClass.class_name` in the DB is the canonical English lowercase key (`barbarian`, `wizard`, ...). The bridge lives in `webapp/src/lib/classProgression.ts` — use `progressionRows(className)` instead of indexing the JSON directly. Both `<ProgressionPreview>` and the multiclass `LevelUpModal` go through this helper.

## Navigation Model

Wiki navigation uses PTB's `arbitrary_callback_data` with a single frozen dataclass `NavAction` (`bot/models/state.py`). The whole object is kept in an in-process LRU cache; Telegram only sees the UUID.

The only callback handler is `bot.handlers.wiki.navigation_callback` — see `bot/main.py`.

## Key Patterns

### Adding a New Wiki Category

1. Add a `MenuCategory(type_name, label, emoji)` to `MENU_CATEGORIES` in `bot/schema/registry.py`.
2. Optionally add a `_format_<type>()` function in `bot/handlers/wiki_formatters.py` and register it in `_FORMATTERS`. Without one, the generic formatter applies.

### Adding a New API Endpoint

1. Create/extend a router in `api/routers/`.
2. Add Pydantic schemas in `api/schemas/`.
3. Use `user_id: int = Depends(get_current_user)` for auth — every endpoint must verify ownership.
4. Register the router in `api/main.py` with the correct prefix.
5. For endpoints that return a `Response` subclass (`FileResponse`, `StreamingResponse`), use `response_model=None` and omit the return type annotation — FastAPI cannot introspect these types.
6. For multipart file uploads, use `Form(...)` and `File(...)` parameters — requires `python-multipart` (already in `pyproject.toml`).

### Adding a New Mini App Page

1. Create `webapp/src/pages/<PageName>.tsx`.
2. Add a route in `webapp/src/App.tsx`.
3. Add API calls via `api` object from `webapp/src/api/client.ts`.
4. Add i18n keys to `webapp/src/locales/it.json` and `en.json`.

## Coding Conventions

### Bot
- **Async only** — use the python-telegram-bot v20+ async API throughout.
- **GraphQL queries** — always generated dynamically via `bot/dnd5e/query_builder.py`; never hardcode query strings.
- **HTTP client** — use the `DnDClient` singleton from `bot/dnd5e/client.py` (`httpx.AsyncClient`).
- **No direct DB access** — the bot does not open SQLite sessions. If you need character data in a future bot feature, go through the API rather than importing from `core/db/`. **Single exception:** the bot writes the `bot_users` table (registration on `/start`, `/unsubscribe`, `/subscribe`) only via `core/db/bot_users.py`.
- **MarkdownV2 escaping** — use `_esc()` from `bot/handlers/wiki_formatters.py` for wiki output.
- **Plain text surfaces** — inline keyboard button labels and `callback_query.answer()` toast messages are **plain text only**.
- **i18n** — call `lang = get_lang(update)` at the top of every handler. Use `translator.t("key", lang=lang)` for all strings; never hardcode text. Default language is `"it"`.
- **Logging** — use `logging` module; never `print()`.
- **Type hints** — required on all function signatures.
- **Chat-type guards** — `/start` is private-chat only.

### API
- **Auth** — every endpoint uses `Depends(get_current_user)` from `api/auth.py`. Never trust user-supplied IDs; always filter by the authenticated `user_id`.
- **Ownership check** — `_get_owned(session, Model, id, user_id)` raises 404/403 appropriately.
- **Async SQLAlchemy** — use `AsyncSession` from `api/database.py`; never sync sessions.

### Frontend
- **Auth header** — every API call includes `X-Telegram-Init-Data` header (handled by `api/client.ts`).
- **Routing** — `HashRouter` only; GitHub Pages cannot serve server-side routes.
- **State** — TanStack Query for server data, Zustand (`webapp/src/store/characterStore.ts`) for `activeCharId`, `activeScreen` (0|1|2), and `locale`. `setActiveCharId` resets `activeScreen` to 0 only when the id actually changes.
- **framer-motion features** — `webapp/src/main.tsx` mounts `<LazyMotion features={domMax} strict>`. **`domMax` is required**: `domAnimation` is missing the drag/layout/reorder plugins, so any `m.div drag="x"` (used by `<CharacterSwiper>`) is a silent no-op without it. Use `m.*` lazy components (strict mode forbids `motion.*`).
- **sendData** — do **not** use `window.Telegram.WebApp.sendData()`. It only works when the Mini App is opened via a reply keyboard button, which on Telegram Android does not provide `initData` (confirmed: `tgWebAppData` absent from hash, no native bridge events). Use the authenticated API endpoint `POST /characters/{id}/dice/post-to-chat` instead — the bot sends the message directly to the user's private chat via the Telegram Bot API.
- **Multipart uploads** — use the `requestFormData<T>()` helper in `api/client.ts` (does not set `Content-Type`; browser sets it automatically with the correct boundary). Never use the regular `request()` helper for `FormData` payloads.

## Persistence

- **Character DB**: SQLite at `data/dnd_bot.db` (override via `DB_PATH`). Owned by the API. Schema migrations run idempotently via `ALTER TABLE` in `_migrate_schema()` in `core/db/engine.py` and are triggered from the API's `lifespan` hook (`api/main.py`). Always add new columns to `_MIGRATIONS` in `core/db/engine.py` — never rely solely on `create_all`. The Telegram bot only writes `bot_users` (via `core/db/bot_users.py`).
- **Map files**: Uploaded via the webapp are stored locally at `data/maps/{char_id}/{uuid}.{ext}` (up to 10 MB, image/PDF formats). The `Map` model stores the path in `local_file_path`; Telegram-sourced maps use `file_id` instead. The `data/maps/` directory is created automatically on first upload.
- **Silhouette files**: Custom paper-doll silhouettes uploaded via the webapp are stored at `data/silhouettes/{char_id}/{uuid}.{ext}` (images only — png/jpg/webp/gif, ≤10 MB, no conversion). The `Character.silhouette_path` column stores the path (one per character; replaced on re-upload); `CharacterFull.has_custom_silhouette` exposes its presence. Served via `GET /characters/{id}/silhouette/file` (auth via `init_data` query param for `<img>`, mirroring maps). Resolution priority in the webapp: custom → class/race/gender manifest → SVG fallback.
- **Release announcements**: only when `.env` has `ANNOUNCE_RELEASES=1` (set it on the Pi only — local APIs and tests must never message users), on startup the API (`api/services/release_announce.py`) compares `changelog.json` `entries[0].version` with `app_meta.last_announced_version`; if new, it records it first and then sends the notes in a private Telegram chat to `bot_users` (announcements on) ∪ character owners, minus opt-outs. A new release therefore goes out at the first API restart after the deploy.
- **Campaign messages**: only when `.env` has `SEND_CAMPAIGN_MESSAGES=1` (Pi only — local APIs and tests must never set it), the API sends the end-of-evening recap and the 24h/1h evening reminders to Telegram.
- **Lore files**: stored at `data/lore/{campaign_id}/` (images ≤10 MB, audio ≤5 MB), served via the `init_data` query param like maps.
- **VTT link**: one `vtt_links` row per campaign (`api/services/vtt_link.py`, contract in `tabletop_dnd/docs/handoff/2026-12-20-bot-collegamento-vtt.md`). ORM listeners (`after_flush`/`after_commit`) and `record_dice` collect what changed; a background queue builds signed batches (`X-VTT-Signature`, persistent `seq`) and posts them to the VTT, never inside the request. With no links the listeners do nothing. Link codes and redeem attempts live in memory.
- **Atlas files**: `data/atlas/{campaign_id}/` (images ≤10 MB, downscaled client-side to 4096 px).
- **Bot state**: `data/persistence.pkl` — stores `user_data` and the `arbitrary_callback_data` LRU cache across restarts.

## Notable API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/characters/{id}/death_saves/roll` | Roll 1d20 for death save (D&D 5e rules: nat 20 = revive, nat 1 = 2 failures) |
| `POST` | `/characters/{id}/dice/post-to-chat` | Send a dice result to the user's private Telegram chat via the Bot API (replaces `sendData()`) |
| `DELETE` | `/characters/{id}/dice/history` | Clear the character's dice roll history |
| `POST` | `/characters/{id}/maps/upload` | Upload a map image from the webapp (multipart/form-data: `zone_name` + `file`) |
| `GET` | `/characters/{id}/maps/{map_id}/file` | Serve map file — local disk if `local_file_path` set, else Telegram proxy |
| `GET` | `/characters/{id}/export` | Export the character as JSON (`/export/send` posts it to the user's chat) |
| `POST` | `/characters/import` | Import an exported character (validated; `/characters/{id}/duplicate` clones one) |
| `GET` | `/characters/{id}/turn-state` | Turn view: action economy, durations, concentration, active conditions |
| `POST` | `/characters/{id}/rounds/tick` | Advance one round: decrement condition/concentration durations |
| `POST` | `/characters/{id}/items/{item_id}/charges` | Spend/restore magic item charges |
| `POST` | `/characters/{id}/items/{item_id}/cast` | Cast a spell granted by an item (consumes charges) |
| `POST` | `/characters/{id}/choices/{choice_id}/resolve` | Resolve a pending level choice (ASI or feat) |
| `*` | `/characters/{id}/companions[...]` | Familiars, companions, summons and wild shape (CRUD, activate/deactivate, hp, attack) |
| `*` | `/campaigns/{id}/lore[...]` | GM lore and compendium: GET/POST/PATCH/DELETE with entry kinds (lore, npc, organization, place, quest, loot), quest steps (`/steps`), links between entries (`/links`), reveal/hide, image/audio upload and file |
| `*` | `/campaigns/{id}/atlas[...]` | Campaign atlas: maps (upload, rename, reveal/hide, image), markers (CRUD, visibility) and custom marker types |
| `GET` | `/sessions/{id}/recap` | End-of-evening recap with statistics |
| `POST` | `/share/recap/{session_id}` | GM shares the recap in the group chat |
| `*` | `/campaigns/{id}/schedule[...]` | Calendar of real evenings (GET/POST/PATCH/DELETE) with Telegram reminders |
| `GET` | `/characters/{id}/notes/campaigns` | Campaigns usable to link/filter journal entries |
| `*` | `/vtt/link[...]` | Virtual tabletop link (Bearer `linkToken`, not Telegram auth): redeem a code, snapshot, portraits, unlink, next/prev turn. The GM side is `/campaigns/{id}/vtt-link[/code]` |

### D&D 5e Rule Compliance Notes
- **Death save roll**: nat 20 → revive with 1 HP + reset saves; nat 1 → 2 failures; 10+ → 1 success; 2-9 → 1 failure
- **Rests and concentration (D8)**: the short rest keeps concentration, the long rest ends it
- **Rests by edition**: rest refused (409 `rest_needs_hp`) at 0 HP (long rest; 2024 also short rest); `last_long_rest_at` + 409 `long_rest_too_soon` under 24 h (2014) / 16 h (2024) unless `confirm_early`; hit dice regained on a long rest: half (min 1) in 2014, all in 2024; hit die heals roll + CON, minimum 0 (2014) / 1 (2024) via `apply_heal`; `interrupted` (2014 long: no benefits; 2024 long: short-rest benefits; 2024 short: none); `ate_and_drank=false` blocks the exhaustion reduction in 2014. `/rest` no longer heals: healing is `POST /hit_dice/spend`
- **HP above 0 resets death saves**: HEAL/SET_CURRENT automatically clears death saves when HP crosses from 0 to positive
- **Long rest includes short-rest resources**: long rest restores abilities/resources with `restoration_type` of `long_rest` OR `short_rest`
- **d20 modes**: advantage/disadvantage on all d20 rolls (skills, saves, initiative, death saves); advantage and disadvantage cancel out
- **Damage types**: resistance halves, vulnerability doubles, immunity zeroes damage before it hits HP
- **Durations**: conditions and concentration expire after a round count, decremented by `rounds/tick`
- **Wild shape**: damage beyond the beast form's HP carries over to the normal form; a form at 0 HP ends

### Class rules by edition (2014 / 2024)
- Every character has `Character.rules_edition` (`"2014"` default, `"2024"`): class features, rests and spells follow that edition. Existing characters stay 2014 until switched; 2024 Beyond imports set it.
- Feature catalog: `core/rules/catalog/y2014/` and `y2024/` (one module per class and per subclass group), built from the types in `core/rules/types.py` (`OnUse` for usable features, `RollOptionSpec` for choices offered on a roll, `StateSpec` for timed states). No DB access in `core/`: the API attaches what the rules need to the character before evaluating them.
- Roll options (reactions, rerolls, damage reductions, spend-a-resource prompts): `core/rules/roll_options.py`. `_spend` pays, `refund_spent` undoes from the spent tokens; options paid by another character (`for_ally`) are spent and refunded on the donor's row with atomic UPDATEs (`api/services/session_allies.py`).
- Party effects (auras, temp HP or healing to an ally, a companion's Gift of the Protectors) only reach characters seated in the same active evening, verified by the server (`attach_party`); outside an evening the result is text for the GM.
- Condition removal by features and spells goes through `core/rules/condition_removal.py` (one `removal {targets, conditions}` contract; spells recognised by name it/en).
- Starting equipment per edition: `core/rules/starting_equipment.py` (inserted into the inventory, no mechanical effect).
- Spell catalog: `core/rules/catalog/spells/` (one entry per spell, both editions), evaluated by `core/rules/spell_effects.py`; `api/services/spell_effects.py` applies casts to the caster and to targets seated in the same active evening as `spell:<key>` states, which end with their duration, with the caster's concentration, or on undo. Rules follow the caster's edition; spells without an entry stay text.
- Homebrew rules that model a feature the catalog now automates must be turned off, or the effect applies twice.

## i18n

### Bot
- Locale files: `bot/locales/it.yaml` (default) and `bot/locales/en.yaml`.
- `Translator` singleton in `bot/utils/i18n.py` with a hot-reload watcher.
- Language detected from `update.effective_user.language_code`.

### Frontend
- Locale files: `webapp/src/locales/it.json` (default) and `en.json`.
- Language detected from `window.Telegram.WebApp.initDataUnsafe.user.language_code`.

## GitHub Pages

`docs/` contains a Jekyll site at `https://cioscos.github.io/DnD-Adventurers-Tome-TGBot`. The `docs/app/` directory is the React build output — **not** excluded from Jekyll (static files are copied as-is). Always use `{{ '/path' | relative_url }}` for Jekyll asset/internal links.

The GitHub Actions workflow `.github/workflows/deploy-webapp.yml` runs a build check on `webapp/**` changes (supports `workflow_dispatch` for manual trigger). The `docs/app/` build output must be committed manually to the branch before merging, as direct pushes to `main` are blocked by branch protection (free plan — no bypass available).

**To update the webapp:**
1. Update `webapp/.env.local` if needed (`VITE_API_BASE_URL=https://api.cischi.dev`)
2. `cd webapp && npm run build` → outputs to `docs/app/`
3. `git add docs/app/ && git commit -m "chore: update webapp build"`
4. Push branch → open PR → merge → Pages redeploys automatically

GitHub Secret `VITE_API_BASE_URL` must be kept in sync with the tunnel URL (`https://api.cischi.dev`) for CI builds.

## Changelog & Release (MANDATORY per ogni sviluppo)

L'app espone le **note di versione** in-app: la home (`CharacterSelect`) mostra `v<version>` cliccabile → pagina `/changelog` (`webapp/src/pages/Changelog.tsx`). L'unica **fonte di verità** è `webapp/src/data/changelog.json` (voce più recente in `entries[0]`, ogni categoria bilingue `it`/`en`). Il helper `webapp/src/lib/version.ts` espone `currentVersion()` / `changelog`.

Versioning **SemVer guidato da label PR** (`release:major|minor|patch`). Due workflow in `.github/workflows/`:
- `changelog-check.yml` (su PR → main): **fallisce** se manca la label, se la voce in testa non vale `ultimo_tag + label`, se la data non è `YYYY-MM-DD`, se la voce è vuota, o se `package.json`/`pyproject.toml` non combaciano. Logica in `.github/scripts/changelog.mjs` (`check`). Caso bootstrap: senza tag preesistenti la versione seed è accettata così com'è.
- `release-on-merge.yml` (al merge in main): crea **tag `v<version>` + GitHub Release** dal corpo di `entries[0]` (`changelog.mjs notes`). Solo tag/release, niente push su `main` → compatibile con la branch protection. Idempotente.

**Checklist quando completi uno sviluppo, PRIMA di aprire la PR:**
1. Decidi il bump (`major`/`minor`/`patch`) rispetto all'ultimo tag rilasciato.
2. Aggiungi una nuova voce in testa a `entries` in `changelog.json`: `version` (nuovo numero), `date` (oggi, `YYYY-MM-DD`), e `added`/`improved`/`fixed` con testi **it + en**.
3. Allinea `webapp/package.json` → `version`, `pyproject.toml` → `version` **e `uv.lock`** (la riga `version` sotto `[[package]]` con `name = "dnd-bot-revamped"`) allo stesso numero, includendoli nello stesso commit del bump. `uv.lock` va modificato **a mano con Edit** (progetto `virtual`: la versione è testo puro, nessun hash da ricalcolare) — non eseguire `uv lock`/`uv sync` da WSL (corrompe il `.venv` Windows). Se lo dimentichi, un `uv run` da Windows riallineerà `uv.lock` più tardi lasciando una modifica orfana non committata (drift osservato: `uv.lock` fermo a una versione vecchia per molte release).
4. Applica alla PR la label `release:<kind>` corrispondente (le 3 label vanno create una volta nelle impostazioni del repo).

Lo script è testabile in locale (non tocca `.venv`): `node .github/scripts/changelog.mjs check <ultimoTag> <kind>`.

## Webapp Knowledge Base

`docs/webapp-audit/` contiene la knowledge base completa della Mini App: report dettagliato per ogni pagina/feature con flussi testati, findings (bug / UX / migliorie), screenshot ed endpoint API chiamati. Generata tramite audit Playwright end-to-end. **Leggere `docs/webapp-audit/00-index.md` prima di qualsiasi modifica significativa al frontend** — copre tutte le 23 route, modal, e workflow del personaggio.

Il roll-up dei findings 🔴/🟠 (bug e regressioni) è in `docs/webapp-audit/known-issues.md`. Lo stato del personaggio fixture creato durante l'audit è documentato in `docs/webapp-audit/fixture-character.md`.

## Design Context

`DESIGN.md` (visual tokens in Stitch-format frontmatter, palette, typography, elevation, components, do's and don'ts) and `DESIGN.json` (machine-readable sidecar — tonal ramps, motion springs, full component CSS consumed by `impeccable`'s live panel and design-aware tooling) at the project root govern visual design decisions for the Mini App. Read `DESIGN.md` before any frontend code change in `webapp/`.

When editing `webapp/`, honor the named rules in DESIGN.md by name: **Gold Leaf**, **Two Inks**, **Semantic Triad**, **Inscription**, **Tabular Numerics**, **No Gradient Text**, **Warm-Shadow**, **Halo-as-Signal**.

To regenerate after major design drift, run `$impeccable document` (DESIGN.md + DESIGN.json).

# General rules

1. Always ask for clarification if the user's request is ambiguous or incomplete. Never make assumptions about what they want.
2. Always work on a feature branch, never directly on main.
3. Use Context7 MCP server when it makes sense.
4. Brainstorming/spec docs from the superpowers skills live under `docs/superpowers/` (and `.superpowers/`), both gitignored. They are **local working material — do not commit them by default**. Commit explicitly with `git add -f` only when the user asks for in-repo traceability.
5. **GitHub account: ALWAYS `Cioscos`, NEVER `cischi`**: this repo belongs to `Cioscos`. The machine also has the `cischi` account, which gets a 403 here and must never be used for this project: no push, PR, merge, release or `gh` call. Before pushing or opening a PR, check with `gh auth status` and, if `Cioscos` is not active, run `gh auth switch --hostname github.com --user Cioscos` (global for github.com: tell the user). Switching is not enough for `git push`, because Git Credential Manager keeps offering `cischi`. Push directly through `gh`'s credentials: `git -c credential.helper= -c "credential.helper=!gh auth git-credential" push`.

## Accessibility scope (webapp)

Screen reader / blind user accessibility is **not in scope** for this Mini App. The audience is sighted D&D players at the table. When auditing, critiquing, polishing, or hardening code under `webapp/`, **do not flag**:

- aria-label values that omit the underlying numeric/text value
- missing heading hierarchy (`<h1>`/`<h2>`/`<h3>` semantics)
- decorative icons missing `aria-hidden`
- missing alt text on decorative images
- missing ARIA roles on custom elements
- screen-reader tab/focus order
- missing `aria-live` announcements

Continue to flag the visual / motor accessibility issues that affect sighted users:

- color contrast (impacts low-light session-mode readability)
- touch targets <44×44 (motor accessibility)
- text too small to read at arm's length
- keyboard focus visibility (desktop users without mouse)
- icon-only chips with no reveal/discovery affordance for sighted users
