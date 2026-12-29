"""P10: compaction from the request to the F08 report, through the API.

D-147: MGFD numbers from the server counter (trial TEST-n), assignment only
when paid («ضمن العقد» counts), the technician's points with 1 to 3 photos, the
send gate, the idempotent send, the return with a reason, final approval by
`lab.final_approve`, the «مسودة» watermark until approved, contracts and their
linked sample and level receipt.
"""

import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.contrib.contenttypes.models import ContentType

from apps.accounts.models import User
from apps.compaction.models import CompactionContract, CompactionRequest
from apps.core.models import AuditEvent
from apps.lab.models import Task
from apps.master.models import Customer
from apps.receipts import services as receipts
from apps.receipts.models import LevelReceipt

from .conftest import URL, api, image, ok, person, post

pytestmark = pytest.mark.django_db


def open_tasks(row_id: int, **filters: Any) -> list[Task]:
    link_type = ContentType.objects.get_for_model(CompactionRequest)
    return list(
        Task.objects.filter(
            link_type=link_type, link_id=str(row_id), done_at__isnull=True
        ).filter(**filters)
    )


def create(user: User, customer: Customer, **data: Any) -> dict[str, Any]:
    body: dict[str, Any] = post(user, "", {"customer": customer.pk, **data}, code=201)
    return body


def assigned(manager: User, tech: User, customer: Customer, **data: Any) -> int:
    row = create(manager, customer, **data)
    post(manager, f"{row['id']}/payment/", {"pay_status": "paid"})
    post(manager, f"{row['id']}/assign/", {"technician": tech.pk})
    return int(row["id"])


def entered(tech: User, row_id: int, points: list[tuple[str, str]]) -> dict[str, Any]:
    """The record (MDD 2.150) and the points (wet, wc), each with one photo."""
    body: dict[str, Any] = {}
    for _ in points:
        body = post(tech, f"{row_id}/points/", code=201)
    ids = [p["id"] for p in body["points"]]
    for pid in ids:
        post(tech, f"{row_id}/points/{pid}/photos/", {"file": str(image(tech).pk)}, 201)
    data = {
        "mdd": "2.150",
        "omc": "8.5",
        "points": [
            {"id": pid, "wet": wet, "wc": wc}
            for pid, (wet, wc) in zip(ids, points, strict=True)
        ],
    }
    result: dict[str, Any] = ok(
        api(tech).put(f"{URL}{row_id}/entry/", data, format="json")
    )
    return result


