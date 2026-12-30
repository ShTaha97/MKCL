"""The role top-up (D-142 #2, D-143 #8): add-only, built-in roles only.

`sync_permissions` creates a default role once and never changes it again
(D-039), so a database made before a code existed keeps roles without it. This
adds each seeded role's missing codes to the built-in role with the same key.
It never removes a code and never touches a role an admin made. Run it once
before go-live and after upgrades (`pnpm roles:topup`, `--dry-run` first).
"""

from django.db import transaction

from apps.accounts.models import User
from apps.core import audit

from . import seed
from .models import Permission, Role


@transaction.atomic
def roles_topup(
    *, dry_run: bool = False, actor: User | None = None
) -> dict[str, list[str]]:
    """Role key -> the codes added (or that would be, with `dry_run`)."""
    added: dict[str, list[str]] = {}
    for spec in seed.SEEDED_ROLES:
        role = (
            Role.objects.select_for_update()
            .filter(key=spec.key, is_seeded=True)
            .first()
        )
        if role is None:
            continue
        held = set(role.permissions.values_list("code", flat=True))
        missing = Permission.objects.filter(
            code__in=spec.permissions - held, is_active=True
        ).order_by("code")
        codes = [permission.code for permission in missing]
        if not codes:
            continue
        added[spec.key] = codes
        if dry_run:
            continue
        role.permissions.add(*missing)
        audit.record(
            "access.role.updated",
            actor=actor,
            target=role,
            before={"permissions": sorted(held)},
            after={"permissions": sorted(held | set(codes))},
            meta={"reason": "roles_topup"},
        )
    if added and not dry_run:
        audit.record("access.roles.topped_up", actor=actor, meta={"added": added})
    return added
