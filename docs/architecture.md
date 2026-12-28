# MKCL One: Architecture

Status: **Draft for owner review (P0-T02).** The decisions behind it are in `../DECISIONS.md`, and one ADR per decision is in `adr/`.
Audience: the engineers and agents who build and maintain the system.

---

## 1. System context

MKCL One is the internal system of a geotechnical and materials-testing lab. Staff use it to register work, move it through workflows, and issue PDF reports and letters. The public uses one page of it: scanning the QR code on an issued document to check that it is genuine.

```mermaid
flowchart LR
  staff([Staff: office, lab, managers]) -->|HTTPS, session cookie| web
  field([Field staff: drillers, receipt technicians on iPads]) -->|HTTPS, offline drafts| web
  public([Anyone holding a printed report]) -->|scan QR| verify
  subgraph MKCL One
    web[React SPA] -->|/api/ JSON, CSRF| api[Django + DRF]
    verify[Public verify page] --> api
    api --> db[(PostgreSQL 16)]
    api --> files[(Object storage: MinIO / S3)]
    api --> redis[(Redis)]
    worker[Celery worker + beat] --> db
    worker --> files
    redis --> worker
  end
  api -->|deed reading, translation| claude[[Anthropic Claude API]]
  worker --> claude
```

Everything runs from one `docker-compose.yml`: `db`, `redis`, `minio`, `backend`, `worker`, `beat`, plus `frontend` in dev (D-004, D-005, D-010, D-021).

## 2. Guiding principles
1. **The server is authoritative.** All rules, numbering, permissions and calculations run on the server, and the browser never decides anything. The old lab's browser-side rules and opaque JSON sync are dropped (D-022).
2. **Modular monolith.** There is one Django project, split into apps along business boundaries, and dependencies point only "downward" (see §4). Nothing is split into microservices.
3. **Thin views, rich services.** HTTP code validates the input, calls one service function, and serialises the output.
4. **Explicit workflows.** Every status field is driven by a declared transition table, never by ad-hoc `status = x`.
5. **Contract-first API.** The OpenAPI schema is generated from the code, and the TypeScript client is generated from the schema (D-017).
6. **Secure by default.** Every endpoint denies access unless a permission allows it. The UI hides only what the server already refuses (D-003).
7. **Arabic first.** RTL, the exact Arabic wording from the spec, and English as a full second language (D-007).

## 3. Backend layout

```
backend/
  config/            settings/ (base, dev, test, prod — all read env vars), urls.py, celery.py, asgi/wsgi
  apps/
    core/            BaseModel (uuid pk + created/updated), AuditEvent, Counter, normalisers,
                     SecretStore (encrypted), storage service, chunked upload, request guards
    accounts/        User, sessions/throttling, Permission catalogue, Role, UserRole, policies helpers
    masterdata/      Customer, EngineeringOffice, Plot (+owners, boundaries), Project
    notifications/   Notification + service `notify(recipients, kind, params, target, actor)`
    verification/    IssuedDocument (token → target), public view, legacy v.php route
    barcode/         ReportType, Report, ReportVersion, ReportNote, ReportHistory, workflow, stamping, jobs
    ai/              Claude client wrapper, rate limits, ID scrubbing, prompts
    lab_core/        Task, Alert, IntakeMessage, LabSetting, trial flag, home dashboard
    soil/            SoilProject stages, dispatch, boreholes/layers/SPT/RQD, calculations, report flow
    receipts/        LevelReceipt, Visit, Photo, Letter
    samples/ compaction/ concrete/ geotools/
    importer/        management commands: generate_fake_legacy, import_legacy
```

Each domain app has the same internal shape:

