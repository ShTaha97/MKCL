# Progress ledger (D-107)

ROADMAP.md stays the full plan. This file records what each phase actually delivered,
and what was left out to keep moving, so a later session can finish the full roadmap.

| Phase | Status | Delivered | Left out / thinner than the roadmap |
|---|---|---|---|
| P0 Foundation | Done (full depth) | All of P0-T01..T08 | None |
| P1 Platform core | Done (full depth), merged to main | All of P1-T01..T11 | None (see the ROADMAP "Later" notes) |
| P2 Master data | In progress | T01 model, T02 API, T03 screens (list/cards, detail, forms, duplicate warning, find by ID, archive/delete) | T04 e2e pending (runs at phase end, D-109) |
| H-01 cPanel hosting (D-108..D-113) | Done; not yet tried on the real host | Profile switch, cron job runner, disk storage, DB cache, WhiteNoise + SPA, `deploy` command, guide `docs/deploy-cpanel.md` | No per-job time limit on cron; Passenger startup advice unverified |
| P3 Barcode & Reports | In progress | Backend T01–T06: types, reports, workflow, flags, versions, server stamping, bulk jobs, dashboard, export | Bulk progress shows counts only, and Excel export is simple (D-116); T07 screens and T08 e2e pending |
