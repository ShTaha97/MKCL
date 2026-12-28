# Installing MKCL One on cPanel

This is the active hosting setup (D-108). The Docker setup in `docker-compose.yml` is unchanged and is what a VPS would use.

| | cPanel | Docker / VPS |
| --- | --- | --- |
| Settings | `config.settings.cpanel` | `config.settings.dev` / `prod` |
| Background jobs | a cron job runs `manage.py run_jobs` | Celery worker + beat |
| Uploaded files | a private folder on disk | S3 |
| Cache and login limits | database | Redis |
| Web pages and static files | the app itself (WhiteNoise) | Vite in development; VPS web server still to be chosen |

Words used below:
- `USER`: your cPanel account name.
- `mkcl`: the application folder, `/home/USER/mkcl`.

## 1. Check three things first

1. **PostgreSQL must be version 14 or newer.** Django will not work with an older one, and many cPanel hosts still ship an old version. Ask the host, or look at the version in phpPgAdmin.
2. **Python 3.11 or newer** must be offered in "Setup Python App".
3. **HTTPS** must work on your domain (cPanel "SSL/TLS Status" → AutoSSL). The app redirects every visit to HTTPS.

## 2. Create the database

In cPanel open **PostgreSQL Databases**:
1. Create a database, for example `mkcl`. cPanel names it `USER_mkcl`.
2. Create a user, for example `mkcl`, with a long password.
3. Add the user to the database with all privileges.

Write down the two full names and the password.

## 3. Create the Python application

cPanel → **Setup Python App** → **Create Application**:

| Field | Value |
| --- | --- |
| Python version | the newest offered, at least 3.11 |
| Application root | `mkcl` (must **not** be inside `public_html`) |
| Application URL | your domain or subdomain |
| Application startup file | leave empty (if the form insists: `cpanel_wsgi.py`) |
| Application Entry point | leave empty (if the form insists: `application`) |
| Passenger log file | `/home/USER/mkcl-passenger.log` |

Do **not** add environment variables in this form: cron jobs and commands would not see them. Everything goes in one file (step 5).

Press **Create**. The top of the page then shows a command like `source /home/USER/virtualenv/mkcl/3.11/bin/activate && cd /home/USER/mkcl`. Keep it.

Do not type `passenger_wsgi.py` as the startup file: cPanel's generated file would then load itself for ever.

## 4. Upload the code

Upload the **contents** of the repository's `backend/` folder into `/home/USER/mkcl` (File Manager: upload a zip, then Extract). Do this after step 3, and let it overwrite the `passenger_wsgi.py` that cPanel created.

Leave out: `.venv`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.coverage`, and any `.env` file.

Also make sure `public_html` (or the folder of your subdomain) has no `index.html` or `index.php` of its own, or it is shown instead of the app. Keep the `.htaccess` file cPanel wrote there.

## 5. Settings file

1. In File Manager create the private folder for uploads, `/home/USER/mkcl-files`, **outside** `public_html`.
2. In `/home/USER/mkcl`, copy `.env.cpanel.example` to `.env.cpanel` and fill it in (File Manager → Settings → "Show hidden files"). Set its permissions to `600`.

**Before you approve any report**, check `MKCL_VERIFY_URL`: it is the address inside each report's QR code, and a printed code cannot be changed. The default is the old system's address. Set your own only if the public check page will live somewhere else.

Make the two keys on your own computer, with the Docker stack running:

```sh
docker compose exec backend python -c "import secrets; print(secrets.token_urlsafe(50))"
docker compose exec backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

The first is `DJANGO_SECRET_KEY`, the second `MKCL_SECRETS_KEY`. Use new ones, not your development keys, and keep a copy somewhere safe: stored ID numbers cannot be read without them.

## 6. Install the Python packages

In Setup Python App, under **Configuration files**, add `requirements.txt`, then press **Run Pip Install** and choose it. (With a terminal: run the `source …` command, then `pip install -r requirements.txt`.)

`requirements.txt` is generated. After changing dependencies, run `pnpm requirements` on your computer and upload the new file.

## 7. Build and upload the web pages

On your computer:

```sh
pnpm --dir frontend build
```

Upload the **contents** of `frontend/dist/` into `/home/USER/mkcl/frontend_dist/`, so that `frontend_dist/index.html` exists. The server does not need Node.

## 8. Prepare the database

One command does everything: tables, cache table, static files and a health check. It is safe to run again.

**With Terminal or SSH:**

```sh
source /home/USER/virtualenv/mkcl/3.11/bin/activate && cd /home/USER/mkcl
python manage.py deploy
```

**Without a terminal:** in Setup Python App, in **Execute python script**, enter `manage.py deploy` and press **Run Script**.

It ends with `database: ok`, `storage: ok` and `Ready`.

