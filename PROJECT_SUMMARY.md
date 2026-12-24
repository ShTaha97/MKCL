# MKCL One — Complete Project Summary

This one document explains what MKCL One is, how it works, what data it keeps, what its APIs do, and what must be kept or fixed when it is rebuilt on another technology. It needs no other document. Arabic UI terms are given in Arabic with an English gloss, because the rebuilt system must show the same words.

---

## 1. What the system is

**MKCL One** is the in-house management system of **Majaz Al-Khalij Co. Ltd.** (شركة مجاز الخليج المحدودة, "MKCL"), a geotechnical engineering company and materials-testing laboratory in Al-Madinah Al-Munawwarah, Saudi Arabia. The live site is `https://lab.majazalkhalig.com.sa/mkcl-lab/`. The interface is Arabic, right to left. User-facing text is formal Arabic.

It has two working halves and a public page:

| Part | What it does | Users today | Status |
| --- | --- | --- | --- |
| **Barcode & Reports section** (قسم الباركود والتقارير) | Registers every technical report the lab issues. Uploads its PDF and routes it through review and final approval. Then stamps a verification QR code on it. | All report staff, every day. About 7,000 reports, about 4,900 approved. | Production. **Must never break.** |
| **Public verification page** (صفحة التحقق) | Anyone who scans a report's QR sees that the report is genuine and can open the stamped PDF. | Public | Production |
| **Internal lab "MKCL One"** (المختبر الداخلي) | An ERP prototype covering the whole lab: soil investigations (boreholes), plots and deeds, dispatch of drilling rigs, settlement calculations, report writing and final approval, level receipts, compaction, samples, concrete, and client/project registers. | Only the general manager (admin) and Eng. Abdullah (executive director) | Trial (marked `TRIAL`). The server locks it to admins. |

The long-term vision, not yet built:
- one modular ERP with Lab, an internal GeoSystem (boring logs and USCS classification, replacing the GEOSYSTEM software), Archive, Clients & Projects, HR, Assets, and Finance;
- Finance covers quotes, contracts, internal invoices and collection. Official e-invoicing goes through the Daftra API, which is linked to the Saudi tax authority;
- a mobile app on the same API, and later an in-system Claude assistant for staff.

The owner (المدير) decides every feature and every role. **Roles and permissions per role have not been decided yet.** Every new feature must start locked to admins only.

---

## 2. Architecture and technology today

### 2.1 Stack
- **Server:** plain PHP 8.4 with curl, mbstring and json. There is no framework and **no database**. It runs on shared cPanel hosting (50 GB plan; the data uses about 30 GB). Time zone is Asia/Riyadh.
- **Data:** JSON files and PDFs in a data folder **outside the web root**, mode `0700`: `/home/<account>/mkcl_trial_data`. A `.htaccess` with `Require all denied` is added as a safety net.
- **Pages:**
  - `index.php` is the sign-in page, and also the lab single-page app when opened as `index.php?lab=1`;
  - `bc.php` is the barcode single-page app;
  - `v.php` is the public verification page.

  Page logic lives in `js/` files: `login.js`, `lab-boot.js`, `lab.js` (about 24,000 lines), `bc.js`, `bc-noaccess.js` and `v.js`.
- **One API entry point:** `api.php?a=<action>`. A GET whitelist and a POST whitelist map each action to its handler. Server code is split into `inc/config.php`, `core.php`, `lab.php`, `ai.php`, `barcode.php` and `import.php`.
- **Libraries:**
  - **pdf-lib 1.17.1** stamps QR codes onto PDFs in the browser. Sources in order: local copy, then cdnjs, then jsDelivr, all pinned with SRI.
  - **pdf.js 3.11.174** renders PDFs, used for deed images and checklist review.
  - **SheetJS xlsx 0.18.5** handles exports.
  - The last two have no SRI.
  - Fonts: IBM Plex Sans Arabic. Montserrat Arabic is referenced but its files are missing.
- **Calculation templates:** seven company Excel workbooks, stored as base64 inside `tpl/*.txt.php` with a PHP 404 guard line: `spread`, `water`, `rigid`, `rigidwater`, `mat`, `rock`, `projects`.

### 2.2 Two very different designs
1. **Barcode section = server-driven.** Every action has its own endpoint with real role and ownership checks on the server.
2. **Internal lab = offline-first, browser-driven.**
   - The browser holds all lab data and runs every business rule: stages, role permissions, calculations, numbering.
   - Nine collections are copied to the server through one generic endpoint (`sync`). The server stores them as **opaque JSON records** with a global version counter.
   - Several lab modules are **never sent to the server**: clients, offices, plot register, core projects, compaction, samples, concrete. They exist only in one browser's localStorage.
   - The server allows only admins to sync.

### 2.3 Configuration (server environment variables `MKCL_<NAME>`, defaults = live site)
| Variable | Default | Meaning |
| --- | --- | --- |
| `ENV` | production | `test` enables loopback-only test hooks (`TEST_AI_URL`, `TEST_LOC_URL` must be `http://127.0.0.1:<port>/`) |
| `VERIFY_URL` | `https://lab.majazalkhalig.com.sa/mkcl-lab/v.php?n=` | Prefix of barcode-section QR links |
| `LAB_REPORT_BASE` | `https://majazalkhalig.com.sa/confirmedReport/` | Prefix of lab-issued report links |
| `LAB_TRIAL` | 1 | Lab codes carry `TRIAL` until the lab goes live |
| `IMPORT_ORIGIN` | `https://crm.majazalkhalig.com.sa` | Old CRM (import finished, access closed) |
| `STORAGE_WARN_GB` | 40 | Daily admin alert threshold for data size |
| `DATA_INSIDE`, `ALLOW_DATA_INSIDE` | unset | Test-only overrides for the data folder location |

Secrets are never in code. The Claude API key is entered by the admin inside the system and saved in a protected file in the data folder.

### 2.4 Web security baseline (keep in any rebuild)
- **Every POST** needs the header `X-MKCL: 1` and must be same-origin: `Sec-Fetch-Site` must be same-origin or none, and `Origin` must match `Host` when present. Otherwise `403 طلب مرفوض`. No CORS anywhere. Nothing is changed by a GET.
- **API responses** carry `Cache-Control: no-store`, `nosniff`, `X-Robots-Tag: noindex`, and `Referrer-Policy: same-origin`.
- **Pages** add `X-Frame-Options: SAMEORIGIN` and a strict **Content-Security-Policy**:
  - scripts only from self, cdnjs and jsDelivr; **no inline scripts and no `onclick`**;
  - connections only to self and the two CDNs;
  - `object-src 'none'`, `frame-ancestors 'self'`.

  Buttons use `data-on="<action>"` and `data-arg`, with one delegated listener. Server values reach scripts through `<script type="application/json">` blocks.
- **JSON reply format:** `{"ok":true,…}` or `{"ok":false,"error":"<Arabic message>"}` with an HTTP status (default 400). Unknown action gives `404 غير موجود`; a crash gives `500 خطأ في السيرفر`, with details only in the server log.
- **Size limits:** request body 16 MiB, one upload part 4 MiB, one file 80 MiB, one synced lab record 6 MiB, a project's working folder 500 MiB.
- **Script cache-busting:** `?v=` plus the first 10 hex characters of md5(file mtime + size).

### 2.5 Safe storage on files (replace with DB transactions in a rebuild)
- **Writes are atomic:** the data goes to a temp file, every byte is checked, then the file is renamed into place. Failure gives `تعذر الحفظ على السيرفر`.
- **One global lock** (`<data>/lock`, flock) allows one writer at a time. If it is busy: `503 السيرفر مشغول، حاول بعد لحظة`.
- **Damaged critical files stop the request.** A critical JSON file that exists but can't be parsed is copied aside as `<file>.corrupt-<date>`, and the request stops with `تعذر قراءة ملف بيانات على السيرفر. تواصل مع مدير النظام.` A damaged file is never treated as empty.
- **Lab sync batches** are written through a journal (`sync.journal`) and finished on the next sync if the server stopped halfway.
- **Barcode index:** the list index is marked dirty before each save and rebuilt automatically from the report files when the marker is left behind or the index is damaged.
- **Audit log:** an append-only `audit.log` line (`date\tuser\taction`) for every mutation.

---

## 3. People, accounts and roles

### 3.1 Accounts (server, `users.json`)
**Account fields**

