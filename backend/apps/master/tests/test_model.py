"""P2-T01: the unified master data model (D-012, D-082..D-095). Written first, by Opus.

App `apps.master`. Models: Customer, EngineeringOffice, Plot, PlotOwner, Project.
Business rules live in `apps.master.services`; every function takes the acting
user first and an optional `request`, and writes an audit event
(`master.<customer|office|plot|project>.<created|updated|archived|restored|deleted>`,
plus `master.plot.approved` and `master.plot.owner_changed`).

Customer (D-082, D-083, D-085, D-093, D-095)
- `code`: 5 letters A-Z without I and O, then 4 digits 1000-9999; random, unique,
  set on creation, never changes.
- `kind`: "individual" | "company" | "government" | "office" | "other".
- `name` (required), `mobile`, `mobile2`, `email`, `usual_office` (optional FK),
  `notes`, `is_archived`, `legacy_barcode_id`, `legacy_lab_code`, created/updated
  by and at. `name_key` = core.text.search_key(name); `mobile_key`/`mobile2_key` =
  core.text.phone_key(...), kept in sync on save.
- ID/CR: given as `id_number` in the data; Arabic digits become Latin and spaces and
  dashes are dropped; must then be 5-20 digits, else ValidationError on
  "id_number" with code "invalid_id_number". Stored encrypted (Fernet,
  settings.MKCL_SECRETS_KEY) in `id_ciphertext`, plus a keyed hash `id_hash` for
  exact matching. `customer.id_number` decrypts; `customer.id_masked` is
  "•" * (len - 4) + the last 4 digits ("" when none). The raw number is in no
  other column and never in the audit log (the audit shows the masked form).
- The same ID/CR as another customer -> ValidationError on "id_number", code
  "duplicate".
- `services.customer_duplicates(name, mobiles, exclude=None)` lists customers whose
  name_key equals the name's key or whose phone key (either mobile) equals one of
  the given mobiles' keys (D-085 warning; never blocks).

EngineeringOffice: `name` (required), `cr`, `contact`, `phone`, `email`,
`is_archived`, `legacy_id`, created/updated by and at.

Plot (D-086, D-087, D-092)
- `city` (default "المدينة المنورة"), `plan`, `plot_number`, `key` =
  core.text.plot_key(plan, plot_number) (required: no key -> ValidationError on
  "plot_number", code "invalid_plot"), `district`, `id_type` ("deed" |
  "investment" | "plan_site" | "coordinates"), `deed_number`, `deed_date`,
  `area_m2` (Decimal), `lat`, `lng` (Decimal, inside Saudi Arabia: lat 15-33.5,
  lng 34-56.5, else ValidationError on "lat"/"lng", code "outside_ksa"),
  `approved_by`, `approved_at`, `is_archived`, legacy ids.
- Unique by (city, key): a second one -> ValidationError on "plot_number", code
  "unique".
- `services.approve_plot` sets approved_by/at; `services.update_plot` with any real
  change clears the approval.
- Owners: `services.set_owner(actor, plot, name, customer=None, since=None)` adds the
  new current owner; earlier owners become previous. `plot.owners_in_order()` returns
  current first, then previous, newest first.

Project (D-084, D-088): `name` (required), `customer` (required), `office`
(optional; defaults to the customer's usual office when not given), `plot`
(optional), `district`, `is_archived`, legacy ids, created/updated by and at.

Archived records cannot be newly linked (D-104): a new project customer, office or
plot, a usual office, or a plot owner's customer that is archived -> ValidationError
on that field, code "archived"; existing links stay. Plot area, when given, must be
greater than 0 (D-105) -> ValidationError on "area_m2", code "invalid".

Deleting (D-089): `services.delete(actor, obj)` works only when nothing points to the
record (a customer used by a project, a plot owner or nothing else; an office used by
a project or as a customer's usual office; a plot used by a project); otherwise it
raises `services.InUse` (APIException, 409, code "in_use"). `services.archive` and
`services.restore` toggle is_archived.
"""

import re
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.master import services
from apps.master.models import Customer, EngineeringOffice, Plot, Project