def test_full_flow_fail_and_pass(
    manager: User, tech: User, executive: User, customer: Customer
) -> None:
    row = create(manager, customer, template="plan", project_text="طريق")
    assert row["number"].startswith("MGFD-")
    assert row["state"] == "new"
    assert row["material"] == "Subbase" and row["layer_thk"] == 20
    assert row["pay_status"] == "unpaid"
    pk = row["id"]
    refused = api(manager).post(f"{URL}{pk}/assign/", {"technician": tech.pk})
    assert refused.status_code == 409
    assert refused.json()["code"] == "compaction_unpaid"
    assert post(manager, f"{pk}/payment/", {"pay_status": "paid"})["state"] == "paid"
    body = post(manager, f"{pk}/assign/", {"technician": tech.pk, "urgent": True})
    assert body["state"] == "assigned" and body["urgent"] is True
    assert open_tasks(pk, assignee=tech, kind="compaction.test")

    blocked = api(tech).post(f"{URL}{pk}/send/")
    assert blocked.status_code == 400
    assert "compaction_incomplete" in str(blocked.json())

    body = entered(tech, pk, [("2.200", "8.0"), ("2.300", "6.0")])
    assert body["missing"] == []
    assert [p["passed"] for p in body["points"]] == [False, True]
    assert [p["pct"] for p in body["points"]] == ["94.7", "100.9"]
    assert body["points"][0]["dry"] == "2.037"
    assert body["result"] == "fail" and body["result_label"] == "غير مطابق"

    key = str(uuid.uuid4())
    sent = ok(api(tech).post(f"{URL}{pk}/send/", HTTP_IDEMPOTENCY_KEY=key))
    assert sent["state"] == "review"
    again = ok(api(tech).post(f"{URL}{pk}/send/", HTTP_IDEMPOTENCY_KEY=key))
    assert again["state"] == "review"
    assert not open_tasks(pk, kind="compaction.test")
    assert open_tasks(pk, audience="lab.compaction.manage", kind="compaction.check")

    report = ok(api(manager).get(f"{URL}{pk}/report/"))
    assert report["watermark"] == "مسودة"
    assert len(report["points"]) == 5
    assert [p["result"] for p in report["points"][:3]] == ["FAIL", "PASS", ""]

    assert api(executive).post(f"{URL}{pk}/check/").status_code == 403
    assert post(manager, f"{pk}/check/")["state"] == "decided"
    assert open_tasks(pk, audience="lab.final_approve")
    queue = ok(api(executive).get(f"{URL}final/"))
    assert [r["id"] for r in queue] == [pk]
    assert api(manager).post(f"{URL}{pk}/approve/").status_code == 403
    body = post(executive, f"{pk}/approve/")
    assert body["state"] == "approved" and body["approved_by_name"]
    assert not open_tasks(pk)
    report = ok(api(executive).get(f"{URL}{pk}/report/"))
    assert report["watermark"] == ""
    assert report["result_label"] == "غير مطابق"
    assert report["tested_by"] and report["checked_by"] and report["approved_by"]
    issued = ok(api(manager).get(f"{URL}?tab=issued"))["results"]
    assert [r["id"] for r in issued] == [pk]
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {
        "compaction.request.created",
        "compaction.request.paid",
        "compaction.request.assigned",
        "compaction.entry.saved",
        "compaction.request.sent",
        "compaction.request.checked",
        "compaction.request.approved",
    } <= actions


def test_returns_need_a_reason(
    manager: User, tech: User, executive: User, customer: Customer
) -> None:
    pk = assigned(manager, tech, customer)
    entered(tech, pk, [("2.300", "6.0")])
    post(tech, f"{pk}/send/")
    refused = api(manager).post(f"{URL}{pk}/return/", {"reason": " "})
    assert refused.status_code == 400
    assert "compaction_reason_required" in str(refused.json())
    body = post(manager, f"{pk}/return/", {"reason": "أعد النقطة"})
    assert body["state"] == "assigned" and body["return_reason"] == "أعد النقطة"
    assert open_tasks(pk, assignee=tech, kind="compaction.test")
    post(tech, f"{pk}/send/")
    post(manager, f"{pk}/check/")
    body = post(executive, f"{pk}/return/", {"reason": "راجع"})
    assert body["state"] == "review"
    assert open_tasks(pk, kind="compaction.check")
    # Only the final approver returns from final approval.
    post(manager, f"{pk}/check/")
    assert api(tech).post(f"{URL}{pk}/return/", {"reason": "x"}).status_code == 403


def test_only_the_assigned_technician_enters(
    manager: User, tech: User, customer: Customer
) -> None:
    pk = assigned(manager, tech, customer)
    other = person("field2", "compaction_field_lead")
    refused = api(other).post(f"{URL}{pk}/points/")
    assert refused.status_code == 403
    assert refused.json()["code"] == "compaction_not_yours"
    executive = person("exec2", "lab_executive")
    assert api(executive).post(f"{URL}{pk}/points/").status_code == 403