| Field | Meaning |
| --- | --- |
| `name` | Display name |
| `role` | Lab persona id |
| `admin` | Administrator |
| `hash` | bcrypt hash, or null when no password is set yet |
| `active` | Account is enabled |
| `must` | Temporary password that must be changed |
| `pv` | Password version; a change ends all other sessions |
| `last` | Last sign-in |
| `email` | The old system signed in by e-mail, and that is still accepted |
| `lab` | May open the internal lab |
| `bcr` | Barcode-section role; having it makes the user a member |
| `bcfull` | Full rights in the barcode section |
| `bcname` | Name shown inside the barcode section |
| `oid` | Old-system user id |
| `mobile` | Mobile number |

**Built-in accounts.** The first-run setup creates seven accounts. Only `admin` is active, with the password chosen during setup.

| Username | Name | Role id |
| --- | --- | --- |
| `admin` | المدير العام | `gm` |
| `yahya` | م. يحيى | `yahya` |
| `ibrahim` | إبراهيم | `ibrahim` |
| `babli` | محمد بابلي | `babli` |
| `shudary` | شودري — حفار | `driller` |
| `ahmed` | أحمد الشريف | `ahmed` |
| `abdullah` | م. عبدالله | `abdullah` |

**Any account with role `abdullah` is treated as admin** (the executive director). The page receives only `{u, name, role, admin, must, lab = admin||lab, bc = admin||has bcr}`, never the hash.

**Account limits:** 60 accounts at most. Usernames are lowercase `^[a-z][a-z0-9_.-]{2,30}$`; the barcode section also accepts an e-mail. Passwords are 8–200 characters.

### 3.2 Barcode-section roles (`bcr`, numbers kept from the old system; there is no role 1)
| bcr | Name | Sees | Notes |
| --- | --- | --- | --- |
| 0 | المعتمد (approver) | all reports | manager. Admins count as 0. |
| 2 | مدير قسم (department manager) | all | manager |
| 3 | محاسب (accountant) | all | not a manager |
| 4 | مهندس (engineer) | only reports where they are the responsible employee or the creator | cannot add customers; customer ID numbers hidden |
| 5 | مدير (manager) | all | manager |

**Special people**
- **Executive director:** the account whose old-system id is `oid = 8` (Eng. Abdullah). They and admins are "final" users. Only final users give final approval and receive the final-approval notifications.
- **"Full" users:** admin, final users, or `bcfull` accounts. They manage offices, delete things, see previous versions and edit customers.

### 3.3 Lab personas (hard-coded in the browser; the server account's `role` picks one)
**Managers**

| id | Person / duty |
| --- | --- |
| `gm` | General Manager (mgr) |
| `abdullah` | Eng. Abdullah, executive director (mgr + exec). Receives every final-approval task. |
| `lab` | Eng. Hasan Ramadan, lab manager (mgr). His name signs letters and reports. |

**Soil team**

| id | Person / duty |
| --- | --- |
| `yahya` | Eng. Yahya: scheduling and soil description (dispatch + review) |
| `ibrahim` | Ibrahim: logs, calculations and report review (review) |
| `babli` | Mohammed Babli: project registration (inbox) |
| `driller` | The rig driller |
| `ghulam` | Field technician (second rig and clay samples) |
| `ahmed`, `soil` | Report writers (writer) |

**Concrete team:** `concrete` (concrete officer), `pourtech` (pour technician), `receiver` (receiving technician), `coder` (coding engineer), `store` (storage and extraction), `crusher` (crushing technician).

**Other roles**

| id | Person / duty |
| --- | --- |
| `field` | Compaction and field lead |
| `ashraf` | Eng. Ashraf: contracts and distribution of level receipts, compaction, samples and concrete |
| `rtech` | Level-receipt technicians; one shared role, the person is picked by name |
| `calib` | Calibration |
| `fin` | Finance |

**Flags**
- `mgr` sees all alerts and tasks and can assign tasks.
- `exec` gives final approval: `canFinal = exec OR gm`.
- `writer` gets restricted menus. Writers and the driller don't see money (`noMoney`).
- `dispatch`, `review` and `inbox` are soil sub-duties.
- `canCalc = review OR mgr`.

**Departments** (used to filter alerts): concrete الخرسانة, compaction الدمك, levels استلام المنسوب, field الاختبارات الحقلية, soil دراسات التربة, calib المعايرة, finance المالية, asphalt الأسفلت.

**Menu restrictions:** the driller sees only route and drill screens; `rtech` only the receipt-technician screen; writers only home, tasks and soil.

**Admin preview:** an admin can preview the lab as any persona ("معاينة كـ").

> **All lab permission checks run only in the browser today.** The server lets only admins sync, so in practice only admins use the lab. A rebuild must enforce each rule on the server.

### 3.4 Sign-in, sessions and limits
- **Routing:** `index.php` shows the sign-in page if you are not signed in or still have a temporary password. Otherwise it redirects to `bc.php`. An admin reaches the lab only through `index.php?lab=1`.
- **Sign-in page:** handles first-run setup (admin password twice), login (username or e-mail), and the forced change of a temporary password. Each password field has a show/hide toggle that hides again after 5 s.
- **Session:** cookie `MKCLSESS` is httponly, secure on HTTPS, and SameSite=Lax. The session id is regenerated at sign-in. A session ends after **12 h idle** or **72 h** in total, when the account is disabled, or when the password changes elsewhere.
- **Login throttling** (HTTP 429 with `Retry-After`; counters kept in `throttle.json`):

| Counter | Limit | Wait |
| --- | --- | --- |
| user + IP | 5 failures | 5 min |
| one account from any IP | 20 failures | 15 min |
| one IP across accounts | 30 failures | 15 min |
| whole system | 500 failures | 5 min |

  - The same generic error is returned whether the user exists or not, and a dummy hash keeps the timing equal.
  - The account is re-checked under the lock after the password is verified.
- **First-run setup** works once only. It is refused if any user, the lab meta file or the barcode folder exists. A corrupt users file stops the system rather than reopening setup.
- **Admin account management:**
  - set a temporary password: this also activates the account, forces a change, and ends the target's sessions;
  - enable or disable an account: you cannot disable yourself or enable an account that has no password;
  - add accounts;
  - set barcode role, full and lab flags.

---

## 4. Barcode & Reports section (production)

### 4.1 Data
**Report fields**

| Group | Fields |
| --- | --- |
| Identity | `id` (sequence), `number` |
| Classification | `type`, `status` 0–7, `project`, `office` |
| People | `user` (responsible employee, الموظف المسؤول), `approver` (supervisor/approver, المشرف), `by` (creator) |
| Times | `created` (ISO UTC) |
| Approval | `confirmed`, `confirmedBy`, `confirmedAt` |
| Files | `file` (original PDF path), `orig` (uploaded file name), `qr` (stamped copy path), `qrsz` (QR size), `qv` (stamp version, 2) |
| Flags | `restamped`, `qr_old`, `touched` (worked on here, so never overwritten by import), `old` (imported) |
| Verification | `tok`: 20-hex verification code, 80-bit random, never sent to pages |
| History | `hist[{at,by,t}]`, `notes[{at,by,t}]` |
| Versions | `vers[]`: previous versions with their files, approval data and deletion marks |

**Report number:** English letters and digits, `^[A-Za-z0-9][A-Za-z0-9/._-]{1,38}$`, unique ignoring case among non-deleted reports. Examples: `MGFD-17956`, `MGQO-210/2`.

**Master data**

| Record | Fields |
| --- | --- |
| Project | `name`, `hood` (district), `land` (plot no.), `customer` |
| Customer | `name`, `mobile`, `idn` (national ID or CR, hidden from engineers), `office` |
| Engineering office | `name` |
| Report type | `name`, `code` (the number prefix, e.g. `MGFD`), responsible users |

- Report types come only from the old-system import; there is no screen to edit them.
- Deleted customers, offices and projects are moved to a `deleted` file.
- Each user has a notification box (last 100 items: text, report id, time, read).

**Storage**
- One JSON file per report, plus a list index with project, customer and office names copied in, so the list never opens 7,000 files. Saving master data rebuilds the index.
- PDFs: `bc/files/<id>/file/…` (original), `qr/confirmed-<number>.pdf` (stamped), `v<n>/…` (archived versions). Deleted versions are moved to `bc/bin/` and never erased.

### 4.2 Statuses and workflow
| Code | Status | Meaning |
| --- | --- | --- |
| 0 | جديد | New (imported data only) |
| 1 | قيد التنفيذ | In progress: **every new report starts here** |
| 2 | منجز | Done (imported only) |
| 3 | تم رفع التقرير | Report uploaded |
| 4 | تم رفض التقرير | Rejected |
| 5 | منتهي | Finished (final approval given, QR stamped) |
| 6 | تم حذفه | Deleted (soft; admins only see it) |
| 7 | بانتظار الموافقة النهائية | Awaiting final approval |