pytestmark = pytest.mark.django_db

CODE = re.compile(r"^[A-HJ-NP-Z]{5}[1-9][0-9]{3}$")


@pytest.fixture
def actor() -> User:
    return User.objects.create_user("clerk")


def codes(error: ValidationError, field: str) -> list[str]:
    detail: Any = error.detail
    return [item.code for item in detail[field]]


def customer(actor: User, **data: Any) -> Customer:
    return services.create_customer(actor, {"name": "نورة السالم", **data})


# Customers ---------------------------------------------------------------------


def test_customer_gets_a_fixed_code(actor: User) -> None:
    first = customer(actor)
    second = customer(actor, name="سالم")
    assert CODE.match(first.code)
    assert first.code != second.code
    services.update_customer(actor, first, {"name": "نوره"})
    first.refresh_from_db()
    assert CODE.match(first.code)
    assert first.name == "نوره"


def test_customer_keys_follow_name_and_mobiles(actor: User) -> None:
    c = customer(actor, name="  أحمد  الغامدي ", mobile="+966 55 123 4567", mobile2="")
    assert c.name_key == "احمدالغامدي"
    assert c.mobile_key == "551234567"
    services.update_customer(actor, c, {"mobile2": "٠٥٠٠٠٠٠٠٠١"})
    c.refresh_from_db()
    assert c.mobile2_key == "500000001"


def test_id_number_is_encrypted_and_masked(actor: User) -> None:
    c = customer(actor, kind="individual", id_number="١٠٢٣-٤٥٦ ٧٨٩")
    assert c.id_number == "1023456789"
    assert c.id_masked == "••••••6789"
    row = Customer.objects.filter(pk=c.pk).values().get()
    flat = str(row)
    assert "1023456789" not in flat
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM master_customer WHERE id = %s", [c.pk])
        assert "1023456789" not in str(cursor.fetchone())
    for event in AuditEvent.objects.filter(action__startswith="master."):
        assert "1023456789" not in str([event.before, event.after, event.meta])


def test_customer_without_id(actor: User) -> None:
    c = customer(actor)
    assert c.id_number == ""
    assert c.id_masked == ""


def test_id_number_must_be_digits(actor: User) -> None:
    with pytest.raises(ValidationError) as caught:
        customer(actor, id_number="12AB")
    assert codes(caught.value, "id_number") == ["invalid_id_number"]


def test_same_id_number_is_refused(actor: User) -> None:
    customer(actor, id_number="1023456789")
    with pytest.raises(ValidationError) as caught:
        customer(actor, name="غيرها", id_number="1023 456 789")
    assert codes(caught.value, "id_number") == ["duplicate"]
    assert Customer.objects.count() == 1


def test_changing_to_another_customers_id_is_refused(actor: User) -> None:
    customer(actor, id_number="1023456789")
    other = customer(actor, name="سالم", id_number="2000000001")
    with pytest.raises(ValidationError) as caught:
        services.update_customer(actor, other, {"id_number": "1023456789"})
    assert codes(caught.value, "id_number") == ["duplicate"]
    other.refresh_from_db()
    assert other.id_number == "2000000001"


def test_duplicate_warning_by_name_or_mobile(actor: User) -> None:
    nora = customer(actor, mobile="0551234567")
    customer(actor, name="سالم", mobile2="0500000001")
    by_name = services.customer_duplicates("نوره  السالم", [])
    assert [c.pk for c in by_name] == [nora.pk]
    by_phone = services.customer_duplicates("x", ["966551234567"])
    assert [c.pk for c in by_phone] == [nora.pk]
    assert services.customer_duplicates("x", ["0500000001"])[0].name == "سالم"
    assert services.customer_duplicates("نورة السالم", [], exclude=nora) == []


