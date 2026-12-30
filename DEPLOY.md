# Deploying MKCL on cPanel

This guide is for whoever installs MKCL on the hosting account, person or AI agent. It assumes you have not worked on this project before. Follow it in order and do not skip the checks: each step says what you should see.

MKCL is the internal system of Majaz Al-Khalij Co. Ltd. (a geotechnical and materials-testing lab). It is a Django app that also serves its own web pages. On cPanel it runs through **Setup Python App** (Passenger), stores uploaded files in a private folder, and uses one cron job for background work. Nothing needs Docker, Node, Redis or a worker process on the server.

The plan has three parts, and you do them at different times:

1. **Trial install** on a temporary address, with no real data. The owner tries it.
2. **Switch-over**, only when the owner says so: the old system's data is imported and MKCL takes over `lab.majazalkhalig.com.sa`.
3. **Updates and backups**, afterwards.

## Rules for the deployer

These apply to everyone, and especially to an AI agent working on its own.

- **Never show a secret.** Do not print, paste or repeat the contents of `.env.cpanel`, the keys, the database password or the administrator password: not on screen, in chat, in email, in tickets or in Git. The commands below write secrets straight into files so that you never see them. If a command would print one, do not run it.
- **Customer data stays on the server.** Never download the old data folder, the database, backups or uploaded files to another computer, and never copy records into a chat or report. Counts and old ID numbers from the import reports are fine to share.
- **Do not change code on the server.** If something fails, stop and report the error message to the owner. Fixes come as a new release zip.
- **Never run test or development commands on the server**: `pytest`, `e2e_seed` (it is not in the zip), `flush`, or anything from `pnpm`.
- **Stop and ask the owner** at every point marked **STOP** below, and whenever something does not match what this guide says you should see.
- **Keep a short log** of what you did and when, in `~/mkcl-deploy-log.md` on the server, with no secrets in it. Give it to the owner at the end.

## What you need before you start