**Transitions**
1. **Create** (any member) → 1. The responsible employee and the approver are notified.
2. **Upload PDF** in 0/1/3/4 → 3. The first upload is by the responsible employee; a replacement is by the responsible employee or a full user, and the old file is archived as a version. The approver is notified "تقرير بحاجة لمراجعتك".
3. **Send** (the approver or a final user) 3 → 7. Final users are notified.
4. **Reject** (the approver or a final user) from 3 or 7 → 4. A reason is required and stored as `سبب الرفض: …`. The responsible employee is notified.
5. **Final approval** (final users, status 7, a file exists): the browser asks for the verification code (`prep`), downloads the original, stamps the QR on every page, and uploads the stamped copy → 5. The employee and the approver are notified.
6. **Re-upload a new version** of a report in 5 or 7 (responsible or full) → 7. The previous file and its stamped copy are archived. **Until the new version is approved, the QR keeps opening the last approved copy.**
7. **Restamp** (final users): old approved reports are re-stamped with the current stamp design. The status stays 5.
8. **Delete** (full) → 6; **delete a previous version** (full). The version the QR currently serves cannot be deleted. Nothing is ever hard-deleted.
9. **Notes:** anyone who can see the report may add one. The employee and the approver are notified.

**Per-report permission flags.** The server computes these and sends them with the report. Definitions:
- `ed` = manager, or the creator while the status is 0/1;
- `resp` = I am the responsible employee.

| Flag | Rule |
| --- | --- |
| `edit` (number, type, office, project) | `ed` and status not 5/6 |
| `editppl` (responsible, approver) | status ≠ 6 and (full, creator or `resp`) |
| `upload` | status 0/1/3/4 and (`resp`, or full when replacing) |
| `send` | status 3 and (approver or final) |
| `reject` | status 3/7 and (approver or final) |
| `final` | status 7, final user, and a file exists |
| `del`, `vdel` | full user |
| `reup` | status 5/7, a file exists, and (`resp` or full) |

**Other access rules**
- Non-managers asking for the original of a stamped report get the stamped copy ("an approved report always leaves with its barcode").
- Customers can be added by any non-engineer and edited only by full users.
- Projects can be added and edited by everyone; deleted only by full users, and only when they have no reports.
- Offices are managed by full users and can't be deleted while linked.

**Next report number** for a type:
1. Take the newest report of that type.
2. Split its number into prefix + digits + suffix.
3. Find the largest digits among numbers with the same prefix and suffix.
4. Add 1, keeping the zero padding. Examples: `MGQO-01530` → `MGQO-01531`; `MGQO-210/2` → `MGQO-210/3`.

**List search** (50 per page, newest first):
- **Filters:** status, type, project, date range, responsible/approver.
- **"My tasks":**
  - mine and in 0/1/4;
  - I am the approver and it is in 3;
  - I am a final user and it is in 7.
- **Number search:** a query of 1–8 digits matches the start of the number's last (or first) digit run.
- **Phone search:** a query that looks like a phone number (starts with 0 and has ≥3 digits, or has ≥6 digits) matches customer mobiles.
- **Text search:** otherwise the query matches number, customer, office and project text.

### 4.3 QR stamp and public verification
- **Verification link:** `VERIFY_URL + token`. The token is created once per report and **never changes**, so printed codes stay valid.
- **QR code:** level M, 45 pt with a 4-module quiet zone, generated in the browser.
- **Stamp position:** bottom-right of **every page**, 10 pt margin, white box with a thin grey border. Page rotation and crop box are taken into account.
- **Stamp caption:** `<report number> <YYYY-MM-DD>` in Helvetica-Bold at most 5.2 pt. The whole box is a clickable link.
- **Stamping always starts from the original,** so stamps never pile up.
- **Errors:**
  - an encrypted PDF gives "report is password-protected";
  - Arabic characters in the number make stamping fail.
- **Bulk approval:** final users can approve many status-7 reports one after another.
- **Bulk restamp:** admins can restamp in 3 parallel workers.
- **Verification page** `v.php?n=<token>` needs no login:
  - **Found:** a green box "✓ تقرير صادر ومعتمد من شركة مجاز الخليج المحدودة", then report number, type, project, customer, approval date, a lab photo slideshow, and the button "عرض التقرير المعتمد" (`&dl=1` streams the stamped PDF, never cached).
  - **Not found:** a red box "لم نجد تقريرًا معتمدًا بهذا الرمز."
  - It never shows mobile numbers or IDs.
  - **120 wrong codes per IP per clock hour,** then 429 "محاولات كثيرة من هذا الجهاز. حاول بعد ساعة."

### 4.4 The barcode page (`bc.php`)
- **Shell:** chooser screen (barcode system, or internal lab for admins), sidebar navigation (drawer on mobile), notification badge. Language: **Arabic by default, with an English toggle** that translates the UI on the fly (about 185 phrases and 40 patterns).
- **Dashboard:** customers, projects and reports totals; "completed" (counts status 2); "awaiting approval" (counts status 1); users. The two status labels are legacy mismatches kept until the owner decides.
- **Reports list** with filters, pager and bulk final approval. **Report page:**
  - details and an edit panel;
  - file actions: download original/stamped, upload, new version, send, final approval, reject with reason, delete;
  - previous versions (full users);
  - history timeline and notes.
- **Add report:**
  - pick the type; the next number is suggested;
  - pick a customer by search, or add a new one (not engineers);
  - pick or add a project (auto-selected if the customer has one);
  - pick the responsible employee and the approver.