def test_three_photos_at_most(manager: User, tech: User, customer: Customer) -> None:
    pk = assigned(manager, tech, customer)
    body = post(tech, f"{pk}/points/", code=201)
    pid = body["points"][0]["id"]
    for _ in range(3):
        body = post(
            tech, f"{pk}/points/{pid}/photos/", {"file": str(image(tech).pk)}, 201
        )
    refused = api(tech).post(
        f"{URL}{pk}/points/{pid}/photos/", {"file": str(image(tech).pk)}
    )
    assert refused.status_code == 409
    assert refused.json()["code"] == "compaction_photo_limit"
    photo = body["points"][0]["photos"][0]["id"]
    image_response = api(manager).get(f"{URL}{pk}/photos/{photo}/image/")
    assert image_response.status_code == 200
    body = ok(api(tech).delete(f"{URL}{pk}/photos/{photo}/"))
    assert len(body["points"][0]["photos"]) == 2
    stranger = person("stranger", "receipt_technician")
    assert api(stranger).get(f"{URL}{pk}/photos/{photo}/image/").status_code == 403


def test_money_is_hidden_and_guarded(
    manager: User, tech: User, customer: Customer
) -> None:
    row = create(manager, customer)
    body = ok(api(tech).get(f"{URL}{row['id']}/"))
    assert body["pay_status"] is None
    refused = api(tech).post(f"{URL}{row['id']}/payment/", {"pay_status": "paid"})
    assert refused.status_code == 403
    paid = post(manager, f"{row['id']}/payment/", {"pay_status": "paid"})
    assert paid["state"] == "paid"
    assert (
        post(manager, f"{row['id']}/payment/", {"pay_status": "unpaid"})["state"]
        == "new"
    )


def test_mine_board_and_search(manager: User, tech: User, customer: Customer) -> None:
    pk = assigned(manager, tech, customer)
    other = create(manager, customer, project_text="مشروع آخر")
    mine = ok(api(tech).get(f"{URL}mine/"))
    assert [r["id"] for r in mine] == [pk]
    board = ok(api(manager).get(f"{URL}?tab=board"))["results"]
    assert [r["id"] for r in board] == [other["id"]]
    found = ok(api(manager).get(f"{URL}?q=آخر"))["results"]
    assert [r["id"] for r in found] == [other["id"]]
    techs = ok(api(manager).get(f"{URL}technicians/"))
    assert tech.pk in [t["id"] for t in techs]
    refused = api(manager).post(f"{URL}{other['id']}/assign/", {"technician": 99999})
    assert refused.status_code == 404


def test_trial_request_and_wrong_choices(manager: User, customer: Customer) -> None:
    row = create(manager, customer, is_trial=True)
    assert row["number"].startswith("TEST-") and row["is_trial"] is True
    report = ok(api(manager).get(f"{URL}{row['id']}/report/"))
    assert report["watermark"] == "تجريبي"
    assert api(manager).post(URL, {"required": 95}).status_code == 400
    bad = api(manager).post(URL, {"customer": customer.pk, "required": 97})
    assert bad.status_code == 400
    refused = api(manager).post(f"{URL}{row['id']}/check/")
    assert refused.status_code == 409
    assert refused.json()["code"] == "compaction_wrong_state"


def test_assign_needs_a_technician(manager: User, customer: Customer) -> None:
    row = create(manager, customer)
    post(manager, f"{row['id']}/payment/", {"pay_status": "paid"})
    outsider = person("outsider", "receipt_technician")
    refused = api(manager).post(
        f"{URL}{row['id']}/assign/", {"technician": outsider.pk}
    )
    assert refused.status_code == 400
    assert "compaction_not_technician" in str(refused.json())


# Contracts ----------------------------------------------------------------------------


def test_point_contract_and_its_paid_request(
    manager: User, tech: User, customer: Customer
) -> None:
    contract = post(
        manager,
        "contracts/",
        {"customer": customer.pk, "ctype": "point", "point_price": "150", "points": 4},
        201,
    )
    assert contract["number"].startswith("MGFD-")
    assert Decimal(contract["total"]) == Decimal(600)
    assert contract["pay_label"] == "غير مسدد"
    assert contract["sample_code"] == ""
    row = post(manager, "", {"contract": contract["id"]}, 201)
    assert row["state"] == "paid" and row["pay_status"] == "contract"
    assert row["contract_number"] == contract["number"]
    post(manager, f"{row['id']}/assign/", {"technician": tech.pk})
    hidden = ok(api(tech).get(f"{URL}contracts/{contract['id']}/"))
    assert hidden["total"] is None and hidden["point_price"] is None
    assert hidden["requests"] == 1
    listed = ok(api(manager).get(f"{URL}contracts/"))["results"]
    assert [c["id"] for c in listed] == [contract["id"]]


