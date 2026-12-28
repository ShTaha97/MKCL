"""Copies the catalogue and the default roles into the database (D-003, D-039)."""

import logging

from django.db import transaction
from django.db.models import Q

from apps.core import audit

# The modules, not their contents: both are read at call time.
from . import catalogue, seed
from .models import Permission, Role

logger = logging.getLogger(__name__)


@transaction.atomic
def sync_permissions() -> None:
    """Idempotent. Runs after every migrate, and as a management command."""
    for spec in catalogue.CATALOGUE:
        Permission.objects.update_or_create(
            code=spec.code,
            defaults={
                "module": spec.module,
                "label_en": spec.label_en,
                "label_ar": spec.label_ar,
                "is_active": True,
            },
        )
    codes = [spec.code for spec in catalogue.CATALOGUE]
    Permission.objects.exclude(code__in=codes).update(is_active=False)
    _move_renamed_codes()

    # An existing role belongs to the admins: it is never modified here.
    existing = set(Role.objects.values_list("key", flat=True))
    for role_spec in seed.SEEDED_ROLES:
        if role_spec.key in existing:
            continue
        clash = Q(name_en=role_spec.name_en) | Q(name_ar=role_spec.name_ar)
        if Role.objects.filter(clash).exists():
            # An admin's role already has this name: never fail `migrate` over it.
            logger.warning(
                "Default role %r not created: an existing role has its name.",
                role_spec.key,
            )
            continue
        role = Role.objects.create(
            key=role_spec.key,
            name_en=role_spec.name_en,
            name_ar=role_spec.name_ar,
            legacy_key=role_spec.legacy_key,
            is_seeded=True,
        )
        role.permissions.set(Permission.objects.filter(code__in=role_spec.permissions))


def _move_renamed_codes() -> None:
    """Gives roles holding a retired code its replacement (D-090).

    The one change the sync makes to existing roles. The old code is taken off, so
    a later sync finds nothing to do and an admin's removal of the new one stays.
    """
    holders = Role.objects.filter(permissions__code__in=catalogue.RENAMED).values("pk")
    for role in Role.objects.select_for_update().filter(pk__in=holders):
        before = sorted(role.permissions.values_list("code", flat=True))
        old = [code for code in before if code in catalogue.RENAMED]
        new = [catalogue.RENAMED[code] for code in old]
        role.permissions.add(*Permission.objects.filter(code__in=new))
        role.permissions.remove(*Permission.objects.filter(code__in=old))
        audit.record(
            "access.role.updated",
            target=role,
            before={"permissions": before},
            after={
                "permissions": sorted(role.permissions.values_list("code", flat=True))
            },
            meta={"reason": "catalogue_rename"},
        )
