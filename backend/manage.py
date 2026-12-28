#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""

import os
import sys
from pathlib import Path


def main() -> None:
    # A cPanel install has .env.cpanel next to this file: cron and terminal then
    # need no extra variable. DJANGO_SETTINGS_MODULE still wins.
    profile = "cpanel" if Path(__file__).with_name(".env.cpanel").is_file() else "dev"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", f"config.settings.{profile}")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
