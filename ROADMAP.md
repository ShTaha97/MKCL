# MKCL Rebuild: Roadmap and Task List

Status: **APPROVED 2026-12-24 (D-023).** Task status is tracked in the tables below.
Every decision referenced (D-xxx) is in `DECISIONS.md`. Every task follows the **Definition of Done** in D-018 and the **agent split** in D-019.

Legend: `[ ]` todo · `[~]` in progress · `[x]` done · **Agent**: O = Opus (architecture, specs, tests-first, review) · S = Sonnet (implementation) · H = Haiku (mechanical)

---

## Architecture at a glance

```
f:\MKCL-Lab
├── backend/            Django + DRF (modular monolith)
│   ├── config/         settings (12-factor, env vars), urls, celery
│   └── apps/
│       ├── core/       base models, audit log, counters, normalisers, encrypted secrets, storage, chunked upload
│       ├── accounts/   users, sessions, throttling, password version, RBAC (permissions, roles, admin API)
│       ├── masterdata/ Customer, EngineeringOffice, Plot, Project (unified, D-012)
│       ├── notifications/
│       ├── barcode/    report types, reports, versions, workflow, stamping, bulk jobs
│       ├── verification/ public verifier, tokens, legacy v.php route (D-013)
│       ├── ai/         Claude service (deed reading, header translation), rate limits (D-011)
│       ├── lab_core/   tasks, alerts, intake inbox, settings, trial flag, home dashboard
│       ├── soil/       requests, dispatch, driller logs, review, calculations, report writing
│       ├── receipts/   level receipts, visits, letters (D-015)
│       ├── samples/  compaction/  concrete/  geotools/
│       └── importer/   management command + fake-data generator (D-002)
├── frontend/           React + TS + Vite + Mantine (RTL), TanStack Query, orval client, i18next
│   └── src/ app/ (shell, routing, auth) · theme/ · i18n/{ar,en} · api/ (generated) · features/<module>/ · shared/
├── docker-compose.yml  postgres:16, redis, minio, backend, celery worker, celery beat, frontend (dev)
├── HANDOFF.md · DECISIONS.md · ROADMAP.md · docs/ (architecture, ADRs, runbook)
```

Patterns used throughout:
- **Service layer.** Views stay thin, business rules live in `services.py` and permission rules in `policies.py`, and serializers only validate shapes.
- **State machines.** Statuses are explicit transition tables. Each transition runs in one DB transaction and writes an audit event, history and notifications.
- **Numbering.** One `Counter` row per prefix, locked with `SELECT … FOR UPDATE`.
- **Contract-first.** The OpenAPI schema is generated, and the TS client is regenerated from it.

---

## Phase 0: Foundation (repo, tooling, design system)
Goal: an empty but production-grade skeleton that runs with one command and has every quality gate wired up.

| ID | Task | Agent | Deliverable |
| --- | --- | --- | --- |
| P0-T01 | Git init, `.gitignore` (old code, data, env), `.editorconfig`, README | H | repo + first commit (D-016) |
| P0-T02 | Architecture doc + ADRs for D-001..D-022 | O | `docs/architecture.md`, `docs/adr/` |
| P0-T03 | docker-compose: postgres 16, redis, minio; `.env.example` | S (O spec) | `docker compose up` healthy |
| P0-T04 | Django skeleton: settings by env, DRF, drf-spectacular, storages, Celery, ruff, mypy, pytest-django | S (O spec) | `/api/health`, `/api/schema` |
| P0-T05 | React skeleton: Vite + TS strict, Mantine, router, TanStack Query, orval, i18next (ar/en, RTL/LTR switch), ESLint, Vitest | S (O spec) | app boots in AR and EN |
| P0-T06 | **Design system / theme** (frontend-design skill): tokens, navy rail, sand accent, Plex fonts self-hosted, light/dark, table→card < 700 px, 44–48 px targets | O design + S build | `theme/`, a component showcase page |
| P0-T07 | Playwright harness: AR + EN projects, auth fixture, screenshot baseline | S | `npm run e2e` green |
| P0-T08 | One-command scripts: `make`-style tasks (setup, test, lint, schema, e2e) for Windows + Docker | S | `scripts/` + docs |

**Exit:** everything starts with one command, all gates run, and the owner signs off on the theme showcase.

