# MKCL: instructions for AI agents

MKCL is the internal system of a geotechnical lab: Django in `backend/`, React in `frontend/`, Arabic-first.

**Before any change, read [WORKFLOW.md](WORKFLOW.md) and follow it.** It holds the session and task steps and the fixed rules for code, tests, documents and Git. Then read [HANDOFF.md](HANDOFF.md) for where work stands. For deployment, follow [DEPLOY.md](DEPLOY.md).

Always:
- With the owner present, every question and approval is a survey (multiple choice). Working alone, take the old system's behaviour as the default and record each choice in DECISIONS.md for review.
- Keep real customer data (`old code/`, the server) and secrets (`.env`, `.env.cpanel`, keys, `frontend/e2e/.auth/`) out of Git, output, tests and messages.
- A task is done when `pnpm check` passes and DECISIONS.md, PROGRESS.md and HANDOFF.md are updated.
