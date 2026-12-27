"""The message codes and the exact parameter names each one takes.

Modules add their kinds here; the frontend holds the ar/en text for each kind.
"""

KINDS: dict[str, frozenset[str]] = {
    "system.notice": frozenset({"text"}),
}
