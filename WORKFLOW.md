# MKCL: How to work on this project

This is the mandatory workflow for everyone who changes this project, person or AI agent (D-136). It has two parts: the **steps** for a session and a task, and the **fixed rules** that every change follows. The steps adapt to who is present; the fixed rules never do.

Where things are: [HANDOFF.md](HANDOFF.md) (current position), [DECISIONS.md](DECISIONS.md) (every decision and its reason), [PROGRESS.md](PROGRESS.md) (what each phase delivered), [ROADMAP.md](ROADMAP.md) (the full plan), [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) (the requirements), [docs/architecture.md](docs/architecture.md), [docs/design-system.md](docs/design-system.md), [docs/permissions.md](docs/permissions.md), [DEPLOY.md](DEPLOY.md), and [README.md](README.md) (commands).

## Two modes

- **Owner present** (the default). The owner decides. Every question, approval and go-ahead is a **survey**: multiple choice, through AskUserQuestion for an AI agent, never a plain-text question. Ask, wait for the answer, record it, then act. Assume nothing the owner has not confirmed.
- **Autonomous**: an AI agent that has been allowed to act without a person present. It skips the surveys and takes the **old system's behaviour** as the default (PROJECT_SUMMARY.md and `old code/mkcl-one/docs/rebuild/`). Where that is silent or clearly broken, it takes the smallest choice that fits the existing patterns. Every choice made this way goes into DECISIONS.md, marked "taken without the owner; review", as D-148 was.

The owner can switch modes or relax the steps for a while (for example D-107..D-109 "fast mode": one survey per phase, no per-task go-ahead, e2e once per phase). HANDOFF.md says which arrangements are in force. Such an arrangement changes the steps, never the fixed rules.

## Session steps

