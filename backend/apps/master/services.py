"""Every change to the master data, with its rules (D-082..D-095).

Each change that happens is written to the audit log in the same transaction.
Permissions are the caller's job; what must hold for the data is checked here.
Field values are given as a mapping: a name outside the record's editable fields
is a programming error (`TypeError`).
"""

import re
import secrets
import string
from collections.abc import Callable, Iterable, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import ProtectedError, Q
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.decorators.debug import sensitive_variables
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.accounts.models import User
from apps.core import audit
from apps.core import secrets as vault
from apps.core.text import phone_key, plot_key, search_key, to_latin_digits

from .models import (
    DEFAULT_CITY,
    Customer,
    EngineeringOffice,
    Plot,
    PlotOwner,
    Project,
    Record,
    id_number_hash,
)

HttpLike = HttpRequest | Request | None

# No I or O: they are read as 1 and 0 (D-082).
_CODE_LETTERS = "".join(c for c in string.ascii_uppercase if c not in "IO")
_CODE_ATTEMPTS = 10
_ID_SEPARATORS = re.compile(r"[\s\-\u2010-\u2015\u2212]+")
_ID_DIGITS = re.compile(r"[0-9]{5,20}")

# What a caller may set; the old-system ids are for the importer.
_FIELDS: dict[type[models.Model], tuple[str, ...]] = {
    Customer: (
        "kind",
        "name",
        "mobile",
        "mobile2",
        "email",
        "usual_office",
        "notes",
        "legacy_barcode_id",
        "legacy_lab_code",
    ),
    EngineeringOffice: ("name", "cr", "contact", "phone", "email", "legacy_id"),
    Plot: (
        "city",
        "plan",
        "plot_number",
        "district",
        "id_type",
        "deed_number",
        "deed_date",
        "area_m2",
        "lat",
        "lng",
        "legacy_lab_id",
    ),
    Project: (
        "name",
        "customer",
        "office",
        "plot",
        "district",
        "land_number",
        "legacy_barcode_id",
        "legacy_lab_id",
    ),
}
_KINDS: dict[type[models.Model], str] = {
    Customer: "customer",
    EngineeringOffice: "office",
    Plot: "plot",
    Project: "project",
}
# Saudi Arabia, roughly.
_BOUNDS = {
    "lat": (Decimal("15"), Decimal("33.5")),
    "lng": (Decimal("34"), Decimal("56.5")),
}


