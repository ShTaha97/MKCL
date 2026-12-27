from django.contrib.auth.password_validation import validate_password

from .models import User


def set_password(user: User, raw: str, *, temporary: bool = False) -> None:
    """Changes a saved user's password.

    Every deliberate change goes through here: it applies the password rules (D-040)
    and bumps `password_version`, which ends the user's other sessions. The model's
    own `set_password` does not, because Django also calls it to upgrade a hash.
    """
    validate_password(raw, user)
    user.set_password(raw)
    user.password_version += 1
    user.must_change_password = temporary
    user.save(update_fields=["password", "password_version", "must_change_password"])
