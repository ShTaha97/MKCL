# MKCL One

Internal management system for Majaz Al-Khalij Co. Ltd. (geotechnical engineering and materials-testing lab): a Django backend (`backend/`) and a React frontend (`frontend/`).

**Start here:** [HANDOFF.md](HANDOFF.md), then [DECISIONS.md](DECISIONS.md) and [ROADMAP.md](ROADMAP.md).

Requirements: [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) (full spec) and `MKCL_One_Project_Report.docx` (executive summary).

> `old code/` (the legacy PHP system) and any real data are deliberately **not** tracked in git.

## Start the services (development)

Requires Docker Desktop.

1. `cp .env.example .env` (first time only)
2. `docker compose up -d --wait db redis s3` then `docker compose up s3-init` (creates the bucket, then exits)
3. Check: `docker compose ps -a` shows `db`, `redis` and `s3` healthy and `s3-init` exited with code 0.

| Service | Address |
| --- | --- |
| PostgreSQL | `127.0.0.1:5432` (db `mkcl`, user `mkcl`) |
| Redis | `127.0.0.1:6379` |
| S3 API (SeaweedFS) | `http://127.0.0.1:8333`, bucket `mkcl-files` |
| SeaweedFS filer UI | `http://127.0.0.1:8888` |

Stop: `docker compose down` (data is kept). Wipe data: `docker compose down -v`.

## Backend (Django)

Runs in Docker with Python 3.13 (D-027). Dependencies are managed with uv (`backend/pyproject.toml`, `backend/uv.lock`).

Start (after `.env` exists):

```sh
docker compose build backend
docker compose up -d --wait db redis s3
docker compose up s3-init
docker compose up -d --wait backend worker beat
```

`backend` applies migrations on start. The code is bind-mounted, so `runserver` reloads on save; restart `worker` and `beat` after changing task code (`docker compose restart worker beat`). Rebuild after changing dependencies.

| Task | Command |
| --- | --- |
| Tests | `docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest` |
| Lint | `docker compose run --rm backend ruff check .` |
| Format check | `docker compose run --rm backend ruff format --check .` |
| Type check | `docker compose run --rm backend mypy .` |
| Re-lock dependencies | `docker compose run --rm --no-deps backend uv lock` |

| URL | What |
| --- | --- |
| `http://127.0.0.1:8000/api/v1/health/` | database, Redis and storage status |
| `http://127.0.0.1:8000/api/docs/` | Swagger UI (dev settings only) |
| `http://127.0.0.1:8000/api/schema/` | OpenAPI schema (dev settings only) |

## Frontend (React)

React + TypeScript + Vite + Mantine in `frontend/`. The dev server runs on the host, not in Docker (D-029).

Prerequisites: Node 24 and `corepack enable` (provides the pnpm version pinned in `frontend/package.json`).

All commands run from `frontend/`:

```sh
pnpm install
pnpm dev        # http://127.0.0.1:5173
```

The backend stack must be running (see above): Vite proxies `/api` to `127.0.0.1:8000`, so the app is same-origin and no CORS is needed (D-008).

| Task | Command |
| --- | --- |
| Tests | `pnpm test` (watch: `pnpm test:watch`, coverage: `pnpm coverage`) |
| Lint | `pnpm lint` |
| Format | `pnpm format` (check only: `pnpm format:check`) |
| Type check | `pnpm typecheck` |
| Production build | `pnpm build` (preview: `pnpm preview`) |
| Regenerate the API client | `pnpm api` |

`pnpm api` exports the OpenAPI schema from Django in Docker to `openapi/schema.json` (needs the `mkcl-backend:dev` image), then generates `src/api/generated/` with orval. Run it after any API change and commit the result; never edit the generated files. `pnpm api:schema` and `pnpm api:gen` run the two steps separately.

## End-to-end tests (Playwright)

Smoke and flow tests in `frontend/e2e/`, run in two projects: `ar-rtl` (Arabic) and `en-ltr` (English) (D-035). Chromium only for now.

One-time setup, from `frontend/`: `pnpm install`, then `pnpm e2e:install`. The browsers go to `F:\PlaywrightBrowsers`; the `e2e*` scripts set `PLAYWRIGHT_BROWSERS_PATH`, so use them instead of calling `playwright` directly.

The Docker stack must be up (see "Backend (Django)" above); the run stops at once if the health check fails. Playwright starts the Vite dev server itself, or reuses one already running on port 5173.

| Task | Command |
| --- | --- |
| Run all tests | `pnpm e2e` |
| Interactive mode | `pnpm e2e:ui` |
| Update screenshot baselines | `pnpm e2e:update` |
| Open the last HTML report | `pnpm e2e:report` |

A test also fails if the browser logs a console error or an uncaught page error.

Screenshot baselines are in `frontend/e2e/__screenshots__/` and are committed. They are rendered on Windows; other operating systems render fonts differently and will not match. After an intended visual change, run `pnpm e2e:update` and review the new images before committing.