| File | Responsibility |
| --- | --- |
| `models.py` | Tables, constraints and indexes. No business logic beyond simple properties. |
| `workflow.py` | The transition table for each stateful model (see §6). |
| `services.py` | Use cases (`create_report`, `upload_version`, `final_approve` …). Each one is transactional and writes audit + history + notifications. |
| `policies.py` | Object-level permission functions (`can_upload(user, report)`), and the per-object `flags` dict sent to the UI. |
| `selectors.py` | Read queries: lists, search and dashboard counts, tuned with `select_related` and annotations. |
| `api/` | DRF serializers, viewsets/views and routers. Thin. |
| `tasks.py` | Celery tasks, which only call services. |
| `tests/` | pytest: services, policies, workflow, API, factories (factory_boy). |

### Dependency rules
```mermaid
flowchart BT
  core --> accounts
  accounts --> masterdata
  accounts --> notifications
  masterdata --> barcode
  masterdata --> lab_core
  notifications --> barcode
  notifications --> lab_core
  verification --> barcode
  verification --> soil
  verification --> receipts
  ai --> soil
  lab_core --> soil --> receipts
  lab_core --> samples
  lab_core --> compaction
  lab_core --> concrete
  receipts --> compaction
  samples --> compaction
```
An arrow `A --> B` means **B may import A**. `core` and `accounts` import no domain app. `verification` defines an `IssuedDocument` registry, and domain apps register their documents in it (verification never imports a domain app). Import-linter enforces this in CI.

## 4. Identity, sessions and permissions

**Sessions (D-008).** Django's session framework (DB-backed), with an httponly `SameSite=Lax` cookie that is `Secure` in production. The session id rotates at login.
- A middleware enforces the 12 h idle and 72 h absolute limits, and compares the session's stored `password_version` with the user's current one. A mismatch, or a disabled account, ends the session.
  - `apps/accounts/middleware.py` does this, with the limits in `MKCL_SESSION_IDLE_SECONDS` and `MKCL_SESSION_ABSOLUTE_SECONDS`. While `must_change_password` is set, it also answers 403 `password_change_required` to every `/api/` call except `health` and `auth/` `csrf`, `me`, `logout`, `password`.
- Login throttling uses Redis counters per username+IP, per account, per IP, and one global, with HTTP 429 and `Retry-After`. Limits are in `MKCL_LOGIN_THROTTLES`; a success clears only the username+IP counter. The IP is `REMOTE_ADDR`; trusting a proxy header is part of the deployment work (Phase 13). Unknown usernames still run a dummy password hash, so the response time does not reveal them.
- Endpoints under `/api/v1/auth/`: `csrf/` (sets the `csrftoken` cookie), `login/` (username or e-mail), `logout/`, `me/`, `password/` (change your own; ends your other sessions, D-045). Every failed sign-in gets the same `invalid_credentials` answer.
- Every API error has the body `{"code", "detail"}`; validation errors add `"fields": {name: [{"code", "message"}]}` (`apps/core/api/exceptions.py`).
- Legacy PHP bcrypt hashes (`$2y$`) are stored as `bcrypt_php$<hash>` and checked by `LegacyPhpBcryptHasher`. Like PHP, it compares only the first 72 bytes. They are re-hashed with the default hasher at the next successful login (D-002, D-041). The re-hash does not change `password_version`.
- The first admin is created only from the command line (`pnpm admin:create`, D-038). There is no web setup page. Only roles are seeded, never staff accounts (D-039).