def test_customer_changes_are_audited_without_the_raw_id(actor: User) -> None:
    c = customer(actor, id_number="1023456789")
    services.update_customer(actor, c, {"id_number": "1023456788", "mobile": "0551"})
    created = AuditEvent.objects.get(action="master.customer.created")
    assert created.actor_id == actor.pk
    assert created.target_id == str(c.pk)
    updated = AuditEvent.objects.get(action="master.customer.updated")
    assert updated.before is not None
    assert updated.after is not None
    assert updated.before["id_number"] == "••••••6789"
    assert updated.after["id_number"] == "••••••6788"
    assert "name" not in updated.after  # only what changed


# Offices -----------------------------------------------------------------------


def test_office_is_created_and_audited(actor: User) -> None:
    office = services.create_office(actor, {"name": "مكتب البناء", "cr": "4650000000"})
    assert EngineeringOffice.objects.get(pk=office.pk).cr == "4650000000"
    assert AuditEvent.objects.filter(action="master.office.created").exists()


# Plots -------------------------------------------------------------------------


def plot(actor: User, **data: Any) -> Plot:
    return services.create_plot(
        actor, {"plan": "مخطط ٣٤١٢/أ", "plot_number": "57", **data}
    )


def test_plot_key_and_default_city(actor: User) -> None:
    p = plot(actor, district="العزيزية", area_m2=Decimal("625.50"))
    assert p.key == "3412#57"
    assert p.city == "المدينة المنورة"


def test_plot_is_unique_per_city(actor: User) -> None:
    plot(actor)
    with pytest.raises(ValidationError) as caught:
        plot(actor, plan="3412")
    assert codes(caught.value, "plot_number") == ["unique"]
    other_city = plot(actor, city="ينبع")
    assert other_city.key == "3412#57"


def test_plot_needs_a_key(actor: User) -> None:
    with pytest.raises(ValidationError) as caught:
        services.create_plot(actor, {"plan": "بدون رقم", "plot_number": "57"})
    assert codes(caught.value, "plot_number") == ["invalid_plot"]


def test_plot_coordinates_must_be_in_saudi_arabia(actor: User) -> None:
    with pytest.raises(ValidationError) as caught:
        plot(actor, lat=Decimal("40.1"), lng=Decimal("39.6"))
    assert codes(caught.value, "lat") == ["outside_ksa"]
    ok = plot(actor, lat=Decimal("24.4672"), lng=Decimal("39.6111"))
    assert ok.lat == Decimal("24.4672")


def test_any_edit_cancels_the_approval(actor: User) -> None:
    p = plot(actor)
    services.approve_plot(actor, p)
    p.refresh_from_db()
    assert p.approved_by == actor
    assert p.approved_at is not None
    assert AuditEvent.objects.filter(action="master.plot.approved").exists()

    services.update_plot(actor, p, {"district": p.district})  # no real change
    p.refresh_from_db()
    assert p.approved_at is not None

    services.update_plot(actor, p, {"district": "قباء"})
    p.refresh_from_db()
    assert p.approved_at is None
    assert p.approved_by is None


def test_owner_chain(actor: User) -> None:
    p = plot(actor)
    nora = customer(actor)
    services.set_owner(actor, p, "خالد الحربي")
    services.set_owner(actor, p, "نورة السالم", customer=nora)
    owners = p.owners_in_order()
    assert [o.name for o in owners] == ["نورة السالم", "خالد الحربي"]
    assert [o.is_current for o in owners] == [True, False]
    assert owners[0].customer == nora
    assert AuditEvent.objects.filter(action="master.plot.owner_changed").count() == 2


# Projects ----------------------------------------------------------------------


def test_project_takes_the_customers_usual_office(actor: User) -> None:
    office = services.create_office(actor, {"name": "مكتب البناء"})
    nora = customer(actor, usual_office=office)
    project = services.create_project(
        actor, {"name": "فيلا العزيزية", "customer": nora}
    )
    assert project.office == office

    other = services.create_office(actor, {"name": "مكتب آخر"})
    chosen = services.create_project(
        actor, {"name": "عمارة", "customer": nora, "office": other}
    )
    assert chosen.office == other


def test_project_links_a_plot(actor: User) -> None:
    p = plot(actor)
    project = services.create_project(
        actor, {"name": "فيلا", "customer": customer(actor), "plot": p}
    )
    assert Project.objects.get(pk=project.pk).plot == p


