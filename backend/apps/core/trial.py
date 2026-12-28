"""Trial records (D-126): a per-record flag, own numbers, and "delete all".

A module whose records can be made for practice gives its model `TrialMixin`
and calls `register` from its AppConfig.ready(). Trial records take numbers from
their own counters (`trial_number`), so the real sequences never move.

`delete_trial_records` removes every registered model's trial rows, plus the
tasks and alerts linked to them (spec §5.4: "removes all demo records and their
tasks"). There is no reset-all (D-126): backups cover that need.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.contrib.contenttypes.models import ContentType
from django.db import models, transaction
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.accounts.models import User

from . import audit, counters

# The word typed to confirm, as in the old system (spec §5.4).
CONFIRM_WORD = "حذف"

# Counter key -> how its numbers are written (spec §7, §5.4).
TRIAL_FORMATS: dict[str, Callable[[int], str]] = {
    "TEST": lambda n: f"TEST-{n:03d}",
    "RC9": lambda n: f"RC-{n}",
}


class TrialMixin(models.Model):
    """Adds `is_trial`. Register the model with `register`."""

    is_trial = models.BooleanField(_("trial record"), default=False, db_index=True)

    class Meta:
        abstract = True


@dataclass(frozen=True)
class _Entry:
    model: type[models.Model]
    label: str


_REGISTRY: dict[str, _Entry] = {}
# Called with (content type, ids) before trial rows are deleted: linked tasks
# and alerts go first. Registered by the lab app.
_LINK_CLEANERS: list[Callable[[ContentType, list[str]], int]] = []


def register(model: type[models.Model], label: str = "") -> None:
    """Adds a model with `is_trial` to "delete all trial records"."""
    if not any(field.name == "is_trial" for field in model._meta.get_fields()):
        raise ValueError(f"{model._meta.label} has no is_trial field")
    _REGISTRY[model._meta.label_lower] = _Entry(
        model, label or str(model._meta.verbose_name_plural)
    )


def register_link_cleaner(cleaner: Callable[[ContentType, list[str]], int]) -> None:
    if cleaner not in _LINK_CLEANERS:
        _LINK_CLEANERS.append(cleaner)


def registered() -> list[str]:
    return sorted(_REGISTRY)


def trial_number(key: str) -> str:
    """The next trial number, e.g. "TEST-001" or "RC-9001". Inside a transaction."""
    try:
        formatter = TRIAL_FORMATS[key]
    except KeyError:
        raise LookupError(f"Unknown trial counter: {key!r}") from None
    return formatter(counters.allocate(key))


def counts() -> dict[str, int]:
    """Trial rows per registered model that has any (the screen lists these)."""
    found = {
        name: entry.model._default_manager.filter(is_trial=True).count()
        for name, entry in sorted(_REGISTRY.items())
    }
    return {name: count for name, count in found.items() if count}


@transaction.atomic
def delete_trial_records(
    actor: User, confirm: str, *, request: HttpRequest | Request | None = None
) -> dict[str, int]:
    """Deletes every trial record and what is linked to it. Returns the counts."""
    if confirm.strip() != CONFIRM_WORD:
        message = _("Type the word حذف to confirm.")
        raise ValidationError(
            {"confirm": [ErrorDetail(str(message), code="confirm_word")]}
        )
    deleted: dict[str, int] = {}
    linked = 0
    for name, entry in sorted(_REGISTRY.items()):
        rows = entry.model._default_manager.filter(is_trial=True)
        ids = [str(pk) for pk in rows.values_list("pk", flat=True)]
        if not ids:
            continue
        content_type = ContentType.objects.get_for_model(entry.model)
        linked += sum(cleaner(content_type, ids) for cleaner in _LINK_CLEANERS)
        rows.delete()
        deleted[name] = len(ids)
    audit.record(
        "trial.deleted",
        actor=actor,
        request=request,
        meta={"deleted": deleted, "linked": linked},
    )
    return deleted