## Phase 1: Platform core (identity, security, shared services)
| ID | Task | Agent |
| --- | --- | --- |
| P1-T01 | User model (keeps legacy fields: bcrypt hash compatibility, `pv`, flags, old id) | O |
| P1-T02 | Login/logout/session API: 12 h idle / 72 h absolute, password version, disabled → logout, 4 throttle counters + 429 Retry-After, constant-time for unknown users, forced temp-password change (D-008) | O tests + S |
| P1-T03 | RBAC: permission catalogue, roles, user-roles, seed of default roles (barcode 0/2/3/4/5/full/final + lab personas, lab = admin-only), admin API (D-003) | O |
| P1-T04 | Audit log (append-only, before/after), encrypted secrets store | O tests + S |
| P1-T05 | Counters + Arabic/phone normalisers (shared) | O tests + S |
| P1-T06 | File storage service: private files, SHA-256, streamed downloads, **chunked upload** (out-of-order, duplicate part, wrong hash) (D-021). The P0-T04 note (presigned URLs pointed at the internal `http://s3:8333`) is resolved by D-059: every download is streamed through Django | O tests + S |
| P1-T07 | Request guards: 17 MB body → 413, cross-origin → 403, CSRF | S |
| P1-T08 | Notifications (in-app; opening screen marks read) | S |
| P1-T09 | Frontend: login, change password, app shell (rail, menus by permission), my account, language + theme toggles | S (O UX review) |
| P1-T10 | Frontend admin: users (add, suspend, temp password), roles & permissions editor | S |
| P1-T11 | E2E + acceptance tests for this phase | S, O review |

> **P1 note (from P1-T01 review):** every password change must go through `apps.accounts.services.set_password`, which bumps `password_version` and so ends other sessions. Django's built-in admin password form does not. The Django admin is not routed today. If it is ever exposed, override that form; the users admin screen (P1-T10) must use the service.
> **P1 notes (from P1-T02 review):**
> - **P1-T10:** disabling an account must also bump `password_version`. Otherwise a session that made no request while the account was disabled would come back if it were re-enabled within the 12 h and 72 h limits.
> - **P1-T09:** after a failed sign-in, the login screen shows the generic `invalid_credentials` error, and `throttled` with the `Retry-After` wait. A user with a temporary password can still sign in as someone else.
> - **P1-T10 (from P1-T03 review):** the users API must stop a non-superuser from changing a superuser's account (temporary password, disabling, editing), just as D-050 protects a superuser's roles. Saving a role's permissions drops retired (inactive) codes from that role, which is intended.
> - **P1-T09 (from P1-T06 review):** the API sends stable error `code`s with English `detail`; the frontend shows each code's text in Arabic or English. The ar/en locale files must carry the spec's exact Arabic messages: upload codes `upload_out_of_order` → «ترتيب الأجزاء غير صحيح، أعد الرفع», `upload_expired` → «حدّث الصفحة ثم أعد الرفع», `upload_incomplete` → «الملف وصل ناقصًا أو تغيّر أثناء الرفع، أعد الرفع», `upload_bad_type` → «الملف ليس PDF صحيحًا», plus the sign-in and password codes. No backend gettext pipeline is needed.
> - **Later (first module that attaches files):** files uploaded but never attached to anything stay forever. Add a sweep for unattached `StoredFile`s older than a day, once modules reference them.
> - **P1-T09/P1-T11 (from P1-T07 review):** the code→text map also needs `request_refused` → «طلب مرفوض», `not_found` → «غير موجود» and `server_error` → «خطأ في السيرفر». The e2e sign-in test must make a real write through the Vite proxy, proving the CSRF token, the `Origin` check and `X-MKCL` end to end; today's e2e tests send no writes.
> - **P1-T11 (from P1-T09 review):** the e2e smoke suite stands in a user for `/auth/me` and the unread count (`signedIn` fixture in `frontend/e2e/fixtures.ts`); replace it with a real sign-in against the backend (an e2e user created by a setup step, never real data). A signed-out visit makes the browser log the 403 from `/auth/me/` as a console error, which the console guard will catch: decide how the sign-in e2e handles it. The build warns that the main chunk is over 500 kB; split routes when it matters.
> - **Later (from P1-T10 review):** giving a temporary password does not clear an existing sign-in lockout for that name; the person waits it out (at most the throttle window). Revisit if support asks.
> - **Later (from P1-T11 review):** each e2e run records about 3 failed sign-ins from 127.0.0.1, so roughly 10 runs within 15 minutes trip the per-IP throttle on the dev machine (wait it out). Runs leave `e2e_u<lang><time>` users (suspended) in the dev database; add a cleanup if they get in the way. Playwright traces in `frontend/test-results/` (git-ignored) contain the dev e2e passwords. The e2e test timeout is 60 s: the admin journey hashes several passwords under two workers.
> - **Accepted limits:**
>   - Parallel requests can get a few guesses past a limit, because the lock is checked before the password.
>   - Until an imported user first signs in, their legacy bcrypt check takes a different time from the dummy hash.

