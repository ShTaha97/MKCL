"""WSGI entry for cPanel "Setup Python App" (D-108).

Use this as the "Application startup file" if cPanel asks for one (entry point
`application`). Left empty, cPanel uses `passenger_wsgi.py`, which imports this.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.cpanel")

from config.wsgi import application

__all__ = ["application"]
