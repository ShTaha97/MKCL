# MKCL

Internal management system for Majaz Al-Khalij Co. Ltd. (geotechnical engineering and materials-testing lab): a Django backend (`backend/`) and a React frontend (`frontend/`).

**Start here:** [HANDOFF.md](HANDOFF.md), then [DECISIONS.md](DECISIONS.md) and [ROADMAP.md](ROADMAP.md).

Requirements: [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) (full spec) and `MKCL_One_Project_Report.docx` (executive summary).

> `old code/` (the legacy PHP system) and any real data are deliberately **not** tracked in git.

## Everyday commands

Requires Docker Desktop, Node 24 and `corepack enable` (provides the pinned pnpm). Run them from the repository root, in PowerShell, Git Bash or any other shell (D-036). The root has no dependencies of its own; each command is a small script in `scripts/`.

| Command | What it does |
| --- | --- |
| `pnpm bootstrap` | First-time setup, safe to repeat: creates `.env` if missing and generates `MKCL_SECRETS_KEY` when it is empty, builds the backend image, starts the stack, installs frontend packages and the Playwright browser |
| `pnpm dev` | Starts the stack if needed, then Vite on `http://127.0.0.1:5173`. Ctrl+C stops Vite only |
| `pnpm check` | The full Definition of Done gate (D-018): lint and type checks, missing migrations, API drift, tests, build, end-to-end. Stops at the first failure |
| `pnpm test` | Backend pytest and frontend Vitest, with coverage |
| `pnpm lint` | ruff, mypy, tsc, ESLint, Prettier (changes nothing) |
| `pnpm format` | Applies ruff fixes, ruff format and Prettier |
| `pnpm e2e` | Playwright; arguments pass through, e.g. `pnpm e2e --project=ar-rtl` |
| `pnpm api` | Regenerates the API schema and client; `pnpm api --check` only reports drift |
| `pnpm stack:up` / `pnpm stack:down` | Starts / stops the Docker services (data is kept) |
| `pnpm stack:logs` | Follows the logs, e.g. `pnpm stack:logs backend` |
| `pnpm requirements` | Rewrites `backend/requirements.txt` from `uv.lock`, for the cPanel host ([DEPLOY.md](DEPLOY.md)) |
| `pnpm release` | Builds the deployment zip in `release/` from a clean, committed tree (see [DEPLOY.md](DEPLOY.md)) |
| `pnpm roles:topup` | Adds missing permission codes to the built-in roles (add-only); `--dry-run` first |
| `pnpm diagnose` | Read-only environment report: tools, Docker, stack health, browsers, free disk space |
| `pnpm admin:create` | Creates the first administrator (the stack must be up) and asks for the password twice: `pnpm admin:create --username <name> --display-name "<name>"` |

## Services (development)

`pnpm stack:up` runs these, in order:

```sh
docker compose up -d --wait db redis s3
docker compose up s3-init                          # creates the bucket, then exits
docker compose up -d --wait backend worker beat
```

`docker compose ps -a` then shows the services healthy or running, and `s3-init` exited with code 0.

| Service | Address |
| --- | --- |
| PostgreSQL | `127.0.0.1:5432` (db `mkcl`, user `mkcl`) |
| Redis | `127.0.0.1:6379` |
| S3 API (SeaweedFS) | `http://127.0.0.1:8333`, bucket `mkcl-files` |
| SeaweedFS filer UI | `http://127.0.0.1:8888` |

Stop: `pnpm stack:down` (data is kept). Wipe data: `docker compose down -v`.

## Backend (Django)

Runs in Docker with Python 3.13 (D-027). Dependencies are managed with uv (`backend/pyproject.toml`, `backend/uv.lock`).

Start it with `pnpm stack:up` (first time: `pnpm bootstrap`). After changing dependencies, rebuild with `docker compose build backend`.

`backend` applies migrations on start. The code is bind-mounted, so `runserver` reloads on save; restart `worker` and `beat` after changing task code (`docker compose restart worker beat`).

`MKCL_SECRETS_KEY` (in `.env`; required in production) encrypts stored secrets. To replace it, put a new Fernet key first (`new,old`), run `docker compose up -d backend worker beat`, then `docker compose exec backend python manage.py rotate_secrets`, then drop the old key. Losing every key loses the stored secrets.

`pnpm test` and `pnpm lint` cover both halves. To run one backend tool on its own:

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

Start it with `pnpm dev` from the repository root. Vite proxies `/api` to `127.0.0.1:8000`, so the app is same-origin and no CORS is needed (D-008).

To run one frontend task on its own, from `frontend/`:

| Task | Command |
| --- | --- |
| Tests | `pnpm test` (watch: `pnpm test:watch`, coverage: `pnpm coverage`) |
| Lint | `pnpm lint` |
| Format | `pnpm format` (check only: `pnpm format:check`) |
| Type check | `pnpm typecheck` |
| Production build | `pnpm build` (preview: `pnpm preview`) |
| Regenerate the API client | `pnpm api` |

`pnpm api` (from the root or `frontend/`) exports the OpenAPI schema from Django in Docker to `openapi/schema.json` (needs the `mkcl-backend:dev` image), then generates `src/api/generated/` with orval. Run it after any API change and commit the result; never edit the generated files. `pnpm api:schema` and `pnpm api:gen` run the two steps separately.

## End-to-end tests (Playwright)

Smoke and flow tests in `frontend/e2e/`, run in two projects: `ar-rtl` (Arabic) and `en-ltr` (English) (D-035). Chromium only for now.

`pnpm bootstrap` installs everything needed (or, from `frontend/`: `pnpm install`, then `pnpm e2e:install`). The browsers go to `C:\PlaywrightBrowsers`; the `e2e*` scripts set `PLAYWRIGHT_BROWSERS_PATH`, so use them instead of calling `playwright` directly.

The Docker stack must be up (`pnpm stack:up`); the run stops at once if the health check fails. Playwright starts the Vite dev server itself, or reuses one already running on port 5173.

Run all tests with `pnpm e2e` from the root. The other modes run from `frontend/`:

| Task | Command |
| --- | --- |
| Run all tests | `pnpm e2e` |
| Interactive mode | `pnpm e2e:ui` |
| Update screenshot baselines | `pnpm e2e:update` |
| Open the last HTML report | `pnpm e2e:report` |

A test also fails if the browser logs a console error or an uncaught page error.

Screenshot baselines are in `frontend/e2e/__screenshots__/` and are committed. They are rendered on Windows; other operating systems render fonts differently and will not match. After an intended visual change, run `pnpm e2e:update` and review the new images before committing.
