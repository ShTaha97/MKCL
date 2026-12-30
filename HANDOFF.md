# MKCL Rebuild: Handoff (read this first)

This is the entry point for any session, on any account, that continues this project.
Read this file, then [WORKFLOW.md](WORKFLOW.md) (how to work: mandatory, D-136), then `DECISIONS.md`, then `ROADMAP.md`, then go on from **Current position** below.

## Goal
Rebuild **MKCL**, the internal management system of Majaz Al-Khalij Co. Ltd. (geotechnical engineering and materials-testing lab, Al-Madinah, KSA), as a fully working **Django (backend) + React (frontend)** application. Quality targets: architecture, user flow and UX, code practices, design patterns, and a professional Arabic RTL admin design.

## Working agreement with the owner (do not break)
The full rules are in [WORKFLOW.md](WORKFLOW.md); this is the short form.
- **Never assume. Always confirm.** Every question, including task go-aheads and approvals, is asked as a survey (never plain text). Every decision is asked as a survey (multiple choice via AskUserQuestion), one at a time, and recorded in `DECISIONS.md` with the reason.
- Work **task by task**. Before starting a task, say what it is, where it lands and why, and get approval.
- A multi-agent team is used: the stronger model (Opus) for architecture, logic and review; a cheaper model (Sonnet/Haiku) for well-specified implementation. Always say which agent does what.
- An AI agent allowed to act without the owner may skip the surveys; it never skips the fixed rules in WORKFLOW.md (D-136).
- Skills to use: grill-me (decisions), frontend-design (UI direction), Playwright (end-to-end tests), tdd, domain-modeling, codebase-design, code-review, accessibility-review.

## Folder layout (root `f:\MKCL-Lab`)
| Path | What |
| --- | --- |
| `HANDOFF.md` | This file: entry point and current position |
| `DECISIONS.md` | Every question asked, options, owner's answer, reason |
| `ROADMAP.md` | Phases and task list, with status (created after scope decisions) |
| `PROGRESS.md` | Per-phase ledger: what each phase delivered and deferred |
| `WORKFLOW.md` | How to work on the project: steps and fixed rules (D-136) |
| `AGENTS.md`, `CLAUDE.md` | Short pointers that AI tools load automatically |
| `DEPLOY.md` | Step-by-step cPanel deployment, written for a deployer who may be an AI agent (D-149) |
| `backend/` | Django project |
| `frontend/` | React project |
| `PROJECT_SUMMARY.md` | Source requirements: the full behaviour of the current system (1,077 lines) |
| `MKCL_One_Project_Report.docx` | Short executive summary of the same |
| `docs/INFO.md` | Lists the inputs that give exact details: source code, 7 Excel workbooks, data export |
| `old code/mkcl-one/` | The current PHP/JS system: `mkcl-lab/` (source, `tpl/` the 7 Excel templates as base64), `docs/rebuild/*.md` (~10,800 lines of detailed rebuild specs per module), `tests/` |

## Source material: what was found (2026-12-24)
- `PROJECT_SUMMARY.md` §1–14 is the master spec. Production part: **Barcode & Reports** section (report register, PDF upload, review, final approval, QR stamping, about 7,000 reports) plus the **public verification page**. Trial part: **Internal lab ERP** (soil 10-stage workflow, plots/deeds, dispatch, driller, settlement calcs, report writing, level receipts, compaction, samples, concrete, core registry, GeoSystem tools).
- `old code/mkcl-one/docs/rebuild/` holds a detailed spec per module (00 overview … C0 shell/login/tests). Use it for exact Arabic wording, fields and formulas.
- The real customer data export is **not** in this folder. Good: it must never go into Git.
- Tooling on this machine: Python 3.14, Node 24, Docker available, no pandoc, root folder is not a git repo yet.

## Current position
- [x] Read all source files.
- [x] Created HANDOFF.md and DECISIONS.md.
- [x] Decision survey round 1: D-001..D-022 answered (session 2 resumed at D-015 after the first session was cut off by an account sign-in change).
- [x] ROADMAP.md drafted (phases 0–13, task IDs, agents, proposed defaults).
- [x] ROADMAP.md approved (D-023).
- [x] P0-T01 git init done (commit 74e26fc on main; work continues on branch chore/p0-foundation). Agent: Haiku, verified by Opus.
- [x] P0-T02 written by Opus: docs/architecture.md, docs/adr/0001..0022 + README. Rendered page (owner-private): https://claude.ai/artifact/KGaiZZC2KB7U4NoWXf6sVs
- [x] Architecture approved (D-024).
- [x] P0-T03 done 2026-12-26 (Sonnet built, Opus verified): docker-compose.yml with db (postgres:16.11-alpine), redis (7.4.7-alpine), s3 (chrislusf/seaweedfs:4.59, auth on, keys from .env) and the one-shot s3-init (bucket mkcl-files). Anonymous S3 gets 403.
  - Incident: MinIO images vanished, so SeaweedFS replaces it (D-025).
  - Incident: C: was 100% full and Docker went read-only. Docker's disk image now lives at F:\DockerDesktopWSL (moved by the owner, then a reboot). C: has ~16 GB free.