# Delete and archive --------------------------------------------------------------


def test_unused_records_can_be_deleted(actor: User) -> None:
    c = customer(actor)
    services.delete(actor, c)
    assert not Customer.objects.filter(pk=c.pk).exists()
    assert AuditEvent.objects.filter(action="master.customer.deleted").exists()


@pytest.mark.parametrize("target", ["customer", "office", "plot"])
def test_linked_records_cannot_be_deleted(actor: User, target: str) -> None:
    office = services.create_office(actor, {"name": "مكتب"})
    c = customer(actor)
    p = plot(actor)
    services.create_project(
        actor, {"name": "x", "customer": c, "office": office, "plot": p}
    )
    obj = {"customer": c, "office": office, "plot": p}[target]
    with pytest.raises(services.InUse) as caught:
        services.delete(actor, obj)
    assert caught.value.status_code == 409
    assert caught.value.get_codes() == "in_use"
    assert type(obj).objects.filter(pk=obj.pk).exists()


def test_usual_office_and_plot_owner_count_as_use(actor: User) -> None:
    office = services.create_office(actor, {"name": "مكتب"})
    customer(actor, usual_office=office)
    with pytest.raises(services.InUse):
        services.delete(actor, office)
    owner = customer(actor, name="مالك")
    services.set_owner(actor, plot(actor), "مالك", customer=owner)
    with pytest.raises(services.InUse):
        services.delete(actor, owner)


def test_archive_and_restore(actor: User) -> None:
    c = customer(actor)
    services.archive(actor, c)
    c.refresh_from_db()
    assert c.is_archived
    services.restore(actor, c)
    c.refresh_from_db()
    assert not c.is_archived
    actions = set(
        AuditEvent.objects.filter(target_id=str(c.pk)).values_list("action", flat=True)
    )
    assert {"master.customer.archived", "master.customer.restored"} <= actions


def test_city_spelling_does_not_split_a_plot(actor: User) -> None:
    """D-096: cities match after Arabic normalisation; shown as typed."""
    first = plot(actor, city="المدينة المنورة")
    with pytest.raises(ValidationError) as caught:
        plot(actor, city=" المدينه  المنوره ")
    assert codes(caught.value, "plot_number") == ["unique"]
    assert first.city == "المدينة المنورة"


# D-104: archived records get no new links; D-105: area is positive -----------------


def test_archived_records_cannot_be_newly_linked(actor: User) -> None:
    office = services.create_office(actor, {"name": "مكتب"})
    nora = customer(actor)
    p = plot(actor)
    project = services.create_project(actor, {"name": "قائم", "customer": nora})
    for record in (office, nora, p):
        services.archive(actor, record)

    with pytest.raises(ValidationError) as caught:
        services.create_project(actor, {"name": "جديد", "customer": nora})
    assert codes(caught.value, "customer") == ["archived"]
    fresh = customer(actor, name="جديد")
    for field, value in (("office", office), ("plot", p)):
        with pytest.raises(ValidationError) as caught:
            services.create_project(
                actor, {"name": "x", "customer": fresh, field: value}
            )
        assert codes(caught.value, field) == ["archived"]
    with pytest.raises(ValidationError) as caught:
        services.update_customer(actor, fresh, {"usual_office": office})
    assert codes(caught.value, "usual_office") == ["archived"]
    with pytest.raises(ValidationError) as caught:
        services.set_owner(actor, plot(actor, plot_number="58"), "نورة", customer=nora)
    assert codes(caught.value, "customer") == ["archived"]

    # An existing link is left alone, and other edits still work.
    services.update_project(actor, project, {"name": "قائم ومعدل"})
    project.refresh_from_db()
    assert project.customer == nora


@pytest.mark.parametrize("area", [Decimal("0"), Decimal("-5")])
def test_area_must_be_positive(actor: User, area: Decimal) -> None:
    with pytest.raises(ValidationError) as caught:
        plot(actor, area_m2=area)
    assert codes(caught.value, "area_m2") == ["invalid"]