**RBAC (D-003).**
```mermaid
erDiagram
  USER ||--o{ USER_ROLE : has
  ROLE ||--o{ USER_ROLE : grants
  ROLE }o--o{ PERMISSION : contains
  PERMISSION { string code "barcode.report.final_approve" string module string label_ar string label_en }
```
- The app is `apps.access`. Its `catalogue.py` declares the permission codes and `seed.py` the default roles (list: `docs/permissions.md`). `sync_permissions` copies them into the DB after every `migrate` (also a management command). It creates missing default roles and never changes existing ones; a code removed from the catalogue is marked inactive.
- Roles live in the DB and admins edit them. A user's codes add up across their roles; superusers hold every active code.
- **No escalation (D-050):** a non-superuser can only grant, assign or remove what they hold, can only edit or delete roles they fully hold, and cannot change a superuser's roles. Default roles cannot be deleted, nor can a role somebody holds (D-051). The rules live in `apps/access/services.py`.
- **Managing accounts (D-072..D-075):** `/api/v1/users/` (admin.users.manage). Temporary passwords are generated by the server and shown once; accounts are suspended (which ends their sessions), never deleted; usernames are fixed. A non-superuser may only edit, suspend, reactivate or reset someone whose every active permission they hold (`apps.access.checks.may_manage`); each user row carries `manageable` for the viewer. The rules live in `apps/accounts/services.py`.
- Endpoints under `/api/v1/access/`: `permissions/`, `roles/`, `roles/<id>/` (`admin.roles.manage`) and `users/<id>/roles/` (`admin.users.manage`).
- There are two layers of checks:
  1. **Coarse:** `requires("code", …)` from `apps.access.checks` is the DRF permission class per endpoint and action (`has_code(user, code)` elsewhere).
  2. **Object level:** `policies.py` combines permission + ownership + status (for example the barcode flags `edit/editppl/upload/send/reject/final/del/reup`, spec §4.2).
- Every object response includes `flags`, so the UI renders exactly the actions the server will accept.
- `GET /api/v1/auth/me/` returns the user and their sorted permission codes, so the frontend never hard-codes roles. A visitor gets 204 No Content (D-079), so a signed-out page logs no error; every other endpoint answers 403 `not_authenticated`.
- **End-to-end tests (D-078):** Playwright signs in for real through the Vite proxy as accounts from `manage.py e2e_seed` (development only; passwords in the git-ignored `frontend/e2e/.auth/accounts.json`).

## 5. Data model highlights

- **Unified master data (D-012).**
  - `Customer` has a code: 5 letters + 4 digits.
  - `Plot` has a unique key: `plan digits + "#" + normalised plot`.
  - `Project` is the one hub that barcode reports and every lab service hang from (FK `project`).
- **Numbering.**
  - Each prefix has one `Counter(key, last_value)` row. `allocate(key)` runs `SELECT … FOR UPDATE` inside the caller's transaction, so numbers never collide (`MG-`, `RC-`, `MGDL-`, …).
  - Numbering and text helpers: `apps.core.counters` (`allocate`, `peek`, `raise_to`, `year_code`; D-056, D-057) and `apps.core.text` (Latin digits, Arabic search, phone and plot keys).
  - `allocate` holds the counter's row lock until the caller's transaction ends. Keep those transactions short, and when one takes several counters, take them in alphabetical key order to avoid deadlocks. `year_code` fits 6 digits, so each coded counter has a lifetime limit of 999,999 numbers.
  - Barcode numbers keep the spec's "next number" rule (prefix + digits + suffix, padding kept). Their uniqueness is case-insensitive, enforced by a functional unique index on `upper(number)`.
- **Audit.** `AuditEvent(actor, action, target_type, target_id, before, after, ip, at)` is append-only (no update or delete permission, and a DB trigger guards against UPDATE/DELETE). Services write it, not signals, so every event has business meaning.
- **Soft delete.** Barcode status 6 and similar states are statuses, not row deletions. Nothing a user can see is ever hard-deleted.
- **Trial data.** Lab records carry `is_trial`. Trial numbering uses separate counters (`RC-9001`, `TEST-001`), and verification shows trial documents as trial.

### Audit and secrets