- [x] P0-T03 extras kept and MinIO images removed (D-026). Backend runs in Docker (D-027).
- [x] P0-T04 done 2026-12-27 (Opus tests first, Sonnet built, Opus reviewed): backend/ Django 5.2.20 + DRF + drf-spectacular + django-storages (SeaweedFS) + Celery 5.7. Image python:3.13.18-slim-trixie with uv 0.14.0. Compose services backend, worker and beat. /api/v1/health/ is live. 19 tests pass, 100% coverage on apps/, ruff + strict mypy clean, `check --deploy` clean.
  - Review fix: the Celery queues shared one routing key, so every job reached all three queues. Fixed, and a regression test was added.
- [x] HSTS switches off by default (D-028). Vite runs on Windows (D-029).
- [x] P0-T05 done 2026-12-27 (Opus tests first, Sonnet built, Opus reviewed): frontend/ React 19.3 + TS 6.0 strict + Vite 8 + Mantine 9.9 (RTL) + React Router 7 + TanStack Query 5 + orval 8.55 client (per-resource, from Django schema) + i18next AR/EN. 20 tests pass. tsc, eslint (0 warnings), prettier and build are clean. The Vite proxy was checked live.
  - Review notes: the Vite proxy keeps the Host header (changeOrigin false), otherwise Django's CSRF check rejects POSTs. Verify this with the real login in P1. drf-spectacular SCHEMA_PATH_PREFIX is set so the client is split per resource.
  - Version holds: TypeScript 6.0 (typescript-eslint needs <6.1), ESLint 9 (jsx-a11y needs <=9), orval 8.55 (8.56 was <1 day old).
- [~] P0-T06 built 2026-12-27 (Opus design brief docs/design-system.md + tests, Sonnet built, Opus reviewed): MKCL Mantine theme, tokens with tested contrast, self-hosted Plex fonts, app shell with navy rail + strata edge, ReportStatusBadge (verbatim Arabic), light/dark toggle, dev-only /design showcase. 67 tests pass, all gates are clean.
- [x] P0-T06 approved and closed (D-031..D-034, commit d37e8b1). Review page: https://claude.ai/artifact/EMFsr4gv9qhMH1QzCU8Gkm
- [x] P0-T07 done 2026-12-27 (Opus smoke spec first, Sonnet built, Opus reviewed): Playwright 1.66.1, projects ar-rtl and en-ltr, Chromium in C:\PlaywrightBrowsers. Auto fixtures set the language and light scheme and fail on any console error. globalSetup fails fast if the backend is down. Visual baselines are committed (Windows-rendered). 16 e2e tests are stable with 2 workers.
  - Review fix: the health check built a new boto3 session per call (~0.2 s CPU), which made e2e flaky under parallel load. The S3 client is now cached and the endpoint takes 0.036 s; a regression test was added.
- [x] P0-T08 done 2026-12-27 (Opus spec, Sonnet built, Opus reviewed): root package.json with Node task scripts. Commands: `pnpm bootstrap | dev | check | test | lint | format | e2e | api [--check] | stack:up | stack:down | stack:logs | diagnose`. `pnpm check` is the full D-018 gate in 13 steps, including coverage floors (backend apps/ >= 90 %, frontend lines >= 90 %).
  - Review fixes: `doctor` (a pnpm built-in) was renamed to `diagnose`, the coverage floors are now enforced, and the e2e setup message points to `pnpm stack:up`.