**Exit:** admins manage users and roles, every security acceptance test passes, and the shell looks final.

## Phase 2: Unified master data (D-012)
| ID | Task | Agent |
| --- | --- | --- |
| P2-T01 | Domain model: Customer (code, class, ID/CR permission-hidden), EngineeringOffice, Plot (key, owner chain, boundaries, approval), Project (links barcode + all lab services) | O |
| P2-T02 | APIs with search/filter/paging + policies | S |
| P2-T03 | Screens: customers, offices, plots, projects (list ↔ card, detail, create/edit) | S |
| P2-T04 | Tests + E2E | S, O review |

> - **P2 notes (from P2-T01 review):** changing `SECRET_KEY` breaks duplicate-ID matching until `rotate_secrets` recomputes `id_hash` (put this in the Phase 13 deployment runbook). Existing roles in a running database get `master.plot.edit`/`master.plot.approve` only when an admin adds them (D-098). P2-T02/T03 need error texts for `in_use`, `invalid_id_number`, `duplicate`, `invalid_plot`, `outside_ksa`, and audit labels and a filter group for `master.*`. An explicit `office: null` on a new project means no office; leaving it out uses the customer's usual office.

## Phase 3: Barcode & Reports (production-critical)
| ID | Task | Agent |
| --- | --- | --- |
| P3-T01 | Domain: report types (+ responsible users), reports (unique ci number, unique 80-bit token), versions, history, notes | O |
| P3-T02 | Workflow state machine (statuses 0–7) + per-report flags policy (`edit/editppl/upload/send/reject/final/del/reup`); engineer restrictions | O tests + S |
| P3-T03 | PDF upload/versions (live version not deletable), review, reject with reason | S |
| P3-T04 | **Server stamping** service (pypdf + reportlab + qrcode): exact layout, rotation/crop-box aware, encrypted PDF refusal (D-009) | O |
| P3-T05 | Final approval (stamp inside transaction) + bulk approve/restamp as Celery jobs with progress (D-010) | O tests + S |
| P3-T06 | Dashboard with corrected counters (D-014), "my tasks", notifications | S |
| P3-T07 | Screens: register, report detail (PDF viewer, versions, history, notes), upload, review/approve, bulk actions, exports (xlsx) | S (O UX review) |
| P3-T08 | Tests + E2E + spec acceptance tests (approval chain, engineer restrictions, reject reason) | S, O review |

## Phase 4: Public verification + importer → barcode go-live candidate
| ID | Task | Agent |
| --- | --- | --- |
| P4-T01 | Public verifier page (no personal data, 120 bad codes/IP/h → 429), legacy `v.php?n=` route, uncached download (D-013) | O tests + S |
| P4-T02 | Fake data generator mirroring the old data-folder layout | S (O spec) |
| P4-T03 | Importer management command: accounts, barcode reports/versions/tokens/notes/history, master data, audit log; idempotent, dry-run, report (D-002) | O |
| P4-T04 | Migration checklist verification script (counts, every token resolves) | S |
| P4-T05 | Barcode go-live review: security review, accessibility audit, performance pass | O |

**Milestone:** the barcode section and verification can replace the live system, pending a production hosting decision (D-004).

**Barcode go-live tasks (D-151, D-152)**, added after the two-day version. P4-T05 is split into BG-4..BG-6; findings become follow-up tasks.
| ID | Task | Agent |
| --- | --- | --- |
| BG-1 | Bulk job progress as in the old system (done of total, failed, minutes left; failed reports listed at the end) | O tests + S |
| BG-2 | Admin bulk restamp screen (candidates with an older stamp, one job, same progress) | O tests + S |
| BG-3 | Excel export polish (widths, frozen bold header, dates, dated file name) | S |
| BG-4 | Security review (P4-T05): sign-in, barcode, verify, cPanel profile; page CSP (D-062); client address on cPanel; cron job time limit | O |
| BG-5 | Accessibility audit (P4-T05): WCAG 2.1 AA, ar + en | O + S |
| BG-6 | Performance pass (P4-T05): ~7,000 fake reports, 200-report bulk job through cron | O + S |
| BG-7 | Go-live rehearsal: import the full fake data set from the release zip in a cPanel-like setup; milestone sign-off | O |