- **Other screens:** customers, projects, offices and types (full users), notifications (opening the screen marks all read), users (admin: role, full and lab flags, temporary password, suspend, add, bulk restamp).
- **No background polling:** counts refresh after every action and on reload.
- **Look:** oxford-blue rail (#3f66b0), white sheets, light/dark colour tokens, 48 px buttons. Below 700 px, tables become cards.

### 4.5 Import from the old CRM (finished)
- **Data pushed in:** the old system pushed raw batches (reports, users, customers, projects, offices, types) and PDFs, downloaded only from `s3.majazalkhalig.com.sa`.
- **One-time build** (`bc_init`), which can be re-run safely:
  - creates accounts from old users (username = e-mail, inactive, role and old id kept);
  - replaces report types;
  - imports offices, customers and projects, except locally edited or deleted ones;
  - imports reports, except those touched here, mapping old fields to new ones and converting old history to Arabic sentences;
  - then rebuilds the index and raises the id sequences.
- Cross-site access from the old CRM was switched off on 2026-12-16.

---

## 5. Internal lab — common machinery

### 5.1 Browser data and sync
- **Storage in the browser:** localStorage keys `mkcl2-<name>`; files in IndexedDB when running stand-alone.
- **Synced collections** (server key in brackets):

| Collection | Key | Holds |
| --- | --- | --- |
| `projects` | `MG-n` | Soil projects |
| `subs` | `MG-n` | Driller submissions / borehole logs |
| `tasks` | id | Tasks |
| `alerts` | id | Alerts |
| `plots` | `MG-n`, aliases `{ref}` | Plots |
| `dispatch` | `main` | The single dispatch board |
| `inbox` | id | WhatsApp requests |
| `settings` | `stamp`, `tpls`, `rcv` | Stamp settings, custom templates, level-receipt settings |
| `rcv` | `RC-n` | Level receipts |

  - The server checks: valid JSON object; the record's own `mg`/`id` equals its key; settings key known; dispatch key is `main`.
- **Protocol:** `POST sync {since, epoch, changes:[{c,k,d}|{c,k,del}]}` returns `{ver, epoch, acks, recs:[{c,k,v,d,by}|{c,k,v,del}]}`.
  - Each write gets the next global version.
  - Deletions are returned as tombstones to clients that already have data.
  - A changed **epoch** (after an admin "reset") makes every client drop its copy and reload.
  - Limits: up to 1,000 changes per call; client batches stay under 900,000 characters.
- **Client behaviour:**
  - polls every 3.5 s (14 s when the tab is hidden) and sends changes 250 ms after a save;
  - records are canonical JSON with keys sorted;
  - incoming changes wait until no dialog is open and the user has paused typing;
  - **conflicts are whole-record last-writer-wins**: a local unsent edit beats the incoming copy;
  - a net indicator shows saved / saving / offline.
- **Empty server:** on the first admin sign-in the browser uploads its built-in **demo data set** as the starting data.
- **Not synced at all** (browser only): clients, offices, plot register, core projects, compaction, samples, concrete pours, concrete photos, editable lists, driller draft.
- **Lab files:**
  - upload: `POST file?mg=&k=` in 1 MiB parts, retried once;
  - download: `GET file`; delete: `file_del`.
  - Keys:
    - `src` = report PDF, `out` = stamped PDF;
    - `d_/w_/c_<12 hex>` = documents / working folder / calculations;
    - receipts `RC-n:d_…`; custom templates `TPL-<id>:d_…`.
  - `mg` must match `^[A-Z]{1,6}-\d{1,7}$`.
- **Admin reset:** type the word `تصفير` and your own password. All lab data is moved aside into a dated folder, nothing is deleted, and a new epoch is created. Accounts and the barcode section are untouched.

### 5.2 Chunked upload protocol (both halves)
- **Client:** computes the SHA-256 of the whole file and a random upload id. It sends ordered parts with `i, n, off, t, uid, h` in the query string and the raw bytes as the body.
- **Server:**
  - checks the order and offset;
  - accepts an identical re-sent part once (after a network glitch);
  - expires an unfinished upload after 1 hour;
  - at the end requires the exact total size and SHA-256 match;
  - checks the real file type (`%PDF-` in the first 1 KB for PDFs);
  - puts the new file in place before archiving the old one.
- **Messages:** "حدّث الصفحة ثم أعد الرفع", "ترتيب الأجزاء غير صحيح، أعد الرفع", "الملف وصل ناقصًا أو تغيّر أثناء الرفع، أعد الرفع", "الملف ليس PDF صحيحًا".

### 5.3 Tasks, alerts, menus
- **Task** `{id, to (persona id), from (name or "النظام"), t (text), due, done, link?}`.
  - Tasks with a link close themselves when the linked work is done.
  - Managers can assign tasks ("توجيه مهمة").
  - **Task text is part of the logic.** Tasks are found by the MG number and phrases inside the text, so the wording must be preserved or replaced by typed task records.
  - At start-up, any project awaiting final approval without an open task gets a task for Abdullah.
- **Alert** `{d (department), lvl bad|warn|info, t, s, to[], link, since, k (dedupe key)}`. Managers see all; others see their departments or explicit recipients. Red after 24 h.
- **Home "لوحة اليوم":** my alerts, my open tasks, team tasks for managers, and the level-receipt morning card.
- **Menus by role:** لوحتي (home, tasks); الأقسام (soil, receipts, samples, concrete, compaction, driller screens, field tests, trial geo tools); العملاء; الإدارة; الإعدادات (users, lists, soil reference, templates); حسابي (accounts for admin, my password, sign out).
- **Admin "accounts" screen:**
  - user cards: set a temporary password, suspend, add;
  - the Claude API key section: model `claude-sonnet-5-5` by default, test connection, delete;
  - warnings when not on HTTPS or when the data folder is inside the web root;
  - the reset box.

### 5.4 Trial mode and demo data
- **Trial mode** is turned on per browser. While on:
  - new receipts and soil projects are marked demo;
  - they get out-of-sequence numbers (`RC-9NNN`, `TEST-NNN`, lowest free `MG-0001`…);
  - a guide bar follows a record through its phases, switching the previewed persona.
- "حذف التجريبي" (type `حذف`) removes all demo records and their tasks.
- **Seed/demo records** for projects, inbox, pours, samples and clients are built into the code. They must not be migrated.

---

## 6. The soil investigation lifecycle (main lab workflow)

A soil project is identified by `MG-<n>` and passes through **10 stages**:

| # | Stage | Who | What |
| --- | --- | --- | --- |
| 1 | الاتفاق مع العميل (agreement) | the agreeing staff member or an engineering office | price, deed, location, mobile, floors, transfer receipt, priority |
| 2 | التسجيل وفتح الملف (registration) | Babli | MG number, register row, project folder |
| 3 | الجدولة والتوزيع (scheduling) | Eng. Yahya | group sites, distribute to rigs by area and priority |
| 4 | التنفيذ في الموقع (site work) | driller | four site photos, then a borehole log on the iPad |
| 5 | التوصيف والتوصيات (description and recommendations) | Yahya with Ibrahim | density, moisture, rock weathering, recommendations |
| 6 | مراجعة اللوج والحسابات (log and calculations) | Ibrahim | system builds the log and settlement files; Ibrahim reviews them and assigns a writer |
| 7 | كتابة التقرير (writing) | the report writer | writes and uploads the PDF |
| 8 | مراجعة التقرير (report review) | Ibrahim | approve or return with notes; the writer must then upload the working file |
| 9 | الاعتماد النهائي (final approval) | Eng. Abdullah | approve (report issued with QR) or reject back |
| 10 | الأرشفة والتسليم (archive and delivery) | reports team | — |

**Stage history:** each stage passed is stamped with who and when (`sd[n] = {by, at}`). Moving back deletes the later stamps. Only final approvers see who did each stage.

**Project folders** (fixed order): الصك والمستندات (deed and documents), صور الموقع (site photos), اللوج (log), الحسابات (calculations), ملف العمل (working file), التقرير النهائي (final report), الفاتورة والسداد (invoice and payment).

**Soil project record fields**
- Basics: `mg`, `opened`, `date`, `client`, `phone`, `kind`/`type`, party type (client / engineering office / contractor) and name, `office`, `by` (who agreed it).
- Money and place: `price`, `pay`, `exception`, `district`, `plot`, `plan`, `floors`, `bh` (borehole count), `rig`, `priority` (عادي / مستعجل), `stage`.
- `notes`: client attends, consultant (with number), bentonite, engineer attendance, borehole plan, other.
- Location and deed: `loc` (lat/lng), `deed` (the AI-read deed).
- Files: `files` (folder → names) and `fk` (stored file keys).
- Automation: `auto` (the log of what the system did automatically).
- Results: `layers`, `rec` / `recs` (recommendations), `sum` (frozen summary), `calc` / `calcs`.
- Report flow: `writer` / `writerId`, `rep`, `wf` (working-file requirement), `chk` (checklists), `final`.

**Payment status chips:** مسدد (paid), مسدد جزئيًا (partly paid), غير مسدد (unpaid), آجل على حساب جهة (deferred to an entity's account), ملغي (cancelled), غير معروف (unknown). Writers and the driller don't see money.

### 6.1 Requests and registration
- **Inbox (طلبات جديدة من الواتساب).** Messages from the company WhatsApp group are shown with the fields extracted from them:
  - client, mobile, price, kind, office or contractor, building, district and plot, priority;
  - payment: "مسدد — الحوالة مرفقة" (paid, transfer attached), "استثناء" (exception), or "غير مسدد — لا يخرج الحفار" (unpaid, the rig doesn't go out);
  - the documents to issue: a quotation and a 3-instalment contract for big projects, otherwise a tax invoice;
  - the proposed MG number.

  "اعتماد وفتح الملف" (approve and open the file) creates the project:
  - next MG = highest + 1;
  - stage 3, or stage 2 with 10 boreholes for big projects; 3 boreholes otherwise;
  - the seven folders.

  The claimed AI reading of messages is **not implemented**. A rebuild needs real ingestion and extraction.
- **Manual new project form (اتفاق):**
  - fields: deed file (read by AI), location (link or coordinates), kind, party, client, phone, agreed-by, price, payment (paid / "exception — monthly office invoice" / unpaid), floors, district, plan, plot, priority, date, attendance notes, bentonite, boreholes (default 3), borehole plan;
  - saving creates the project at stage 3 and runs the automatic pipeline.
- **Automatic pipeline (after registration).** Each step writes a line in the project's "ما أنجزه النظام تلقائيًا" log.
  1. Store the deed and log what the AI read.
  2. Take the location from the form or the deed and log it in UTM 37.
  3. Link or create the **plot** record. The same plot used by another project is shared, and one approval covers both.
  4. Create a boundary approval task for Eng. Yahya.
  5. Big projects wait for quotation and contract.
  6. **Payment gate:** unpaid projects without an exception go to the "waiting for payment" list with a red alert and do not enter dispatch.
  7. Paid projects become a stop on tomorrow's dispatch: the lane with the same district, otherwise the lane with the fewest stops. If the dispatch was already approved, it is reopened.

### 6.2 Plots, deeds and maps
- **Deed reading (AI):**
  - The deed image goes to the server. A PDF's first page is rendered to JPEG first, and images are shrunk to ≤2,200 px.
  - The server asks Claude for strict JSON: owner, city, district, plan, plot, block, area, four boundaries (description + length), deed number and date, location, real-estate id, notes.
  - The prompt tells the model to convert Eastern Arabic digits, never guess unclear numbers, and **never return the owner's ID number**. The server also deletes any 10-digit number starting with 1 or 2 (Saudi ID pattern).
  - Limits: 20 reads per user per hour and 150 per day for everyone; images up to about 5 MB; JPEG, PNG, GIF or WEBP checked by magic bytes.
- **Location:**
  - Pasted coordinates, or Google/Apple Maps links.
  - Short links are expanded by the server: allow-listed map hosts only, at most 3 hops, 60 per user per hour.
  - Coordinates must be inside Saudi Arabia (lat 15–33.5, lng 34–56.5) with at least 3 decimals. `@lat,lng` (the map centre) is marked approximate.
- **UTM zone 37N (WGS84):**
  - Krüger series: k0 = 0.9996, central meridian 39°, false easting 500,000.
  - Manual entry valid when E is 166,000–834,000 and N is 1,650,000–3,700,000.
- **Boundaries:**
  - From the deed: width = average of the north/south lengths, depth = average of east/west, as a rectangle around the pin.
  - Front side = the boundary described as a street (شارع / طريق / ممر …) with the greatest width.
  - Irregular sides are flagged when opposite sides differ by > max(0.3 m, 2%).
  - Other sources: a Google Earth **KML/KMZ** polygon (20 m² – 5 km², inside KSA), or a hand-drawn sketch.
  - Area check against the deed: OK when the difference ≤ max(3 m², 3%).
  - **KML download:** `MG-n_Plot_<plot>.kml`.
  - The full boundary flow sits behind a feature flag that is off by default; by default only the location is logged.
- **Approval:** Eng. Yahya or a manager approves or returns the plot (return creates a correction task to Babli). Approved plots form the permanent **approved plots register** and are reused for later services on the same land. Any edit cancels the approval.
- **Plot record fields:** corners (lat/lng), schematic shape, source, client, where (district/plot/plan), centroid coordinates, `approved` / `by` / `on`, linked `services`, KML.
- **Plot key:** first ≥3-digit run of the plan + `#` + normalised plot number.

### 6.3 Dispatch (توزيع جسات غدًا)
**Board**
- Lanes are rigs, and each lane holds stops for tomorrow.
- **Stop fields:** MG or a temporary appointment (`TMP-xxxx`), client, district, priority, note, time, tag, accompanying engineer, what to check, execution day, "merged with previous" (same land), and group totals (boreholes, cores).

**Scheduler controls** (Yahya and final approvers)
- move, swap, delete with a reason;
- waiting list;
- add appointment;
- disable a rig;
- change log.

**Approval gate**
- The board can't be approved while any stop's plot is unapproved ("لا يعتمد التوزيع قبل اعتماد حدود القطع").
- Approving sends tasks: lane 1 to the `driller`, every other lane to `ghulam`, and accompanying-engineer tasks.
- Client "we'll be at your site" WhatsApp texts are shown but **not sent**.

### 6.4 Driller (iPad screens)
**Route screen** lists today's stops, with navigation links and call buttons.
- "وصلت الموقع" (arrived) creates the draft log with 3 boreholes and tells Ibrahim.
- "توجد مشكلة" (problem) suspends the site with a reason (owner absent, no access, land occupied, rig fault…) and creates a follow-up task.

**Driller screen**
- Ground level vs the street is required.
- **Four site photos (N/S/E/W) are mandatory before the log unlocks.** Photos are 320 px JPEG with a time stamp.
- Per borehole:
  - **layers**: from–to, type from the catalogue, colour, moisture, cobbles/boulders with %, rock RQD and core recovery;
  - **SPT** readings;
  - groundwater depth and reference, with a "re-measure tomorrow" option;
  - **GPS location** (device GPS, or manual UTM). Outside the plot needs a reason;
  - 2–3 photos.
- **Submission gate:** the submit button lists everything still missing.
- **Submit → engineer review:** stage ≥ 5. The driller must wait on site until the engineer approves.

**Rules**
- **SPT:** one reading every **1.5 m** inside soil layers (not fill, rock or "other"). A slot is skipped when ≤ 0.5 m of the layer remains, and a reading counts within ±0.5 m. N = N2 + N3. A missing reading needs a reason: refusal (رفض, with blows and cm), boulders, hole collapse, other.
- **RQD:** one value per 1.5 m of rock: `max(1, ceil(thickness/1.5))`.
- Selecting a clay layer sends Ghulam an immediate clay-sample task.

**Soil catalogue**
- 33 soil types from the company classification sheet. Each has USCS, English, Arabic and AASHTO names, LL, PL and sieve gradation. Examples:
  - GP — poorly graded gravel, A-1-a;
  - SC — clayey sand, A-2-6;
  - CL — lean clay, A-7-6, LL 46 / PL 25;
  - CH — sandy fat clay, A-7-6.
- 2 fills (ردم ومخلفات, ردم نظيف), 4 rocks (basalt, vesicular basalt, basalt with volcanic ash, granite), and "Other".
- 14 colours, 4 moisture states, boulder options.
- **Density** (non-cohesive, SPT N): very loose ≤4, loose 5–10, medium dense 11–30, dense 31–50, very dense >50.
- **Consistency** (cohesive CL/CH/ML/MH): very soft 0–2, soft 3–5, medium stiff 6–10, very stiff 11–30, hard >30.
- 8 weathering terms.
- **Fracturing by RQD:** very highly 0–25, highly 26–50, moderately 51–75, slightly 76–90, massive 91–100.
- Stored layer type text is "Arabic (English)".

### 6.5 Engineer review and description
- The review list shows held sites, logs awaiting review, and sample requests.
- **Description panel ("توصيف الطبقات"):**
  - density or consistency is suggested from the SPT values, and fracturing from RQD;
  - the engineer confirms or reclassifies each layer, and an English description is built automatically;
  - approval is blocked until every layer is complete;
  - the engineer can request samples from the site (task to the driller) and mark them arrived.
- **Log approval form:**
  - foundation depth **D** (m below the lowest street), bearing **q** (kg/cm²), engineered fill (cm), gravel (cm), groundwater depth (prefilled from the log);
  - excavation depth = `round2(D + fill/100 + gravel/100)`;
  - water below founding = `max(0, round2(dw − D))`;
  - **6 mandatory checkboxes**.

  The engineer's WhatsApp message can be pasted to fill D, q and dw.
- Approval moves the stage to ≥ 6, adds `MG_Log.pdf` and the borehole location figure to the log folder, and creates calculation tasks.
- **Borehole log PDF** (`<MG>_Log.pdf`, A4):
  - page 1 "SOIL BOREHOLES FORM IN SITE": per-borehole layer columns (depth, layer, description, SPT), a UTM coordinates table with inside/outside, the site plan, site photos, and signatures;
  - page 2 the engineer's description table and recommendations.

### 6.6 Settlement calculations
The company's Excel workbooks are the source of truth. The system reproduces their **SETTLEMENT** sheet exactly and writes downloads back into the original workbook.

**Inputs**

| Cell | Symbol | Value |
| --- | --- | --- |
| B19 | q0 | contact pressure, kPa = q (kg/cm²) × 100 |
| B20 | Es | soil modulus, kPa |
| B21 | u | 0.3 |
| B22 | m | 4 corners |
| B23 | D | foundation depth, m |
| B24 | H | compressible thickness, m (default 5) |
| B25 | L | footing length |
| B26 | B | footing width (the smaller side) |

**Formulas**
- `B' = B/2`, `N = H/B'`, `M = L/B`.
- **Steinbrenner factors:**
  - `I1 = (1/π)[ M·ln((1+√(M²+1))·√(M²+N²) / (M(1+√(M²+N²+1)))) + ln((M+√(M²+1))·√(1+N²) / (M+√(M²+N²+1))) ]`
  - `I2 = (N/2π)·atan(M / (N√(M²+N²+1)))`
- **Fox (1948) depth factor:**
  - From a fixed table of D/B against L/B = 1 and 5 (u = 0.3 and 0.5 columns), using Excel's **FORECAST**: one least-squares straight line over the whole column, not interpolation.
  - For D/B < 0.5 the first row is used (0.775 and 0.87).
  - `Iƒ = F26·(1 − M/5) + G26·(M/5)`.
- **Settlement:** `ΔH (mm) = q0·B'·(1−u²)/Es · (I1 + (1−2u)/(1−u)·I2) · Iƒ · m · 1000`.

**Templates**

| Template | Arabic | Extra step | Final cell |
| --- | --- | --- | --- |
| spread | قواعد منفصلة | — | B37 |
| water | قواعد منفصلة مع مياه | water factor `Cw = max(1, min(2, 2 − Dw/(D+B)))`, Dw = water below founding (Bowles); ΔH × Cw | B39 |
| rigid | قواعد مع جسر صلب | ΔH × 0.82 | B38 |
| rigidwater | قواعد مع جسر صلب ومياه | water factor, then × 0.82 | B40 |
| mat | لبشة | subgrade modulus uses ×60 instead of ×120; no water correction | B37 |

- **Choice:** mat → mat; rigid → rigidwater if there is water, else rigid; otherwise water if there is water, else spread.
- **Test values** (q0 = 200, Es = 17,300, D = 1.5, H = 5, 3×3 m): Iƒ = 0.730373, **ΔH = 18.70 mm**. The cached results stored inside the shipped templates are out of date and must not be used as test values.
- **Rock** (Duncan Wyllie 2005):
  - `Em = j·Mr·qun`, `δv = Cd·q·B·1000·(1−v²)/Em` mm.
  - Defaults: Cd 1.12, q 0.27 MPa, v 0.2, j 0.1, Mr 250, qun 25 MPa, which give δv = 1.39 mm.
  - Cd values by L/B shape: square 1.12; 1.5 → 1.36; 2 → 1.52; 3 → 1.78; 5 → 2.1; 10 → 2.53.

**How it is used**
- One calculation set has one sheet per footing size (e.g. "3×3، 1×1"). A project may have several sets (`#calc-<n>-<k>`, each with a tag).
- Every non-formula cell can be edited, with live recalculation by a built-in spreadsheet engine. That engine supports about 30 Excel functions, including FORECAST, VLOOKUP and IF.
- **Excel download:** the original workbook plus the inputs and fresh results, recalculated on open. File name `MG-n[_tag]_Settlement_B{B}xL{L}_{case}.xlsx`.
- **English header:** project, location `<district>, Al Madinah Al Munawarah, KSA`, client, date, reference, "All borings". It is translated by Claude, and **download is blocked while the header has Arabic**.
- **Manual mode:** upload finished Excel files instead.
- **Custom templates:** final approvers can add their own .xlsx (≤20 MB) with cell mappings.
- **Other workbook sheets** are filled with the header only and kept for reference: soil bearing (Terzaghi, ECP) and rock bearing (Goodman, Peck and others).

### 6.7 Report writing, review and final approval
1. **Assign a writer** (Ibrahim or a manager): writer, due date, note → stage 7, plus a task "اكتب تقرير MG-x …".
2. **Writer uploads the PDF.** The pages are shown beside a **9-item checklist**, and items unlock only after scrolling to the end. Items cover:
   - streets;
   - plot and plan;
   - name per deed;
   - foundation level;
   - bearing;
   - backfill suitability;
   - log and layers;
   - engineer notes;
   - photos.

   Then stage 8 and a task to Ibrahim.
3. **Ibrahim reviews** with the same list plus "calculations" (10 items).
   - **Approve:** stage 9, sent to the executive. The first time, the writer must also upload the **working file**; an alert stays until it is uploaded and turns red after 24 h.
   - **Return with notes:** back to stage 7, with a return counter.
4. **Executive final approval screen.** Each project card shows:
   - payment (an unpaid project needs a written reason to approve);
   - who it belongs to, the writer, writing time (late or on time), how many times it was returned, and days until the site visit;
   - links to the PDF, files, log and calculations.

   Actions:
   - **Approve:** stage 10, the summary is frozen, and the QR is stamped.
   - **Reject with a reason:** back to stage 8 and Ibrahim.
5. **Lab QR stamp:**
   - link = `LAB_REPORT_BASE + [TRIAL-] + MG`;
   - QR 60 pt, 18 pt margin, caption `[TRIAL ]MG YYYY-MM-DD`;
   - default first page, bottom-left (configurable to any corner and all pages);
   - the stamped copy is cached;
   - **nothing on the server verifies these lab links yet.**
6. **Recommendations summary** (used by level receipts): "التأسيس D م من أخفض شارع — التحمل q كجم/سم² — على تربة/صخر — المياه … — ردم هندسي … سم — بحص … سم". It can be edited only by Ibrahim, Yahya, the lab manager or final approvers, with a reason, and only until final approval freezes it.

### 6.8 GeoSystem trial tools (not linked to projects)
- **USCS classifier**, following ASTM D2487 as coded.
  - Inputs: % passing #200 and #4, LL, PL, Cu, Cc, organic.
  - Derived: PI = LL − PL; A-line = 0.73(LL − 20).
  - **Fines ≥ 50:**
    - LL ≥ 50: CH if PI ≥ A-line, else MH.
    - LL < 50: CL if PI > 7 and ≥ A-line; ML if PI < 4 or below the A-line; otherwise CL-ML.
    - Organic: OH or OL.
  - **Coarse:**
    - gravel if gravel > sand;
    - well graded if Cu ≥ 4 (gravel) or ≥ 6 (sand) and 1 ≤ Cc ≤ 3;
    - fines < 5% → GW/GP/SW/SP; > 12% → GC/GM/SC/SM (or GC-GM/SC-SM); 5–12% → dual symbols.
  - "With sand / with gravel" modifiers at ≥ 15%.
  - Gaps: no U-line, no peat, Arabic group names.
- **Boring log editor and TEST BORING LOG printout.** Columns: depth, symbol, sample, USCS, description, water content, LL, PI, N-value curve. Scale 74 px/m, one boring per page.
- **Sieve analysis.**
  - Sieves 75 mm – #200; % passing entered directly.
  - D10/D30/D60 by log-linear interpolation; `Cu = D60/D10`, `Cc = D30²/(D10·D60)`.
  - Particle-size distribution chart (ASTM D422/D2487).

---

## 7. Level receipt (استلام المنسوب)

After a soil study, a technician checks the excavation on site. The result is compared with the report's foundation level **D** (m below the lowest street) and bearing **q**. The lab then issues an official A4 letter:
- **«لا مانع»** (no objection): the contractor may proceed;
- **«يوجد مانع»** (objection): lists what must be fixed and asks for a re-receipt.

The soil report may come from an MKCL project, an "old project" (192 past projects kept as data), or an external office.

**Receipt kinds**
- soil or rock foundation level (منسوب تأسيس);
- pit bottom after removing fill (قاع حفر);
- after replacement layers (بعد الإحلال).

**Numbering:** request `RC-0001`, letter `MGDL-000001`. Trial: `RC-9001`, `TEST-001`. Counters are kept in the synced settings.

**Statuses**

| State | Label | Next |
| --- | --- | --- |
| new | بانتظار التوزيع | Ashraf assigns a technician |
| assigned | موزع على فني | technician records the visit |
| visited | بانتظار قرار م. أشرف | Ashraf decides (or the system auto-decides) |
| decided | بانتظار الاعتماد النهائي | the executive approves, or returns it to Ashraf with a reason |
| approved | معتمد | the letter is issued |

**Rules**
- **Who registers:** Ashraf, Babli, Yahya, Ibrahim, the lab manager, final approvers. From a project, the approved summary is used. A manual or external summary must be confirmed by Ashraf before it can be assigned.
- **Working day:** a request made at or after **11:00** goes to the next day; **Friday** is skipped. There is no holiday calendar. Ashraf can make an exception "اليوم" with a reason.
- **Technician suggestion:** requests are grouped by district per day. A group goes to a technician already working in that district, otherwise to the least-loaded one.
- **Visit:**
  - four readings N/S/E/W (m below the asphalt), plus the pit level for replacement receipts;
  - street, bottom type (natural soil, rock, fill, debris, water), note;
  - **8 mandatory photos** (ground and measuring staff in 4 directions).
  - average = mean of the 4 readings; spread = max − min.
- **Comparison** (tolerance **0.05 m**):
  - fill or debris at the bottom = bad;
  - otherwise `L − D` within ±0.05 = **match**, deeper, or shallower than required;
  - "danger" = bad or shallow.
  - A bottom-type mismatch (rock found where soil was expected, or the reverse) is flagged.
- **Auto-decision:** a clean visit (match, no mismatch, no water, spread ≤ 0.1 m, photos present) is decided «لا مانع» by "النظام" and goes straight to the executive.
- **Re-receipt:** a new linked record.

**Letter**
- Letterhead and a Gregorian + Hijri date; "تقرير رقم: MGDL-…"; the addressee with a title (السيد / السيدة / السادة).
- A title per kind; three paragraphs built from templates: the request, the measured result, and the instruction. Examples of instructions:
  - compact to ≥ 95% modified Proctor;
  - a replacement layer of thickness `max(0, level − D)` with A-1-a/A-1-b fill in ≤ 30 cm layers;
  - complete the excavation and request a re-receipt.
- Signature, the lab manager's name and title, and the stamp.
- A QR to `LAB_REPORT_BASE + [TRIAL-] + MGDL-…`, which **has no verifier yet**.
- A "مسودة" (draft) watermark when unpaid or not approved.
- **Payment doesn't block approval,** and an approved unpaid letter can't be marked paid later.

---

## 8. Compaction (الدمك, field density by nuclear gauge, ASTM D6938)

Prototype, browser-only data.

**Request**
- Templates: basic foundation level; companies (with permit number); plans/roads (with station).
- Fields: lab or external project, client, project, address.
- Required compaction: 95 (default), 98, 100 or 90%.
- Number `MGFD-<18500 + count + 1>`.

**Statuses**

| State | Label | Moved by |
| --- | --- | --- |
| new | طلب جديد | registration |
| paid | بانتظار التوزيع | marked paid (Ashraf, final approvers or Ibrahim); unpaid requests can't be distributed |
| assigned | موزّع — قيد الاختبار | Ashraf assigns a technician |
| review | بانتظار تشييك أشرف | technician sends a complete request for checking |
| decided | بانتظار الاعتماد النهائي | Ashraf checks it (he can also return it to the technician) |
| approved | صدر بالباركود | executive approval. **Nothing is actually generated.** |

**Technician entry**
- MDD, OMC, layer thickness, material, test location.
- Per point: water content and wet density, with up to 3 photos.
- The "read Troxler from a photo" button is a random stub.

**Formulas**
- `dry = wet/(1 + w/100)`
- `%C = dry/MDD × 100`
- PASS when `%C ≥ required`, with no rounding.
- Site result: مطابق (all pass), غير مطابق (some fail), ناقص (incomplete).

**Report:** "FIELD DENSITY BY NUCLEAR GAUGE METHODS REPORT", ASTM D6938-23, document MKCL-P-18-F08. It has report data, five materials, and a results table of up to 6 points (water content, wet and dry density, MDD, % compaction, required, PASS/FAIL).

---

## 9. Samples (العينات)

Prototype, browser-only data.

**Sample types and default tests**

| Type | Prefix | Default tests |
| --- | --- | --- |
| soil | SL | sieve, Atterberg, Proctor |
| ABC base | AG | the soil set + CBR |
| sand | SA | sieve, Atterberg, relative density |
| aggregate | AG | sieve, CBR |
| concrete | CN | — |
| asphalt | AS | — |

Optional tests include sand equivalent, thermal and electrical resistivity, chemical and organic.

**Standards**

| Test | Standard |
| --- | --- |
| Sieve | ASTM D6913 |
| Atterberg | D4318 |
| Modified Proctor | D1557 |
| CBR | D1883 |
| Relative density | D4254 |
| Sand equivalent | D2419 |
| Thermal resistivity | IEEE 442 |
| Electrical resistivity | G57 |
| Organic | D2974 |
| Curing | C31 |
| Compressive strength | C39 |
| Temperature | C1064 |

**Numbering**
- Sample code = prefix + **"26"** (year, hard-coded) + 6-digit counter per prefix, e.g. `SL26002835`.
- Request no. `9050 + count + 1` (work order `W.O.<n>`); report no. `MKCL-<14510 + count>`.

**Flow**
1. New sample: client, project, material and source, taken by technician or sent by owner/contractor, quantity, sampling time, location, transport, tests. Status جديد — بانتظار الاستلام, with a receipt task to Ashraf.
2. **Lab receipt** with photos (1 if the client brought it, 2 if a technician did) → بالمختبر.
3. Ashraf or a final approver assigns tests to the field technician. Result files are uploaded per test.
4. Extra tests can be requested with a reason and need the engineer's approval.
5. Manual statuses: قيد الاختبار → بانتظار التشييك → صدر.
6. Disposal date = receipt + 15 days (concrete/asphalt: after crushing).

**Printed quality forms** (A4)
- **F01 Test Request** (MKCL-P-09-F01)
- **F02 Work Order** (MKCL-P-09-F02)
- **F04 Sample Identification Card** (MKCL-P-09-F04)

---

## 10. Concrete (الخرسانة)

Prototype, browser-only data. It covers a field pour from request to the ASTM C39 compressive-strength report.

**Pour statuses**

| # | Status | Meaning |
| --- | --- | --- |
| 1 | بانتظار التوزيع | awaiting distribution: Ashraf assigns the pour technician, approves the date and planned sample count (default 6) |
| 2 | موزّعة | distributed: the site technician records batches and photos, then "finish pour" sets the **cast date** |
| 3 | بانتظار توزيع الاستلام | awaiting assignment of the receiving technician |
| 4 | بانتظار الاستلام بالمختبر | awaiting delivery to the lab (photo) |
| 5 | بانتظار التكويد | awaiting coding: the coding engineer checks labels and condition, with a photo |
| 6 | غير مطابقة | non-conforming: stopped with a reason, the client is informed, and a fix is recorded (accept / reject / resample) |
| 7 | مكوّدة | coded |
| 8 | بالحوض | in the curing tank (photo) |
| 9 | صدر | issued, when **all** age reports are approved |

- **Batch fields:** mixer, ticket, m³, dispatch/arrival/start/end times, ambient and concrete temperature, slump, air, unit weight, cylinders.
- **Coding:**
  - one code per pour, `CN26` + 6 digits;
  - samples `<code>-S1…Sn`, **odd = 7-day, even = 28-day**;
  - crush date = cast date + age;
  - tests: curing + crushing (+ temperature on the full path);
  - tasks go to storage and the crusher for each age date.
- **Tank room:** groups are due on their crush date (or opened early by an engineer with a reason). Extraction needs a photo, then crushing.
- **Crushing results** per sample: weight, diameter, length, load (kN), fracture type 1–6, and 3 photos.
  - `area = πd²/4`
  - `MPa = kN/area × 1000`
  - `kgf/cm² = kN × 102/area × 100`
  - `density = round(g/(area·length) × 1e6 / 10) × 10` kg/m³
  - Averages to 1 decimal.
  - **There is no pass/fail rule.**
- **Report per age:** draft → review (Ashraf) → final (Abdullah) → approved. The number is `CN-S-` (7 days) or `CN-TE-` (28 days) + the last 5 digits of the code. The report dates are planned values: received = cast + 1, tested = cast + age.
- **Outputs:**
  - site labels 100×60 mm (QR of `ref-Sx`, age badge, +2 spares) and sample labels 60×40 mm;
  - **F09 Pouring Observation Sheet** (MKCL-P-18-F09);
  - **C39 report** (MKCL-P-18-F02) with the fracture-type table;
  - work order.
- **Other:** a pour reference `P-YYYY-NNNN`, a concrete clients index, and an Excel export of concrete samples.

---

## 11. Core registry (clients, offices, plots, projects/transactions)

Prototype, browser-only data. This is a separate "MKCL One" model, not linked to soil projects.

- **Client:**
  - Fields: code, name, class (فرد individual, شركة company, جهة حكومية government entity, مكتب هندسي engineering office, أخرى other), ID/CR, mobile, e-mail.
  - The code is 5 letters (A–Z without I and O) + 4 digits (1000–9999), unique.
  - Duplicate names trigger a warning.
- **Engineering office:** name, CR, contact.
- **Plot register:**
  - plan, plot, district, ID type (صك deed, investment contract/allocation, plan + site, coordinates only), deed, area, coordinates;
  - an **owner chain** (current and previous owners).
- **Transaction types and prefixes:**

| Type | Prefix |
| --- | --- |
| soil study | MG |
| compaction test | MGFD |
| level receipt | MGDL |
| concrete test | CN |
| sample test | SMP |

  - Counters seed at MG 6831, MGFD 18510, MGDL 1200, CN 300, SMP 312. They are independent of the soil MG sequence, so the two can collide.
- **Transaction fields:** client, project name, office, owner, plot, location, price, paid, priority, plus type-specific fields.
  - Compaction contracts are per point or per trip.
  - A compaction trip contract can auto-create linked sample and level-receipt transactions, marked "ضمن العقد" (within the contract).
  - Statuses are set by hand: جديد, قيد العمل, بانتظار الاعتماد, صدر.
- **Payment status:**
  - with a total: مسدد كامل (paid ≥ total), أكثر من النص (≥ half), جزئي (partial), غير مسدد (unpaid);
  - without a total: مدفوع (paid) / غير مسدد (unpaid).
- **Arabic search normalisation:**
  - strip diacritics and tatweel;
  - أ/إ/آ/ٱ → ا, ى → ي, ؤ → و, ئ → ي, ة → ه;
  - remove spaces;
  - lowercase.
- **Phone matching:** ignores 966 / 00966 and leading zeros.
- **Soil projects list:**
  - filters and the columns file no., client, mobile, office, district, boreholes, date, stage, payment;
  - **Excel export** into the company "projects" template, with 16 columns and a link to the network folder `Z:\جسات\عملاء(<year>)\<MG>`.

---

## 12. Complete API list

**Who may call**
- **public**: no sign-in.
- **login**: signed in.
- **user**: signed in, temporary password changed.
- **admin**: admin or role `abdullah`.
- **member**: barcode-section member.
- **full**: admin, executive director or `bcfull`.

All POSTs need `X-MKCL: 1` and same-origin.

| Area | Endpoint | Who | Purpose |
| --- | --- | --- | --- |
| Auth | `GET status` | public | version, setup done?, current user, https |
| | `POST setup` | public, once | first admin password |
| | `POST login` / `logout` / `passwd` | public / any / login | sign in, out, change own password |
| | `GET users`, `POST user_set`, `POST user_add` | admin | account management |
| Lab | `POST sync` | admin | versioned record sync |
| | `GET/POST file`, `POST file_del` | admin | lab files (chunked) |
| | `POST reset` | admin + password | move lab data aside |
| | `GET tpl&f=` | admin | base64 Excel template |
| | `GET ai_status`, `POST ai_set` / `ai_test` | admin | Claude key and model |
| | `POST deed` | admin | read a deed image |
| | `POST tr` | admin | translate the calculation header to English |
| | `POST loc` | admin | expand a short map link |
| Barcode | `GET bc_boot` | member | start-up bundle (me, types, offices, users, statuses, roles, counts, unread) |
| | `GET bc_list`, `bc_get`, `bc_file` | member | list, one report, PDF download |
| | `GET bc_find`, `bc_projects`, `bc_customers`, `bc_next`, `bc_notif` | member | pickers, lists, next number, notifications |
| | `GET bc_users` | admin | staff |
| | `POST bc_add`, `bc_edit` | member | create and edit reports |
| | `POST bc_up` | member | chunked PDF upload (`k=file` original, `qr` final stamp, `rs` restamp) |
| | `POST bc_act` | member | actions `send`, `reject`, `prep`, `reprep`, `note`, `vdel`, `del` |
| | `POST bc_cust_save`, `bc_proj_save`, `bc_office_save` (+ `_del`) | member / full | master data |
| | `POST bc_notif_read` | member | mark notifications read |
| | `POST bc_reindex`, `bc_user_set`, `bc_user_add`, `bc_init` | admin | admin tools |
| Import | `POST imp_meta`, `imp_file`; `GET imp_stat`, `imp_review`, `imp_get` | admin | old-CRM import (finished) |
| Pages | `index.php`, `index.php?lab=1`, `bc.php`, `v.php?n=` | — | sign-in, lab, barcode, public verification |

**APIs a rebuild must add** (the UI implies them, but the server lacks them):
- real per-module lab endpoints with server-side role checks;
- shared storage for every browser-only module;
- server-side numbering for MG, MGFD, MGDL, RC, CN, SMP, sample codes and pour refs;
- public verification for lab report and receipt-letter QR codes;
- WhatsApp ingestion and message sending, if wanted.

---

## 13. Proposed database (for the rebuild)

**Identity**
- users, roles / user_roles (data-driven, since roles are undecided);
- barcode membership (role 0/2/3/4/5, full flag, display name);
- sessions, login counters;
- an append-only audit log with who, when, before and after;
- encrypted secrets.

**Master data** (unify the barcode and lab copies)
- customers (with code), engineering offices;
- plots with owners and boundaries;
- projects, one table for soil projects, transactions and barcode projects;
- counters per prefix.

**Barcode**
- report types (+ responsible users), reports (unique case-insensitive number, unique verification token);
- report versions, history, notes;
- notifications, files, upload sessions.

**Lab**
- tasks, alerts, inbox messages;
- dispatch days / lanes / stops;
- boreholes, layers, SPT and RQD readings, site photos;
- project stage events, project files, recommendations / frozen summaries;
- calculations and templates, final approvals;
- level receipts with visits, photos and letters;
- compaction requests and points;
- samples and sample tests;
- concrete pours, batches, age reports and photos;
- settings.

---

## 14. Must-keep behaviour, known gaps and owner decisions

**Must keep**
- **Barcode workflow:**
  - statuses 0–7 with these Arabic names, and new reports start at 1;
  - the transitions and permission flags above;
  - version archiving;
  - the QR keeps serving the last approved copy;
  - every existing token and the `v.php?n=` URL (or a redirect) must keep working.
- **Barcode stamp:** 45 pt, M level, bottom-right, every page, caption, clickable.
- **Lab stamp:** 60 pt, first page, bottom-left by default.
- **Security baseline** (§2.4, §3.4): login throttling, session limits, the audit log.
- **Calculation results** must match the formulas above: settlement test value 18.70 mm, rock 1.39 mm.
- **Arabic wording** of statuses, messages, notifications and letters.

**Known gaps and defects to fix** (with the owner's agreement)
1. **Lab permissions are client-side only.** The lab server is admin-only.
2. **Browser-only modules** are not shared between devices and are lost if the browser is cleared.
3. **Numbers are allocated in the browser.** Duplicates are possible, and the soil MG sequence and the core MG counter can collide.
4. **Sync:** whole-record last-writer-wins.
5. **Duplicate models:** two plot registers, two Arabic normalisers, and three unlinked project models (barcode, soil, core).
6. **USCS** is incomplete against ASTM D2487. The sieve tool has no weight-based calculation.
7. **Concrete:** no acceptance rule, and the report dates are planned, not actual.
8. **Compaction:** "issued with barcode" produces nothing, and its numbering can collide.
9. **Demo stubs shown as features:** AI message extraction and grouping, simulated GPS and geofence, the Troxler photo reader, WhatsApp texts that are never sent.
10. **Barcode quirks:**
    - a non-numeric role is accepted as 0;
    - an edit may notify before a later validation fails;
    - a new stamped copy replaces the old one without archiving it;
    - master-data lists aren't filtered by role;
    - the dashboard counters use legacy statuses.
11. **No verifier** for lab report and receipt-letter QR codes.
12. **The first admin sign-in on an empty server** uploads demo data as live data.
13. **`today` is fixed at page load,** so it goes stale after midnight.
14. **Two libraries load without SRI,** and the brand fonts are missing.

**Decisions only the owner can make**
- the technology: current PHP, or Laravel + MySQL on the same hosting;
- the roles and the permissions of each role;
- whether to unify customers, projects and plots;
- the legacy dashboard semantics;
- the receipt payment rule;
- public verification for lab codes.

**Privacy**
- The code contains **192 real customer records** (old projects: names, plots, plans) and real-looking seed data. They belong in the database as imported data, not in code or Git, and should be removed from the repository history.
- Deed images and client names go to the Claude API only through the admin-only, rate-limited features. The owner's ID is never returned or stored.
- No key, password or customer data may ever go into Git.

**Migration checklist**
1. Accounts: keep the bcrypt hashes, `pv`, flags, barcode fields and old ids.
2. All barcode data and PDFs, including every verification token and the import files.
3. Lab synced records and files.
4. **Export each admin browser's localStorage** for the browser-only modules before switching.
5. The audit log.
6. Old projects plus their edits.
7. Verify that every existing QR still resolves, that the counts match (about 7,000 reports, about 4,900 approved), and that the acceptance tests pass.

**Acceptance tests to re-implement**
- chunked-upload integrity: out of order, duplicate part, wrong hash, archiving;
- the approval chain and an uncached verification download;
- engineer restrictions: can't see others' reports, can't approve, delete or add customers; lab endpoints are refused;
- reject needs a reason, and the live version can't be deleted;
- request guards: 17 MB body → 413, cross-origin → 403, login throttle, logout clears the cookie, 121 bad codes → 429;
- sync record validation and journal replay;
- corrupt-file handling: lab index → error and the file kept, barcode index → rebuilt, users file → no re-setup;
- reset needs the password and moves the data aside;
- page checks: zero `onclick` attributes, no CSP violations, a 2.5 MB file round-trip.