- **Writing.** `apps.core.audit.record(...)` is the only way in; action codes are listed in `audit.ACTIONS`. It is called inside the transaction of the change, so refused changes leave nothing.
- **Trail (D-054), kept forever.** Sign-ins (succeeded, failed, locked out), sign-outs, password changes and temporary passwords, role and permission changes, secret changes, superuser creation. The actor is stored as id plus username, without a foreign key.
- **Append-only.** Triggers refuse UPDATE and DELETE. TRUNCATE is left open (the test runner needs it), and the database owner can drop the triggers: production should connect with a role that owns neither.
- **Reading.** `GET /api/v1/audit/events/` with `admin.audit.view`.
- **Secrets (D-053).** `apps.core.secrets` keeps them Fernet-encrypted under `MKCL_SECRETS_KEY`; only the allowed names exist, and values never reach the audit log.

## 6. Workflows as state machines

Each workflow is a declared table of transitions:

```python
TRANSITIONS = {
  "send":   Transition(source={UPLOADED}, target=AWAITING_FINAL, policy=can_send, notify=notify_finals),
  "reject": Transition(source={UPLOADED, AWAITING_FINAL}, target=REJECTED, policy=can_reject, requires_reason=True, ...),
  ...
}
```
`run_transition(obj, name, actor, **payload)` does the following, in one DB transaction with the row locked:
1. Checks the source state and the policy.
2. Runs the side effect.
3. Sets the new state.
4. Writes history and an audit event.
5. Queues notifications (`transaction.on_commit`).

The same engine drives all the workflows below.

**Barcode report (spec §4.2):**
```mermaid
stateDiagram-v2
  [*] --> InProgress: create
  InProgress --> Uploaded: upload PDF
  Rejected --> Uploaded: upload PDF
  Uploaded --> Uploaded: replace PDF (archived as version)
  Uploaded --> AwaitingFinal: send
  Uploaded --> Rejected: reject (reason)
  AwaitingFinal --> Rejected: reject (reason)
  AwaitingFinal --> Finished: final approve (server stamps QR)
  Finished --> AwaitingFinal: re-upload new version (QR keeps serving last approved)
  Finished --> Finished: restamp
  InProgress --> Deleted: delete (full)
  Uploaded --> Deleted
  Rejected --> Deleted
  AwaitingFinal --> Deleted
  Finished --> Deleted
```
Codes keep the legacy numbers (1 قيد التنفيذ, 3 تم رفع التقرير, 4 تم رفض التقرير, 5 منتهي, 6 تم حذفه, 7 بانتظار الموافقة النهائية). Codes 0 and 2 exist for imported data only.

**Soil project:** 10 stages (agreement → registration → scheduling → site work → description → log and calculations → writing → review → final approval → archive). Each stage passed is stamped `{by, at}`, and moving back clears the later stamps.

**Level receipt:** new → assigned → visited → decided → approved. Payment is independent: the letter is clean only when it is **approved and paid** (D-015).

## 7. Files, PDFs and stamping

- **Storage (D-021, D-025).** All files go through `apps.core.files`, which wraps django-storages S3 (SeaweedFS in dev). Each `StoredFile(storage_key, name, size, sha256, content_type, kind, created_by)` row is private and never changes. `store_bytes` saves server-made files (stamped PDFs) with the same type checks as uploads.
- **Downloads (D-059)** are always streamed through Django; the store is never reachable from browsers and no signed URL is produced. There is no generic download endpoint: each module wraps `files.stream_file` in its own permission-checked view. The response carries `nosniff`, `Cache-Control: private, no-store` and the name in RFC 5987 form.
  - Non-managers who ask for the original of a stamped report get the stamped copy.
