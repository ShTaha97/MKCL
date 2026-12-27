"""Copies the catalogue and the default roles into the database (D-003, D-039)."""

import logging

from django.db import transaction
from django.db.models import Q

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
