# Decision Log

Each entry: ID, date, question, options offered, **answer**, reason/notes. Answers come from the owner unless marked otherwise.
Do not reopen an answered decision unless the owner asks.

## D-000: Technology (given in the initial request)
- **Date:** 2026-12-24
- **Answer:** Django backend + React frontend, in two folders at the root, with the handoff documents beside them.
- **Note:** this settles the "technology" item from PROJECT_SUMMARY §14 (the options there were PHP or Laravel).

<!-- New decisions are appended below in order. -->

## D-001: Scope
- **Date:** 2026-12-24
- **Question:** What should the finished app cover?
- **Options:** Everything, phased / Barcode + verification only / Lab ERP first / Core + soil workflow
- **Answer:** **Everything, phased.** Barcode & Reports + public verification first (production-critical). Then the lab modules one phase at a time, each finished and tested before the next.

## D-002: Data migration
- **Date:** 2026-12-24
- **Question:** Import the live JSON/PDF data or start fresh?
- **Options:** Build importer + test with fake data / Fresh start / Import later
- **Answer:** **Build an importer and test it with fake data.** It is a Django management command that reads the old data-folder layout: accounts (keeping bcrypt hashes and `pv`), barcode reports, versions, verification tokens, notes/history, master data, audit log, lab synced records. It is tested only on a generated fake data set that mirrors the real layout. The owner runs it on the real export later. **Real customer data never enters this folder or Git.**
- **Implication:** old `v.php?n=<token>` links must resolve in the new system (route or redirect), with tokens preserved exactly.

## D-003: Permissions model
- **Date:** 2026-12-24
- **Question:** How to handle undecided roles?
- **Options:** Data-driven RBAC with admin UI / Hard-code current roles / Admin-only for now
- **Answer:** **Data-driven RBAC with an admin UI.**
  - Permissions are fine-grained codes, e.g. `barcode.report.final_approve` or `lab.soil.dispatch`.
  - Roles are named sets of permissions, editable by the admin in a screen.
  - Default roles are seeded to mirror today's barcode roles (0/2/3/4/5, full, final) and the lab personas.
  - **Every lab permission starts granted to admin only.**
  - All checks are enforced on the server. The UI only hides what the server already refuses.
  - Object-level rules (e.g. engineers see only their own reports; the per-report flags `edit/editppl/upload/send/reject/final/del/reup`) stay in code as policy functions, using permissions plus ownership.

## D-004: Deployment target
- **Date:** 2026-12-24
- **Question:** Where will production run?
- **Options:** VPS with Docker / Same cPanel hosting / Cloud managed / Local-dev only for now
- **Answer:** **Local/dev only for now.** Production hosting will be decided later. Keep the project Docker-ready and settings 12-factor (environment variables), so any target is possible later. No deploy scripts in scope yet.

## D-005: Database
- **Date:** 2026-12-24
- **Question:** Which database?
- **Options:** PostgreSQL in Docker / SQLite / MySQL
- **Answer:** **PostgreSQL in Docker** (docker-compose service, PostgreSQL 16). Tests run against PostgreSQL as well. Number allocation uses row locks in transactions.

## D-006: Frontend UI foundation
- **Date:** 2026-12-24
- **Question:** Which component system for the RTL admin UI?
- **Options:** Mantine + custom theme / Ant Design / shadcn+Tailwind / MUI
- **Answer:** **Mantine + custom theme.** Base: React + TypeScript + Vite. Mantine for components, with a distinctive MKCL theme and RTL as first class.

## D-007: Language
- **Date:** 2026-12-24
- **Question:** Which languages?
- **Options:** Arabic default + English / Arabic only i18n-ready / Match today
- **Answer:** **Arabic default + English across the whole app.** Full i18n from day one: every string lives in translation files, Arabic is the source of truth, and direction switches RTL/LTR. The spec's Arabic wording (statuses, messages, notifications, letters) is kept verbatim in the Arabic catalogue. Generated documents (letters, PDF reports) keep their specified language. Server error messages are localised too.

## D-008: Authentication
- **Date:** 2026-12-24
- **Question:** Auth approach?
- **Options:** Django sessions + CSRF / JWT / Sessions now, tokens later
- **Answer:** **Django sessions + CSRF.**
  - Same-origin: the API lives under `/api/`, and in dev Vite proxies `/api`. No CORS.
  - Httponly session cookie, SameSite=Lax, Secure on HTTPS, session id rotated at login.
  - 12 h idle and 72 h absolute expiry.
  - A password version ends other sessions; disabled accounts are logged out.
  - Login throttling with the spec's 4 counters (HTTP 429 + Retry-After), plus constant-time behaviour for unknown users.
  - The Django CSRF token replaces the old `X-MKCL: 1` header.

## D-009: QR stamping location
- **Date:** 2026-12-24
- **Question:** Browser or server stamping?
- **Options:** Server-side in Django / Browser-side like today
- **Answer:** **Server-side in Django** (pypdf + reportlab + qrcode).
  - Final approval is one API call that stamps from the stored original inside the workflow transaction.
  - Clients never upload "stamped" files.
  - Layout follows the spec exactly: barcode stamp 45 pt, level M, 4-module quiet zone, bottom-right, every page, 10 pt margin, caption `<number> <YYYY-MM-DD>` in Helvetica-Bold ≤5.2 pt, clickable link, rotation/crop-box aware. Lab stamp: 60 pt, first page, bottom-left by default.
  - Encrypted PDFs are refused with the spec's message.
  - Bulk approve/restamp run as server jobs.

## D-010: Background jobs
- **Date:** 2026-12-24
- **Question:** How to run background work?
- **Options:** Celery + Redis / Django-Q2 / Synchronous
- **Answer:** **Celery + Redis.** Worker and beat run as docker-compose services. Used for bulk approve/restamp with progress, AI calls, scheduled alerts (24 h red, storage warning) and date-based reminders. Tests run tasks eagerly.

## D-011: Integrations and fake features
- **Date:** 2026-12-24
- **Question:** How to treat AI/WhatsApp/GPS/Troxler stubs?
- **Options:** Real Claude, no fake features / Build real integrations / Everything manual
- **Answer:** **Real Claude, no fake features.**
  - Claude deed reading and header translation are implemented for real, through the official `anthropic` SDK. The admin enters the key in-app and it is stored encrypted at rest. The model is configurable (default per spec, `claude-sonnet-5-5`). The spec's rate limits apply (deed 20/user/h, 150/day; map links 60/user/h), plus Saudi-ID scrubbing (10 digits starting with 1 or 2).
  - Fake features are removed and replaced with honest flows:
    - WhatsApp requests: the user pastes the message text into an intake form.
    - Client "we'll be at your site" texts: a copy-to-clipboard / wa.me link, not automatic sending.
    - GPS: real browser Geolocation or manual UTM entry.
    - Troxler readings: manual entry.
  - Each sits behind a clean service interface so a real integration can be plugged in later.

## D-012: Unify master data
- **Date:** 2026-12-24
- **Question:** Unify customers/projects/plots?
- **Options:** Unify into one model / Keep separate / Shared customers only
- **Answer:** **Unify into one model.**
  - One `Customer` (5-letter + 4-digit code, class, ID/CR hidden by permission), one `EngineeringOffice`, one `Plot` register (key = plan digits + `#` + normalised plot, owner chain, boundaries, approval).
  - One `Project` that barcode reports and every lab service (soil MG, receipt, compaction, sample, concrete) link to.
  - One `Counter` row per prefix, allocated with `SELECT … FOR UPDATE`, so no collisions.
  - One Arabic normaliser and one phone normaliser.
  - The importer maps old barcode and lab records onto this model.

## D-013: Public verification of lab documents
- **Date:** 2026-12-24
- **Question:** Verify lab QR codes?
- **Options:** One verifier with random tokens / Verify by number / Barcode only
- **Answer:** **One verifier with random tokens.** Every issued document (barcode report, soil report, receipt letter, later compaction and concrete reports) gets an unguessable 80-bit token that never changes. One public page verifies them all: no personal data, 120 bad codes/IP/hour, then 429. Old `v.php?n=<token>` links keep working through a route/redirect.

## D-014: Barcode dashboard counters
- **Date:** 2026-12-24
- **Question:** Legacy or corrected dashboard counts?
- **Options:** Correct counts / Keep legacy / Show both
- **Answer:** **Correct counts per status.** Completed = 5 (منتهي) and awaiting final approval = 7, plus cards for uploaded (3), rejected (4), in progress (1) and "my tasks". Legacy statuses 0/2 count toward totals only.

## D-015: Level-receipt payment rule
- **Date:** 2026-12-24
- **Question:** How should payment interact with level-receipt letter approval?
- **Options:** Pay any time, watermark lifts / Payment blocks final approval / Keep today's behaviour / Approver can waive payment
- **Answer:** **Pay any time, watermark lifts.**
  - Payment never blocks approval.
  - Payment can be recorded before or after approval. It needs a permission and is written to the audit log.
  - The clean letter (no "مسودة" watermark) is issued only once the letter is **both approved and paid**. Until then every render carries the watermark.
  - This fixes today's bug where an approved unpaid letter stays a draft forever.

## D-016: Version control
- **Date:** 2026-12-24
- **Question:** How to set up git?
- **Options:** Git init, exclude old code / Include everything / Git + GitHub remote / No git
- **Answer:** **Git init at the root, with `old code/` excluded.**
  - Tracked: `backend/`, `frontend/`, the docs and the handoff files.
  - Ignored: `old code/`, any data or import folders, `.env` files and secrets, so real customer data never enters history.
  - Work goes on feature branches with one commit per finished task. No remote for now.

## D-017: API style
- **Date:** 2026-12-24
- **Question:** How does React talk to Django?
- **Options:** DRF + OpenAPI typed client / DRF + hand-written client / Django Ninja / GraphQL
- **Answer:** **DRF + OpenAPI typed client.**
  - Django REST Framework, with drf-spectacular generating the OpenAPI schema.
  - The TypeScript client and types are generated with orval, and TanStack Query handles fetching and caching.
  - The schema is the contract between backend and frontend. CI later checks that the generated client is up to date.

