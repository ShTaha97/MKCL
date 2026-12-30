"""P2-T02: the master-data API (D-091, D-097, D-100..D-102). Written first, by Opus.

Under /api/v1/master/. Lists are paged ({count, next, previous, results}) and
exclude archived records unless ?archived=true (then only archived ones).
Reading anything needs barcode.access or lab.access (D-091), else 403
"permission_denied". Rules and audit come from apps.master.services; errors use the
usual envelope (400 fields with codes, 409 "in_use").

customers/
  GET   ?q= (D-101/D-103: name key partial, code partial, mobiles when the query
        looks like a phone; never ID numbers), ?kind=
  POST  master.customer.create -> 201 Customer
  GET   duplicates/?name=&mobile=&mobile2=&exclude=<id> -> [{id, code, name,
        mobile, is_archived}] (D-085 warning list; archived ones included, D-104)
  POST  find-by-id/ {"id_number"} -> [Customer] (exact; D-103): needs
        master.customer.view_ids, audited master.customer.id_searched
  GET/PATCH/DELETE <id>/   PATCH, DELETE need master.customer.edit
  POST  <id>/archive/, <id>/restore/   master.customer.edit -> 200 Customer
  GET   <id>/id-number/    master.customer.view_ids -> {"id_number"}; audited
        master.customer.id_viewed (D-102)
  Customer = {id, code, name, kind, id_masked, mobile, mobile2, email,
  usual_office: {id, name} | null, notes, is_archived, created_at, updated_at}.
  The full ID is accepted on write as "id_number" but never returned here.
offices/   GET ?q= (name, partial, normalised); writes, archive, restore and DELETE
  need master.office.manage. Office = {id, name, cr, contact, phone, email,
  is_archived}.
plots/     GET ?q= (key, plan, plot number, district, owner names), ?approved=
  true|false; writes, owners, archive, restore and DELETE need master.plot.edit;
  POST <id>/approve/ needs master.plot.approve. POST <id>/owners/ {name,
  customer?, since?} -> 200 Plot.
  Plot = {id, city, plan, plot_number, key, district, id_type, deed_number,
  deed_date, area_m2 (string), lat, lng (strings or null), approved_by:
  {id, display_name} | null, approved_at, owners: [{name, customer: {id, code,
  name} | null, since, is_current}] (current first), is_archived}.
projects/  GET ?q= (project name, customer name or code), ?customer=, ?office=,
  ?plot=; POST and PATCH for anyone who may read; archive, restore and DELETE
  need master.project.delete. On POST, leaving "office" out uses the customer's
  usual office; "office": null means none.
  Project = {id, name, customer: {id, code, name}, office: {id, name} | null,
  plot: {id, city, key} | null, district, is_archived, created_at}.
"""

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.access.models import RoleAssignment
from apps.access.tests.conftest import client_for, make_role
from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.master import services
from apps.master.models import Customer, EngineeringOffice, Project

pytestmark = pytest.mark.django_db

BASE = "/api/v1/master/"
CUSTOMER_KEYS = {
    "id",
    "code",
    "name",
    "kind",
    "id_masked",
    "mobile",
    "mobile2",
    "email",
    "usual_office",
    "notes",
    "is_archived",
    "created_at",
    "updated_at",
}


def person(username: str, *codes: str) -> User:
    user = User.objects.create_user(username)
    RoleAssignment.objects.create(user=user, role=make_role(f"r-{username}", *codes))
    return user


def api(*codes: str) -> APIClient:
    return client_for(person(f"user{User.objects.count() + 1}", *codes))


@pytest.fixture
def clerk() -> User:
    return User.objects.create_user("seed")


@pytest.fixture
def nora(clerk: User) -> Customer:
    return services.create_customer(
        clerk,
        {"name": "نورة السالم", "mobile": "0551234567", "id_number": "1023456789"},
    )


