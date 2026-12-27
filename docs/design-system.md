# MKCL One: Design System (P0-T06)

Owner decision: **D-020** (evolve the current oxford-blue identity). Review method: **D-030** (`/design` showcase in the app plus screenshots).
This document is the brief that `frontend/src/theme/` implements. Change the tokens here first, then in code.

## 1. Subject, audience, job
- **Subject:** a geotechnical engineering and materials-testing lab in Al-Madinah. Its world is soil strata, borehole logs, core samples, foundation levels (منسوب), stamped PDF reports and QR codes.
- **Audience:** office staff and engineers working in Arabic all day on desktops, plus drillers and receipt technicians on iPads in the sun.
- **Primary job:** move hundreds of reports and lab requests through their statuses quickly and without mistakes. The UI is a work surface, not a showcase. Density, legibility and unmistakable status come first.

## 2. Tokens

### Colour
| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `oxford` (primary, base of the 10-shade scale) | **#3f66b0** | #7d9fe0 | primary actions, links, focus ring, selected rows |
| `rail` | #14233f | #0a1020 | the navigation rail (deep navy) |
| `railText` / `railMuted` | #d9e1f0 / #93a3c2 | same | rail labels / rail secondary text |
| `page` | #eceae5 | #0e1424 | app background: warm stone, not cream |
| `sheet` | #ffffff | #161e31 | content surfaces ("sheets") |
| `ink` / `muted` | #1a2130 / #5a6273 | #e4e8f1 / #9aa4b8 | body text / secondary text |
| `border` | #d7d3ca | #2a3550 | hairlines, table rules |
| `sand` | #c49a5a | #d4b078 | the one accent: active-nav marker, strata edge, highlights (never body text on white) |
| `sandText` | #7d5a22 | #d4b078 | sand used as text on light surfaces |

**Report status colours** (always shown as a tinted badge with a text label; colour is never the only signal):

| Code | Arabic (verbatim) | English | Colour family |
| --- | --- | --- | --- |
| 0 | جديد | New (imported) | neutral (visible tint, D-031) |
| 1 | قيد التنفيذ | In progress | oxford |
| 2 | منجز | Done (imported) | gray |
| 3 | تم رفع التقرير | Report uploaded | teal |
| 4 | تم رفض التقرير | Rejected | clay red |
| 5 | منتهي | Finished | green |
| 6 | تم حذفه | Deleted | gray, struck through |
| 7 | بانتظار الموافقة النهائية | Awaiting final approval | sand / amber |

**Contrast floor (tested):**
- Text pairs are ≥ 4.5:1 in both schemes.
- UI marks (the sand marker on the rail, focus ring on the sheet) are ≥ 3:1.

### Type
- **IBM Plex Sans Arabic** carries Arabic, and **IBM Plex Sans** carries Latin. They are one family designed together, so mixed Arabic and English lines (report numbers inside Arabic sentences) sit on one baseline and in one colour of type. Both are self-hosted (`@fontsource`), with no Google Fonts request.
- **Sizes:** body 15 px (Arabic needs the extra pixel over 14). Scale 12 / 13 / 15 / 18 / 22 / 28 / 34, on a 1.25 ratio rounded to whole pixels. Line-height 1.6 for Arabic body, 1.25 for headings.
- **Weights:** 400 body, 500 labels and table headers, 600 headings. No 700+, which smears in Arabic at small sizes.
- **Numbers:** report numbers, dates and quantities use `font-variant-numeric: tabular-nums`, so columns of numbers align.
- **Digits (D-033):** Latin digits 0–9 everywhere, in both languages. Arabic formatting uses the `latn` numbering system, and dates are `YYYY-MM-DD`.
- **Monospace:** not used. Codes like `MGQO-01530` are set in Plex Sans with tabular figures.
- **Casing:** sentence case everywhere in English. No ALL-CAPS labels.

### Layout
```
RTL (Arabic)                                         LTR (English) mirrors it
┌──────────────────────────────────────────┬──────┐
│ header 56px: page title · search · user  │      │
├──────────────────────────────────────────┤ rail │  rail 248px, navy, inline-start
│  sheet (white, radius 6, 1px border)     │ ░    │  ░ = 4px strata edge at its inner side
│  ┌ filter bar ─────────────────────────┐ │ ░    │
│  │ table: 44px rows, sticky header,    │ │ ░    │
│  │ numbers tabular, status badge col   │ │ ░    │
│  └─────────────────────────────────────┘ │ ░    │
└──────────────────────────────────────────┴──────┘
700–1100px: rail collapses to an icon rail (labels as tooltips), so the full table still fits (D-032)
< 700px: rail → drawer, table rows → stacked cards: number + status on one header row, then label/value pairs
```
- Text aligns to the start edge (right in Arabic). Numbers align to the end edge of their column.
- Spacing scale is 4 / 8 / 12 / 16 / 24 / 32. Radius is 6 for sheets and inputs, 4 for badges, 999 for none.
- Touch targets: controls are 40 px on desktop and 44 px or more below 700 px (D-020).

### Principles
1. **One memorable thing: the strata edge.** A 4 px band on the rail's inner edge is built from stacked earth tones (sand, clay, silt, rock grey), like a borehole log column. It is the only decoration in the product. Everything else stays quiet.
2. **Status is the loudest information on any screen.** Badges are the most saturated element after primary buttons.
3. **Sheets, not cards.** Content sits on a few full-width sheets with hairline rules. There is no grid of identical rounded cards and no drop shadows (only `0 1px 0` rules).
4. **Mirror, don't translate.** Direction-aware logical properties (`margin-inline-start` etc.) everywhere. Icons that imply direction (arrows, chevrons) flip, and icons that don't (search, print) stay.
5. **Words:** plain, active verbs that match the action ("Approve and stamp" → toast "Approved and stamped"). Errors say what happened and how to fix it.

## 3. Review against the brief (what I changed and why)
- **Background:** my first instinct was cream (#f4f1ea). That is the common generated-design default, and it reads beige next to navy. I changed it to warm *stone* (#eceae5), which is closer to dry soil and keeps the warmth D-020 asked for.
- **Codes:** I first planned a monospace face for report codes. That is a generic "data label" tell, and Plex Mono has no Arabic. I changed it to tabular figures in Plex Sans.
- **Accent:** a sand accent could become a second primary. It is restricted to the marker, the strata edge and the awaiting-approval status, and is never a button colour.
- **Cards:** the SaaS card kit was rejected in favour of sheets with rules, which suits dense registers of about 7,000 reports.

## 4. Showcase (`/design`, dev only)
The showcase uses the real app shell with the rail and strata edge. It has these sections:
- palette with contrast ratios;
- type scale in Arabic and English;
- buttons (primary, default, subtle, danger, loading, disabled);
- form controls with an error state;
- report status badges 0–7;
- a register table of 8 sample reports that becomes cards below 700 px;
- empty state;
- alert / notification;
- a light/dark switch and a language switch.

The sample data is visibly fake (customer names like «عميل تجريبي 1»).
