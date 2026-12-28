# Progress ledger (D-107)

ROADMAP.md stays the full plan. This file records what each phase actually delivered,
and what was left out to keep moving, so a later session can finish the full roadmap.

| Phase | Status | Delivered | Left out / thinner than the roadmap |
|---|---|---|---|
| P0 Foundation | Done (full depth) | All of P0-T01..T08 | None |
| P1 Platform core | Done (full depth), merged to main | All of P1-T01..T11 | None (see the ROADMAP "Later" notes) |
| P2 Master data | In progress | T01 model, T02 API, T03 screens (list/cards, detail, forms, duplicate warning, find by ID, archive/delete) | T04 e2e pending (runs at phase end, D-109) |
| H-01 cPanel hosting (D-108..D-113) | Done; not yet tried on the real host | Profile switch, cron job runner, disk storage, DB cache, WhiteNoise + SPA, `deploy` command, guide `docs/deploy-cpanel.md` | No per-job time limit on cron; Passenger startup advice unverified |
| P3 Barcode & Reports | In progress | Backend T01–T06 (types, reports, workflow, flags, versions, server stamping, bulk jobs, dashboard, export); T07 screens (dashboard, list, add, report page, types admin, chunked upload) | Bulk progress shows counts only, and Excel export is simple (D-116); T08 e2e pending (phase end) |
| P4 Public verifier & migration | Done | Verifier at `/mkcl-lab/v.php` (Django page, strict CSP, throttle) plus JSON API, verifier photos admin, fake old-data generator, importer with LegacyLink ledger, import check; `land_number` mapped (D-132) | e2e at phase end; the throttle uses REMOTE_ADDR (fix behind the VPS proxy); old folder rename at switch-over (D-131) |
| P5 Lab common machinery | Done | Tasks, alerts (red after 24 h, worked out when read), «لوحة اليوم», WhatsApp inbox with Claude extraction (ID scrubbing, limits, audit), AI settings, lab settings and templates, offline drafts + resend queue with idempotency keys, trial flag + delete trial records (D-123..D-126, D-134) | No service worker; resend queue holds JSON only (photos wait for P6 chunked upload); deeds sent unresized; alerts/tasks send no notifications; minimal lab settings; only InboxItem registered for trial delete; inbox → soil request conversion in P6; task texts not translated |
| P7-T02 Settlement engine (early) | Done | Exact cell-by-cell soil calc (spread, water, rigid, rigid+water, mat) and rock calc; fills the cleaned original workbooks; sets, footings, uploads API (D-128, D-133) | No screens yet (come with P7); no rock workbook (manual upload); in-browser spreadsheet engine and custom templates left out (D-128) |