## 9. Create the first administrator

**With a terminal** (it asks for the password):

```sh
python manage.py create_admin --username admin --display-name "Admin"
```

**Without a terminal:**
1. Add a line to `.env.cpanel`: `MKCL_ADMIN_PASSWORD=` followed by a strong password.
2. Execute python script: `manage.py create_admin --username admin --display-name Admin --no-input` (one-word name here; you can change it later in the app).
3. **Delete that line from `.env.cpanel` at once.**

## 10. Restart and test

Setup Python App → **Restart**. Then open:
- `https://your-domain/api/v1/health/` should show `{"status":"ok", …}`.
- `https://your-domain/` should show the sign-in page. Sign in, and upload a file where a screen offers it.

Restart after **every** change to code, `.env.cpanel` or `frontend_dist`.

## 11. Cron job (background work)

cPanel → **Cron Jobs** → "Once Per Minute" (`* * * * *`), with this command (take the Python path from your `source …` command, replacing `activate` with `python`):

```sh
cd /home/USER/mkcl && /home/USER/virtualenv/mkcl/3.11/bin/python manage.py run_jobs >> /home/USER/mkcl-jobs.log 2>&1
```

It prints nothing when there is nothing to do. Two runs never overlap. If the host only allows every 5 minutes, that works too; background work just starts later.

**If there is no Cron Jobs:** the site works, but background work does not happen on its own:
- abandoned, unfinished uploads are not removed (disk use grows);
- work that later versions queue (for example bulk stamping and timed alerts) waits.

You can run it by hand now and then (Execute python script: `manage.py run_jobs`). Ask the host to enable cron before those features are needed.

## 12. Move the old system's data in (once, at switch-over)

The importer reads a **copy** of the old data folder (the one with `users.json`, `audit.log` and `bc/`). It never changes that folder. Customer data stays on the server: never download it to a PC or put it in Git.

1. Copy the old folder, for example to `/home/USER/old-data` (File Manager → Copy). Keep `bc/files/`, `bc/bin/` and `import/files/`: they hold the PDFs.
2. With Terminal (recommended; the first run of about 7,000 reports takes a while):

   ```sh
   cd /home/USER/mkcl
   python manage.py import_legacy /home/USER/old-data --dry-run --report /home/USER/import-dry.md
   python manage.py import_legacy /home/USER/old-data --report /home/USER/import.md
   python manage.py check_legacy_import /home/USER/old-data --report /home/USER/import-check.json
   ```

   Read the dry-run report first: counts per kind and warnings by code, with old ids only. The check must end with "The import matches the old data." (exit code 0).
3. **Without Terminal:** add a temporary cron line that runs every 5 minutes and stops itself after 4 minutes; each run continues where the last stopped:

   ```sh
   cd /home/USER/mkcl && /home/USER/virtualenv/mkcl/3.11/bin/python manage.py import_legacy /home/USER/old-data --max-seconds 240 --report /home/USER/import.md >> /home/USER/import.log 2>&1
   ```

   When `import.md` says "Complete: yes", remove the line and run the check the same way once.
4. Running it again is safe: it updates what it imported, skips what has not changed, and never overwrites anything that was worked on in the new system.
5. **The verification address.** Printed codes open `https://<old domain>/mkcl-lab/v.php?n=…`. The new app answers that address itself, so once the app serves that domain, rename the old `public_html/mkcl-lab` folder (Apache would otherwise keep serving the old PHP page). Open one printed code to confirm. The enquiry line under the page comes from `MKCL_VERIFY_CONTACT` in `.env.cpanel` (empty: no line).

## Updating to a new version

1. Upload the changed `backend/` files (never overwrite `.env.cpanel`), and `frontend_dist/` if the pages changed. Delete the old `frontend_dist/assets` first.
2. If `requirements.txt` changed, run pip install again.
3. Run `manage.py deploy`.
4. Restart.

## Backups

Back up all three together: the PostgreSQL database, `/home/USER/mkcl-files`, and `.env.cpanel` (keys).

## Problems

| What you see | What to check |
| --- | --- |
| "Incomplete response" or a 500 page | `/home/USER/mkcl-passenger.log`; usually a missing value in `.env.cpanel` (the message names it). |
| "Too many redirects" | A proxy sits in front of Apache: set `DJANGO_TRUST_X_FORWARDED_PROTO=true`. |
| "Request refused" when signing in | Open the site with exactly the `https://` address in `DJANGO_ALLOWED_HOSTS`; then try the setting above. |
| "The frontend has not been uploaded yet" | Step 7, then restart. |
| Uploads fail with 403, 406 or 413 | Ask the host about ModSecurity rules or the request size limit (parts are 4 MiB). |
| Many users locked out together | All visitors reach the app from one proxy address; ask the host to pass the real client IP. |