- **Chunked upload** (spec §5.2, D-058), `apps.core.uploads`, under `/api/v1/uploads/`, for any signed-in user (a module decides later what the file belongs to):
  1. `POST ""` with `name, size, sha256, kind` (`pdf` or `image`) returns `id, part_size, part_count, expires_at`.
  2. `PUT <id>/parts/<i>/` sends the raw bytes, `i` from 0, in order. Every part but the last is exactly 4 MiB. The last part received may be sent again if the bytes are identical.
  3. `POST <id>/complete/` checks the exact size, the SHA-256 and the real type (`%PDF-` in the first 1 KB; PNG, JPEG or WEBP magic), then stores the file. Repeating it returns the same file. A failed check discards the upload.
  - Limits: 80 MiB per file, 1 hour from creation (`MKCL_UPLOAD_PART_BYTES`, `MKCL_UPLOAD_MAX_BYTES`, `MKCL_UPLOAD_TTL_SECONDS`). Parts are temporary objects under `uploads/<id>/`; beat removes expired uploads every 15 minutes.
  - Errors: `upload_out_of_order`, `upload_part_mismatch`, `upload_incomplete` (409), `upload_part_size`, `upload_bad_type` (400), `upload_expired` (410). Another user's upload is a 404.
  - The overall request body limit (17 MB, 413) is P1-T07.
- **Stamping (D-009).** `barcode.stamping.stamp(original_pdf, token, caption) -> bytes` uses pypdf + reportlab + qrcode.
  - It always starts from the stored original. It reads each page's rotation and crop box, and places a 45 pt level-M QR with a 4-module quiet zone, a white box and grey border, a 10 pt margin, and a caption in Helvetica-Bold ≤ 5.2 pt, with a link annotation, on every page.
  - The lab variant is 60 pt, on the first page, at the bottom-left.
  - Encrypted PDFs raise a domain error with the spec's message.
  - The stamper is a pure function, golden-tested against fixture PDFs (rotated, cropped, multi-page).
- **Final approval** = one service call: lock the report → stamp → store the stamped version → set the status → register/confirm the verification token → notify. Bulk approve and restamp are Celery jobs, with progress shown in the UI.

**Notifications** (spec §4.4, D-063..D-065), `apps.notifications`:
- Modules send with `services.notify(recipients, kind, params=…, target=…, actor=…)`. Rows are written by `transaction.on_commit`, so a rolled-back change sends nothing. Each active recipient gets one; the actor gets none.
- A row holds a `kind` and `params`, not text. `kinds.KINDS` lists each kind's parameter names (a mismatch raises at once); the frontend holds the ar/en wording.
- Each user keeps their newest 100 (`MKCL_NOTIFICATIONS_KEEP`); older rows are deleted on delivery.
- `/api/v1/notifications/`: the user's own list, `unread-count/`, and `read-all/` (POST). The badge refreshes after actions, on reload and when the tab regains focus, without polling (frontend in P1-T09).

## 8. Public verification (D-013)

- Built in P4-T01 (`apps.verify`). Today the token lives on the barcode `Report` (20 hex = 80 bits, created once, never changed); `verify.services.find(token)` is the one lookup, and lab documents join it later.
- The printed address `/mkcl-lab/v.php?n=<token>` (`MKCL_VERIFY_URL`, D-121) is answered by Django on every profile, before the SPA fallback: a small server-rendered Arabic page (no JavaScript, CSP with only its own hashed style block and same-origin images). `&dl=1` streams the last approved stamped copy with `Cache-Control: no-store`.
- JSON for other clients: `GET /api/v1/verify/<token>/` and `<token>/download/`. No mobiles, ID numbers or customer codes.
- Wrong codes are counted in the cache (Redis, or the database cache on cPanel): 120 per IP per clock hour (Riyadh), then 429 `verify_throttled` with the spec's Arabic text.
- Photos for the page's CSS slideshow: `VerifyPhoto`, managed under `/api/v1/verify/photos/` with `barcode.verify_photos.manage` (D-115).

## 9. Background jobs (D-010)

Celery with Redis as broker and result backend. The queues are `default`, `pdf` (stamping, concurrency 3) and `ai`. Beat runs the 24 h red alerts, the storage warning, and the date reminders (sample disposal). Tasks are idempotent and call services. In tests they run eagerly. Job progress lives in a `Job` model that the UI polls.

## 10. AI integration (D-011)

