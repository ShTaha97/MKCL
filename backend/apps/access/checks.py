"""The server-side permission checks every API uses (D-003, D-048)."""

from django.contrib.auth.models import AnonymousUser
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User

from . import catalogue
from .models import Permission

_CACHE_ATTRIBUTE = "_mkcl_permission_codes"


def codes_for(user: User | AnonymousUser) -> frozenset[str]:
    """The active codes the user holds. Cached on the object, so per request."""
    if not isinstance(user, User) or not user.is_active:
        return frozenset()
    cached: frozenset[str] | None = getattr(user, _CACHE_ATTRIBUTE, None)
    if cached is None:
        permissions = Permission.objects.filter(is_active=True)
        if not user.is_superuser:
            permissions = permissions.filter(roles__users=user)
        cached = frozenset(permissions.values_list("code", flat=True))
        setattr(user, _CACHE_ATTRIBUTE, cached)
    return cached


def role_codes(user: User) -> frozenset[str]:
    """The active codes the user's roles give, whether or not the account is active.

    Uses `roles__permissions` when prefetched.
    """
    return frozenset(
        permission.code
        for role in user.roles.all()
        for permission in role.permissions.all()
        if permission.is_active
    )


def may_manage(actor: User, user: User) -> bool:
    """D-075: change an account only when holding every permission it has."""
    if actor.is_superuser:
        return True
    if user.is_superuser:
        return False
    return codes_for(actor).issuperset(role_codes(user))


def has_code(user: User | AnonymousUser, code: str) -> bool:
    _reject_unknown(code)
    return code in codes_for(user)


def requires(*codes: str) -> type[BasePermission]:
    """A DRF permission class: signed in and holding all of `codes`."""
    if not codes:
        raise ValueError("requires() needs at least one permission code.")
    _reject_unknown(*codes)

    class RequiresCodes(BasePermission):
        def has_permission(self, request: Request, view: APIView) -> bool:
            # For an anonymous user DRF turns False into `not_authenticated`.
            user = request.user
            return user.is_authenticated and codes_for(user).issuperset(codes)

    return RequiresCodes


def _reject_unknown(*codes: str) -> None:
    """A mistyped code must fail loudly, not deny silently."""
    unknown = set(codes) - catalogue.CODES
    if unknown:
        raise ValueError(f"Unknown permission codes: {', '.join(sorted(unknown))}")