1. **Orient.** Read HANDOFF.md (the **Now** line and the queue), the newest entries in DECISIONS.md, and PROGRESS.md. Done when you can say which task is next, and which decisions bind it.
2. **Check the machine.** `pnpm diagnose`, then `pnpm stack:up` and `pnpm dev` (http://127.0.0.1:5173). Done when the health badge is green. If the backend is unhealthy on a cold start, run `docker compose -p mkcl up -d --wait backend worker beat` once more.
3. **Work task by task** (next section) until the session ends.
4. **Leave a clean handover.** Done when HANDOFF.md's **Now** line names exactly where to resume, and every decision taken is in DECISIONS.md. A new session on another account must be able to continue from the files alone.

## Task steps

1. **Frame the task.** Say what it is, where it lands (files, apps, screens) and why. Owner present: get the go-ahead by survey. Done when the task is approved, or in autonomous mode written down in DECISIONS.md.
2. **Research.** Read the spec for the behaviour: PROJECT_SUMMARY.md, then `old code/mkcl-one/docs/rebuild/` and the old source for exact Arabic wording, fields and formulas. Done when every field, state, permission and text the task needs has a source. Open questions go to the owner as one survey (or, autonomous, become recorded defaults).
3. **Tests first.** Write the tests that define the behaviour (backend pytest, frontend Vitest, Playwright for flows). Done when they run and fail for the right reason.
4. **Build** to the fixed rules below until the tests pass.
5. **Gate.** `pnpm check` (all 13 steps) passes in one run. A failure that is clearly environmental (a timeout under load) is re-run alone and reported; any other failure is fixed.
6. **Review.** Read the diff as a reviewer: correctness, the fixed rules, security, Arabic texts. For screens, look at them in Arabic RTL and English, light and dark, and at phone width. Owner present: show the result and get approval by survey.
7. **Record.** Update DECISIONS.md, PROGRESS.md and HANDOFF.md, plus any document the change touches (see **Documents**).
8. **Commit** on the working branch (see **Git**). Done when `git status` is clean and the commit message says what and why.

---

## Fixed rules

### Safety and privacy

- Real customer data lives only in `old code/` and on the server. `old code/` is git-ignored: read its source and docs to learn formats, and leave its records where they are. No real record is copied, printed, quoted, put in a test or fixture, or imported on a development machine. Test data is invented and marked «تجريبي» or TEST.
- Secrets stay in `.env` (development) and `.env.cpanel` (server), which are never committed, printed or quoted. That includes `MKCL_SECRETS_KEY`, `DJANGO_SECRET_KEY`, database passwords and `frontend/e2e/.auth/accounts.json`.
- Docker work stays inside the `mkcl` compose project.
- Files the owner made, and anything outside this repository, are moved or deleted only after the owner approves.
- Nothing is pushed, published or sent outside this machine without the owner's approval.

### Backend (Django, `backend/`)

- One Django app per area under `backend/apps/`, with the same parts: `models.py`, `rules.py` (pure decisions, no database), `services.py` (every change of state, in a transaction, with audit), `errors.py` (the app's own error codes), `api/` (`serializers.py`, `views.py`, `urls.py`), `migrations/`, `tests/`. Views stay thin and call services.
- Errors reach the client as `{code, detail, fields?}`. Every new `code` gets its Arabic and English text in `frontend/src/i18n/locales/{ar,en}.json`, its entry in `frontend/src/i18n/errors.ts`, and a line in `BACKEND_CODES` in `errors.test.ts`.
- Permissions are data: a new code goes into `apps/access/catalogue.py`, the roles that get it into `apps/access/seed.py`, and both into `docs/permissions.md`. Views check with `requires(...)`. Existing databases receive new codes through `roles_topup`.
- Shared machinery is reused from `apps/core`: `audit` (append-only, actions listed in `ACTIONS`), `counters` (every document number), `idempotency` (repeatable writes), `trial` (trial records), `files` and `uploads` (every stored file), `jobs.enqueue` (every background job; tasks are idempotent), `text` (search keys, Latin digits), `secrets` (encrypted fields).
- Code runs on Python 3.11 to 3.14, passes `ruff` (line length 88) and strict `mypy`, and its texts are translatable (`gettext_lazy`).
- New Python dependencies are a decision for the owner. They are pinned in `uv.lock`, and `pnpm requirements` refreshes `backend/requirements.txt`.

### Frontend (React, `frontend/`)

- One folder per area under `frontend/src/features/`, with its own `routes.tsx`, screens, CSS modules and tests. Routes and menu entries are gated by the user's permissions (`app/GuardedLayout.tsx`, `app/AppShellLayout.tsx`).
- The API is reached only through the generated client in `src/api/generated/`. After any API change run `pnpm api` and commit the result. The generated files are only ever changed by regenerating them.
- Every visible text is in `ar.json` and `en.json`. Arabic and right-to-left is the default, English left-to-right the second language. Numbers use Latin digits. Arabic domain wording is copied exactly from the spec.
- Styling uses the Mantine theme and tokens in `src/theme/` ([docs/design-system.md](docs/design-system.md)). Screens work in light and dark, below 700 px wide (tables become cards), with touch targets of 44 to 48 px.
- Screens refresh after actions and on window focus; nothing polls the server in the background.
- New npm dependencies are a decision for the owner, and are pinned.

### Hosting: both profiles stay working

The same code runs on cPanel (active, `config.settings.cpanel`: cron jobs, files on disk, database cache) and on Docker/VPS (`dev`/`prod`: Celery, S3, Redis). Every change works on both:
- background work goes through `apps.core.jobs`, so it runs under cron as well as Celery;
- files go through Django storage, so they work on disk as well as S3;
- a new setting or environment variable is added to `.env.example`, `backend/.env.cpanel.example`, and the settings table in DEPLOY.md;
- a new deployment step (command, cron line, folder) is added to DEPLOY.md and to `manage.py deploy` where it can run automatically.

### Tests and the gate

- `pnpm check` is the Definition of Done (D-018): lint, format, types, migrations, API drift, pytest with backend coverage ≥ 90 %, Vitest with frontend floors (statements 90, branches 75, functions 90, lines 90), the build, and the end-to-end tests in `ar-rtl` and `en-ltr`.
- Coverage comes from real tests of behaviour. Problems are fixed in the code: the gate keeps its floors, rules and tests exactly as strict, with no ignore comments.
- A test written as the specification is changed only by its owner (the task's spec writer) or with the owner's approval.
- Screenshot baselines are updated only when the change is intended, and the new image is shown in the review.
- Parallel work (several agents at once) has known clashes: every e2e run calls `e2e_seed`, which resets the test passwords and signs out other runs; the test database and the mypy cache are shared; two `pnpm api` runs at once race; backend edits reload `runserver`. Run the full gate alone, once, at the end.

### Documents

- DECISIONS.md: every decision gets the next number (D-nnn), the date, the question or context, the answer and the reason. Earlier entries stay as written; a later decision can replace an earlier one by saying so.
- PROGRESS.md: one row per phase, saying what was delivered and what was deferred.
- HANDOFF.md: the **Now** line is always current.
- ROADMAP.md is the full plan. Its scope changes only on the owner's decision.
- Documents are in plain English, with Arabic interface terms quoted exactly. The product is called **MKCL** in everything people read (D-135). Internal names (`mkcl` folders, the Docker project, database names, the `mkcl-one` package name) stay.

### Git

- Work happens on a feature branch, merged to `main` when the owner accepts a phase.
- Commit messages follow `type(scope): summary` (`feat`, `fix`, `docs`, `test`, `chore`) and say what and why. AI commits end with the `Co-Authored-By:` line of the model used.
- Staged files are checked before each commit: never `.env*` (except the two examples), `accounts.json`, `old code/`, `release/`, test output or data.
- `pnpm release` builds the deployment zip from a clean, committed tree. The zip goes to the deployer with DEPLOY.md and never into Git.

### Working with several AI agents

- The stronger model (Opus) writes specs and tests, decides logic, and reviews. A cheaper model (Sonnet or Haiku) implements well-specified work. Say which agent does what.
- A helper agent receives a brief with the goal, the files, the decisions that bind it and these rules. It works only in its scope: it leaves spec tests it does not own unchanged, adds no lint or type ignores, and leaves committing, pushing and branch changes to the lead.
- The lead reviews every helper's diff before it counts as done.