def results(response: Any) -> list[dict[str, Any]]:
    assert response.status_code == 200, response.content
    body = response.json()
    assert set(body) == {"count", "next", "previous", "results"}
    rows: list[dict[str, Any]] = body["results"]
    return rows


def field_codes(response: Any, field: str) -> list[str]:
    assert response.status_code == 400, response.content
    return [e["code"] for e in response.json()["fields"][field]]


# Access ---------------------------------------------------------------------------


def test_signed_out_and_outsiders_are_refused(nora: Customer) -> None:
    assert APIClient().get(f"{BASE}customers/").status_code == 403
    outsider = api("admin.audit.view")
    response = outsider.get(f"{BASE}customers/")
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


@pytest.mark.parametrize("section", ["barcode.access", "lab.access"])
def test_either_section_may_read(section: str, nora: Customer) -> None:
    for kind in ["customers", "offices", "plots", "projects"]:
        assert api(section).get(f"{BASE}{kind}/").status_code == 200, kind


# Customers ------------------------------------------------------------------------


def test_customer_shape_never_carries_the_full_id(nora: Customer) -> None:
    client = api("barcode.access", "master.customer.view_ids")
    row = results(client.get(f"{BASE}customers/"))[0]
    assert set(row) == CUSTOMER_KEYS
    assert row["id_masked"] == "••••••6789"
    detail = client.get(f"{BASE}customers/{nora.pk}/")
    assert set(detail.json()) == CUSTOMER_KEYS
    assert "1023456789" not in detail.content.decode()


def test_search_by_name_code_and_phone(clerk: User, nora: Customer) -> None:
    services.create_customer(clerk, {"name": "سالم", "mobile": "0500000001"})
    client = api("barcode.access")
    for q in ["نوره", "السالم", nora.code[:3].lower(), "0551234", "966551234567"]:
        names = [r["name"] for r in results(client.get(f"{BASE}customers/", {"q": q}))]
        assert names == ["نورة السالم"], q


def test_find_by_id_is_a_post_and_audited(nora: Customer) -> None:
    """D-103: never in the address; needs view_ids; every search audited."""
    allowed = person("finder", "barcode.access", "master.customer.view_ids")
    client = client_for(allowed)
    assert results(client.get(f"{BASE}customers/", {"q": "1023456789"})) == []

    url = f"{BASE}customers/find-by-id/"
    hits = client.post(url, {"id_number": "١٠٢٣٤٥٦٧٨٩"}, format="json")
    assert hits.status_code == 200, hits.content
    assert [r["id"] for r in hits.json()] == [nora.pk]
    assert set(hits.json()[0]) == CUSTOMER_KEYS
    assert client.post(url, {"id_number": "102345"}, format="json").json() == []

    events = AuditEvent.objects.filter(action="master.customer.id_searched")
    assert events.count() == 2
    assert all(e.actor_id == allowed.pk for e in events)
    for event in events:
        assert "1023456789" not in str([event.before, event.after, event.meta])

    plain = api("barcode.access")
    assert (
        plain.post(url, {"id_number": "1023456789"}, format="json").status_code == 403
    )


