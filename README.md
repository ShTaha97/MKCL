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
