"""P1-T01 acceptance tests: old PHP bcrypt hashes keep working (D-002, D-041).

The old system stored `password_hash()` output such as `$2y$10$...`. The importer
(P12) wraps it with `wrap_legacy_hash`. The first successful sign-in re-hashes the
password with the current default hasher, without counting as a password change.
"""

import bcrypt
import pytest
from django.contrib.auth.hashers import get_hasher, identify_hasher

from apps.accounts.hashers import LegacyPhpBcryptHasher, wrap_legacy_hash
from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def php_hash(raw: str) -> str:
    """What PHP's password_hash(PASSWORD_BCRYPT) produced (it cut at 72 bytes)."""
    digest = bcrypt.hashpw(raw.encode()[:72], bcrypt.gensalt(rounds=4)).decode()
    return digest.replace("$2b$", "$2y$", 1)


def legacy_user(raw: str) -> User:
    user = User.objects.create_user("legacy")
    user.password = wrap_legacy_hash(php_hash(raw))
    user.save(update_fields=["password"])
    return user


def test_wrapped_hash_is_identified_as_the_legacy_hasher() -> None:
    encoded = wrap_legacy_hash(php_hash("Old-Password-1"))
    assert encoded.startswith("bcrypt_php$$2y$")
    assert identify_hasher(encoded).algorithm == LegacyPhpBcryptHasher.algorithm


@pytest.mark.parametrize(
    "not_a_bcrypt_hash",
    ["", "secret", "md5$abc$def", "$2y$10$tooshort", "$1$abcdefgh$" + "x" * 49],
)
def test_wrap_rejects_anything_that_is_not_a_bcrypt_hash(
    not_a_bcrypt_hash: str,
) -> None:
    with pytest.raises(ValueError):
        wrap_legacy_hash(not_a_bcrypt_hash)


def test_correct_legacy_password_is_accepted_and_wrong_one_rejected() -> None:
    user = legacy_user("Old-Password-1")
    assert not user.check_password("old-password-1")
    assert user.check_password("Old-Password-1")


def test_first_sign_in_upgrades_the_hash_without_changing_password_version() -> None:
    user = legacy_user("Old-Password-1")
    version = user.password_version
    must_change = user.must_change_password

    assert user.check_password("Old-Password-1")

    user.refresh_from_db()
    assert identify_hasher(user.password).algorithm == get_hasher().algorithm
    assert user.check_password("Old-Password-1")
    assert user.password_version == version
    assert user.must_change_password == must_change


def test_failed_sign_in_does_not_touch_the_stored_hash() -> None:
    user = legacy_user("Old-Password-1")
    stored = user.password
    assert not user.check_password("wrong")
    user.refresh_from_db()
    assert user.password == stored


def test_passwords_longer_than_72_bytes_match_like_php_did() -> None:
    long_latin = "L" * 100
    assert legacy_user(long_latin).check_password(long_latin)


def test_arabic_passwords_are_compared_as_utf8_bytes() -> None:
    arabic = "كلمة-سر-" * 10  # multibyte and longer than 72 bytes
    assert legacy_user(arabic).check_password(arabic)


def test_legacy_hashes_with_2a_and_2b_prefixes_also_work() -> None:
    raw = "Old-Password-1"
    for prefix in ("$2a$", "$2b$"):
        user = User.objects.create_user(f"legacy{prefix[2]}")
        user.password = wrap_legacy_hash(php_hash(raw).replace("$2y$", prefix, 1))
        user.save(update_fields=["password"])
        assert user.check_password(raw)


def test_the_legacy_hasher_is_never_the_default() -> None:
    """New passwords must never be stored in the legacy format."""
    assert get_hasher().algorithm != LegacyPhpBcryptHasher.algorithm
    assert LegacyPhpBcryptHasher().must_update("bcrypt_php$" + php_hash("x"))
