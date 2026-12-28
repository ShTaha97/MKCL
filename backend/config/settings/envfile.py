"""Loads `backend/.env.cpanel` (or `MKCL_ENV_FILE`) when imported.

cPanel's cron jobs and terminal do not get the variables typed into "Setup Python
App", so one file serves the web app, cron and commands alike. Variables already
set in the environment win.
"""

import os
from pathlib import Path

import environ

ENV_FILE = Path(
    os.environ.get("MKCL_ENV_FILE")
    or Path(__file__).resolve().parents[2] / ".env.cpanel"
)
if ENV_FILE.is_file():
    environ.Env.read_env(ENV_FILE)