## D-018: Testing bar (Definition of Done)
- **Date:** 2026-12-24
- **Question:** What must pass before a task is done?
- **Options:** TDD + Playwright per feature / Backend TDD + E2E per phase / Pragmatic coverage
- **Answer:** **TDD + Playwright per feature.** A task is done only when all of these hold:
  - **Backend:** pytest (pytest-django) is written test-first for services, permissions and workflows, with ≥ 90% coverage on domain logic. Tests run on PostgreSQL.
  - **Frontend:** Vitest + Testing Library cover the components and hooks.
  - **End to end:** Playwright covers every user flow, in both Arabic RTL and English.
  - The spec's acceptance tests (PROJECT_SUMMARY §14) are re-implemented.
  - Ruff, mypy, ESLint and tsc are clean.
  - An Opus code review passes.
  - The owner approves before the next task starts.

## D-019: Agent team
- **Date:** 2026-12-24
- **Question:** How to split work between models?
- **Options:** Opus plans/reviews + Sonnet builds / Opus + Haiku / Opus only / Sonnet only
- **Answer:** **Opus plans and reviews, Sonnet builds.**
  - **Opus** (the main session) owns the architecture, domain models, and workflow and permission logic. It writes the task specs and the tests first, and it reviews every diff.
  - **Sonnet** subagents implement against those specs: endpoints, serializers, React screens and Playwright tests.
  - **Haiku** does only mechanical work: translation-key extraction, fixtures and renames.
  - Agents run in parallel only on independent tasks. Each task report says which agent did what.