def test_create_customer_needs_the_permission() -> None:
    data = {"name": "سالم", "kind": "company", "id_number": "7001234567"}
    assert api("barcode.access").post(f"{BASE}customers/", data).status_code == 403
    response = api("barcode.access", "master.customer.create").post(
        f"{BASE}customers/", data, format="json"
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert set(body) == CUSTOMER_KEYS
    assert body["id_masked"] == "••••••4567"
    assert Customer.objects.get(pk=body["id"]).id_number == "7001234567"


def test_create_customer_errors(nora: Customer) -> None:
    client = api("barcode.access", "master.customer.create")
    dup = client.post(
        f"{BASE}customers/", {"name": "x", "id_number": "1023456789"}, format="json"
    )
    assert field_codes(dup, "id_number") == ["duplicate"]
    bad = client.post(f"{BASE}customers/", {"name": "x", "id_number": "12AB"})
    assert field_codes(bad, "id_number") == ["invalid_id_number"]
    assert field_codes(client.post(f"{BASE}customers/", {}), "name") == ["required"]


def test_duplicates_warning(nora: Customer) -> None:
    client = api("lab.access")
    rows = client.get(f"{BASE}customers/duplicates/", {"name": "نوره السالم"}).json()
    assert rows == [
        {
            "id": nora.pk,
            "code": nora.code,
            "name": nora.name,
            "mobile": nora.mobile,
            "is_archived": False,
        }
    ]
    by_phone = client.get(f"{BASE}customers/duplicates/", {"mobile": "966551234567"})
    assert [r["id"] for r in by_phone.json()] == [nora.pk]
    none = client.get(
        f"{BASE}customers/duplicates/", {"name": "نورة السالم", "exclude": str(nora.pk)}
    )
    assert none.json() == []


def test_edit_archive_delete_need_edit(nora: Customer) -> None:
    viewer = api("barcode.access", "master.customer.create")
    url = f"{BASE}customers/{nora.pk}/"
    assert viewer.patch(url, {"name": "x"}).status_code == 403
    assert viewer.post(f"{url}archive/").status_code == 403
    assert viewer.delete(url).status_code == 403

    editor = api("barcode.access", "master.customer.edit")
    response = editor.patch(url, {"mobile2": "0500000002"}, format="json")
    assert response.status_code == 200
    assert response.json()["mobile2"] == "0500000002"
    assert editor.post(f"{url}archive/").json()["is_archived"] is True
    assert results(editor.get(f"{BASE}customers/")) == []
    archived = results(editor.get(f"{BASE}customers/", {"archived": "true"}))
    assert [r["id"] for r in archived] == [nora.pk]
    assert editor.post(f"{url}restore/").json()["is_archived"] is False
    assert editor.delete(url).status_code == 204
    assert not Customer.objects.filter(pk=nora.pk).exists()


def test_delete_in_use_is_409(clerk: User, nora: Customer) -> None:
    services.create_project(clerk, {"name": "فيلا", "customer": nora})
    response = api("barcode.access", "master.customer.edit").delete(
        f"{BASE}customers/{nora.pk}/"
    )
    assert response.status_code == 409
    assert response.json()["code"] == "in_use"


def test_full_id_on_request_is_audited(nora: Customer) -> None:
    url = f"{BASE}customers/{nora.pk}/id-number/"
    assert api("barcode.access").get(url).status_code == 403
    viewer = person("viewer", "barcode.access", "master.customer.view_ids")
    response = client_for(viewer).get(url)
    assert response.status_code == 200
    assert response.json() == {"id_number": "1023456789"}
    assert "no-store" in response["Cache-Control"]
    event = AuditEvent.objects.get(action="master.customer.id_viewed")
    assert event.actor_id == viewer.pk
    assert event.target_id == str(nora.pk)
    assert "1023456789" not in str([event.before, event.after, event.meta])


# Offices --------------------------------------------------------------------------


def test_offices(clerk: User) -> None:
    services.create_office(clerk, {"name": "مكتب البناء الحديث"})
    reader = api("barcode.access")
    rows = results(reader.get(f"{BASE}offices/", {"q": "البناء"}))
    assert set(rows[0]) == {
        "id",
        "name",
        "cr",
        "contact",
        "phone",
        "email",
        "is_archived",
    }
    assert reader.post(f"{BASE}offices/", {"name": "x"}).status_code == 403
    manager = api("barcode.access", "master.office.manage")
    created = manager.post(f"{BASE}offices/", {"name": "مكتب جديد"}, format="json")
    assert created.status_code == 201
    office = EngineeringOffice.objects.get(pk=created.json()["id"])
    assert manager.delete(f"{BASE}offices/{office.pk}/").status_code == 204


# Plots ----------------------------------------------------------------------------


def test_plots_register_approve_and_owners(nora: Customer) -> None:
    editor = api("lab.access", "master.plot.edit")
    created = editor.post(
        f"{BASE}plots/",
        {
            "plan": "3412",
            "plot_number": "57",
            "district": "العزيزية",
            "area_m2": "625.5",
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    plot = created.json()
    assert plot["key"] == "3412#57"
    assert plot["area_m2"] == "625.50"
    assert plot["approved_by"] is None
    url = f"{BASE}plots/{plot['id']}/"

    owners = editor.post(
        f"{url}owners/", {"name": "نورة السالم", "customer": nora.pk}, format="json"
    )
    assert owners.status_code == 200
    assert owners.json()["owners"][0]["customer"]["code"] == nora.code
    assert owners.json()["owners"][0]["is_current"] is True

    assert editor.post(f"{url}approve/").status_code == 403
    approver = person("yahya", "lab.access", "master.plot.approve")
    approved = client_for(approver).post(f"{url}approve/")
    assert approved.status_code == 200
    assert approved.json()["approved_by"]["id"] == approver.pk
    assert (
        results(editor.get(f"{BASE}plots/", {"approved": "true"}))[0]["id"]
        == plot["id"]
    )

    edited = editor.patch(url, {"district": "قباء"}, format="json")
    assert edited.json()["approved_by"] is None

    duplicate = editor.post(
        f"{BASE}plots/", {"plan": "3412", "plot_number": "57"}, format="json"
    )
    assert field_codes(duplicate, "plot_number") == ["unique"]
    found = results(editor.get(f"{BASE}plots/", {"q": "نورة"}))
    assert [p["id"] for p in found] == [plot["id"]]


def test_plot_writes_need_edit() -> None:
    reader = api("lab.access")
    response = reader.post(f"{BASE}plots/", {"plan": "3412", "plot_number": "1"})
    assert response.status_code == 403


# Projects -------------------------------------------------------------------------


def test_projects_for_everyone_in_a_section(clerk: User, nora: Customer) -> None:
    office = services.create_office(clerk, {"name": "مكتب"})
    services.update_customer(clerk, nora, {"usual_office": office})
    client = api("barcode.access")
    created = client.post(
        f"{BASE}projects/",
        {"name": "فيلا العزيزية", "customer": nora.pk},
        format="json",
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["office"] == {"id": office.pk, "name": "مكتب"}
    assert body["customer"] == {"id": nora.pk, "code": nora.code, "name": nora.name}

    none = client.post(
        f"{BASE}projects/",
        {"name": "عمارة", "customer": nora.pk, "office": None},
        format="json",
    )
    assert none.json()["office"] is None

    edited = client.patch(
        f"{BASE}projects/{body['id']}/", {"district": "قباء"}, format="json"
    )
    assert edited.json()["district"] == "قباء"

    # D-132: the old "land" number is plain text, found by the search box.
    landed = client.patch(
        f"{BASE}projects/{body['id']}/", {"land_number": "512"}, format="json"
    )
    assert landed.json()["land_number"] == "512"
    found = results(client.get(f"{BASE}projects/", {"q": "٥١٢"}))
    assert [r["id"] for r in found] == [body["id"]]

    rows = results(client.get(f"{BASE}projects/", {"customer": str(nora.pk)}))
    assert {r["id"] for r in rows} == set(Project.objects.values_list("pk", flat=True))
    by_code = results(client.get(f"{BASE}projects/", {"q": nora.code}))
    assert len(by_code) == 2

    assert client.delete(f"{BASE}projects/{body['id']}/").status_code == 403
    deleter = api("barcode.access", "master.project.delete")
    assert deleter.delete(f"{BASE}projects/{body['id']}/").status_code == 204


def test_lists_are_paged(clerk: User) -> None:
    for n in range(55):
        services.create_office(clerk, {"name": f"مكتب {n}"})
    body = api("barcode.access").get(f"{BASE}offices/").json()
    assert body["count"] == 55
    assert len(body["results"]) == 50
    assert body["next"] is not None