def test_trip_contract_creates_its_sample(manager: User, customer: Customer) -> None:
    from apps.samples.models import Sample

    contract = post(
        manager,
        "contracts/",
        {
            "customer": customer.pk,
            "ctype": "trip",
            "value": "5000",
            "trips": 3,
            "paid_amount": "3000",
            "includes_sample": True,
            "sample_type": "abc",
            "includes_level": True,
        },
        201,
    )
    assert contract["pay_label"] == "أكثر من النص"
    sample = Sample.objects.get(pk=contract["sample_id"])
    assert sample.code == contract["sample_code"]
    assert sample.pay_status == "contract"
    assert sample.sample_type == "abc"
    missing_type = api(manager).post(
        f"{URL}contracts/",
        {"customer": customer.pk, "ctype": "trip", "includes_sample": True},
        format="json",
    )
    assert missing_type.status_code == 400


def test_level_receipt_joins_the_contract(manager: User, customer: Customer) -> None:
    contract = post(
        manager,
        "contracts/",
        {"customer": customer.pk, "ctype": "trip", "includes_level": True},
        201,
    )
    receipt, _created = receipts.register(
        manager,
        {
            "source": "external",
            "kind": "level",
            "client_name": "عميل تجريبي",
            "plot_number": "5",
            "district": "قباء",
            "depth": "2.00",
            "bearing": "2.00",
        },
    )
    body = post(
        manager, f"contracts/{contract['id']}/link-receipt/", {"receipt": receipt.pk}
    )
    assert body["receipt_number"] == receipt.letter_number
    receipt.refresh_from_db()
    assert receipt.pay_status == "contract"
    plain = post(manager, "contracts/", {"customer": customer.pk}, 201)
    refused = api(manager).post(
        f"{URL}contracts/{plain['id']}/link-receipt/", {"receipt": receipt.pk}
    )
    assert refused.status_code == 400
    assert "compaction_no_level" in str(refused.json())
    second = post(
        manager,
        "contracts/",
        {"customer": customer.pk, "ctype": "trip", "includes_level": True},
        201,
    )
    taken = api(manager).post(
        f"{URL}contracts/{second['id']}/link-receipt/", {"receipt": receipt.pk}
    )
    assert "compaction_level_taken" in str(taken.json())
    assert CompactionContract.objects.filter(receipt=receipt).count() == 1
    assert LevelReceipt.objects.get(pk=receipt.pk).pay_status == "contract"


def test_idempotent_create(manager: User, customer: Customer) -> None:
    key = str(uuid.uuid4())
    first = api(manager).post(
        URL, {"customer": customer.pk}, format="json", HTTP_IDEMPOTENCY_KEY=key
    )
    second = api(manager).post(
        URL, {"customer": customer.pk}, format="json", HTTP_IDEMPOTENCY_KEY=key
    )
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


def test_points_can_be_removed_and_gate_the_send(
    manager: User, tech: User, customer: Customer
) -> None:
    pk = assigned(manager, tech, customer)
    body = entered(tech, pk, [("2.300", "6.0")])
    body = post(tech, f"{pk}/points/", code=201)
    assert body["missing"] == ["point_values", "point_photos"]
    blocked = api(tech).post(f"{URL}{pk}/send/")
    assert blocked.status_code == 400
    empty = body["points"][1]["id"]
    body = ok(api(tech).delete(f"{URL}{pk}/points/{empty}/"))
    assert body["missing"] == [] and body["result"] == "pass"
    gone = api(tech).put(
        f"{URL}{pk}/entry/", {"points": [{"id": empty, "wc": "5"}]}, format="json"
    )
    assert gone.status_code == 400
