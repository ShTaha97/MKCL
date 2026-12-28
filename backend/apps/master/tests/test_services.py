"""P2-T01: service behaviour beyond the spec tests."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from cryptography.fernet import Fernet
from django.core.management import call_command
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.core.secrets import SecretUnreadable
from apps.master import services
from apps.master.models import Customer, Plot, Project, id_number_hash

pytestmark = pytest.mark.django_db


@pytest.fixture
def actor() -> User:
    return User.objects.create_user("clerk")


def codes(error: ValidationError, field: str) -> list[str]:
    detail: Any = error.detail
    return [item.code for item in detail[field]]


def customer(actor: User, **data: Any) -> Customer:
    return services.create_customer(actor, {"name": "نورة", **data})


def plot(actor: User, **data: Any) -> Plot:
    return services.create_plot(actor, {"plan": "3412", "plot_number": "57", **data})


def events(action: str) -> int:
    return AuditEvent.objects.filter(action=action).count()


def test_arabic_digits_and_separators_in_an_id_number(actor: User) -> None:
    c = customer(actor, id_number="١٠٢٣-٤٥٦ ٧٨٩")
    assert c.id_number == "1023456789"
    assert c.id_masked == "••••••6789"
    assert c.id_hash == id_number_hash("1023456789")
    assert "1023456789" not in str(Customer.objects.filter(pk=c.pk).values().get())


def test_an_id_number_can_be_cleared_and_unchanged_is_not_an_edit(actor: User) -> None:
    c = customer(actor, id_number="1023456789")
    services.update_customer(actor, c, {"id_number": "1023 456 789", "name": "نورة"})
    assert events("master.customer.updated") == 0
    c = services.update_customer(actor, c, {"id_number": ""})
    assert (c.id_number, c.id_hash) == ("", "")
    customer(actor, name="سالم", id_number="1023456789")


def test_rotating_the_secrets_key_covers_id_numbers(actor: User, settings: Any) -> None:
    old, new = (Fernet.generate_key().decode() for _ in range(2))
    settings.MKCL_SECRETS_KEY = [old]
    c = customer(actor, id_number="1023456789")
    settings.MKCL_SECRETS_KEY = [new, old]
    # The hash follows `SECRET_KEY`, and rotating repairs it.
    settings.SECRET_KEY = Fernet.generate_key().decode()
    call_command("rotate_secrets")
    settings.MKCL_SECRETS_KEY = [new]
    c.refresh_from_db()
    assert c.id_number == "1023456789"
    assert c.id_hash == id_number_hash("1023456789")

    settings.MKCL_SECRETS_KEY = [old]
    with pytest.raises(SecretUnreadable):
        _ = c.id_number


@pytest.mark.parametrize(
    ("data", "field", "code"),
    [
        ({"name": "  "}, "name", "blank"),
        ({"kind": "robot"}, "kind", "invalid_choice"),
        ({"email": "nope"}, "email", "invalid"),
    ],
)
def test_field_values_are_checked(
    actor: User, data: dict[str, str], field: str, code: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        customer(actor, **data)
    assert codes(caught.value, field) == [code]
    assert not Customer.objects.exists()


def test_only_editable_fields_can_be_set(actor: User) -> None:
    c = customer(actor)
    with pytest.raises(TypeError):
        services.update_customer(actor, c, {"code": "AAAAA1000"})
    with pytest.raises(TypeError):
        services.create_plot(
            actor, {"plan": "3412", "plot_number": "1", "approved_by": actor}
        )


def test_office_edits_are_audited_only_when_something_changes(actor: User) -> None:
    office = services.create_office(actor, {"name": "مكتب"})
    services.update_office(actor, office, {"name": " مكتب "})
    assert events("master.office.updated") == 0
    office = services.update_office(actor, office, {"phone": "0501"})
    assert office.phone == "0501"
    assert events("master.office.updated") == 1


def test_plot_edits_keep_the_rules(actor: User) -> None:
    plot(actor)
    other = plot(actor, plot_number="58")
    for data, field, code in (
        ({"plot_number": "57"}, "plot_number", "unique"),
        ({"plan": "x"}, "plot_number", "invalid_plot"),
        ({"lng": Decimal("10")}, "lng", "outside_ksa"),
    ):
        with pytest.raises(ValidationError) as caught:
            services.update_plot(actor, other, data)
        assert codes(caught.value, field) == [code]
    other = services.update_plot(
        actor, other, {"plot_number": "59", "city": "", "deed_date": date(2026, 1, 2)}
    )
    other.refresh_from_db()
    assert other.key == "3412#59"
    event = AuditEvent.objects.get(action="master.plot.updated")
    assert event.after == {"plot_number": "59", "deed_date": "2026-01-02"}


def test_a_new_owner_cancels_the_approval(actor: User) -> None:
    p = plot(actor)
    first = services.set_owner(actor, p, "خالد")
    p = services.approve_plot(actor, p)
    services.approve_plot(actor, p)
    assert events("master.plot.approved") == 1

    assert services.set_owner(actor, p, " خالد ").pk == first.pk
    p.refresh_from_db()
    assert p.approved_at is not None

    services.set_owner(actor, p, "سالم", since=date(2026, 5, 1))
    p.refresh_from_db()
    assert p.approved_at is None
    assert events("master.plot.owner_changed") == 2


def test_project_edits(actor: User) -> None:
    office = services.create_office(actor, {"name": "مكتب"})
    nora = customer(actor, usual_office=office)
    project = services.create_project(
        actor, {"name": "فيلا", "customer": nora, "office": None}
    )
    assert project.office is None
    project = services.update_project(actor, project, {"office": office})
    event = AuditEvent.objects.get(action="master.project.updated")
    assert event.after == {"office": office.pk}

    with pytest.raises(ValidationError) as caught:
        services.update_project(actor, project, {"customer": None})
    assert codes(caught.value, "customer") == ["required"]
    with pytest.raises(ValidationError) as caught:
        services.create_project(actor, {"name": "x"})
    assert codes(caught.value, "customer") == ["required"]


def test_unlinked_records_of_every_kind_can_be_deleted(actor: User) -> None:
    office = services.create_office(actor, {"name": "مكتب"})
    p = plot(actor)
    services.set_owner(actor, p, "خالد")
    project = services.create_project(actor, {"name": "x", "customer": customer(actor)})
    for obj in (office, p, project):
        services.delete(actor, obj)
    assert not Plot.objects.exists()
    assert not Project.objects.exists()
    assert events("master.office.deleted") == 1
