"""Login throttling (spec §3.4): four failure counters kept in the cache.

Reaching a counter's limit sets a lock that holds its unlock time. Attempts made
while locked are refused without being counted, so they never extend the lock.
"""

import hashlib
import math

from django.conf import settings
from django.core.cache import cache

from apps.accounts import clock
from apps.accounts.models import User, normalize_identifier


def check(identifier: str, ip: str, user: User | None) -> int | None:
    """Whole seconds to wait before another attempt, or None if it may proceed."""
    now = clock.now()
    locks = [_lock_key(key) for key in _keys(identifier, ip, user).values()]
    waits = [unlock_at - now for unlock_at in cache.get_many(locks).values()]
    longest = max(waits, default=0)
    return math.ceil(longest) if longest > 0 else None


def record_failure(identifier: str, ip: str, user: User | None) -> int | None:
    """Counts a failure. Returns the longest wait if it started a lock, else None."""
    started: list[int] = []
    for scope, key in _keys(identifier, ip, user).items():
        limit, wait = settings.MKCL_LOGIN_THROTTLES[scope]
        if _count(key, wait) >= limit:
            cache.set(_lock_key(key), clock.now() + wait, timeout=wait)
            # Counting starts again once the lock is over.
            cache.delete(key)
            started.append(wait)
    return max(started, default=None)


def record_success(identifier: str, ip: str, user: User) -> None:
    """Clears the username + IP counter only; the wider ones keep their history."""
    key = _keys(identifier, ip, user)["user_ip"]
    cache.delete_many([key, _lock_key(key)])


def _count(key: str, wait: int) -> int:
    cache.add(key, 0, timeout=wait)
    try:
        return cache.incr(key)
    except ValueError:  # expired between the two calls
        cache.add(key, 1, timeout=wait)
        return 1


def _keys(identifier: str, ip: str, user: User | None) -> dict[str, str]:
    """Cache key of each counter, by its name in `MKCL_LOGIN_THROTTLES`."""
    name = normalize_identifier(identifier)
    # The account counter follows the account, by username or e-mail alike.
    account = f"id:{user.pk}" if user else f"name:{name}"
    values = {
        "user_ip": f"{name}\x00{ip}",
        "account": account,
        "ip": ip,
        "global": "",
    }
    # Hashed: typed text must not end up in, or break, a cache key.
    return {
        scope: f"login:{scope}:{hashlib.sha256(value.encode()).hexdigest()}"
        for scope, value in values.items()
    }


def _lock_key(counter_key: str) -> str:
    return f"{counter_key}:lock"