class InUse(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "in_use"
    default_detail = _("Other records use this one. Archive it instead.")


# Customers ---------------------------------------------------------------------


@sensitive_variables("data", "values", "digits")
@transaction.atomic
def create_customer(
    actor: User, data: Mapping[str, Any], *, request: HttpLike = None
) -> Customer:
    values = dict(data)
    digits = _id_digits(values.pop("id_number", ""))
    customer = Customer(created_by=actor, updated_by=actor)
    _assign(customer, values)
    _clean(customer, _FIELDS[Customer])
    _require_active_links(customer, ["usual_office"])
    _require_free_id(digits)
    customer.set_id_number(digits)
    _insert_with_code(customer, digits)
    after = _snapshot(customer)
    after["code"] = customer.code
    if digits:
        after["id_number"] = customer.id_masked
    _record("created", actor, request, customer, after=after)
    return customer


@sensitive_variables("data", "values", "digits")
@transaction.atomic
def update_customer(
    actor: User,
    customer: Customer,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> Customer:
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    values = dict(data)
    digits: str | None = None
    if "id_number" in values:
        digits = _id_digits(values.pop("id_number"))
        if digits == customer.id_number:
            digits = None
    before, after = _apply(customer, values)
    _require_active_links(customer, after)
    fields = list(after)
    if digits is not None:
        _require_free_id(digits, exclude=customer.pk)
        before["id_number"] = customer.id_masked
        customer.set_id_number(digits)
        after["id_number"] = customer.id_masked
        fields += ["id_ciphertext", "id_hash"]
    if not fields:
        return customer
    try:
        _save(actor, customer, fields)
    except IntegrityError:
        if digits:
            _require_free_id(digits, exclude=customer.pk)
        raise
    _record("updated", actor, request, customer, before=before, after=after)
    return customer


@sensitive_variables("digits")
@transaction.atomic
def reveal_id_number(
    actor: User, customer: Customer, *, request: HttpLike = None
) -> str:
    """The full ID/CR number, on request; each time is audited (D-102)."""
    digits = customer.id_number
    audit.record(
        "master.customer.id_viewed", actor=actor, request=request, target=customer
    )
    return digits


@sensitive_variables("value", "digits")
@transaction.atomic
def find_customers_by_id(
    actor: User, value: str, *, request: HttpLike = None
) -> list[Customer]:
    """Whoever has exactly this ID/CR number; every search is audited (D-103)."""
    digits = _ID_SEPARATORS.sub("", to_latin_digits(value))
    found: list[Customer] = []
    if _ID_DIGITS.fullmatch(digits):
        matches = Customer.objects.select_related("usual_office")
        found = list(matches.filter(id_hash=id_number_hash(digits)))
    audit.record(
        "master.customer.id_searched",
        actor=actor,
        request=request,
        meta={"found": len(found)},
    )
    return found


def customer_duplicates(
    name: str, mobiles: Iterable[str], exclude: Customer | None = None
) -> list[Customer]:
    """Customers who may be the same person: a warning, never a block (D-085)."""
    match = Q()
    if name_key := search_key(name):
        match |= Q(name_key=name_key)
    if keys := {key for mobile in mobiles if (key := phone_key(mobile))}:
        match |= Q(mobile_key__in=keys) | Q(mobile2_key__in=keys)
    if not match:
        return []
    found = Customer.objects.filter(match)
    if exclude is not None:
        found = found.exclude(pk=exclude.pk)
    return list(found.order_by("pk"))


def rotate_customer_ids() -> int:
    """Re-encrypts and re-hashes every ID number. Part of `rotate_secrets`.

    The hash is keyed with `SECRET_KEY`, so this also repairs it after that changes.
    """
    customers = list(Customer.objects.select_for_update().exclude(id_ciphertext=""))
    for customer in customers:
        label = f"customer {customer.pk}"
        customer.id_ciphertext = vault.reencrypt(customer.id_ciphertext, label=label)
        customer.id_hash = id_number_hash(customer.id_number)
    # Not `save`: the value, and so `updated_at`, did not change.
    Customer.objects.bulk_update(customers, ["id_ciphertext", "id_hash"])
    return len(customers)


# Offices -----------------------------------------------------------------------


@transaction.atomic
def create_office(
    actor: User, data: Mapping[str, Any], *, request: HttpLike = None
) -> EngineeringOffice:
    office = EngineeringOffice(created_by=actor, updated_by=actor)
    _assign(office, data)
    _clean(office, _FIELDS[EngineeringOffice])
    office.save()
    _record("created", actor, request, office, after=_snapshot(office))
    return office


@transaction.atomic
def update_office(
    actor: User,
    office: EngineeringOffice,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> EngineeringOffice:
    office = EngineeringOffice.objects.select_for_update().get(pk=office.pk)
    before, after = _apply(office, data)
    if after:
        _save(actor, office, list(after))
        _record("updated", actor, request, office, before=before, after=after)
    return office


# Plots -------------------------------------------------------------------------


@transaction.atomic
def create_plot(
    actor: User, data: Mapping[str, Any], *, request: HttpLike = None
) -> Plot:
    plot = Plot(created_by=actor, updated_by=actor)
    _assign(plot, data)
    plot.city = plot.city or DEFAULT_CITY
    _require_key(plot)
    _clean(plot, _FIELDS[Plot])
    _require_inside_ksa(plot, _BOUNDS)
    _require_positive_area(plot)
    _require_free_key(plot)
    try:
        with transaction.atomic():
            plot.save()
    except IntegrityError:
        # Another request registered the plot after it was checked.
        _require_free_key(plot)
        raise
    _record("created", actor, request, plot, after=_snapshot(plot))
    return plot


@transaction.atomic
def update_plot(
    actor: User, plot: Plot, data: Mapping[str, Any], *, request: HttpLike = None
) -> Plot:
    """Any real change cancels the approval (D-092)."""
    plot = Plot.objects.select_for_update().get(pk=plot.pk)
    values = dict(data)
    if "city" in values:
        values["city"] = (values["city"] or "").strip() or DEFAULT_CITY
    before, after = _apply(plot, values, check=_require_key)
    if not after:
        return plot
    _require_inside_ksa(plot, after)
    if "area_m2" in after:
        _require_positive_area(plot)
    _require_free_key(plot)
    fields = list(after)
    if plot.approved_at is not None:
        before.update(_approval(plot))
        plot.approved_by = plot.approved_at = None
        after.update(_approval(plot))
        fields += ["approved_by", "approved_at"]
    try:
        _save(actor, plot, fields)
    except IntegrityError:
        _require_free_key(plot)
        raise
    _record("updated", actor, request, plot, before=before, after=after)
    return plot


@transaction.atomic
def approve_plot(actor: User, plot: Plot, *, request: HttpLike = None) -> Plot:
    """Approving an approved plot keeps the first approval."""
    plot = Plot.objects.select_for_update().get(pk=plot.pk)
    if plot.approved_at is not None:
        return plot
    before = _approval(plot)
    plot.approved_by = actor
    plot.approved_at = timezone.now()
    _save(actor, plot, ["approved_by", "approved_at"])
    audit.record(
        "master.plot.approved",
        actor=actor,
        request=request,
        target=plot,
        before=before,
        after=_approval(plot),
    )
    return plot


@transaction.atomic
def set_owner(
    actor: User,
    plot: Plot,
    name: str,
    customer: Customer | None = None,
    since: date | None = None,
    *,
    request: HttpLike = None,
) -> PlotOwner:
    """A new current owner; earlier ones stay as previous (D-087).

    A change of owner is an edit of the plot, so it cancels the approval (D-092).
    Naming the current owner again changes nothing.
    """
    plot = Plot.objects.select_for_update().get(pk=plot.pk)
    owner = PlotOwner(
        plot=plot,
        name=name.strip(),
        customer=customer,
        since=since,
        created_by=actor,
    )
    _clean(owner, ("name", "since"))
    current = plot.owners.filter(is_current=True).first()
    if (
        current is not None
        and current.name == owner.name
        and current.customer_id == owner.customer_id
        and since in (None, current.since)
    ):
        return current
    # A corrected name for the same customer is not a new link.
    if current is None or current.customer_id != owner.customer_id:
        _require_active_links(owner, ["customer"])
    before = _owner_snapshot(current)
    after = _owner_snapshot(owner)
    fields: list[str] = []
    if plot.approved_at is not None:
        before.update(_approval(plot))
        plot.approved_by = plot.approved_at = None
        after.update(_approval(plot))
        fields = ["approved_by", "approved_at"]
    plot.owners.filter(is_current=True).update(is_current=False)
    owner.save()
    _save(actor, plot, fields)
    audit.record(
        "master.plot.owner_changed",
        actor=actor,
        request=request,
        target=plot,
        before=before,
        after=after,
    )
    return owner


# Projects ----------------------------------------------------------------------


@transaction.atomic
def create_project(
    actor: User, data: Mapping[str, Any], *, request: HttpLike = None
) -> Project:
    values = dict(data)
    customer: Customer | None = values.get("customer")
    if customer is None:
        raise _field_error("customer", "required", _("This field is required."))
    # Only when the office is not mentioned: None means "no office" (D-084).
    # An archived usual office is not filled in (D-104).
    usual = customer.usual_office
    values.setdefault("office", None if usual and usual.is_archived else usual)
    project = Project(created_by=actor, updated_by=actor)
    _assign(project, values)
    _clean(project, _FIELDS[Project])
    _require_active_links(project, ["customer", "office", "plot"])
    project.save()
    _record("created", actor, request, project, after=_snapshot(project))
    return project


@transaction.atomic
def update_project(
    actor: User,
    project: Project,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> Project:
    project = Project.objects.select_for_update().get(pk=project.pk)
    if "customer" in data and data["customer"] is None:
        raise _field_error("customer", "required", _("This field is required."))
    before, after = _apply(project, data)
    _require_active_links(project, after)
    if after:
        _save(actor, project, list(after))
        _record("updated", actor, request, project, before=before, after=after)
    return project


# Archive and delete (D-089) ----------------------------------------------------


@transaction.atomic
def archive(actor: User, obj: Record, *, request: HttpLike = None) -> None:
    _set_archived(actor, obj, True, request)


@transaction.atomic
def restore(actor: User, obj: Record, *, request: HttpLike = None) -> None:
    _set_archived(actor, obj, False, request)


@transaction.atomic
def delete(actor: User, obj: Record, *, request: HttpLike = None) -> None:
    """Only a record nothing points to; anything linked can only be archived."""
    # The lock also holds back a concurrent link to this record.
    row = type(obj).objects.select_for_update().get(pk=obj.pk)
    # Recorded first: deleting clears the id. A refusal rolls it back.
    _record("deleted", actor, request, row, before=_snapshot(row))
    try:
        row.delete()
    except ProtectedError as error:
        raise InUse from error


def _set_archived(actor: User, obj: Record, value: bool, request: HttpLike) -> None:
    row = type(obj).objects.select_for_update().get(pk=obj.pk)
    if row.is_archived != value:
        row.is_archived = value
        _save(actor, row, ["is_archived"])
        _record("archived" if value else "restored", actor, request, row)
    obj.is_archived = value


# Helpers -----------------------------------------------------------------------


def _assign(obj: Record, data: Mapping[str, Any]) -> None:
    if unknown := set(data) - set(_FIELDS[type(obj)]):
        raise TypeError(f"Not editable: {', '.join(sorted(unknown))}")
    for name, value in data.items():
        field = obj._meta.get_field(name)
        if isinstance(field, (models.CharField, models.TextField)):
            value = (value or "").strip()
        setattr(obj, name, value)


def _clean(obj: models.Model, names: Iterable[str]) -> None:
    """The model's own field checks, raised as API field errors."""
    checked = set(names)
    # Relations are given as instances, which the database keeps honest.
    exclude = [
        field.name
        for field in obj._meta.fields
        if field.is_relation or field.name not in checked
    ]
    try:
        obj.clean_fields(exclude=exclude)
    except DjangoValidationError as error:
        raise ValidationError(
            {
                name: [
                    ErrorDetail(" ".join(item.messages), code=item.code or "invalid")
                    for item in items
                ]
                for name, items in error.error_dict.items()
            }
        ) from error


def _apply(
    obj: Record,
    data: Mapping[str, Any],
    *,
    check: Callable[[Any], None] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Sets the values and returns the changed fields, before and after.

    Only the given fields are checked, so that an old record with a bad value
    elsewhere can still be edited.
    """
    old = {name: _value(obj, name) for name in _FIELDS[type(obj)]}
    _assign(obj, data)
    if check is not None:
        check(obj)
    _clean(obj, data)
    changed = [name for name, value in old.items() if _value(obj, name) != value]
    return (
        {name: _plain(old[name]) for name in changed},
        {name: _plain(_value(obj, name)) for name in changed},
    )


def _value(obj: models.Model, name: str) -> Any:
    """The stored value: the id for a relation."""
    field = obj._meta.get_field(name)
    assert isinstance(field, models.Field)  # noqa: S101
    return getattr(obj, field.attname)


def _plain(value: Any) -> Any:
    """A value as the audit log's JSON keeps it."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _snapshot(obj: Record) -> dict[str, Any]:
    """The filled-in fields, for the audit log. An ID number only masked."""
    values = {name: _value(obj, name) for name in _FIELDS[type(obj)]}
    snapshot = {
        name: _plain(value) for name, value in values.items() if value not in (None, "")
    }
    if isinstance(obj, Customer):
        snapshot["code"] = obj.code
        if obj.id_ciphertext:
            snapshot["id_number"] = obj.id_masked
    return snapshot


def _save(actor: User, obj: Record, fields: list[str]) -> None:
    obj.updated_by = actor
    with transaction.atomic():
        obj.save(update_fields=[*fields, "updated_by", "updated_at"])


def _record(
    verb: str,
    actor: User,
    request: HttpLike,
    obj: Record,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    audit.record(
        f"master.{_KINDS[type(obj)]}.{verb}",
        actor=actor,
        request=request,
        target=obj,
        before=before,
        after=after,
    )


@sensitive_variables("value", "digits")
def _id_digits(value: str | None) -> str:
    """The ID/CR number as stored: Latin digits only; empty when not given."""
    if not (value or "").strip():
        return ""
    digits = _ID_SEPARATORS.sub("", to_latin_digits(value or ""))
    if not _ID_DIGITS.fullmatch(digits):
        message = _("Enter 5 to 20 digits.")
        raise _field_error("id_number", "invalid_id_number", message)
    return digits


@sensitive_variables("digits")
def _require_free_id(digits: str, *, exclude: int | None = None) -> None:
    if not digits:
        return
    taken = Customer.objects.filter(id_hash=id_number_hash(digits))
    if exclude is not None:
        taken = taken.exclude(pk=exclude)
    if taken.exists():
        message = _("Another customer has this ID number.")
        raise _field_error("id_number", "duplicate", message)


def _new_code() -> str:
    letters = "".join(secrets.choice(_CODE_LETTERS) for _index in range(5))
    return f"{letters}{secrets.choice(range(1000, 10000))}"


@sensitive_variables("digits")
def _insert_with_code(customer: Customer, digits: str) -> None:
    for _attempt in range(_CODE_ATTEMPTS):
        customer.code = _new_code()
        try:
            with transaction.atomic():
                customer.save(force_insert=True)
            return
        except IntegrityError:
            # Another request took the ID number after it was checked.
            _require_free_id(digits)
            if not Customer.objects.filter(code=customer.code).exists():
                raise
    raise RuntimeError("No free customer code was found.")


def _require_active_links(obj: models.Model, changed: Iterable[str]) -> None:
    """An archived record gets no new links (D-104). `changed`: the fields set."""
    errors = {}
    for name in changed:
        field = obj._meta.get_field(name)
        if not isinstance(field, models.ForeignKey):
            continue
        target = field.related_model
        assert isinstance(target, type) and issubclass(target, Record)  # noqa: S101
        pk = getattr(obj, field.attname)
        if pk is not None and target.objects.filter(pk=pk, is_archived=True).exists():
            message = _("This record is archived. Restore it to link it.")
            errors[name] = [ErrorDetail(str(message), code="archived")]
    if errors:
        raise ValidationError(errors)


def _require_positive_area(plot: Plot) -> None:
    if plot.area_m2 is not None and plot.area_m2 <= 0:
        message = _("The area must be greater than zero.")
        raise _field_error("area_m2", "invalid", message)


def _require_key(plot: Plot) -> None:
    if plot_key(plot.plan, plot.plot_number) is None:
        message = _("Enter a plan with its number, and a plot number.")
        raise _field_error("plot_number", "invalid_plot", message)


def _require_free_key(plot: Plot) -> None:
    key = plot_key(plot.plan, plot.plot_number)
    taken = Plot.objects.filter(city_key=search_key(plot.city), key=key)
    taken = taken.exclude(pk=plot.pk)
    if taken.exists():
        message = _("This plot is already registered in this city.")
        raise _field_error("plot_number", "unique", message)


def _require_inside_ksa(plot: Plot, names: Iterable[str]) -> None:
    errors = {}
    for name in _BOUNDS.keys() & set(names):
        value: Decimal | None = getattr(plot, name)
        low, high = _BOUNDS[name]
        if value is not None and not low <= value <= high:
            message = _("These coordinates are outside Saudi Arabia.")
            errors[name] = [ErrorDetail(str(message), code="outside_ksa")]
    if errors:
        raise ValidationError(errors)


def _approval(plot: Plot) -> dict[str, Any]:
    at = plot.approved_at
    return {
        "approved_by": plot.approved_by_id,
        "approved_at": at.isoformat() if at else None,
    }


def _owner_snapshot(owner: PlotOwner | None) -> dict[str, Any]:
    if owner is None:
        return {"owner": None, "customer": None, "since": None}
    return {
        "owner": owner.name,
        "customer": owner.customer_id,
        "since": _plain(owner.since),
    }


def _field_error(field: str, code: str, message: Any) -> ValidationError:
    return ValidationError({field: [ErrorDetail(str(message), code=code)]})
