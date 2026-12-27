"""Password hashes imported from the old PHP system (D-002, D-041)."""

import re

import bcrypt
from django.contrib.auth.hashers import BCryptPasswordHasher

# A modular-crypt bcrypt string, 60 characters long.
BCRYPT_HASH = re.compile(r"\$2[aby]\$\d\d\$[./A-Za-z0-9]{53}")
# bcrypt reads at most 72 bytes. PHP cut silently; the Python library raises.
BCRYPT_MAX_BYTES = 72


class LegacyPhpBcryptHasher(BCryptPasswordHasher):
    """Verifies PHP `password_hash()` output; never creates it.

    Encoded as `bcrypt_php$` + the raw PHP hash. It is never the default hasher, so
    Django re-hashes the password on the first successful sign-in. The inherited
    `decode` and `safe_summary` understand this layout.
    """

    algorithm = "bcrypt_php"

    def encode(self, password: str, salt: str | bytes) -> str:
        raise NotImplementedError("Legacy bcrypt hashes are never created.")

    def verify(self, password: str, encoded: str) -> bool:
        algorithm, stored = encoded.split("$", 1)
        if algorithm != self.algorithm:
            return False
        secret = password.encode()[:BCRYPT_MAX_BYTES]
        # `checkpw` knows the $2a$, $2b$ and PHP's $2y$ prefixes and compares in
        # constant time.
        return bcrypt.checkpw(secret, stored.encode("ascii"))

    def must_update(self, encoded: str) -> bool:
        return True

    def harden_runtime(self, password: str, encoded: str) -> None:
        """Nothing to even out: there is no newer work factor for these hashes."""


def wrap_legacy_hash(raw: str) -> str:
    """Turns a PHP bcrypt hash into the form stored in `User.password`."""
    if not BCRYPT_HASH.fullmatch(raw):
        # The value is not echoed: it may be a password or a hash.
        raise ValueError("Not a bcrypt password hash.")
    return f"{LegacyPhpBcryptHasher.algorithm}${raw}"
