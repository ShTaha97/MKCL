"""What Passenger loads on cPanel. See cpanel_wsgi.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cpanel_wsgi import application

__all__ = ["application"]