`ai.client` wraps the official `anthropic` SDK.
- The admin enters the API key, which `SecretStore` keeps encrypted at rest. The model is a setting (default `claude-sonnet-5-5`).
- Rate limits: deed reading 20 per user per hour and 150 per day; map links 60 per user per hour. Saudi IDs (10 digits starting with 1 or 2) are scrubbed from both input and output.
- Calls run as Celery tasks, and the UI shows a pending state. All other "integrations" (WhatsApp intake, client texts, GPS, Troxler) are honest manual flows behind service interfaces.

## 11. Frontend architecture

```
frontend/src/
  app/        providers (Mantine, Query, i18n, Router), AppShell (rail + header), route guards, error boundary
  theme/      tokens, Mantine theme, fonts (IBM Plex Sans Arabic / IBM Plex Sans, self-hosted), dark mode
  i18n/       ar/*.json (source of truth), en/*.json, direction switch (dir + Mantine DirectionProvider)
  api/        generated by orval from /api/schema (types + TanStack Query hooks) — never edited by hand
  shared/     DataTable (table ↔ cards < 700 px), FilterBar, StatusBadge, PdfViewer, FileUpload (chunked),
              ConfirmDialog with reason, PermissionGate (uses server flags), EmptyState, PageHeader
  features/   <module>/ pages, components, hooks — one folder per backend app
  offline/    IndexedDB draft store + submit queue (field screens only)
  public/     verification page (no auth, minimal bundle)
```
- **Server state:** TanStack Query only. There is no global store for server data; UI-only state stays in component state or the URL (filters live in the query string, so views are shareable).
- **Freshness (D-023):** data is invalidated after every mutation and refetched on window focus. Nothing is polled in the background, neither counters nor notifications (spec §4.4, D-065). The one exception is the home page server-status badge, every 30 s while that page is open (D-070).
- **Permissions:** the menu comes from `/api/me`, and actions are rendered from each object's `flags`.
- **Routing:** lazy-loaded routes per feature. The public verify route is a separate entry chunk.
- **Forms:** Mantine Form + zod schemas, with server validation errors mapped onto the fields.
- **Offline field drafts (D-022):** the driller and receipt-visit screens write to IndexedDB on every change. Submitting enqueues a request with a client UUID (the server treats it as an idempotency key). The queue retries with backoff when back online, and a status chip shows "محفوظ على الجهاز / تم الإرسال".

## 12. API conventions

- REST under `/api/v1/…`, with plural nouns and actions as sub-resources (`POST /reports/{id}/send`).
- Errors follow one shape: `{code, detail, fields?}`. `code` is stable and is what the frontend translates: the ar/en locale files hold the spec's exact Arabic texts. `detail` is an English fallback for logs and developers.
- Lists use page-number pagination (50 per page, as in the spec) with `?search=`, filter params and `?ordering=`.
- drf-spectacular serves `/api/schema` and `/api/docs` (dev only). `pnpm api:gen` regenerates the client, and CI fails if the generated client is out of date.

## 13. Security baseline (spec §2.4)

- Same-origin only, with no CORS (no CORS package, no `Access-Control-*` header).
- `apps.core.middleware.RequestGuardMiddleware` covers everything under `/api/`. It sits just after `SecurityMiddleware` and before sessions, CSRF, authentication and the session policy. In order:
  1. a body over `MKCL_MAX_BODY_BYTES` (16 MiB, by `Content-Length`) gets 413 `request_too_large`, unread;
  2. `POST`, `PUT`, `PATCH` and `DELETE` get 403 `request_refused` unless `X-MKCL: 1` is sent (D-061), `Sec-Fetch-Site` is absent, `same-origin` or `none`, and `Origin` is absent or equals the request's scheme and host;
  3. Django's CSRF check then applies as a separate layer.