## Phase 5: Lab common machinery
| ID | Task | Agent |
| --- | --- | --- |
| P5-T01 | Tasks, alerts (24 h red via Celery beat), home "لوحة اليوم", persona menus | O + S |
| P5-T02 | Intake inbox (pasted WhatsApp text, D-011) | S |
| P5-T03 | Claude service: key admin (encrypted), model setting, rate limits, Saudi-ID scrubbing | O |
| P5-T04 | Offline field-draft infrastructure: IndexedDB store, retry queue, idempotent submit, status indicator (D-022) | O |
| P5-T05 | Trial flag per record + lab settings (stamp, templates, receipt settings) | S |

## Phase 6: Soil lifecycle part A (intake → field)
| ID | Task | Agent |
| --- | --- | --- |
| P6-T01 | 10-stage soil workflow state machine + stage events | O |
| P6-T02 | Requests & registration (MG numbering) | S |
| P6-T03 | Plots, deeds and maps: AI deed reading, map links, GPS/UTM (D-011) | S (O for AI flow) |
| P6-T04 | Dispatch board "توزيع جسات غدًا" (days/lanes/stops) | S (O UX) |
| P6-T05 | Driller iPad screens: route, arrived/problem, 4 mandatory photos, boreholes/layers/SPT/RQD, offline drafts | S (O review) |

## Phase 7: Soil lifecycle part B (office → issued report)
| ID | Task | Agent |
| --- | --- | --- |
| P7-T01 | Engineer review and description | S |
| P7-T02 | Settlement calculations, ported from the 7 Excel templates, with golden tests against the workbooks | O |
| P7-T03 | Report writing, review, recommendations summary (edit rules + freeze), final approval | O + S |
| P7-T04 | Lab stamping (60 pt, first page, bottom-left) + verification token | S |

## Phase 8: Level receipts (D-015)
Working-day rules (11:00 cut-off, Friday), technician suggestion, visit with 8 photos (offline), comparison and auto-decision, letters (Gregorian + Hijri, templates, watermark until approved **and** paid), re-receipt, verification. **Agents:** O for the rules, S for the screens.

## Phase 9: Samples · Phase 10: Compaction · Phase 11: Concrete
Each: domain + workflow (O), API + screens + E2E (S), review (O). Compaction contracts auto-create linked samples and receipts ("ضمن العقد").

## Phase 12: GeoSystem trial tools
Standalone calculators, not linked to projects (S, O verifies the formulas).

## Phase 13: Hardening and final handover
- Full security review, accessibility audit (WCAG 2.1 AA) and performance pass.
- Importer dry run on the full fake data set, including the localStorage-export path.
- The spec's page Content-Security-Policy (D-062) on the server that serves the built frontend: scripts from self only, no inline scripts, `object-src 'none'`, `frame-ancestors 'self'`. With a test of the served headers. The API already sends its own (P1-T07).
- Production Docker images and a runbook (hosting still per D-004). The dev image includes dev tools and runs `runserver`. Production needs a separate stage without dev dependencies, running gunicorn.
- Production object storage: the SeaweedFS filer (port 8888) and internal ports have no authentication and bypass S3 auth. Close them off or use a managed S3 service. Enable SSE-S3 encryption at rest. (Found in P0-T03.)
- Audit log (P1-T04): the app must connect as a database role that owns neither the audit table nor its triggers. That role must also lack TRUNCATE, so the log stays append-only even against the app's own credentials. Django's built-in `createsuperuser` is not audited: document `pnpm admin:create` as the only way, or disable the built-in command. The audit log stores the typed sign-in name, so a password typed into the username box by mistake is kept; review this with the owner if it matters.
- The reverse proxy must pass the original `Host` and `X-Forwarded-Proto`, or the same-origin check (P1-T07) refuses every write. The 16 MiB body guard relies on `Content-Length`: configure the server to refuse chunked request bodies, or to cap them.
- Behind the reverse proxy, every request shows the proxy's IP. The login throttles (by IP, P1-T02) must read the client IP from a trusted `X-Forwarded-For`, set only by our own proxy. Otherwise 30 failures from anyone lock out everyone.
- Final HANDOFF.md covering how to run, test, extend and migrate.

---

## Proposed defaults (need owner OK with this roadmap)
1. **Toolchain:** Python 3.13 in Docker (pinned); `uv` for Python packages; `pnpm` for the frontend. The latest Django LTS line is pinned in P0-T04.
2. **Freshness:** data refreshes after every action, on window focus, and with light polling (30 s) for counters and notifications. No websockets.
3. **Email/SMS:** none. Notifications are in-app only, as today.
4. **Lab order:** soil first, then receipts, samples, compaction, concrete, geo tools. Each step depends on the one before it.
5. **Granularity:** one task = one approval. Before each task I say what it is, where it lands, which agent does it and why. After it I report results against the Definition of Done.
