"""The sample flow: create → receive → assign → results → issue (D-147)."""

from typing import Any

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.lab.models import Task
from apps.master.models import Customer
from apps.samples import services
from apps.samples.models import Sample, State

from .conftest import URL, api, image, ok, pdf, person

pytestmark = pytest.mark.django_db


def create(user: User, customer: Customer, **extra: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "sample_type": "soil",
        "customer": customer.pk,
        "tests": ["sieve", "atter", "proctor"],
        "delivery": "sent",
        "sent_by": "owner",
        **extra,
    }
    body: dict[str, Any] = ok(api(user).post(URL, data, format="json"), 201)
    return body


def receive(user: User, sample_id: int, mode: str = "client", photos: int = 1) -> Any:
    ids = [str(image(user).pk) for _ in range(photos)]
    return api(user).post(
        f"{URL}{sample_id}/receive/", {"mode": mode, "photos": ids}, format="json"
    )


def test_create_sample_for_other_modules(engineer: User, customer: Customer) -> None:
    sample = services.create_sample(
        customer=customer,
        sample_type="abc",
        tests=None,
        pay_status="contract",
        origin="compaction",
        origin_ref="MGFD-18510",
        created_by=engineer,
    )
    year = timezone.localdate().year % 100
    assert sample.code == f"AG{year:02d}000030"
    assert sample.request_no == "9051"
    assert sample.report_no == "MKCL-14510"
    assert sample.pay_status == "contract"
    assert sorted(t.key for t in sample.tests.all()) == sorted(
        ["sieve", "atter", "proctor", "cbr"]
    )
    assert Task.objects.filter(kind=services.RECEIVE_TASK, done_at=None).count() == 1
    other = services.create_sample(
        customer=customer,
        sample_type="aggregate",
        tests=["sieve"],
        pay_status="unpaid",
        origin="compaction",
        origin_ref="",
        created_by=None,
        is_trial=True,
    )
    assert other.code.startswith("TEST-")
    assert other.is_trial


def test_the_whole_flow(engineer: User, tech: User, customer: Customer) -> None:
    body = create(tech, customer)
    sid = body["id"]
    assert body["code"].startswith("SL")
    assert body["state"] == "new"
    assert "pay_status" not in body
    # Nothing before receipt.
    test_id = body["tests"][0]["id"]
    blocked = api(engineer).post(
        f"{URL}{sid}/tests/{test_id}/assign/", {"assignee": tech.pk}
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "sample_not_received"
    # The technician brought it: 2 photos.
    short = receive(tech, sid, "tech", 1)
    assert short.status_code == 400
    assert ok(receive(tech, sid, "tech", 2))["state"] == "in_lab"
    assert not Task.objects.filter(kind=services.RECEIVE_TASK, done_at=None).exists()
    # A technician may not assign; the engineer may.
    refused = api(tech).post(
        f"{URL}{sid}/tests/{test_id}/assign/", {"assignee": tech.pk}
    )
    assert refused.status_code == 403
    body = ok(
        api(engineer).post(f"{URL}{sid}/tests/{test_id}/assign/", {"assignee": tech.pk})
    )
    assert body["state"] == "testing"
    assert body["tests"][0]["assignee_name"] == tech.display_name
    mine = ok(api(tech).get(URL, {"tab": "mine"}))
    assert [row["id"] for row in mine["results"]] == [sid]
    # Results for every test → checking.
    for test in body["tests"]:
        body = ok(
            api(tech).post(
                f"{URL}{sid}/tests/{test['id']}/result/",
                {"file": str(pdf(tech).pk)},
                format="json",
            )
        )
    assert body["state"] == "checking"
    assert all(t["done"] for t in body["tests"])
    assert not Task.objects.filter(kind=services.TEST_TASK, done_at=None).exists()
    assert api(tech).post(f"{URL}{sid}/issue/").status_code == 403
    body = ok(api(engineer).post(f"{URL}{sid}/issue/"))
    assert body["state"] == "issued"
    assert body["issued_by_name"] == engineer.display_name
    assert api(engineer).post(f"{URL}{sid}/issue/").status_code == 409
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {
        "samples.sample.created",
        "samples.sample.received",
        "samples.test.assigned",
        "samples.test.done",
        "samples.sample.issued",
    } <= actions


def test_extra_test_needs_approval(
    engineer: User, tech: User, customer: Customer
) -> None:
    sid = create(tech, customer, tests=["sieve"])["id"]
    ok(receive(tech, sid))
    url = f"{URL}{sid}/extra/"
    assert api(tech).post(url, {"key": "sieve", "reason": "x"}).status_code == 400
    assert api(tech).post(url, {"key": "proctor", "reason": " "}).status_code == 400
    body = ok(api(tech).post(url, {"key": "cbr", "reason": "طلب العميل"}))
    eid = body["extra_requests"][0]["id"]
    decide = f"{URL}{sid}/extra/{eid}/decide/"
    assert api(tech).post(decide, {"approve": True}).status_code == 403
    body = ok(api(engineer).post(decide, {"approve": True}))
    added = [t for t in body["tests"] if t["key"] == "cbr"]
    assert added and added[0]["added"] and added[0]["reason"] == "طلب العميل"
    assert body["extra_requests"][0]["state"] == "approved"


def test_validation(engineer: User, customer: Customer) -> None:
    response = api(engineer).post(
        URL,
        {"sample_type": "soil", "customer": customer.pk, "tests": []},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["fields"]["tests"][0]["code"] == "sample_tests_required"
    response = api(engineer).post(
        URL,
        {"sample_type": "soil", "customer": customer.pk, "tests": ["reldens"]},
        format="json",
    )
    assert response.status_code == 400


def test_lists_search_and_rights(engineer: User, customer: Customer) -> None:
    sid = create(engineer, customer, is_trial=True)["id"]
    sample = Sample.objects.get(pk=sid)
    assert sample.is_trial and sample.state == State.NEW
    inbox = ok(api(engineer).get(URL, {"tab": "inbox"}))
    assert [row["id"] for row in inbox["results"]] == [sid]
    found = ok(api(engineer).get(URL, {"q": "عميل"}))
    assert found["count"] == 1
    assert ok(api(engineer).get(URL, {"q": "nothing"}))["count"] == 0
    outsider = person("someone", "lab_access")
    assert api(outsider).get(URL).status_code == 403
    catalogue = ok(api(engineer).get(f"{URL}catalogue/"))
    assert len(catalogue["types"]) == 4
    testers = ok(api(engineer).get(f"{URL}testers/"))
    assert engineer.pk in [row["id"] for row in testers]