- Headers on every `/api/` response, refusals included: `Cache-Control: no-store` (added to what a view set, such as `private`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `X-Robots-Tag: noindex`, `X-Frame-Options: DENY`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (D-062; with `DEBUG`, HTML pages such as the API docs are left without it).
- Errors: an unknown path gives a JSON 404 `not_found`; an unhandled exception gives a JSON 500 `server_error`, with the details only in the server log.
- The pages' strict CSP (no inline script) is set in Phase 13 (D-062), and HSTS in production.
- Uploads are checked by magic bytes, not the extension. PDFs are parsed in the worker with limits.
- Secrets come only from env vars or `SecretStore`, and no secret or customer data ever goes into git.
- Personal IDs and CR numbers are hidden by permission at the serializer level.

## 14. Testing (D-018)

| Layer | Tool | What |
| --- | --- | --- |
| Domain | pytest + factory_boy on PostgreSQL | services, workflows, policies, numbering under concurrency, stamping golden files (≥ 90% on domain code) |
| API | pytest + DRF test client | permissions per role, error shapes, the spec's acceptance tests |
| Frontend unit | Vitest + Testing Library | components, hooks, form logic |
| E2E | Playwright (projects `ar-rtl`, `en-ltr`) | every user flow, plus screenshot checks of key screens |
| Static | ruff, mypy (django-stubs), import-linter, ESLint, tsc --strict | run on every task |

## 15. Environments

- **Dev:** `docker compose up` brings up everything. Vite serves on port 5173 and proxies `/api` and `/v.php` to Django on 8000. MinIO's console is on 9001.
- **Test:** the same compose services, with a separate DB per run.
- **Prod:** undecided (D-004). The images are built to be 12-factor, so any host is possible later.

## Hosting profiles (D-108..D-113)

`DJANGO_SETTINGS_MODULE` chooses the profile. The code is the same in both; the guide for cPanel is `deploy-cpanel.md`.

| | cPanel (active): `config.settings.cpanel` | Docker / VPS: `dev`, `prod` |
| --- | --- | --- |
| Entry | Passenger (`passenger_wsgi.py`) | containers |
| Jobs (§9) | `MKCL_JOBS_BACKEND=cron`: `manage.py run_jobs` every minute | `celery`: worker + beat |
| Files (§7) | `FileSystemStorage` in `MKCL_MEDIA_ROOT`, outside the web root | S3 |
| Cache, login throttles | `apps.core.cache.DatabaseCache` | Redis |
| SPA and static files | WhiteNoise, with an `index.html` fallback (`config/spa.py`) | Vite in dev |
| Health checks | database, storage | database, redis, storage |

Rules for new code:
- Queue background work with `apps.core.jobs.enqueue(task, …)`, never `.delay()`. Tasks are `@shared_task`, take JSON-serialisable arguments and are idempotent. Periodic jobs go in `CELERY_BEAT_SCHEDULE`, for both profiles.
- Reach files only through `default_storage` (usually `apps.core.files`); assume neither S3 nor a local path.
- Do not use Redis directly.
- Code must run on Python 3.11 (no PEP 695 `type X =` or `def f[T]`).

## Master data (Phase 2, D-082..D-098)
- App `apps.master`: Customer, EngineeringOffice, Plot (+ PlotOwner chain), Project. Rules live in `apps/master/services.py`; every change is audited (`master.*`).
- Customer code: 5 letters (no I/O) + 4 digits, random, fixed. ID/CR numbers are Fernet-encrypted with `MKCL_SECRETS_KEY` (`id_ciphertext`) plus a keyed hash (`id_hash`, `salted_hmac` over `SECRET_KEY`) for duplicate blocking; only the masked form is shown without `master.customer.view_ids` and in the audit log. `rotate_secrets` re-encrypts them too.
- Plot: unique by normalised city (`city_key`) + plot key (plan digits `#` plot). Any edit or owner change cancels the approval.
- Project: a customer's job; the office lives here (defaults to the customer's usual office). Barcode reports and lab services link to it in later phases.
- Delete only what nothing points to (`InUse`, 409 `in_use`); archive the rest.