| What | From whom | Used in |
| --- | --- | --- |
| The release zip, named `mkcl-YYYYMMDD-<commit>.zip` | The owner (see [Making the release zip](#making-the-release-zip-owner-or-developer)) | Step 4 |
| A login to the cPanel account that hosts `majazalkhalig.com.sa`, and SSH or cPanel **Terminal** if the plan has it | The owner | Everything |
| The **trial address**. Suggested: `mkcl-trial.majazalkhalig.com.sa` | The owner confirms it | Steps 2, 5 |
| The first administrator's **username** and **display name** | The owner | Step 9 |
| The enquiry line under the public verification page (for example a phone number), or "none" | The owner | Step 5 (optional) |

In the commands below:
- Lines starting with `#` are comments.
- `~` is the account's home folder (usually `/home/USER`, where `USER` is the cPanel account name). Commands use `~`, `$HOME` and `$(whoami)`, so you rarely need to type the account name.
- Each step gives the **terminal** way first, then the **cPanel screens** way for when there is no terminal. Use one or the other for each step.

---

## Part 1: Trial install

### Step 1. Check the host

Three things must be true. If any is not, **STOP** and tell the owner: MKCL cannot run on this account as it is.

1. **Setup Python App** exists in cPanel (section "Software") and offers **Python 3.11 or newer** (3.11 to 3.14 are supported).
2. **PostgreSQL Databases** exists in cPanel, and the server is **PostgreSQL 14 or newer**.
   - Terminal: `psql --version` shows the client version. The server version is confirmed in step 6.
   - Screens: phpPgAdmin (cPanel → phpPgAdmin) shows the version on its first page.
3. **SSL** works for the domain: cPanel → **SSL/TLS Status** shows AutoSSL (or another valid certificate) for the domain and its subdomains.

Also note whether **Cron Jobs** exists in cPanel (section "Advanced"). The site works without it, but background work then waits until someone runs it by hand (step 11).

### Step 2. Create the trial address

cPanel → **Domains** (or **Subdomains** on older cPanel) → **Create A New Domain**:
- Domain: the trial address, for example `mkcl-trial.majazalkhalig.com.sa`.
- Untick "Share document root" if that option exists. Accept the document root cPanel proposes.

Then cPanel → **SSL/TLS Status** → tick the new address → **Run AutoSSL**. Wait until it shows a valid certificate. This can take a few minutes; if the domain's DNS is not managed in this cPanel, the owner must first add an `A` record for the trial address pointing to the server's IP.

Check: `https://<trial address>/` opens without a certificate warning (it may show an empty page or a cPanel default page for now).

### Step 3. Create the Python application

cPanel → **Setup Python App** → **Create Application**:

| Field | Value |
| --- | --- |
| Python version | the newest offered, at least 3.11 |
| Application root | `mkcl` |
| Application URL | the trial address, with nothing after the `/` |
| Application startup file | leave empty (if the form insists: `cpanel_wsgi.py`, never `passenger_wsgi.py`: cPanel's own generated file would then load itself for ever) |
| Application Entry point | leave empty (if the form insists: `application`) |
| Passenger log file | `/home/USER/mkcl-passenger.log` (use the real account name) |

Do **not** add environment variables in this form. Cron jobs and terminal commands would not see them, so all settings go in one file (step 5).

Press **Create**. At the top of the page cPanel then shows a command such as `source /home/USER/virtualenv/mkcl/3.11/bin/activate && cd /home/USER/mkcl`. Note the Python version in it.

Check: the folder `~/mkcl` exists and the application shows as started.

### Step 4. Put the code on the server

Upload the release zip to your home folder (`~`), with `scp`, SFTP or cPanel **File Manager** → Upload. Then:

**Terminal:**

```sh
cd ~/mkcl
unzip -o ~/mkcl-*.zip
ls manage.py passenger_wsgi.py requirements.txt frontend_dist/index.html RELEASE.txt
cat RELEASE.txt
```

**Screens:** File Manager → open `mkcl` → Upload the zip there → select it → **Extract** into `/home/USER/mkcl` → allow it to overwrite `passenger_wsgi.py`.

Check: all five files listed above exist, and `RELEASE.txt` shows the commit you were told to deploy.

Also open the trial address's **document root** (from step 2) in File Manager. Delete any `index.html` or `index.php` there, or it is shown instead of the app. Keep the `.htaccess` file: cPanel wrote it for the Python app.

### Step 5. Write the settings file

All settings live in one file, `~/mkcl/.env.cpanel`. Its permissions must be `600`, so that only the account can read it. The app refuses to start if a required value is missing, and the error message names the value.

**Terminal.** This writes the file with new random keys and a new database password, and prints none of them. Set `TRIAL` to the confirmed trial address first:

```sh
TRIAL=mkcl-trial.majazalkhalig.com.sa
mkdir -p ~/mkcl-files && chmod 700 ~/mkcl-files
cd ~/mkcl && test ! -e .env.cpanel && TRIAL="$TRIAL" python3 - <<'EOF'
import base64, os, pwd, secrets
user = pwd.getpwuid(os.getuid()).pw_name
home = os.path.expanduser("~")
text = f"""# MKCL settings (DEPLOY.md step 5). Never copy this file into chat, email, tickets or Git.
DJANGO_SECRET_KEY={secrets.token_urlsafe(50)}
DJANGO_ALLOWED_HOSTS={os.environ["TRIAL"]}
MKCL_SECRETS_KEY={base64.urlsafe_b64encode(os.urandom(32)).decode()}
POSTGRES_DB={user}_mkcl
POSTGRES_USER={user}_mkcl
POSTGRES_PASSWORD={secrets.token_urlsafe(24)}
MKCL_MEDIA_ROOT={home}/mkcl-files
"""
fd = os.open(".env.cpanel", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
os.write(fd, text.encode())
os.close(fd)
print("Written .env.cpanel (values not shown).")
EOF
ls -l ~/mkcl/.env.cpanel
```

If it prints nothing and no file appears, `.env.cpanel` already existed: **STOP** and ask the owner. Never overwrite an existing settings file, because its keys protect stored data.

**Screens.** File Manager → Settings → tick "Show Hidden Files". In `mkcl`, copy `.env.cpanel.example` to `.env.cpanel`, edit it and fill in the values from the table below. Then set its permissions to `600` (right-click → Change Permissions). For the two keys, on any computer with Python 3 run these and paste the results; they are not stored anywhere else:

```sh
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                          # DJANGO_SECRET_KEY
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())" # MKCL_SECRETS_KEY
```

Every setting:

| Setting | Required | Value |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | yes | A random 50+ character key. |
| `MKCL_SECRETS_KEY` | yes | A Fernet key (44 characters ending in `=`). It encrypts stored ID numbers and secrets. **If it is lost, that data cannot be read again.** |
| `DJANGO_ALLOWED_HOSTS` | yes | The address(es) the app answers, without `https://`, comma-separated. Trial: the trial address. After switch-over: `lab.majazalkhalig.com.sa`. |
| `POSTGRES_DB`, `POSTGRES_USER` | yes | The database and user names **exactly as cPanel shows them**, including the account prefix (for example `USER_mkcl`). Some cPanel versions shorten the prefix to 8 characters: check in step 6. |
| `POSTGRES_PASSWORD` | yes | The database user's password. It must not start with `$`. |
| `MKCL_MEDIA_ROOT` | yes | Full path of the private uploads folder, **outside** `public_html`: `/home/USER/mkcl-files`. Create the folder first (permissions `700`). |
| `POSTGRES_HOST`, `POSTGRES_PORT` | no | Defaults `localhost` and `5432`; change only if the host says so. |
| `MKCL_VERIFY_URL` | no | **Leave it out.** The default, `https://lab.majazalkhalig.com.sa/mkcl-lab/v.php?n=`, is the address printed inside every report's QR code, old and new. A printed code can never be changed, so never set this unless the owner tells you to. |
| `MKCL_VERIFY_CONTACT` | no | The enquiry line under the public verification page, from the owner. Leave it out for none. |
| `DJANGO_TRUST_X_FORWARDED_PROTO` | no | Set to `true` only if the site loops with "too many redirects" (a proxy in front of Apache). |
| `DJANGO_SECURE_SSL_REDIRECT` | no | Default `true`. Never set it to `false` on the real site. |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS`, `DJANGO_HSTS_PRELOAD` | no | Leave them out. They would force HTTPS on every subdomain of the company for a year. |
| `DJANGO_LOG_LEVEL` | no | Default `INFO`. |

**Tell the owner** that `~/mkcl/.env.cpanel` exists and that they must keep a copy of it somewhere safe (for example a password manager), downloaded through File Manager. Without its keys, backups cannot be fully restored. Do not send it to them yourself.

### Step 6. Create the database

**Terminal** (cPanel's `uapi` command; it reads the names and password from the settings file without showing the password):

```sh
cd ~/mkcl
DB=$(grep '^POSTGRES_DB=' .env.cpanel | cut -d= -f2-)
uapi Postgresql create_database name="$DB" | grep -E 'status|errors'
uapi Postgresql create_user name="$DB" password="$(grep '^POSTGRES_PASSWORD=' .env.cpanel | cut -d= -f2-)" | grep -E 'status|errors'
uapi Postgresql grant_all_privileges user="$DB" database="$DB" | grep -E 'status|errors'
```

Each command must show `status: 1`. If one shows an error about the name (for example a shortened prefix), fix `POSTGRES_DB` and `POSTGRES_USER` in `.env.cpanel` to the names cPanel accepts and run that command again. If `uapi` is not found, use the screens.

**Screens:** cPanel → **PostgreSQL Databases**:
1. Create a database `mkcl`; cPanel names it `USER_mkcl`.
2. Create a user `mkcl` with the password from `POSTGRES_PASSWORD` (or let cPanel generate one and put that in `.env.cpanel`).
3. Add the user to the database with **all privileges**.
4. Make sure `POSTGRES_DB` and `POSTGRES_USER` in `.env.cpanel` match the full names cPanel shows.

Check the server version (it must be 14 or newer):

```sh
cd ~/mkcl && set -a && . ./.env.cpanel && set +a
PGPASSWORD="$POSTGRES_PASSWORD" psql -h localhost -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc 'show server_version'
```

If it is older than 14, **STOP** and tell the owner.

### Step 7. Install the Python packages

**Terminal:**

```sh
source ~/virtualenv/mkcl/*/bin/activate && cd ~/mkcl
pip install -r requirements.txt
```

It ends with `Successfully installed …`. If pip is killed or runs out of memory, run it again: it continues.

**Screens:** Setup Python App → the `mkcl` application → **Configuration files** → add `requirements.txt` → **Run Pip Install** → choose `requirements.txt`.

### Step 8. Prepare the database and static files

One command does everything: tables, cache table, static files and a health check. It is safe to run again.

**Terminal** (in the activated environment from step 7):

```sh
cd ~/mkcl && python manage.py deploy
```

**Screens:** Setup Python App → **Execute python script** → `manage.py deploy` → **Run Script**.

Check: the last lines are `database: ok`, `storage: ok` and `Ready. Now restart the application.`

### Step 9. Create the first administrator

**Terminal.** This makes a random password, keeps it in a private file and never shows it. Set the two values from the owner first:

```sh
ADMIN_USER=the-username-from-the-owner
ADMIN_NAME="The display name from the owner"
cd ~/mkcl
(umask 077; python3 -c "import secrets; print(secrets.token_urlsafe(14))" > ~/mkcl-admin-password.txt)
MKCL_ADMIN_PASSWORD="$(cat ~/mkcl-admin-password.txt)" python manage.py create_admin --username "$ADMIN_USER" --display-name "$ADMIN_NAME" --no-input
```

Check: it reports that the administrator was created.

**Screens:**
1. Add a line to `.env.cpanel`: `MKCL_ADMIN_PASSWORD=` followed by a strong password. Save that password in `~/mkcl-admin-password.txt` (permissions `600`).
2. Execute python script: `manage.py create_admin --username <username> --display-name <one-word-name> --no-input`. The name can have only one word here; the administrator can change it in the app later.
3. **Remove the `MKCL_ADMIN_PASSWORD` line from `.env.cpanel` at once.**

**Tell the owner:** the password is in `~/mkcl-admin-password.txt`. They open it in File Manager, sign in, change the password at once (account menu → Change password), and then delete the file.

### Step 10. Restart

**Terminal:** `mkdir -p ~/mkcl/tmp && touch ~/mkcl/tmp/restart.txt`
**Screens:** Setup Python App → `mkcl` → **Restart**.

Restart after **every** change to the code, `.env.cpanel` or `frontend_dist`.

### Step 11. Cron job for background work

**Terminal** (adds one line, every minute; running it twice does not add a second line):

```sh
PY=$(ls -d ~/virtualenv/mkcl/*/bin/python | tail -1)
(crontab -l 2>/dev/null | grep -v 'manage.py run_jobs'; echo "* * * * * cd $HOME/mkcl && $PY manage.py run_jobs >> $HOME/mkcl-jobs.log 2>&1") | crontab -
crontab -l | grep run_jobs
```

**Screens:** cPanel → **Cron Jobs** → Common settings "Once Per Minute (`* * * * *`)" → command (use the Python path from step 3, with `activate` replaced by `python`):

```sh
cd /home/USER/mkcl && /home/USER/virtualenv/mkcl/3.11/bin/python manage.py run_jobs >> /home/USER/mkcl-jobs.log 2>&1
```

It prints nothing when there is nothing to do, and two runs never overlap. If the host allows only every 5 minutes, use that. **If there is no Cron Jobs at all:** tell the owner. The site works, but unfinished uploads are not cleaned up and queued work (such as bulk stamping) waits until someone runs `manage.py run_jobs` by hand.

### Step 12. Check the trial install

Run these from any computer (replace the address):

```sh
curl -s https://mkcl-trial.majazalkhalig.com.sa/api/v1/health/
curl -s -o /dev/null -w '%{http_code}\n' https://mkcl-trial.majazalkhalig.com.sa/
curl -s -o /dev/null -w '%{http_code}\n' "https://mkcl-trial.majazalkhalig.com.sa/mkcl-lab/v.php?n=check"
curl -s -o /dev/null -w '%{http_code}\n' http://mkcl-trial.majazalkhalig.com.sa/
```

You should see, in order:
1. `{"status":"ok","checks":{"database":"ok","storage":"ok"}}`
2. `200`
3. `404` (the old QR address answers; "check" is simply not a real code)
4. `301` (plain HTTP is sent to HTTPS)

Then in a browser: open the trial address, sign in as the administrator, open **Lab settings** (إعدادات المختبر), and upload any file where a screen offers it (for example a photo). If anything fails, see [Problems](#problems).

Check the logs are quiet: `tail -n 50 ~/mkcl-passenger.log ~/mkcl-jobs.log`.

### Step 13. Hand the trial to the owner

Tell the owner, with no secrets in the message:
- the trial address, and that it holds **no real data** and must not be given real data;
- where the administrator password file is (step 9), and that they must change the password and delete the file;
- that they must keep a safe copy of `~/mkcl/.env.cpanel` (step 5);
- that the cron job is on (or that the host has no cron);
- what you could not do, and any warnings you saw;
- your log, `~/mkcl-deploy-log.md`.

The owner (or their administrator) then fills in **Lab settings**: the lab manager's name and title (default «مدير المختبر»), the mobile numbers printed on letters, the region on letters (default «منطقة المدينة المنورة»), the stamp size and position, and the level-receipt rules. They also add users and give them roles. None of this is the deployer's job unless the owner asks.

**STOP here.** Part 2 starts only when the owner says so.

---

## Part 2: Switch-over to lab.majazalkhalig.com.sa

Today the old system runs on `lab.majazalkhalig.com.sa` from the folder `mkcl-lab` in that domain's document root. Its data is in a folder **outside** the web root, usually `~/mkcl_trial_data`: the folder that holds `users.json`, `audit.log` and `bc/`. QR codes already printed on reports open `https://lab.majazalkhalig.com.sa/mkcl-lab/v.php?n=…`, and MKCL answers that same address, so they keep working once MKCL serves the domain.

Before you start, get from the owner:
- the **go-ahead and a time window** (the old system is unavailable for the length of the switch-over, usually 1 to 3 hours with ~7,000 reports);
- **one printed report with its QR code** (or a photo of it), to test at the end.

### Step 14. Look before you change anything

```sh
DOCROOT=$(uapi DomainInfo single_domain_data domain=lab.majazalkhalig.com.sa | awk '/documentroot:/ {print $2}')
echo "$DOCROOT"; ls -la "$DOCROOT"
ls -la ~/mkcl_trial_data | head
```

(Screens: cPanel → Domains shows the document root; open it in File Manager.)

MKCL will answer **every** address on `lab.majazalkhalig.com.sa`, not only `/mkcl-lab/`. If the document root holds anything besides `mkcl-lab`, `.htaccess`, `cgi-bin` and `.well-known`, **STOP** and show the owner the list: those pages would stop working. If the data folder is not at `~/mkcl_trial_data`, or has no `users.json`, **STOP** and ask the owner where it is.

### Step 15. Back up the old system

```sh
mkdir -p ~/mkcl-backups && chmod 700 ~/mkcl-backups
STAMP=$(date +%Y%m%d-%H%M)
tar -czf ~/mkcl-backups/old-site-$STAMP.tar.gz -C "$DOCROOT" .
tar -czf ~/mkcl-backups/old-data-$STAMP.tar.gz -C ~ mkcl_trial_data
ls -lh ~/mkcl-backups
```

(Screens: File Manager → select the folder → **Compress** → Gzipped Tar, into `mkcl-backups`.) Both archives stay on the server.

### Step 16. Close the old system

At the start of the window, rename the old app folder so that nobody can add work while you copy its data:

```sh
mv "$DOCROOT/mkcl-lab" "$DOCROOT/mkcl-lab-old-$(date +%Y%m%d)"
```

From now on, printed QR codes do not open until step 20. Then copy the data folder; the importer reads the **copy** and never changes the original:

```sh
cp -a ~/mkcl_trial_data ~/old-data
```

### Step 17. Start from an empty database

The trial database holds test records that must not mix with real data. Lab settings, users and roles entered during the trial are lost too: the owner enters them again after the switch-over (D-150).

```sh
cd ~/mkcl && DB=$(grep '^POSTGRES_DB=' .env.cpanel | cut -d= -f2-)
uapi Postgresql delete_database name="$DB" | grep -E 'status|errors'
uapi Postgresql create_database name="$DB" | grep -E 'status|errors'
uapi Postgresql grant_all_privileges user="$DB" database="$DB" | grep -E 'status|errors'
rm -rf ~/mkcl-files && mkdir ~/mkcl-files && chmod 700 ~/mkcl-files
source ~/virtualenv/mkcl/*/bin/activate && python manage.py deploy
```

(Screens: PostgreSQL Databases → delete the database, create it again with the same name, add the same user with all privileges; empty `mkcl-files` in File Manager; Execute python script `manage.py deploy`.) Then create the administrator again (step 9).

Keep the same `.env.cpanel`, so the keys stay the same.

### Step 18. Import the old data

**Terminal** (recommended; the first run can take a long time):

```sh
cd ~/mkcl && source ~/virtualenv/mkcl/*/bin/activate
python manage.py import_legacy ~/old-data --dry-run --report ~/import-dry.md
python manage.py import_legacy ~/old-data --report ~/import.md
python manage.py check_legacy_import ~/old-data --report ~/import-check.json
```

- Read `~/import-dry.md` first. It lists counts per kind and warnings by code, with old IDs only. If it shows errors, **STOP** and send the owner the report.
- The check must end with `The import matches the old data.` (exit code 0). If not, **STOP** and send the owner both reports.
- Running the import again is safe: it updates what it imported and skips what has not changed.

**Without a terminal:** add a temporary cron line every 5 minutes. It stops itself after 4 minutes, and each run continues where the last one stopped:

```sh
cd /home/USER/mkcl && /home/USER/virtualenv/mkcl/3.11/bin/python manage.py import_legacy /home/USER/old-data --max-seconds 240 --report /home/USER/import.md >> /home/USER/import.log 2>&1
```

When `import.md` says `Complete: yes`, remove the line and run `check_legacy_import` the same way once.

### Step 19. Move MKCL to lab.majazalkhalig.com.sa

1. In `~/mkcl/.env.cpanel`, set `DJANGO_ALLOWED_HOSTS=lab.majazalkhalig.com.sa`.
2. Save a copy of the domain's `.htaccess`: `cp "$DOCROOT/.htaccess" ~/mkcl-backups/htaccess-before-mkcl` (skip if there is none).
3. Setup Python App → `mkcl` → edit → **Application URL**: choose `lab.majazalkhalig.com.sa` with nothing after the `/` → **Save**. If the form does not allow changing the domain: **Stop app** → delete the application (this removes the virtual environment, not the `mkcl` folder), then create it again as in step 3 with the same root `mkcl` and the new URL, and repeat step 7 (pip install).
4. Make sure the document root has no `index.html` or `index.php`.
5. Look at `$DOCROOT/.htaccess`. It should hold cPanel's Passenger block (lines starting with `PassengerAppRoot`, `PassengerBaseURI`, `PassengerPython` and similar). If it still holds old rewrite rules from the old site, **STOP** and show the owner, before removing anything.
6. Restart (step 10).

### Step 20. Check the live site

Repeat step 12 with `lab.majazalkhalig.com.sa`. Then:
- scan the owner's printed QR code with a phone: it must open the report's verification page on the new system;
- sign in and open a few imported reports;
- check `tail -n 50 ~/mkcl-passenger.log ~/mkcl-jobs.log`.

If the site does not work and you cannot fix it within the window, **roll back**: rename `mkcl-lab-old-…` back to `mkcl-lab`, restore the `.htaccess` copy, set the Python app back to the trial address, and tell the owner.

### Step 21. Finish

- Delete the trial address's domain in cPanel (Domains), and remove it from AutoSSL if listed.
- Delete `~/old-data` (the copy). Keep `~/mkcl_trial_data`, `mkcl-lab-old-…` and the backups until the owner says they may go.
- Set up the daily backup (step 24).
- Report to the owner as in step 13, adding the import counts and the check result.

---

## Part 3: Updates and backups

### Step 22. Install a new version

You receive a new zip. Back up first (step 24, run the script by hand), then:

```sh
cd ~ && rm -rf mkcl-new && mkdir mkcl-new && unzip -q ~/mkcl-YYYYMMDD-xxxxxxxxxx.zip -d mkcl-new
cp -p mkcl/.env.cpanel mkcl-new/
cp -rp mkcl/tmp mkcl-new/ 2>/dev/null; cp -rp mkcl/public mkcl-new/ 2>/dev/null
source ~/virtualenv/mkcl/*/bin/activate
cd ~/mkcl-new && pip install -r requirements.txt && python manage.py deploy
cd ~ && mv mkcl mkcl-old-$(date +%Y%m%d-%H%M) && mv mkcl-new mkcl
touch ~/mkcl/tmp/restart.txt
cd ~/mkcl && python manage.py roles_topup --dry-run
```

- `roles_topup --dry-run` lists the permissions this version adds to the built-in roles. If it lists any, ask the owner before running `python manage.py roles_topup` without `--dry-run`: it also gives back built-in rights that an administrator removed on purpose.
- Check as in step 12. Keep the last `mkcl-old-…` folder until the next update, then delete it.
- **Rollback:** swap the folders back (`mv mkcl mkcl-bad && mv mkcl-old-… mkcl`), restore the database from the backup taken before the update (`pg_restore --clean`, see step 24), and restart.

Without a terminal: in File Manager, extract the zip into a new folder `mkcl-new`, copy `.env.cpanel` into it, rename `mkcl` to `mkcl-old-<date>` and `mkcl-new` to `mkcl`, then Run Pip Install, Execute python script `manage.py deploy`, and Restart.

### Step 23. Never overwrite these

- `~/mkcl/.env.cpanel`: the keys. A new one cannot read data saved with the old one.
- `~/mkcl-files`: every uploaded file and report PDF.

### Step 24. Daily backups

This keeps 14 days of database dumps and uploaded files on the server, in `~/mkcl-backups`. The owner decides whether copies also go off the server; never move them yourself.

```sh
mkdir -p ~/mkcl-backups && chmod 700 ~/mkcl-backups
cat > ~/mkcl-backup.sh <<'EOF'
#!/bin/sh
# MKCL daily backup (DEPLOY.md step 24). Prints nothing on success.
set -e
cd "$HOME/mkcl"
set -a; . ./.env.cpanel; set +a
DAY=$(date +%F)
umask 077
PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -h "${POSTGRES_HOST:-localhost}" -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > "$HOME/mkcl-backups/db-$DAY.dump"
tar -czf "$HOME/mkcl-backups/files-$DAY.tar.gz" -C "$HOME" mkcl-files
find "$HOME/mkcl-backups" -name 'db-*.dump' -mtime +14 -delete
find "$HOME/mkcl-backups" -name 'files-*.tar.gz' -mtime +14 -delete
EOF
chmod 700 ~/mkcl-backup.sh && ~/mkcl-backup.sh && ls -lh ~/mkcl-backups
(crontab -l 2>/dev/null | grep -v mkcl-backup.sh; echo "30 2 * * * $HOME/mkcl-backup.sh >> $HOME/mkcl-backup.log 2>&1") | crontab -
```

To restore a database dump: `PGPASSWORD=… pg_restore -h localhost -U <user> -d <db> --clean --if-exists ~/mkcl-backups/db-<day>.dump`, then restart. A full restore needs all three: the dump, the `files-…` archive and the owner's copy of `.env.cpanel`.

---

## Problems

| What you see | What to check |
| --- | --- |
| "Incomplete response", "We're sorry, but something went wrong" or a 500 page | `~/mkcl-passenger.log`. Usually a missing or wrong value in `.env.cpanel`; the message names it. Restart after fixing. |
| `ImproperlyConfigured: MKCL_MEDIA_ROOT …` | The uploads folder must be a full path and outside `public_html` (step 5). |
| `database: error` from `manage.py deploy` | The names or password in `.env.cpanel` do not match cPanel (step 6), or PostgreSQL is older than 14. |
| "Too many redirects" | A proxy sits in front of Apache: set `DJANGO_TRUST_X_FORWARDED_PROTO=true`, restart. |
| "Bad Request (400)" | The address you opened is not in `DJANGO_ALLOWED_HOSTS`. |
| "Request refused" when signing in | Open the site with exactly the `https://` address in `DJANGO_ALLOWED_HOSTS`; then try the setting above. |
| "The frontend has not been uploaded yet" | `~/mkcl/frontend_dist/index.html` is missing: extract the zip again (step 4), restart. |
| An old page or a cPanel page instead of MKCL | An `index.html` or `index.php` in the domain's document root (step 4 or 19). |
| Uploads fail with 403, 406 or 413 | Ask the host about ModSecurity rules or the request size limit (uploads are sent in 4 MiB parts). |
| Many users locked out at the same time | Everyone reaches the app from one proxy address; ask the host to pass the real client IP. |
| pip fails building a package | The Python version is too new or too old for a package: recreate the app with Python 3.11 to 3.13. |

When you report a problem to the owner, include the step number, the command, and the error lines from the log, with any secret removed.

---

## Making the release zip (owner or developer)

On the development computer, in the project folder, with the Docker stack running and everything committed:

```sh
pnpm release
```

It refreshes `backend/requirements.txt`, builds the web pages, and writes `release/mkcl-YYYYMMDD-<commit>.zip`. The zip holds only the server code that Git tracks (without tests and development-only commands), `frontend_dist/`, `requirements.txt`, this guide and `RELEASE.txt`. It refuses to run with uncommitted changes, and never packs a `.env` file or keys. Give the deployer the zip and this guide. The `release/` folder is never committed.

## The other hosting setup (later)

The same code also runs with Docker (`docker-compose.yml`: PostgreSQL, Redis, S3 storage, Celery). That is the development setup and the future VPS setup, chosen with `DJANGO_SETTINGS_MODULE`. A production VPS setup is not finished yet (Phase 13 in [ROADMAP.md](ROADMAP.md)), so do not use it for the live site.