## D-020: Visual direction
- **Date:** 2026-12-24
- **Question:** What look for the admin UI?
- **Options:** Evolve current identity / Fresh modern identity / Neutral enterprise / Mockups first
- **Answer:** **Evolve the current identity.**
  - **Colour:** keep the oxford-blue brand (#3f66b0), refined into a full Mantine token system: a deep navy sidebar, warm neutral surfaces, and an earth/sand accent that suits a geotechnical lab.
  - **Type:** IBM Plex Sans Arabic + IBM Plex Sans (Latin), self-hosted, which fixes the missing-font gap.
  - **Modes:** light and dark.
  - **Layout:** dense data tables. Below 700 px, tables become cards.
  - **Touch targets:** 44–48 px for field technicians.
  - The frontend-design skill is used to set the theme in Phase 0.

## D-021: File storage
- **Date:** 2026-12-24
- **Question:** Where do uploaded files live?
- **Options:** django-storages + MinIO in dev / Local disk volume / Database
- **Answer:** **django-storages, with MinIO (S3-compatible) in docker-compose for dev.**
  - Production can later point at any S3 service, or at local disk, through env vars only.
  - Files are private and served only through permission-checked, short-lived download URLs (or streamed by Django).
  - A SHA-256 is stored per file for integrity checks.
  - Chunked upload is kept for large PDFs.

## D-022: Offline behaviour
- **Date:** 2026-12-24
- **Question:** How much offline support?
- **Options:** Online app + offline field drafts / Fully online / Full offline-first PWA
- **Answer:** **An online app, with offline drafts on the field screens only.**
  - The server is authoritative everywhere. The generic sync engine, opaque JSON records and last-writer-wins are dropped.
  - Only the field screens (driller route/log, level-receipt visit) keep drafts and photos in IndexedDB while offline. They submit through a retry queue when the connection returns, with a visible "saved on device / sent" indicator.
  - The server validates every submission, and submissions are idempotent (a client-generated UUID).
  - Lab modules that today live only in one browser's localStorage get real server models. Their data comes over through the importer from a localStorage export (spec migration step 4).

## D-023: Roadmap approval
- **Date:** 2026-12-24
- **Question:** Approve ROADMAP.md (phases 0–13, agent split, proposed defaults)?
- **Answer:** **Approved as drafted, including the 5 proposed defaults:**
  1. Python 3.13 in Docker, with uv and pnpm.
  2. Refresh after each action, on focus, and by 30 s polling for counters. No websockets.
  3. In-app notifications only.
  4. Lab order: soil → receipts → samples → compaction → concrete → geo tools.
  5. One task per approval.

## D-024: Architecture approval
- **Date:** 2026-12-24
- **Question:** Approve docs/architecture.md and the ADRs (P0-T02)?
- **Answer:** **Approved as written.**

## D-025: S3 store for development (amends D-021)
- **Date:** 2026-12-26
- **Question:** The official MinIO Docker images are no longer downloadable (removed from Docker Hub, Quay and GHCR). Which S3-compatible store should run in dev?
- **Options:** SeaweedFS 4.59 / Garage v2.6.0 / Bitnami legacy MinIO / Local disk in dev
- **Answer:** **SeaweedFS, pinned to `chrislusf/seaweedfs:4.59`.** It is Apache-2.0 licensed, actively maintained, and runs as one container with the S3 API.
  - The Django side is unchanged: django-storages with the S3 API (D-021).
  - Every "MinIO" mention in the docs now means "the S3-compatible store (SeaweedFS in dev)".

## D-026: P0-T03 extras and Docker cleanup
- **Date:** 2026-12-26
- **Answer:** Keep all four additions the subagent made beyond the spec:
  - SeaweedFS telemetry is off.
  - The Iceberg and Lance catalog servers are off.
  - The S3 container refuses to start with empty keys.
  - Bucket init verifies the bucket exists after creating it.
- **Cleanup:** the three unused MinIO images (Chainguard, two Bitnami) are removed. `amazon/aws-cli` is kept for S3 checks.

## D-027: Where the backend runs in development
- **Date:** 2026-12-26
- **Question:** Run Django, its tests and Celery in Docker or locally?
- **Options:** In Docker, Python 3.13 / Locally with uv / Not yet
- **Answer:** **In Docker, Python 3.13.**
  - backend, worker and beat run as compose services, with the code mounted for live reload.
  - A local uv-managed 3.13 venv exists only for editor autocomplete and type checking.
  - Tests run inside the backend container, against the compose PostgreSQL.

## D-028: HSTS in production
- **Date:** 2026-12-27
- **Question:** Keep HSTS include-subdomains and preload on in prod settings?
- **Options:** Off until the domain is chosen / Keep both on / Subdomains on, preload off
- **Answer:** **Off until the production domain is chosen.**
  - HSTS stays on for 1 year.
  - `DJANGO_HSTS_INCLUDE_SUBDOMAINS` and `DJANGO_HSTS_PRELOAD` are env switches that default to off.
  - `check --deploy` shows the expected security.W005 and W021 warnings until then.

## D-029: Where the frontend dev server runs
- **Date:** 2026-12-27
- **Question:** Run Vite on Windows or in Docker?
- **Options:** On Windows, API in Docker / In Docker too / Not yet
- **Answer:** **On Windows with pnpm (Node 24). The API stays in Docker.**
  - Vite proxies `/api` to `127.0.0.1:8000`, so the app stays same-origin (D-008).
  - A frontend compose service comes later, for CI/E2E.

## D-030: How the design system is reviewed
- **Date:** 2026-12-27
- **Question:** How should the owner review and sign off the MKCL look (P0-T06)?
- **Options:** Showcase in app + screenshots / Two directions first / Showcase in app only / Not yet
- **Answer:** **A showcase in the app, plus screenshots.**
  - A dev-only `/design` route shows the theme and components.
  - Full-page screenshots (Arabic light, Arabic dark, English, mobile) go into a private page, so the owner can approve without running anything.

## D-031: Design sign-off and polish (P0-T06)
- **Date:** 2026-12-27
- **Answer:** **The MKCL look is approved.** Fix these four polish items before closing P0-T06:
  - a clear warm alert colour in dark mode;
  - denser phone cards, with number and status on one header row;
  - stronger neutral tints for the grey statuses (0, 2, 6);
  - the loading button keeps its label beside the spinner.

## D-032: Tablet layout
- **Date:** 2026-12-27
- **Question:** Should tablets show the register as cards or as a table?
- **Options:** Table on tablets / Cards on tablets / Table that scrolls
- **Answer:** **Table on tablets.**
  - The register stays a table down to a 700 px viewport.
  - Between 700 and about 1100 px the rail collapses to an icon rail, so the full table fits.
  - Below 700 px the rail becomes a drawer and rows become cards.

## D-033: Digits convention
- **Date:** 2026-12-27
- **Question:** Which digits does the UI use in Arabic mode?
- **Options:** Latin digits everywhere / Arabic-Indic in Arabic text / Follow the old system
- **Answer:** **Latin digits (0–9) everywhere, in both languages**: numbers, dates, codes and measurements.
  - Formatting uses the `latn` numbering system (e.g. `ar-u-nu-latn`).
  - Dates are shown as `YYYY-MM-DD`.
  - No Arabic-Indic digits appear in the translation files.

## D-034: Design system closed
- **Date:** 2026-12-27
- **Answer:** **P0-T06 is approved and closed** after the polish round (commit d37e8b1). The design system is final for Phase 0, and later screens build on it.

## D-035: End-to-end test setup
- **Date:** 2026-12-27
- **Question:** Where should Playwright's browsers be stored?
- **Options:** Browsers on F: / Browsers on C: (default) / Chromium + WebKit on F: / Not yet
- **Answer:** **Store them on F: (`F:\PlaywrightBrowsers`, via `PLAYWRIGHT_BROWSERS_PATH` in the project scripts).**
  - Chromium only for now. WebKit (the Safari/iPad engine) comes later with the field screens.
  - Tests run on Windows against the Vite dev server and the Docker backend, in two projects: `ar-rtl` and `en-ltr`.

## D-036: One-command project tasks
- **Date:** 2026-12-27
- **Question:** Which runner provides the project-wide commands (P0-T08)?
- **Options:** Root package.json + pnpm / PowerShell script / just / Not yet
- **Answer:** **A root `package.json`, run with pnpm, with each task as a small Node script.**
  - It works the same in PowerShell, Git Bash, macOS/Linux and CI.
  - `setup` and `up` clash with built-in pnpm commands, so they are named `pnpm bootstrap` and `pnpm stack:up` / `pnpm stack:down`.
  - `pnpm check` runs the full Definition of Done gate (D-018).

## D-037: Phase 0 accepted, merged to main
- **Date:** 2026-12-27
- **Question:** Merge Phase 0 and start Phase 1?
- **Options:** Merge to main, start Phase 1 / Start Phase 1, merge later / Pause here
- **Answer:** **Merge `chore/p0-foundation` into main (fast-forward) and start Phase 1 on a new branch `feat/p1-platform-core`**: one commit per task, with the same Opus-spec / Sonnet-build / Opus-review loop and a survey before each task.

## D-038: First administrator
- **Date:** 2026-12-27
- **Question:** How is the first admin created?
- **Options:** Command line only / Web setup page like today / Both
- **Answer:** **Command line only.**
  - The first admin is created with a management command (exposed as `pnpm admin:create`) run by whoever controls the server.
  - There is no web first-run setup page, so a visitor can never claim an empty server.
  - This replaces the old one-time setup page (spec §3.4).

## D-039: What is seeded
- **Date:** 2026-12-27
- **Question:** Which built-in accounts does the new system seed?
- **Options:** Roles only, no people / Seed the 7 accounts, inactive / Demo accounts in dev only
- **Answer:** **Roles and permissions only, no personal accounts.**
  - The seed covers the barcode roles 0/2/3/4/5, full and final, and the lab personas.
  - Real staff accounts come from the importer (Phase 12, which keeps their bcrypt hashes) or are added in the users admin screen.
  - No staff names appear in code or Git.

## D-040: Password rules
- **Date:** 2026-12-27
- **Question:** Which password rules apply?
- **Options:** Spec + Django checks / Spec only (8–200) / Stricter (12+)
- **Answer:** **8–200 characters, and Django's checks refuse common, all-numeric and username-like passwords.**
  - Messages are clear, in Arabic and English.
  - The rules apply whenever a password is set or changed.
  - Imported legacy bcrypt hashes keep working until the user changes their password.

## D-041: P1-T01 scope and build split
- **Date:** 2026-12-27
- **Answer:** **The custom User model holds:**
  - a lowercase username matching `^[a-z][a-z0-9_.-]{2,30}$`;
  - an optional unique e-mail (sign-in by username or e-mail);
  - display name and mobile;
  - active and must-change-password flags;
  - `password_version`, the last sign-in and the old-system id.
- Legacy PHP bcrypt hashes (`$2y$`) are accepted and upgraded on next login.
- Password rules follow D-040; `pnpm admin:create` follows D-038.
- **Build split:** Opus writes the spec and failing tests, Sonnet implements, Opus reviews and runs `pnpm check`.

## D-042: Old account flags become roles
- **Date:** 2026-12-27
- **Question:** How are the old `bcr`/`bcfull`/`lab` columns and the hard-coded special cases held?
- **Options:** As role assignments / Keep the columns too / Keep columns, decide access from them
- **Answer:** **As role assignments in the RBAC (P1-T03), with no special ids or names in code.**
  - The old special cases (role `abdullah` = admin, old id 8 = executive director) also become roles.
  - The importer maps each old account's flags to roles.
  - Only the barcode display name stays, as a profile field (`barcode_display_name`).

## D-043: No account cap
- **Date:** 2026-12-27
- **Question:** Keep the old 60-account limit?
- **Answer:** **No cap.** The limit only protected the old JSON file.

## D-044: P1-T02 go-ahead
- **Date:** 2026-12-27
- **Answer:** **Build the sign-in API: Opus writes the security tests first, Sonnet implements, Opus reviews.**
  - Sign-in is by username or e-mail.
  - The API also covers sign-out and "who am I".
  - A session ends after 12 h idle or 72 h in total, or when the account is disabled or its password changes.
  - Four throttle counters apply, answering 429 with `Retry-After`.
  - The error and the timing are the same whether or not the user exists.
  - A temporary password must be changed before anything else.

## D-045: Users can change their own password
- **Date:** 2026-12-27
- **Question:** May signed-in users change their own password at any time?
- **Options:** Yes, and sign out other devices / Only when forced, like today / Yes, but keep other sessions
- **Answer:** **Yes.** Every user can change their password; it asks for the current password and applies the D-040 rules.
  - The change ends the user's other sessions, and the current one stays signed in.
  - The forced change of a temporary password uses the same call.

## D-046: P1-T03 go-ahead
- **Date:** 2026-12-27
- **Answer:** **Build roles and permissions: Opus writes the catalogue and tests first, Sonnet implements, Opus reviews.**
  - A catalogue of fine-grained permission codes.
  - Roles are named sets of permissions that admins edit; users hold roles.
  - Default roles are seeded (roles only, D-039).
  - Server-side checks are used by every later API.
  - "Who am I" returns the user's permissions.
  - The admin screens are P1-T10.

## D-047: Seeded lab roles are cut by duty
- **Date:** 2026-12-27
- **Question:** How are the old person-named lab personas turned into roles?
- **Options:** By duty / One role per old persona / Both
- **Answer:** **One role per duty**, e.g. "Soil: scheduling", "Soil: review", "Soil: project registration", "Soil: report writer", "Driller", "Concrete officer", "Finance", "Lab manager", "Executive (final approval)".
  - A person gets one or more roles; for example, the old `yahya` persona becomes scheduling + review.
  - No person's name appears in a role.

## D-048: Several roles per person
- **Date:** 2026-12-27
- **Question:** Can one person hold several roles?
- **Answer:** **Yes.** Permissions add up across the person's roles.
  - Admins (superusers) always have every permission, as today: admins count as barcode role 0 and as final approvers.

## D-049: Permission catalogue and default roles approved
- **Date:** 2026-12-27
- **Answer:** **The draft in `docs/permissions.md` is the starting set: 49 codes and 30 default roles.**
  - The source of truth is `backend/apps/access/catalogue.py` and `seed.py`.
  - Barcode roles 0/2/3/4/5, full and final follow spec §3.2. The lab roles are cut by duty (D-047).
  - Later phases add codes as each module is built.
  - Admins edit the roles in the app (P1-T10).

## D-050: No privilege escalation
- **Date:** 2026-12-27
- **Question:** What stops a non-superuser administrator from giving more power?
- **Options:** Can't give what you don't have / Only superusers manage roles / No restriction
- **Answer:** **You cannot give what you do not have.**
  - A non-superuser can only grant permissions, or assign and remove roles, whose codes they hold themselves.
  - They can only edit roles whose permissions they fully hold, and cannot change a superuser's roles.
  - Superusers are created only from the command line (D-038).

## D-051: Deleting roles
- **Date:** 2026-12-27
- **Question:** When may a role be deleted?
- **Options:** Not while in use; defaults never / Any role, removing it from users / Never delete, only deactivate
- **Answer:** **Default (seeded) roles can be edited but never deleted**, because the importer maps old flags to them. **A custom role can be deleted only when nobody holds it.**

## D-052: P1-T04 go-ahead
- **Date:** 2026-12-27
- **Answer:** **Build the append-only audit log and the encrypted secrets store: Opus writes the tests first, Sonnet implements, Opus reviews.**
  - The audit log is wired into the existing sign-in and roles code.

## D-053: Secrets encryption key
- **Date:** 2026-12-27
- **Question:** Where does the key that encrypts stored secrets come from?
- **Options:** Its own env variable / Derived from Django's secret key / Not encrypted, just hidden
- **Answer:** **Its own env variable, `MKCL_SECRETS_KEY`**, separate from Django's secret key.
  - It holds a comma-separated list of Fernet keys: the first encrypts and all decrypt, so the key can be rotated without losing data.
  - Production refuses to start without it; `pnpm bootstrap` generates one into `.env` for development.

## D-054: Audit scope and retention
- **Date:** 2026-12-27
- **Question:** Which security events does the audit log record?
- **Options:** Full security trail / Changes only / Full trail, kept 2 years
- **Answer:** **The full security trail, kept forever.** It records:
  - successful and failed sign-ins (the typed name, never the password), lockouts and sign-outs;
  - password changes and temporary passwords;
  - role and permission changes;
  - secret changes (never the value);
  - creation of superusers.
- Business changes are recorded as each module is built.

## D-055: P1-T05 go-ahead
- **Date:** 2026-12-27
- **Answer:** **Build the shared number counters and text helpers: Opus writes the tests first (including concurrency), Sonnet implements.**
  - Counters never issue a number twice. They start from the spec's values (MG 6831, MGFD 18510, MGDL 1200, CN 300, SMP 312), and the importer may only raise them, never lower them.
  - The text helpers are:
    - Arabic search normalisation;
    - Arabic-Indic digits → 0–9;
    - Saudi phone matching keys (numbers are kept as typed);
    - the plot key.

## D-056: Year in coded numbers
- **Date:** 2026-12-27
- **Question:** Sample codes contain the year (old system: fixed "26"). What should the new system use?
- **Options:** Current year, counter continues / Current year, counter restarts / Keep '26' fixed
- **Answer:** **The current year (2 digits, Asia/Riyadh date), and the counter keeps running across years.** For example `SL26002835`, and later `SL27002836`.

## D-057: One MG counter
- **Date:** 2026-12-27
- **Question:** The old registry and soil projects issue MG numbers from separate counters, so they can collide. What now?
- **Answer:** **One MG counter for every soil project.**
  - The importer starts it above the highest MG in either old source and reports any duplicates it finds.

## D-058: P1-T06 go-ahead
- **Date:** 2026-12-27
- **Answer:** **Build file storage with the spec's chunked upload (§5.2): Opus writes the protocol tests first, Sonnet implements.**
  - Files are private in the S3 store and checked by SHA-256.
  - Uploads come in 4 MiB parts, up to 80 MiB per file. An identical re-sent part is accepted; parts out of order are refused.
  - An unfinished upload expires after 1 hour. At the end the exact size and SHA-256 must match, and the real file type is checked.
  - The spec's Arabic messages are kept.
  - **Protocol shape:** the server issues the upload id: create, then `PUT` each part, then complete. The spec's query-string format is not kept, because the frontend is new.

## D-059: Downloads are streamed through Django
- **Date:** 2026-12-27
- **Question:** How do browsers download private files?
- **Options:** Streamed through Django / Short-lived signed links / Streamed now, links later
- **Answer:** **Every download is streamed through the app, which checks permissions each time.**
  - The S3 store stays fully private and is never reachable from browsers.
  - This resolves the P0-T04 note about presigned URLs pointing at `http://s3:8333`.

## D-060: P1-T07 go-ahead
- **Date:** 2026-12-27
- **Answer:** **Build the request guards from spec §2.4: Opus writes the tests first, Sonnet implements.**
  - A body over 16 MiB gets 413.
  - Write requests must be same-origin: `Sec-Fetch-Site` same-origin or none, and `Origin` must match the host. Otherwise 403.
  - No CORS anywhere.
  - API responses carry no-store, nosniff, noindex and Referrer-Policy same-origin.
  - Unknown API paths get a JSON 404, and a crash gets a JSON 500 with code `server_error` (details only in the server log).

## D-061: Keep the X-MKCL header
- **Date:** 2026-12-27
- **Question:** Keep the old custom header `X-MKCL: 1` on write requests?
- **Options:** Keep it as a third layer / Drop it
- **Answer:** **Keep it.** Every write request to `/api/` must carry `X-MKCL: 1`, which the frontend's `apiFetch` adds. Without it the request gets 403.
  - Write requests now pass three independent checks: the CSRF token, the origin and the custom header.

## D-062: Content-Security-Policy
- **Date:** 2026-12-27
- **Question:** When is the strict CSP set?
- **Options:** API now, pages with production / Pages now too
- **Answer:** **The API now, the pages in Phase 13.**
  - API responses get `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` and `X-Frame-Options: DENY`.
  - The spec's page CSP (scripts from self only, no inline scripts, `object-src 'none'`, `frame-ancestors 'self'`) is written and tested in Phase 13, together with whatever serves the built frontend.

## D-063: P1-T08 go-ahead
- **Date:** 2026-12-27
- **Answer:** **Build in-app notifications: Opus writes the tests first, Sonnet implements.**
  - Each user has a notification box with an unread count for the badge, and opening the screen marks everything read (spec §4.4).
  - A notification is stored as a message code (`kind`) plus values, and the frontend shows it in the reader's language.
  - Notifications are sent only after the change that caused them is saved, through one service, `notify(...)`.
  - Nobody is notified about their own action, and inactive users are skipped.

## D-064: Notification retention
- **Date:** 2026-12-27
- **Question:** How many notifications does each user keep?
- **Options:** The last 100, like today / Everything, forever / Last 12 months
- **Answer:** **The last 100 per user.** Older ones are removed automatically; the audit log and each record's history hold the permanent trail.

## D-065: When the badge updates
- **Date:** 2026-12-27
- **Question:** When does the unread badge update?
- **Options:** Actions + when the tab comes back / Also poll every 60 seconds / Exactly like today
- **Answer:** **After every action, on reload, and whenever the user comes back to the tab or window**, with one small unread-count request. There is no constant polling. The frontend part is built with the app shell (P1-T09).

## D-066: P1-T09 build and review
- **Date:** 2026-12-27
- **Answer:** **Opus writes the screen spec and component tests, Sonnet builds, Opus takes screenshots, and the owner approves them in a design survey before the commit** (like P0-T06).
  - Screenshots cover light/dark, Arabic/English, and phone/desktop.
  - The task covers:
    - the sign-in screen and the forced change of a temporary password;
    - your own password change;
    - the app shell with permission-driven menus;
    - the notifications badge and screen;
    - Arabic and English texts for every API error code.

## D-067: Sign-in screen layout
- **Date:** 2026-12-27
- **Question:** What should the sign-in screen look like?
- **Options:** Split: brand panel + form / Centred card
- **Answer:** **Split.** A deep navy brand panel carries the company name and the soil-strata motif from the app shell, beside a calm form. On phones the panel becomes a band at the top.

## D-068: Keep the section chooser
- **Date:** 2026-12-27
- **Question:** After sign-in, show the old chooser (barcode system or internal lab)?
- **Options:** One app, sections in the menu / Keep the chooser
- **Answer:** **Keep the chooser.** After sign-in, a person who can use both sections chooses one:
  - `barcode.access` is the barcode system;
  - `lab.access` is the internal lab.
- A person with only one section goes straight to it. A person with neither (for example, administration only) goes to the home screen.
- The shell shows the chosen section's menu plus administration and account items, and has a "switch section" control for people who can use both.

## D-069: P1-T09 screens approved
- **Date:** 2026-12-27
- **Question:** Approve the P1-T09 screens (sign-in, forced and own password change, section chooser, shell with permission menus, notifications badge and screen) and their wording?
- **Options:** Approve and commit / Changes first; wording fine / change wording
- **Answer:** **Approved as built.** Wording kept: sign-in tagline «المختبر الجيوتقني وفحص المواد»; sections «تقارير الباركود» (stamped reports and their check codes) and «المختبر الداخلي» (testing requests and work inside the lab).

## D-070: Keep the 30 s server-status check
- **Date:** 2026-12-27
- **Question:** The home page's server-status badge checks the server every 30 s (D-023). Keep it, given D-065 (no polling)?
- **Options:** Keep the 30 s check / Check on focus only
- **Answer:** **Keep it.** It is the one timed request in the app: one light request, only while the home page is open. Nothing else is polled.

## D-071: P1-T10 scope and method
- **Date:** 2026-12-27
- **Question:** How to build P1-T10, and include an audit-log viewer?
- **Options:** Go, with audit viewer / Go, users and roles only
- **Answer:** **Go, with the audit viewer.** Opus writes the spec and tests, Sonnet builds, Opus reviews and screenshots, then the owner approves. Scope: a new backend users API (list, add, edit, suspend, temporary password), the users screen, the roles and permissions editor, and a filterable read-only audit log.

## D-072: Temporary passwords are generated by the system
- **Date:** 2026-12-27
- **Question:** Where does a temporary password come from?
- **Options:** System generates, shown once / Admin types it
- **Answer:** **System generates it.** A strong random password is shown once to the admin with a copy button; the person must change it at first sign-in.

## D-073: Accounts are suspended, never deleted
- **Date:** 2026-12-27
- **Question:** Can accounts be deleted?
- **Options:** Suspend only, never delete / Delete when never used
- **Answer:** **Suspend only.** Suspending blocks sign-in and ends the person's sessions (bumps `password_version`); it can be undone. Reports and the audit trail keep pointing at the real person.

## D-074: Usernames are fixed after creation
- **Date:** 2026-12-27
- **Question:** Can an admin change a username?
- **Options:** Fixed after creation / Editable
- **Answer:** **Fixed.** The username is the stable sign-in name the audit log records. Display name, e-mail, mobile and roles stay editable.

## D-075: To manage a person you must hold all their permissions
- **Date:** 2026-12-27
- **Question:** Someone with only "manage users" could give a temporary password to a more powerful person and sign in as them, getting around D-050. How to close it?
- **Options:** Hold all their permissions / Only for temporary passwords / Leave as is
- **Answer:** **Hold all their permissions.** To edit, suspend, reactivate or give a temporary password to someone, a non-superuser must hold every active permission that person's roles give (whether or not the account is active). Superusers are exempt; superuser accounts stay protected (D-050). Refused with 403 `permission_not_held`. The API marks each user `manageable` for the viewer; the screen disables the form, hides the actions and explains why.

## D-076: P1-T10 screens approved
- **Date:** 2026-12-27
- **Question:** Approve the users, roles and audit log screens?
- **Options:** Approve, commit after the fix / Changes first
- **Answer:** **Approved**, to be committed once D-075 is in and `pnpm check` passes.

## D-077: P1-T11 method
- **Date:** 2026-12-27
- **Question:** How to build the Phase 1 end-to-end and acceptance tests?
- **Options:** Opus writes, Sonnet fixes / Opus does it all
- **Answer:** **Opus writes the Playwright scenarios, Sonnet fixes what they expose, Opus reviews**, then the owner approves closing Phase 1. Scenarios: real sign-in, forced password change, section chooser, an admin adds a user who then signs in, suspension blocks them, and one real write through the Vite proxy (CSRF, Origin and X-MKCL end to end).

## D-078: E2E accounts come from a dev-only seed command
- **Date:** 2026-12-27
- **Question:** How are e2e accounts created?
- **Options:** Seed command, dev only / Separate e2e database
- **Answer:** **A seed command.** It refuses to run unless DEBUG is on, creates or resets only accounts named `e2e_*` with fresh random passwords, and writes them to a git-ignored file. It never touches other accounts.

## D-079: /auth/me answers 204 when signed out
- **Date:** 2026-12-27
- **Question:** A signed-out /auth/me 403 shows as a console error on every sign-in page visit. How to handle it?
- **Options:** Return 204 when signed out / Keep 403, allow it in tests
- **Answer:** **204 No Content for a visitor**, so the console stays clean. Every other endpoint still answers 403 `not_authenticated`.

## D-080: Phase 1 closed and merged to main
- **Date:** 2026-12-28
- **Question:** P1-T11 done and every check passes. Close Phase 1?
- **Options:** Commit, merge to main / Commit, keep branch / Review first
- **Answer:** **Commit and merge.** Phase 1 (platform core) is done; main is fast-forwarded to `feat/p1-platform-core`, as for Phase 0 (D-037). Next: propose Phase 2 (unified master data).

## D-081: Phase 2 starts with model questions
- **Date:** 2026-12-28
- **Question:** How to start Phase 2 (unified master data)?
- **Options:** Model questions first / Opus drafts, owner approves / Pause here
- **Answer:** **Model questions first.** Opus reads PROJECT_SUMMARY.md, the project report and the old code's structure (never customer records), then asks short surveys on the domain model before any spec. After that, the Phase 1 method: Opus specs and tests, Sonnet builds, owner approval per task.

## D-082: Every customer has a code
- **Date:** 2026-12-28
- **Question:** Who gets the 5-letter + 4-digit customer code?
- **Options:** Every customer, auto / Lab customers only / Drop the code
- **Answer:** **Every customer**, imported barcode customers included, gets a random unique code at creation (5 letters A–Z without I and O, then 4 digits 1000–9999). It never changes.

## D-083: One permission to see ID/CR numbers
- **Date:** 2026-12-28
- **Question:** Who may see a customer's national ID / CR number?
- **Options:** One permission, both sections / Per section
- **Answer:** **One permission everywhere** (barcode, lab, search, exports). Without it the number is masked (last 4 digits only) and the full value never reaches the browser.

## D-084: The office lives on the project
- **Date:** 2026-12-28
- **Question:** Where does the engineering office live?
- **Options:** On the project / On the customer only / Both, independent
- **Answer:** **On the project** (and so on its reports and services). A customer may have a usual office, used only as the default for new projects.

## D-085: Duplicate customers
- **Date:** 2026-12-28
- **Question:** What to do about duplicate customers?
- **Options:** Warn on name/mobile, block same ID / Warn only / Block name and ID
- **Answer:** **Warn, and block only the same ID/CR.** A similar name (after Arabic normalisation) or the same mobile (phone key) shows a warning listing the matches; the same ID/CR number is refused.

## D-086: A plot is unique per city
- **Date:** 2026-12-28
- **Question:** How unique is a plot key (plan digits + `#` + normalised plot)?
- **Options:** Unique per city / Unique everywhere
- **Answer:** **Per city.** City + plot key identifies a plot; the city defaults to Madinah.

## D-087: Plot owners are names with an optional customer link
- **Date:** 2026-12-28
- **Question:** What is an owner in a plot's owner chain?
- **Options:** Name, optional customer link / Always a customer
- **Answer:** **A name as on the deed**, with an optional link to a customer and a "since" date. The chain keeps current and previous owners.

## D-088: A project is a customer's job on a plot
- **Date:** 2026-12-28
- **Question:** What is the Project that reports and lab services link to?
- **Options:** A customer's job on a plot / One per service
- **Answer:** **A customer's job:** name, customer, office (D-084), optional plot, district. One project collects many barcode reports and lab services (MG, MGFD, MGDL, CN, SMP), each with its own number.

## D-089: Delete unused records, archive the rest
- **Date:** 2026-12-28
- **Question:** How are customers, offices, plots and projects deleted?
- **Options:** Delete unused, archive the rest / Archive only
- **Answer:** **A record nothing points to may be deleted** (by those allowed); anything linked can only be archived: hidden from pickers, still shown where it is used, and restorable.

## D-090: One shared set of master-data permissions
- **Date:** 2026-12-28
- **Question:** Master data is shared by both sections; what about the barcode-only codes?
- **Options:** One shared set / Keep per section
- **Answer:** **One shared `master.*` set** used by both sections: add customers, edit customers, see customer ID numbers, delete projects, manage offices, edit plots, approve plots. The old `barcode.customer.*`, `barcode.project.delete` and `barcode.office.manage` codes are retired, and every role that held them gets the matching new codes (a data migration, audited).

## D-091: Anyone in either section can view master data
- **Date:** 2026-12-28
- **Question:** Who can see the customers, offices, plots and projects lists?
- **Options:** Anyone in either section / A view permission
- **Answer:** **Anyone with barcode or lab access** can search and view them (ID numbers masked per D-083). Adding, editing, archiving and deleting need their own permissions.

## D-092: Plot register and approval in Phase 2
- **Date:** 2026-12-28
- **Question:** How much of plots belongs in Phase 2?
- **Options:** Register + approval now / Register only / Everything now
- **Answer:** **The register and its approval.** City, plan, plot, district, ID type, deed number, area, coordinates, owner chain, and approval (any edit cancels it). AI deed reading, maps, boundaries and KML come with the soil-lab phase.

## D-093: Customer phones
- **Date:** 2026-12-28
- **Question:** How many phone numbers does a customer have?
- **Options:** One mobile + optional second / One mobile / Any number of contacts
- **Answer:** **A main mobile and an optional second number**; phone search matches both (phone key, D-055).

## D-094: P2-T01 model approved
- **Date:** 2026-12-28
- **Question:** Go ahead with the drafted master-data model?
- **Options:** Go with this model / Change something
- **Answer:** **Go.** Opus writes the spec and tests, Sonnet builds.
  - Customer: code (fixed), name, kind (individual / company / government / engineering office / other), ID/CR, mobile, second mobile, e-mail, usual office, notes, archived.
  - EngineeringOffice: name, CR, contact, phone, e-mail, archived.
  - Plot (unique by city + plot key): city (Madinah default), plan, plot, district, ID type (deed / investment / plan + site / coordinates only), deed number and date, area m², lat/lng, approved by/on (any edit cancels it); owners: name, optional customer, since, current or previous.
  - Project: name, customer, office, optional plot, district, archived; barcode reports and lab services link to it in later phases.
  - Every record keeps legacy ids for the importer and created/updated by and at, and every change is audited.

## D-095: ID/CR numbers are encrypted at rest
- **Date:** 2026-12-28
- **Question:** How are ID/CR numbers stored?
- **Options:** Encrypted / Plain text
- **Answer:** **Encrypted** with the secrets key (D-052), plus a keyed hash for duplicate blocking (D-085) and exact search. A database copy alone does not reveal them. Searching by ID needs the full number.

## D-096: Cities are compared after normalisation
- **Date:** 2026-12-28
- **Question:** Plot cities were compared exactly as typed. How should they match?
- **Options:** Normalise spelling / Fixed city list / Exact, as now
- **Answer:** **Normalised.** A plot is unique by the city's search key (same Arabic normalisation as search) + plot key; the city is still shown as typed.

## D-097: Master-data API rules
- **Date:** 2026-12-28
- **Question:** Which permission each master-data action needs.
- **Options:** Accept / Change
- **Answer:** **Accepted.**
  - Projects: anyone in either section adds and edits; deleting or archiving needs `master.project.delete`.
  - Offices: add, edit, archive and delete need `master.office.manage`.
  - Plots: add, edit, owners, archive and delete need `master.plot.edit`; approving needs `master.plot.approve`.
  - Customers: adding needs `master.customer.create`; editing, archiving and deleting need `master.customer.edit`.

## D-098: Default plot roles
- **Date:** 2026-12-28
- **Question:** Which default roles get the plot permissions?
- **Options:** OK / Change
- **Answer:** **As proposed.** `master.plot.edit` goes to seeded roles holding `lab.soil.register`; `master.plot.approve` to seeded roles holding `lab.soil.review` or `lab.final_approve`. Roles already in a running database get them only when an admin adds them.

## D-099: P2-T01 committed
- **Date:** 2026-12-28
- **Question:** Commit P2-T01 once the city rule is in and the full check passes?
- **Options:** Commit / Review first
- **Answer:** **Commit**, migrate the development database, then start P2-T02 (APIs) with D-097.

## D-100: P2-T02 go-ahead
- **Date:** 2026-12-28
- **Question:** Build the master-data APIs the same way as before?
- **Options:** Go: Opus tests, Sonnet builds / Change scope
- **Answer:** **Go.** Customers, offices, plots (owners, approval) and projects, with search, filters, paging and the D-097 rules. Opus writes the API spec tests, Sonnet builds, Opus reviews, owner approves.

## D-101: Customer search
- **Date:** 2026-12-28
- **Question:** What does the customer search box match?
- **Options:** Name, code, mobile, full ID / Name and code only
- **Answer:** **Name (normalised, partial), code (partial), either mobile (when the query looks like a phone), and the full ID/CR exactly** — the ID match only for people allowed to see ID numbers.

## D-102: Seeing a full ID is on request and audited
- **Date:** 2026-12-28
- **Question:** Should seeing a full ID/CR be recorded?
- **Options:** Show on request, audited / Always shown, not audited
- **Answer:** **On request, audited.** The customer page shows the masked number with a "show" button; showing it fetches the full number (needs `master.customer.view_ids`) and records `master.customer.id_viewed`. Lists and exports never carry full numbers.

## D-103: Find by ID is a separate, audited POST (amends D-101)
- **Date:** 2026-12-28
- **Question:** A full ID in `?q=` can land in web-server and proxy logs. How should ID search work?
- **Options:** Separate POST, audited / Keep in search box
- **Answer:** **A separate POST** (`customers/find-by-id/`, number in the body), needing `master.customer.view_ids`, each search audited (`master.customer.id_searched`, no number stored). The search box matches name, code and phone only.

## D-104: Archived records cannot get new links
- **Date:** 2026-12-28
- **Question:** Should the server refuse archived records in new links?
- **Options:** Refuse new links / Pickers only
- **Answer:** **Refuse** (400 code `archived`) when an archived customer, office or plot is newly linked (project customer/office/plot, usual office, plot owner). Existing links stay. The duplicate warning still lists archived customers, marked as archived.

## D-105: Plot area is positive when given
- **Date:** 2026-12-28
- **Question:** Should plot area be positive?
- **Options:** Positive when given / Leave as is
- **Answer:** **Yes:** optional, but greater than 0 when given (400 code `invalid`).

## D-106: P2-T02 committed after the fixes
- **Date:** 2026-12-28
- **Question:** Commit P2-T02 after D-103..D-105?
- **Options:** Commit after fixes / Review first
- **Answer:** **Commit after fixes**, then propose P2-T03 (screens).

## D-107: Two-day goal is breadth at acceptable quality
- **Date:** 2026-12-28
- **Question:** With about 2 days left, what should the work aim for?
- **Options:** Barcode go-live (P2–P4) / Breadth over depth / Keep the current pace
- **Answer:** **Breadth over depth, but only so that all of the project's features work at acceptable quality.** ROADMAP.md is **not** changed to match this goal. Instead, PROGRESS.md records what was finished (and what was left out) in each phase, so the full roadmap can be completed later.

## D-108: cPanel (Python app) hosting active now; VPS kept
- **Date:** 2026-12-28
- **Question:** (Owner instruction, given with D-107.)
- **Answer:** **Adapt the project to cPanel hosting with Python, and make that the active setup for now. Keep the VPS (Docker) setup working**, so a later move to a VPS needs no rewrite. Details are confirmed by survey (D-110 onward).

## D-109: Faster working mode (until the owner says otherwise)
- **Date:** 2026-12-28
- **Question:** Which speed-ups may be used?
- **Answer:** **All three, until the owner says to go back to the original plan:**
  1. One survey per phase, asking all of that phase's questions up front.
  2. No go-ahead survey per task within an approved phase. Each task still gets one approval survey before its commit.
  3. Per task, run `pnpm check` steps 1–12. Run e2e once, at the end of each phase.

## D-110: cPanel database is PostgreSQL
- **Date:** 2026-12-28
- **Question:** Which database does the cPanel host provide?
- **Options:** PostgreSQL / MySQL-MariaDB only / Don't know
- **Answer:** **PostgreSQL.** VPS and cPanel use the same engine.

## D-111: Background jobs on cPanel run from cron
- **Date:** 2026-12-28
- **Question:** cPanel can't keep workers running. How do background jobs run there?
- **Options:** Cron jobs / Inside the request only
- **Answer:** **Cron jobs.** A cPanel cron runs a jobs command every minute, and small jobs run inside the request. On a VPS the same code runs on Celery. One setting chooses between them.

## D-112: Files on cPanel go in a private folder on disk
- **Date:** 2026-12-28
- **Question:** Where do uploaded files live on cPanel?
- **Options:** Private folder on disk / External S3 service
- **Answer:** **A private folder outside public_html**, served only through the app (streamed, as today). A VPS keeps S3. One setting chooses between them.

## D-113: cPanel plan features
- **Date:** 2026-12-28
- **Question:** What does the cPanel plan include?
- **Answer:** **"Setup Python App" is confirmed. Nothing else is known yet** (no access). **Assume no Redis.** Use database cache, sessions and throttles. The deploy guide must cover both the case with Terminal/SSH and the case without it, and give the cron line to add if Cron Jobs is available.

## D-114: Report types get a small admin screen
- **Date:** 2026-12-28
- **Question:** Report types come only from the import (Phase 4). How are they created before then?
- **Options:** Small admin screen / Import only
- **Answer:** **A small admin screen:** name, number prefix and responsible users, for holders of `barcode.type.manage`. The importer fills it too.

## D-115: Verification-page photos are uploaded by an admin
- **Date:** 2026-12-28
- **Question:** Where do the public verification page's lab photos come from?
- **Options:** Admin uploads them / Fixed images in the app / No slideshow
- **Answer:** **An admin uploads and orders them on a small settings screen.** With no photos, the page has no slideshow.

## D-116: Phase 3 parts that may be thinner
- **Date:** 2026-12-28
- **Question:** If time is short, which Phase 3 parts may be simpler?
- **Answer:** **Excel export** (the filtered list with its visible columns) and **bulk job progress** (running / done / n failed, no live progress bar). The version history UI stays full. The workflow, stamping and permissions stay complete. Anything made thinner is recorded in PROGRESS.md.

## D-117: Defaults accepted (P2-T02 build and the report office)
- **Date:** 2026-12-28
- **Answer:** **All accepted:**
  1. A new project skips an archived usual office and is created without one.
  2. A plot owner's name can be corrected even if the linked customer is archived.
  3. Plot area is checked only when it changes.
  4. Find-by-ID results include archived customers, marked as archived.
  5. A report's office is taken from its project and can be changed.

## D-118: Barcode behaviour the spec left open (P3 backend)
- **Date:** 2026-12-28
- **Answer:** **All accepted.**
  1. Every upload is a numbered version, including rejected or replaced files.
  2. The stamp date is the final-approval day (Riyadh); a restamp keeps the original approval date.
  3. Final users may restamp any approved report.
  4. A restamp keeps the earlier stamped copy for imported reports. For other reports the earlier copy is referenced in the audit log and never deleted.
  5. When the project changes, the office follows the new project unless one is chosen.
  6. Responsible and approver are optional on create, and must be active section members.
  7. A type with no reports has no suggested next number.
  8. A type's responsible users are only stored and shown.
  9. Bulk restamp runs one report after another in one job, up to 10,000 reports; the starter is notified when it ends.
  10. The dashboard counts reports by status (deleted excluded), plus my tasks, customers, projects and members.
  11. Search: 1–8 digits match the number's digit runs, phone-like queries match mobiles, and other text matches number, customer, office and project.
  12. Export columns: number, type, status, project, customer, office, responsible, approver, created, approved; up to 20,000 rows.

## D-119: P2-T03 screens approved, with their defaults
- **Date:** 2026-12-28
- **Answer:** **Approved and committed.** Defaults accepted:
  1. The master-data menu shows for anyone with `barcode.access` or `lab.access`.
  2. A new project with no office chosen uses the customer's usual office.
  3. On edit, the ID field means "new number"; empty keeps the old one.
  4. Picking a customer as plot owner fills an empty deed name.
  5. Plot approval can't be withdrawn; only an edit ends it.
  6. Pickers show the first 50 matches.

## D-120: cPanel hosting profile (H-01) and the barcode backend (P3-T01..T06) approved
- **Date:** 2026-12-28
- **Answer:** **Both approved and committed.**
  - **Hosting:** `DJANGO_SETTINGS_MODULE=config.settings.cpanel`. Cron runs `run_jobs`. Files live in `MKCL_MEDIA_ROOT`, outside public_html. No Redis: database cache with an expiry-safe incr. Assets via WhiteNoise. `manage.py deploy`. The guide is `docs/deploy-cpanel.md`.
  - **Code** stays Python 3.11-compatible.

## D-121: PostgreSQL 14+ is assumed on the cPanel host
- **Date:** 2026-12-28
- **Question:** Django 5.2 needs PostgreSQL 14+. What should we plan for?
- **Options:** Assume 14+ (owner checks) / Downgrade to Django 4.2
- **Answer:** **Assume 14+; the owner checks the host's version.** If it is older, fall back to Django 4.2 then.
- **Note for P4-T01:** printed QR codes point to `/mkcl-lab/v.php?n=<token>` (`MKCL_VERIFY_URL`). The verifier must answer on that exact path on both profiles (D-013).

## D-122: P3-T07 barcode screens approved, with their defaults
- **Date:** 2026-12-28
- **Answer:** **Approved and committed.** Defaults accepted:
  1. The PDF is shown inside the page from a `blob:` URL; the production CSP must allow `frame-src blob:` (Phase 13).
  2. Bulk approval ticks status-7 rows on the current page. Its status is polled every 3 s only while the user's own job runs (an allowed exception to D-070).
  3. The dashboard shows my tasks plus cards for statuses 1, 3, 4, 7 and 5, each linking to the filtered list.
  4. In add report, the suggested number applies until the user types; a customer's only project is auto-picked.
  5. Delete is hidden for the current version and for the QR-served version.

## D-123: Typed, role-based tasks
- **Date:** 2026-12-28
- **Options:** Typed tasks, role-based / Keep text-based tasks
- **Answer:** **Typed tasks.** Each task links to its record or stage and closes itself when that work is done. "Awaiting final approval" tasks go to holders of the lab final-approval permission, not a named person. The Arabic task wording is kept.

## D-124: AI default model stays claude-sonnet-5-5
- **Date:** 2026-12-28
- **Options:** Claude Sonnet 5.6 / Keep claude-sonnet-5-5
- **Answer:** **Keep `claude-sonnet-5-5` as the default.** The admin can change the model in settings. Without a key, AI actions are hidden and everything else works.

## D-125: Offline drafts with auto-resend on field screens
- **Date:** 2026-12-28
- **Options:** Drafts + auto-resend / Full offline app / Online only
- **Answer:** **Drafts and the 4 mandatory photos are saved on the device as typed.** A queue resends them idempotently when the connection returns, and a saved/sending/offline indicator shows the state. The app still needs a connection to open (no service worker for now; noted in PROGRESS.md).

## D-126: Trial flag and "delete trial records"; no reset box
- **Date:** 2026-12-28
- **Answer:** **Keep a per-record trial flag, with its own numbers (`TEST-…`, `RC-9…`), and admin "delete all trial records" (type «حذف»).** The «تصفير» reset-all box is **dropped**; database backups cover that need.

## D-127: Soil stages are assigned by permission
- **Date:** 2026-12-28
- **Answer:** **One permission per stage** (e.g. register, schedule, review log, assign writer, review report, final approval). Seeded lab roles hold them (D-047). Tasks go to the holders; no named people in code.

## D-128: Settlement = input form + exact server calc + filled original workbook
- **Date:** 2026-12-28
- **Answer:**
  - **Inputs:** a form per footing size.
  - **Calculation:** the server reproduces the SETTLEMENT sheet formulas exactly (Steinbrenner, Fox via FORECAST, water/rigid/mat cases, Wyllie rock), with golden tests at 18.70 mm and 1.39 mm.
  - **Download:** the original workbook filled with the inputs and results.
  - **Kept:** manual upload of finished workbooks.
  - **Left out (in PROGRESS.md):** the in-browser spreadsheet engine and custom templates.

## D-129: Plot location + UTM only; boundary flow later
- **Date:** 2026-12-28
- **Answer:** **Kept:** location from a link or coordinates (KSA bounds, approximate marker), UTM 37N, deed reading, and plot link and approval. **Recorded in PROGRESS.md for later:** the deed rectangle, KML/KMZ and sketch boundary flow, which was off by default in the old system.

## D-130: Dispatch board uses lanes with move buttons
- **Date:** 2026-12-28
- **Answer:** **One column per rig**, with move/swap/delete-with-reason buttons, a waiting list, appointments, rig disable, a change log, and the approval gate (no approval while a plot is unapproved). Touch-friendly; no drag-and-drop.

## D-131: Phase 4 approved (verifier, photos, generator, importer, check)
- **Date:** 2026-12-28
- **Answer:** **Approved and committed.** Defaults accepted:
  1. Old `admin` accounts and role `abdullah` become superusers.
  2. `barcode.verify_photos.manage` goes to no seeded role.
  3. An existing account with the same username or e-mail is linked, not changed.
  4. A duplicate ID number stays on the first customer only.
  5. Projects with a deleted customer share one archived «عميل غير معروف (من النظام القديم)».
  6. Old notifications are not imported.
  7. The verify page shows the company name as text, with `MKCL_VERIFY_CONTACT` as an optional phone line.
  
  The old page is rendered by Django at `/mkcl-lab/v.php`, with a strict CSP and no JS. At switch-over, the old `public_html/mkcl-lab` folder must be renamed (see `docs/deploy-cpanel.md` §12).

## D-132: Project keeps the old land number
- **Date:** 2026-12-28
- **Question:** Keep old barcode projects' `land` number?
- **Answer:** **Yes.** Project gets a plain, editable, searchable `land_number` text field, filled by the importer.

## D-133: Settlement calculations (P7-T02) approved
- **Date:** 2026-12-28
- **Answer:** **Approved; committed together with P4 and P5** (it needs P5's `FileKind.SHEET` and `core/0006`). Choices:
  1. **Rock:** results are computed, but the Excel file stays a manual upload, as in the old system. The rock template is not extracted.
  2. **Rock Cd:** pre-filled with 1.12; if cleared, it is read from the guidance table by L/B, interpolating between rows.
  3. **Defaults accepted:** no new permission codes (`lab.soil.view` to read and download, `lab.soil.calculate` to compute and change). A mat ignores the water level and is flagged `water_ignored`. Deleting a set or footing is permanent and audited, and removing a file leaves its stored bytes. Poisson's ratio is fixed at 0.3 and corners at 4. H1 defaults to today in Riyadh, and B1 to "Residential Building".
  
  The calculation follows the sheet cells, not the equation picture in the template. The workbook is generated per request, not stored. Dev-only deps `formulas` and `numpy<2.5` were added: numpy 2.5's stubs break mypy at Python 3.11.

## D-134: Phase 5 approved (lab common machinery)
- **Date:** 2026-12-28
- **Answer:** **Approved; committed together with P4 and P7-T02.** Defaults accepted:
  1. An alert turns red after 24 h, worked out when it is read; there is no periodic job.
  2. There is no automatic fallback AI model; the admin chooses the model, which must support low effort and structured output.
  3. Department members come from permission prefixes; asphalt has none yet.
  4. Deleting a template asks no confirmation and keeps its stored file.
  5. Converting an inbox message into a soil request comes in P6; for now it only creates the customer.
  6. Roles already in a database don't get the new codes from the seed; an admin adds them.
  
  `file_not_usable` gets a general wording that fits every file type: «تعذّرت قراءة الملف. ارفع ملفًا سليمًا من جديد.»

## D-135: Name is "MKCL", not "MKCL One" (queued after the two-day version)
- **Date:** 2026-12-28
- **Answer:** **Rename everything people read:** screen titles, browser tab, login page, notifications, PDFs, Excel exports, the verify page and all documents. Internal code names (folders, the `mkcl` Docker project, database names) stay.

## D-136: A mandatory workflow guide for future people and AI agents (queued after the two-day version)
- **Date:** 2026-12-28
- **Answer:** Write **WORKFLOW.md** (the full guide), plus short **CLAUDE.md** and **AGENTS.md** pointers that AI tools load automatically; HANDOFF.md links it. **Rule:** an AI agent that is allowed to act without a human **may skip the surveys**. Nobody may ever deviate from the project's logic, structure, architecture, code practices, design patterns, documentation and testing, for anything they do. When a human is present, the survey workflow applies as before.

## D-137: Phase 6 backend approved (soil lifecycle A)
- **Date:** 2026-12-28
- **Answer:** **Approved.** It is committed once the phase-end e2e work is in. Defaults accepted:
  1. Dispatch accepts paid, deferred or exception; partly paid waits.
  2. Any layer text with «طين»/clay (clayey sand included) opens a clay-sample task.
  3. A rig with no driller sends its tasks to everyone with `lab.soil.drill`.
  4. The driller route opens on the rig they drive, otherwise the first rig.
  5. No stops onto a disabled rig, and no approval while a disabled rig holds stops.
  6. Edits after approval send the driller a «تعديل على مسار غدًا» task.
  7. Registration creates a master project «دراسة تربة MG-x», except for trial records.
  8. Deleting trial records leaves the plot and customer.
  9. Live roles need `lab.soil.deliver` added by an admin.
  10. Stages 5–9 can be moved by hand until the P7 content gates exist.
  11. Big projects wait at stage 2 (no quotation or contract yet).
  
  MG continues as `MG-<n>` from 6831 (old `lab.js` max+1); trial records are TEST-NNN (D-126). UTM 37N uses Krüger 3rd order and matches the old example (561930 / 2706090).

## D-138: Phase 6 screens approved; small gaps a–e fixed next, f later
- **Date:** 2026-12-28
- **Answer:** **Approved and committed** with the Phase 6 backend and the phase-end e2e (P2-T04, P3-T08, P4). Choices accepted:
  1. Dispatch uses buttons, not drag-and-drop.
  2. The driller route is cached on the device per day and rig.
  3. The English gate texts are new translations; the Arabic is verbatim from the old system.
  
  **Fix now (follow-up task P6-F1):**
  - (a) Expose `log_status`/`log_id` on the soil project, so "resolve hold" shows only when the log is on hold.
  - (b) Let the scheduling role pick a rig's driller (a drillers list under `lab.soil.dispatch`).
  - (c) Let a driller list rigs, so a relief driller can switch.
  - (d) Start a new borehole with one empty layer from 0 m.
  - (e) Show a stop's engineer.
  
  **Later (PROGRESS.md):** (f) logs created when the day is approved, so the first offline "arrived" can open the log.

## D-139: Phase 7 (soil lifecycle B) decisions
- **Date:** 2026-12-28
- **Answer:**
  1. **Borehole log sheet:** a print page in the browser for now, as in the old system. A saved Arabic + English PDF comes later (PROGRESS.md).
  2. **Workflow:**
     - A writer can be assigned only after at least one settlement calculation is done or its Excel file uploaded (rock: the uploaded file).
     - The manual moves for stages 5–9 are removed (ends D-137 #10); only the real actions move a project, and send-backs with a reason stay.
     - The working file after review is chased by a task and an alert (red after 24 h) but does not block final approval.
  3. **Stamp:** 60 pt QR, first page, bottom-left, **18 pt** margin (fix `stamp.margin_pt` from 24), caption `[TRIAL ]MG-n YYYY-MM-DD`, set in lab settings. A change applies only to reports issued afterwards; there is no re-stamp.
  4. **Trial reports** resolve on the public QR page with a red "trial, not an official report" notice, and the stamp says TRIAL.
  5. **Issued reports** live on the soil project and are verified by the same public QR page with a random 80-bit code; they are not added to the Barcode list. The final approver can issue a corrected copy under the same QR, which always opens the latest approved copy.
  6. **Checklists:** writer 9 items, reviewer the same plus "calculations"; all boxes are required, with no scroll-to-end lock.
  7. **Summary and payment:** the description and review staff, the lab manager and final approvers may edit the summary before final approval, each with a reason and logged. Final approval freezes it. An unpaid project needs a written, recorded reason for final approval.
  8. **Defaults, as in the old system:**
     - Density/consistency is suggested from SPT and fracturing from RQD. The engineer can override, and the driller's type is kept.
     - Log approval is blocked until every layer is described. A description can be copied from another borehole.
     - "Request samples" gives the driller a dated task and holds the log until the samples arrive.
     - The log approval form takes D, q, fill, gravel, water, 6 checks and a pasted engineer message (a text rule, no AI).
     - Approving the log creates the calculation task and a prefilled settlement set. The English header is typed by staff.
     - The writer is chosen with a due date. Reports are PDF with numbered versions, and returns are counted.
     - A final rejection goes back to stage 8 with a reason.
     - The final-approval cards show payment, writer, lateness, returns and days since the site visit.
     - No new permissions.

## D-140: P6-F1 fixes approved; two small gaps go to Phase 7
- **Date:** 2026-12-28
- **Answer:** **Approved and committed.** This covers fixes a–e (D-138) and the direct-link fix: a signed-in admin who opens a link reaches it after choosing a section, if that section allows it. **Added to the Phase 7 scope:**
  1. Choose a stop's accompanying engineer on the dispatch board.
  2. Keep a direct link through sign-in, so a signed-out user lands on it after signing in.

## D-141: Phase 7 backend approved
- **Date:** 2026-12-29
- **Answer:** **Approved**; it is committed with the Phase 7 screens.
  1. The public QR page shows the customer name for soil reports, like barcode; it never shows phone or ID numbers.
  2. A PDF that can't be stamped **blocks** final approval (422) until a readable PDF is uploaded. This differs from the old system, which issued it unstamped.
  3. A corrected copy uses today's stamp settings and date.
  4. Working files may be PDF, image or xlsx; Word and zip come later.
  5. The settlement header district is prefilled from the Arabic name, and staff retype it in English.
  6. The lab manager (`lab.alerts.view_all`) may upload in place of the writer and edit the summary.
  
  Verification extends `verify.find()` (barcode, then soil) instead of adding IssuedDocument; that table waits for a third document kind. The barcode stamp output is byte-identical (regression hashes; re-take them if pypdf, reportlab or qrcode are upgraded). `stamp.margin_pt` defaults to 18.

## D-142: Phase 7 screens approved, with four fixes before the commit
- **Date:** 2026-12-29
- **Answer:** **Approved and committed** together with the Phase 7 backend (D-141). Fixed before the commit:
  1. **Clay bug:** the soil-type reading accepts both «عربي (English)» and «عربي — English», so clay and silt layers get consistency (e.g. Very stiff), not density. "Clayey Sand" and "Silty Sand" stay non-cohesive.
  2. **Role rights:** `master.plot.approve` goes to `soil_scheduling` and `lab_manager`; `master.customer.create` goes to `soil_registration` and `lab_manager`. The seed already had all of these except plot approval for `soil_scheduling`, which was added. Databases whose roles were created before these codes existed still lack them (`sync_permissions` never changes an existing role, D-039). The dev database was topped up by hand; any other database is fixed once before go-live (open item).
  3. **Accompanying engineer:** new `GET /soil/engineers/` under `lab.soil.dispatch` lists active holders of describe or review. The stop dialog uses it, so schedulers no longer need `lab.tasks.assign`.
  4. **Log-sheet photos:** ordered N, S, E, W, then by borehole. Each is captioned with its direction or its borehole name only.

  Screens: description panel (iPad), log approval dialog with the pasted-message reader, recommendations card, settlement panel, report panel, final approval page `/soil/final` («الاعتماد النهائي», `lab.final_approve`), and the A4 log-sheet print page. Results show 2 decimals. Final-queue cards carry the version number that the QR opens. The phase-end e2e (`soil.spec.ts`, ar/en) takes a TEST project from registration to a stamped report with the red TRIAL notice on the QR page.

## D-143: Phase 8 (level receipts) decisions
- **Date:** 2026-12-29
- **Answer:** research notes on the old module (rebuild doc 40, `lab.js` receipts section) are summarised here.
  1. **Letter:** a browser A4 print page (Gregorian + Hijri), like the soil log sheet. «مسودة» watermark until approved **and** paid (D-015); «تجريبي» for trial records. The QR is printed only on the clean letter. The QR page shows the letter's details, with no download, and trial letters get the red TRIAL notice (as D-139). A saved server PDF comes later.
  2. **Letterhead, stamp, signature:** the old system's images are the defaults. The signatory's name and title come from lab settings; phone numbers and region become two new lab settings.
  3. **Permissions:** a new `lab.receipts.register` goes to soil registration, soil scheduling, soil review, lab manager and contracts. `manage` keeps the board, summary confirmation, the decision and old projects. `lab.final_approve` approves or returns. `lab_executive` also gets `lab.receipts.view`.
  4. **Technicians** are real users with `lab.receipts.perform` and see only their own visits. Suggestions and the board pick from them.
  5. **Old projects:** a `PastSummary` table with add, edit and search screens, starting empty. The 192 old summaries are real data: they are imported later on the real server only, never through Git.
  6. **Decision vs wording:** when the decision differs from the comparison, the distributor must edit the letter text before saving.
  7. **Old defaults accepted:**
     - Rules: 11:00 cut-off and Friday skip (no holiday calendar); 0.05 m tolerance, 0.1 m spread, 8 required photos (4 ground and 4 staff, one per direction); the old comparison rules (fill or debris = bad; pit bottom has no "deeper"); auto «لا مانع» by النظام when clean.
     - Payment: unpaid, paid or «ضمن عقد دمك», changeable any time (also after approval), audited, hidden without `lab.money.view`. A re-receipt copies the payment.
     - Letter: dated by the visit date; Hijri date from the browser (Umm al-Qura); MGDL-n taken at registration.
     - Re-receipt: new numbers.
     - Visit: works offline.
     - Verify: the receipt lookup extends `verify.find()`.
  8. **Role top-up:** an add-only command copies missing seed codes into the built-in roles. It never removes codes or touches custom roles, and it is audited. Run it once before go-live and after upgrades. This settles the open item from D-142.

## D-144: Phase 8 backend approved
- **Date:** 2026-12-29
- **Answer:** **Approved**; it is committed with the Phase 8 screens.
  1. The letter's signatory title defaults to «مدير المختبر» from lab settings. The old letter used «مدير منطقة المدينة المنورة»; either can be set in lab settings.
  2. The public QR page finds receipt letters by QR token only, never by MGDL number (the D-013 guessing risk).
  3. Uploading a replacement letterhead, stamp or signature comes later; the old images are the defaults.
  4. `letters.phones` starts empty and the owner fills it in lab settings. `letters.region` defaults to «منطقة المدينة المنورة».
  5. `pnpm roles:topup` restores a seed right that an admin removed from a built-in role; it never touches custom roles.
  6. The vitest per-test timeout is 15 s, because loaded machines pushed some soil screen tests past 5 s.
  
  Notes from the build:
  - A technician is an active `perform` holder without `manage`.
  - A re-receipt of a trial record is itself a trial.
  - A typed manual MG number is added to the past summaries unless the record is a trial or the number already exists.
  - The lab executive can only view receipts.

## D-145: Redesign after the two-day version (queued)
- **Date:** 2026-12-29
- **Answer:** the owner finds the old system's design much better than the current one. After the two-day version, which ends 2026-12-29, the look gets a full redesign starting from the old design. The two-day version ships with the current design; no design work goes into it.

## D-146: Today's scope: thin Phases 9–12, built in parallel (today only)
- **Date:** 2026-12-29
- **Answer:** the two-day version is finished today. Phase 8 is finished and committed. Phases 9 (samples), 10 (compaction), 11 (concrete) and 12 (GeoSystem tools) are built **at the same time**, each as a thin working version:
  - records, workflow states, list and detail screens, and the key rules;
  - one e2e per phase;
  - deeper features listed in PROGRESS.md for later.
- **For today only:**
  - one decision survey covers Phases 9–12;
  - each open choice defaults to the old system's behaviour unless that behaviour is clearly broken;
  - commits go in after the checks pass, with no approval survey before each one;
  - every default taken is listed for the owner to review later.

## D-147: Phases 9–12 decisions (one survey, D-146)
- **Date:** 2026-12-29
- **Answer:** everything follows the old system (research at `phase9-12-research.md`, summarised here) except the points below.
  1. **Samples, new right:** a new `lab.samples.approve` assigns tests and approves extra tests. It goes to Contracts & distribution and the Lab executive; the Lab manager gets it through LAB_ALL. Field technicians keep `lab.samples.manage`.
  2. **Compaction contract and level receipt:** the contract records "level receipt included". Whoever registers the receipt picks the contract, and the receipt's payment becomes «ضمن العقد». Samples are still auto-created by a trip contract that includes a sample test, also marked «ضمن العقد».
  3. **Fixes to broken old behaviour:**
     - Sample states only move forward and advance by themselves; the engineer sets «صدر».
     - Compaction PASS/FAIL uses the percentage rounded to 1 decimal, as printed.
     - The compaction F08 report is a print page with a «مسودة» watermark until approved; its QR comes later.
     - Concrete crush results lock once the age report is sent; «إرجاع للتعديل» unlocks them.
     - Concrete reports print the real receipt and crushing dates.
  4. **Counters:** concrete specimen codes use their own keys, separate from the old registry's `CN` key: `SAMPLE:CN`, `SAMPLE:SL/AG/SA/AS`, `SAMPLE_REQ`, `SAMPLE_REPORT`, `POUR`.
  5. **GeoSystem tools:** frontend only. Data stays in the browser, as in the old system, behind `lab.geo_tools.use`.

## D-148: Defaults taken while building Phases 8–12 (owner to review later)
- **Date:** 2026-12-29
- **Answer:** taken under D-146 (old behaviour unless broken; no approval survey before each commit). Change any of these later through a survey.
  - **Receipts:**
    - No kind filter on the list.
    - The letter's Gregorian date is YYYY-MM-DD with Latin digits.
    - The technician filter shows to managers only.
    - New dependency `qrcode-generator@2.0.4` (MIT, pinned) draws the letter QR.
    - The technician's device warns at a fixed 0.1 m spread.
  - **Samples:**
    - Trial samples are TEST-nnn, with no request or report number.
    - Report numbers are MKCL-<n>. The code year is the local year, and counters never reset.
    - Tests go only to active holders of `lab.samples.manage`.
    - Result files may be PDF, image or xlsx.
    - The Lab executive also holds `lab.samples.manage`, so they can open the screens.
  - **Compaction:**
    - The old six states, 95% by default, and the template defaults.
    - Payment comes before assignment, and a contract counts as paid.
    - The technician is the assigned real user.
    - The F08 report is in English and signed by real users.
    - A point contract takes the executed-points count at creation.
    - The contract → receipt link is made from the contract page.
  - **Concrete:**
    - The pour number P-YYYY-NNNN never resets.
    - Trial pours use TEST numbers, so a trial report number could match a real one (no uniqueness check).
    - The fracture type is required; the old system defaulted to Type 1.
    - There is no pass/fail rule.
    - The approver comes from the `letters.manager_*` settings.
    - A pour is issued when every age report is done.
    - Execution checks the permission only, not the assigned technician.
  - **GeoSystem:**
    - Fixed English labels on the printed sheets.
    - The fractions line shows only when both #4 and #200 are typed.
    - Values that aren't numbers count as empty.
    - The log print shows every boring, one per page.
    - English USCS names were added.

## D-149: Rename, workflow docs and a deployment guide for someone else (owner survey)
- **Date:** 2026-12-30
- **Context:** The owner asked for D-135 (rename) and D-136 (workflow docs) now, plus deployment instructions specific enough for another person, probably an AI agent, to deploy without them.
- **Answers:**
  - **Address:** the new MKCL replaces the old system on `lab.majazalkhalig.com.sa`, so QR codes already printed keep working (the app answers `/mkcl-lab/v.php`). `MKCL_VERIFY_URL` keeps its default.
  - **Deployer access:** the guide gives terminal/SSH commands first, with the cPanel-screen way beside each step.
  - **Code hand-over:** one release zip made by a new `pnpm release` command (server code, built pages, requirements.txt; no secrets, no customer data, no Node needed on the server).
  - **Old data:** a trial run first, with no real data, on a temporary address; importing the old data and moving the app to `lab.majazalkhalig.com.sa` is a separate switch-over step, done only when the owner says so.

## D-150: Commit approved; the trial database is emptied at switch-over (owner survey)
- **Date:** 2026-12-30
- **Answers:** Commit the rename, the workflow docs, `pnpm release` and DEPLOY.md. At switch-over the trial database is emptied before the old data is imported (DEPLOY.md step 17), so test records never mix with real ones; users, roles and lab settings are entered again afterwards.

## D-151: Back to the original plan; redesign last (owner instruction and survey)
- **Date:** 2026-12-30
- **Context:** The owner ended fast mode: "go back to where we stopped before the two-days period, and continue according to the original plan, and leave the redesign for the end."
- **Answers:**
  - D-109's speed-ups end. Every task again gets its own go-ahead survey, its decision surveys, and an approval survey before its commit (D-018, ROADMAP proposed default 5).
  - **Order:** finish the barcode go-live first (the P3 gaps, then P4-T05: security review, accessibility audit, performance pass); then the P5 → P12 gaps in order; then Phase 13; the redesign (D-145) last.
  - **Planning:** at the start of each phase, its PROGRESS.md gaps and roadmap items become numbered tasks, which the owner approves, drops or reorders in one survey.
  - **Gate:** the full `pnpm check`, including every end-to-end test, before each task is called done.

## D-152: Barcode go-live phase task list (owner survey)
- **Date:** 2026-12-30
- **Answer:** All seven tasks, gaps first, then the reviews: **BG-1** bulk progress as in the old system («تم n من N — تعذر m — المتبقي تقريبًا k دقيقة», then the failed reports); **BG-2** admin bulk restamp screen; **BG-3** Excel export polish; **BG-4** security review (incl. the page CSP of D-062 now that the app serves its own pages on cPanel, client address for sign-in limits on cPanel, cron job time limit); **BG-5** accessibility audit (WCAG 2.1 AA, ar + en); **BG-6** performance pass with ~7,000 fake reports and a 200-report bulk job through cron; **BG-7** go-live rehearsal from the release zip, ending with the barcode milestone sign-off. Review findings become follow-up tasks the owner approves.

## D-153: BG-1 bulk progress (owner survey)
- **Date:** 2026-12-30
- **Answers:** Start BG-1 (Opus tests first, Sonnet builds, Opus reviews). While running: the old line «تم n من N — تعذر m — المتبقي تقريبًا k دقيقة» plus a progress bar that screen readers announce, and «بانتظار البدء…» before the first report. The reports page shows the person's running job, or the last one finished within the past hour, when they come back. At the end the first 20 failed reports are listed with the reason, each report number a link to the report, then «و n أخرى».

## D-154: Port the backend to Laravel + MySQL (owner instruction and survey)
- **Date:** 2026-12-30
- **Context:** The owner asked for instructions for another agent to replace Django and PostgreSQL with Laravel and MySQL, as fast as possible, with no Docker, Redis or S3, keeping the logic and the security procedures. Its only job is that replacement.
- **Answers:** The Laravel app is built in a new `laravel/` folder beside `backend/`; Django stays untouched and working until Laravel matches it, then a final step removes `backend/` and Docker. The agent works on its own branch `feat/laravel-port` in its own git worktree, in parallel with the barcode go-live tasks, and carries over Django changes made meanwhile. The instructions are in LARAVEL-PORT.md.

## D-155: Screen tests wait up to 10 s for an element (owner survey)
- **Date:** 2026-12-30
- **Context:** Two full `pnpm check` runs for BG-1 each failed on a different long screen test (soil driller log, then receipts visit) that passes alone: under coverage on a busy machine, the 3 s wait of `findBy…`/`waitFor` was too short.
- **Answer:** Raise Testing Library's `asyncUtilTimeout` from 3 s to 10 s (`frontend/src/test/setup.ts`). Assertions are unchanged.