- [x] **PHASE 0 COMPLETE** (2026-12-27) on branch `chore/p0-foundation`.
- [x] Phase 0 accepted and merged to main (D-037). Phase 1 decisions: first admin by command line only (D-038); seed roles only, no people (D-039); password rules (D-040).
- [x] P1-T01 User model: legacy PHP bcrypt hashes, `password_version`, password rules, `pnpm admin:create` (D-041..D-043).
- [x] P1-T02 sign-in API: `/api/v1/auth/{csrf,login,logout,me,password}/`, session limits, the 4 throttles (also on password change), the temporary-password gate, and the error format `{code, detail, fields?}` (D-044, D-045).
- [x] P1-T03 roles and permissions: app `apps.access`, 49 codes and 30 default roles (`docs/permissions.md`), `requires(...)`, `/api/v1/access/` roles admin API, no-escalation rule, and `permissions` in "who am I" (D-046..D-051).
- [x] P1-T04 audit log and secrets: `AuditEvent` is append-only (DB triggers) and records the full security trail. A lockout is recorded once, when it starts. `GET /api/v1/audit/events/`. `apps.core.secrets` uses Fernet with `MKCL_SECRETS_KEY` (rotatable; `pnpm bootstrap` generates it) (D-052..D-054).
- [x] P1-T05 counters and text helpers: `apps.core.counters` (`allocate`, `peek`, `raise_to`, `year_code`) and `apps.core.text` (`search_key`, `phone_key`, `looks_like_phone`, `plot_key`, `to_latin_digits`) (D-055..D-057).
- [x] P1-T06 file storage: `/api/v1/uploads/` chunked upload (with a 5 open uploads per user limit), `StoredFile`, `apps.core.files.store_bytes`/`stream_file` (downloads streamed, D-059), and expiry cleanup in Celery beat (D-058, D-059).
- [x] P1-T07 request guards: `RequestGuardMiddleware` enforces the 16 MiB body limit, same-origin writes, `X-MKCL: 1` and the API safety headers and CSP, and returns JSON 404/500. `apiFetch` sends `X-MKCL`. Test clients add it through the root `backend/conftest.py` (D-060..D-062).
- [x] P1-T08 notifications: app `apps.notifications`, `notify(...)` after commit, `KINDS`, last 100 per user, and `/api/v1/notifications/` (list, unread-count, read-all with `up_to`) (D-063..D-065). Nothing is polled in the background; the architecture doc is aligned with this.
- [x] P1-T09 frontend: sign-in (split strata panel), forced and own password change, section chooser (`mkcl.section`), guarded routes, shell menus from `/auth/me` permissions, notifications badge (refresh on actions and focus) and screen (read-all `up_to`), ar/en texts for every error code (`src/i18n/errors.ts`). Screens approved (D-069); health badge keeps its 30 s check (D-070).
- [x] P1-T10 admin: users API `/api/v1/users/` (list/search, add with one-time temporary password, edit, suspend/reactivate, new temporary password, role options) and screens for users, roles and permissions, and the audit log (D-071..D-074). Review found an escalation path; closed by D-075 (to manage someone you must hold all their permissions; `manageable` on each user). Screens approved (D-076).
- [x] P1-T11 e2e and acceptance: `manage.py e2e_seed` (dev only, D-078), `/auth/me` 204 for visitors (D-079), Playwright signs in for real; `e2e/phase1.spec.ts` covers sign-in, chooser, add user → temporary password → forced change → suspension, and the request guards through the Vite proxy. 26 e2e tests.
- [x] Phase 1 closed and merged to main (D-080).
- [x] P2-T01 master-data model: app `apps.master` (Customer with fixed code and encrypted ID/CR, EngineeringOffice, Plot unique by normalised city + key with owner chain and approval, Project), services with audit, delete-or-archive, shared `master.*` permissions replacing the barcode codes (D-082..D-099).
- [ ] **Now:** Fast mode (D-107..D-109; cPanel active, D-108..D-113, D-120). Committed: P2, P3, P4, P5, P6 (backend + screens + F1 fixes), P7-T02 settlement engine and P7 soil office work (description to stamped report), thin P8 level receipts, P9 samples, P10 compaction, P11 concrete and P12 geo tools, with phase-end e2e (decisions to D-148; D-148 lists the defaults taken for later review). Two-day version done. Then: rename to "MKCL" (D-135), WORKFLOW.md + AGENTS.md + CLAUDE.md (D-136), DEPLOY.md rewritten for an outside deployer and `pnpm release` (D-149). Next: the redesign (D-145), then Phase 13 hardening. Deploying: `pnpm release`, then hand the zip and DEPLOY.md to the deployer. PROGRESS.md is the per-phase ledger.
- [ ] **Queued (owner, D-145):** redesign the look, starting from the old system's design, which the owner prefers. (D-135 rename and D-136 workflow docs are done.)

## Quick start for a new session
1. `pnpm diagnose`: is the environment OK? Docker running, disk space.
2. `pnpm stack:up`, then `pnpm dev` (http://127.0.0.1:5173).
3. `pnpm check` before calling any task done (D-018).
4. Create the first admin (stack up; command line only, D-038): `pnpm admin:create --username <name> --display-name "<name>"`.

## How to resume
1. Read the four files above.
2. Look at the last answered decision in `DECISIONS.md` and the first open item in **Current position**.
3. Continue the survey or the task from there. Do not redo answered decisions unless the owner asks.
