"""The time used by session and throttle rules.

Call it as `clock.now()` through the module, so that tests can move time.
"""

import time


def now() -> float:
    """Seconds since the epoch."""
    return time.time()
