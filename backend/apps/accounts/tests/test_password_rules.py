"""P1-T01 acceptance tests: password rules (D-040).

8 to 200 characters, and no common, all-numeric or username-like passwords. The
API reports the Django error codes; the frontend shows Arabic/English text for
each code (P1-T09), so the codes are part of the contract.
"""

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from apps.accounts.models import User


def error_codes(password: str, user: User | None = None) -> set[str]:
    try:
        validate_password(password, user)
    except ValidationError as error:
        return {e.code for e in error.error_list if e.code}
    return set()


def test_a_good_password_passes() -> None:
    assert error_codes("Sand-Dune-Tower-7") == set()


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("Ab-3xyz", "password_too_short"),  # 7 characters
        ("A" + "b-3" * 67, "password_too_long"),  # 202 characters
        ("password123", "password_too_common"),
        ("8264019375", "password_entirely_numeric"),
    ],
)
def test_bad_passwords_are_reported_with_a_stable_code(
    password: str, code: str
) -> None:
    assert code in error_codes(password)


def test_exactly_8_and_exactly_200_characters_are_allowed() -> None:
    assert error_codes("Qx7-Lm2!") == set()
    assert error_codes(("Qx7-Lm2!" * 25)[:200]) == set()


def test_password_similar_to_the_username_is_rejected() -> None:
    user = User(username="mohammed.babli", email="m.babli@example.com")
    assert "password_too_similar" in error_codes("mohammed.babli1", user)
