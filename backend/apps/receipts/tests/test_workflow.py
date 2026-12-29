"""P8: level receipts from the request to the letter, through the API.

D-143: numbers at registration (RC-n, MGDL-n; trial RC-9nnn/TEST-nnn), the
typed summary needs the distributor's confirmation before assignment, real
technicians see only their own visits, the offline-safe visit, the automatic
«لا مانع», the distributor's decision (a decision against the comparison needs
edited wording), final approval or return, payment at any time (D-015), the
re-receipt, notes, the letter data and the public verification of the clean
letter only.
"""

import datetime
import json
import uuid
from io import StringIO
from typing import Any

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.access.models import RoleAssignment
from apps.access.tests.conftest import make_role
from apps.accounts.models import User
from apps.core import trial
from apps.core.models import AuditEvent
from apps.lab import services as lab
from apps.lab.models import Alert, Task
from apps.master.models import Customer
from apps.receipts import services
from apps.receipts.models import LevelReceipt, PastSummary, ReceiptVisit
from apps.verify import services as verify

from .conftest import (
    URL,
    api,
    assigned,
    external,
    image,
    ok,
    person,
    photograph,
    register,
    soil_project,
    visit,
)

pytestmark = pytest.mark.django_db


def tasks_for(receipt_id: int, **filters: Any) -> list[Task]:
    link_type = ContentType.objects.get_for_model(LevelReceipt)
    return list(
        Task.objects.filter(
            link_type=link_type, link_id=str(receipt_id), done_at__isnull=True
        ).filter(**filters)
    )


def actions(receipt_id: int) -> list[str]:
    return list(
        AuditEvent.objects.filter(
            target_type="receipts.levelreceipt", target_id=str(receipt_id)
        ).values_list("action", flat=True)
    )


# Registration -------------------------------------------------------------------------


def test_register_from_a_soil_project(registrar: User, customer: Customer) -> None:
    project = soil_project(customer)
    key = str(uuid.uuid4())
    body = register(
        registrar, summary_source="project", soil_project=project.pk, client_uuid=key
    )
    assert body["number"] == "RC-0001"
    assert body["letter_number"] == "MGDL-001200"
    assert body["kind"] == "soil"
    assert body["state"] == "new"
    assert (body["client_name"], body["district"], body["plot_number"]) == (
        "عميل تجريبي",
        "العزيزية",
        "12",
    )
    assert (body["depth"], body["bearing"], body["base"]) == ("2.50", "2.25", "soil")
    assert body["summary_confirmed"] is True
    assert body["phone"] == "0550000001"
    assert body["title"] == 1
    assert body["visit_date"] == services.due_date().isoformat()
    assert body["pay_status"] == "unpaid"
    # The distributor gets the task «طلب استلام جديد».
    (task,) = tasks_for(body["id"], audience="lab.receipts.manage")
    assert task.text.startswith("طلب استلام جديد من babli تجريبي MGDL-001200")
    assert "receipts.receipt.created" in actions(body["id"])
    # Resending the same submission returns the first request.
    again = api(registrar).post(
        URL,
        {"summary_source": "project", "soil_project": project.pk, "client_uuid": key},
        format="json",
    )
    assert again.status_code == 200
    assert again.json()["id"] == body["id"]
    second = register(
        registrar, summary_source="project", soil_project=project.pk, kind="pit"
    )
    assert (second["number"], second["letter_number"]) == ("RC-0002", "MGDL-001201")
    assert second["kind"] == "pit"


def test_a_rock_summary_makes_a_rock_level(registrar: User, customer: Customer) -> None:
    project = soil_project(customer, base="rock")
    body = register(
        registrar, summary_source="project", soil_project=project.pk, kind="soil"
    )
    assert body["kind"] == "rock"


def test_a_project_without_recommendations_is_refused(
    registrar: User, customer: Customer
) -> None:
    project = soil_project(customer, recs=False)
    response = api(registrar).post(
        URL, {"summary_source": "project", "soil_project": project.pk}, format="json"
    )
    assert response.status_code == 409
    assert response.json()["code"] == "recommendations_missing"
    response = api(registrar).post(URL, {"summary_source": "project"}, format="json")
    assert response.json()["fields"]["soil_project"][0]["code"] == "required"


def test_registering_needs_the_register_right(tech: User, customer: Customer) -> None:
    project = soil_project(customer)
    response = api(tech).post(
        URL, {"summary_source": "project", "soil_project": project.pk}, format="json"
    )
    assert response.status_code == 403
    assert api(tech).get(URL).status_code == 403


def test_a_typed_summary_waits_for_confirmation(
    registrar: User, distributor: User, tech: User
) -> None:
    body = register(registrar, **external())
    assert body["summary_confirmed"] is False
    assert body["title"] == 3  # «شركة …» → السادة
    assert body["report_ref"] == "R-77"
    response = api(distributor).post(
        f"{URL}{body['id']}/assign/", {"technician": tech.pk}, format="json"
    )
    assert response.status_code == 409
    assert response.json()["code"] == "summary_unconfirmed"
    # Not on the board's suggestions either.
    assert body["id"] not in services.suggestions()
    ok(api(distributor).post(f"{URL}{body['id']}/confirm-summary/"))
    done = ok(
        api(distributor).post(
            f"{URL}{body['id']}/assign/", {"technician": tech.pk}, format="json"
        )
    )
    assert done["state"] == "assigned"
    assert done["technician_name"] == "tech1 تجريبي"
    # The distributor's own typed summary needs no confirmation.
    own = register(distributor, **external(client_name="محمد"))
    assert own["summary_confirmed"] is True
    assert own["title"] == 1


def test_typed_values_are_checked(registrar: User) -> None:
    response = api(registrar).post(URL, external(depth="0"), format="json")
    assert response.json()["fields"]["depth"][0]["code"] == "min_value"
    response = api(registrar).post(URL, external(district=""), format="json")
    assert response.json()["fields"]["district"][0]["code"] == "required"


def test_a_manual_mg_joins_the_past_projects(registrar: User) -> None:
    body = register(registrar, **external(summary_source="manual", mg="mg 6900"))
    assert body["mg"] == "MG-6900"
    assert body["report_ref"] == "MG-6900"
    past = PastSummary.objects.get(mg="MG-6900")
    assert past.client_name == "شركة البناء"
    # Again (or as a trial) adds nothing.
    register(registrar, **external(summary_source="manual", mg="6900"))
    register(registrar, **external(summary_source="manual", mg="6901", is_trial=True))
    assert PastSummary.objects.count() == 1
    response = api(registrar).post(
        URL, external(summary_source="manual"), format="json"
    )
    assert response.json()["fields"]["mg"][0]["code"] == "required"


def test_register_from_a_past_project(registrar: User, distributor: User) -> None:
    past = ok(
        api(distributor).post(
            f"{URL}past/",
            {
                "mg": "MG-5000",
                "client_name": "مؤسسة الأفق",
                "plot_number": "8",
                "district": "الحرة",
                "depth": "3.00",
                "bearing": "2.00",
                "base": "rock",
            },
            format="json",
        ),
        201,
    )
    body = register(
        registrar, summary_source="past", past_summary=past["id"], phone="055"
    )
    assert (body["kind"], body["mg"], body["title"]) == ("rock", "MG-5000", 3)
    assert body["summary_confirmed"] is True
    response = api(registrar).post(URL, {"summary_source": "past"}, format="json")
    assert response.json()["fields"]["past_summary"][0]["code"] == "required"


def test_trial_requests_take_trial_numbers(registrar: User) -> None:
    body = register(registrar, **external(is_trial=True))
    assert (body["number"], body["letter_number"]) == ("RC-9001", "TEST-001")
    assert body["is_trial"] is True
    assert body["visit_date"] == timezone.localdate().isoformat()
    real = register(registrar, **external())
    assert real["number"] == "RC-0001"


def test_payment_is_hidden_and_not_set_without_the_money_right() -> None:
    viewer = User.objects.create_user("viewer")
    role = make_role("Receipts viewer", "lab.receipts.register")
    RoleAssignment.objects.create(user=viewer, role=role)
    body = register(viewer, **external(pay_status="paid"))
    assert body["pay_status"] is None
    assert body["is_paid"] is None
    assert LevelReceipt.objects.get(pk=body["id"]).pay_status == "unpaid"
    response = api(viewer).post(
        f"{URL}{body['id']}/payment/", {"pay_status": "paid"}, format="json"
    )
    assert response.status_code == 403


def test_list_filters_and_search(registrar: User, executive: User) -> None:
    first = register(registrar, **external(client_name="سالم"))
    register(registrar, **external(client_name="خالد", plot_number="99"))
    rows = ok(api(executive).get(URL, {"q": "سالم"}))["results"]
    assert [row["id"] for row in rows] == [first["id"]]
    rows = ok(api(executive).get(URL, {"q": "قطعة ٩٩"}))["results"]
    assert [row["client_name"] for row in rows] == ["خالد"]
    rows = ok(api(executive).get(URL, {"q": "MGDL-001200"}))["results"]
    assert len(rows) == 1
    assert ok(api(executive).get(URL, {"q": "قطعة"}))["count"] == 2
    assert ok(api(executive).get(URL, {"state": "approved"}))["count"] == 0
    assert ok(api(executive).get(URL, {"is_trial": "true"}))["count"] == 0
    day = first["visit_date"]
    assert ok(api(executive).get(URL, {"day": day}))["count"] == 2
    assert ok(api(executive).get(URL, {"technician": 1}))["count"] == 0


def test_update_title_phone_note_and_external_file(registrar: User) -> None:
    body = register(registrar, **external())
    stored = image(registrar)
    done = ok(
        api(registrar).patch(
            f"{URL}{body['id']}/",
            {"title": 2, "phone": "0559", "external_file": str(stored.pk)},
            format="json",
        )
    )
    assert (done["title"], done["phone"]) == (2, "0559")
    assert done["external_file"] == str(stored.pk)
    assert "receipts.receipt.updated" in actions(body["id"])
    download = api(registrar).get(f"{URL}{body['id']}/external/")
    assert download.status_code == 200
    other = person("other", "soil_registration")
    response = api(other).patch(
        f"{URL}{body['id']}/",
        {"external_file": str(image(registrar).pk)},
        format="json",
    )
    assert response.json()["fields"]["external_file"][0]["code"] == "file_not_usable"


def test_no_external_file_is_404(registrar: User) -> None:
    body = register(registrar, **external())
    assert api(registrar).get(f"{URL}{body['id']}/external/").status_code == 404


# The board ----------------------------------------------------------------------------


def test_board_suggests_and_applies(
    registrar: User, distributor: User, tech: User, tech2: User
) -> None:
    rows = [register(distributor, **external(district=d)) for d in ("أ", "أ", "ب")]
    board = ok(api(distributor).get(f"{URL}board/"))
    assert {t["id"] for t in board["technicians"]} == {tech.pk, tech2.pk}
    listed = [r for day in board["days"] for r in day["receipts"]]
    by_id = {r["id"]: r for r in listed}
    assert by_id[rows[0]["id"]]["suggested"] == by_id[rows[1]["id"]]["suggested"]
    assert by_id[rows[2]["id"]]["suggested"] != by_id[rows[0]["id"]]["suggested"]
    assert by_id[rows[2]["id"]]["suggested_name"]
    applied = ok(api(distributor).post(f"{URL}board/apply/", {}, format="json"))
    assert applied == {"assigned": 3}
    assert set(LevelReceipt.objects.values_list("state", flat=True)) == {"assigned"}
    # Each technician got a typed task for their visits.
    assert Task.objects.filter(kind=services.VISIT_TASK, done_at=None).count() == 3
    techs = ok(api(distributor).get(f"{URL}technicians/"))
    assert [t["name"] for t in techs] == ["tech1 تجريبي", "tech2 تجريبي"]
    # Another day's apply assigns nothing.
    later = datetime.date(2099, 1, 1).isoformat()
    assert (
        ok(api(distributor).post(f"{URL}board/apply/", {"day": later}))["assigned"] == 0
    )
    assert api(registrar).get(f"{URL}board/").status_code == 403


def test_assign_checks_the_technician(
    distributor: User, registrar: User, tech: User
) -> None:
    body = register(distributor, **external())
    response = api(distributor).post(
        f"{URL}{body['id']}/assign/", {"technician": registrar.pk}, format="json"
    )
    assert response.json()["fields"]["technician"][0]["code"] == "not_a_technician"
    response = api(distributor).post(
        f"{URL}{body['id']}/assign/", {"technician": 99999}, format="json"
    )
    assert response.status_code == 404
    ok(api(distributor).post(f"{URL}{body['id']}/assign/", {"technician": tech.pk}))
    done = ok(
        api(distributor).post(
            f"{URL}{body['id']}/assign/", {"technician": None}, format="json"
        )
    )
    assert done["state"] == "new"
    assert not tasks_for(body["id"], kind=services.VISIT_TASK)


def test_schedule_urgent_exception_and_day(distributor: User, tech: User) -> None:
    body = register(distributor, **external())
    receipt = LevelReceipt.objects.get(pk=body["id"])
    today = timezone.localdate()
    receipt.visit_date = today + datetime.timedelta(days=2)
    receipt.save()
    ok(api(distributor).post(f"{URL}{body['id']}/assign/", {"technician": tech.pk}))
    done = ok(
        api(distributor).post(
            f"{URL}{body['id']}/schedule/",
            {"today_reason": "طلب المالك", "urgent": True},
            format="json",
        )
    )
    assert done["visit_date"] == today.isoformat()
    assert done["urgent"] is True
    assert done["exception_reason"] == "طلب المالك"
    assert done["exception_from"] == (today + datetime.timedelta(days=2)).isoformat()
    texts = [t.text for t in tasks_for(body["id"], assignee=tech)]
    assert any(text.startswith("⚡ استثناء اليوم — MGDL-") for text in texts)
    response = api(distributor).post(
        f"{URL}{body['id']}/schedule/", {"today_reason": "مرة ثانية"}, format="json"
    )
    assert response.json()["fields"]["today_reason"][0]["code"] == "already_today"
    later = today + datetime.timedelta(days=5)
    done = ok(
        api(distributor).post(
            f"{URL}{body['id']}/schedule/",
            {"day": later.isoformat(), "urgent": False},
            format="json",
        )
    )
    assert (done["visit_date"], done["urgent"]) == (later.isoformat(), False)
    assert "receipts.receipt.scheduled" in actions(body["id"])


# The visit ----------------------------------------------------------------------------


def test_a_clean_visit_is_decided_by_the_system(
    registrar: User, distributor: User, tech: User, tech2: User, customer: Customer
) -> None:
    project = soil_project(customer)
    body = assigned(
        distributor, tech, registrar, summary_source="project", soil_project=project.pk
    )
    rid = body["id"]
    mine = ok(api(tech).get(f"{URL}mine/"))
    assert [row["id"] for row in mine] == [rid]
    assert mine[0]["pay_status"] is None
    assert ok(api(tech2).get(f"{URL}mine/")) == []
    # Another technician can neither read nor visit it.
    assert api(tech2).get(f"{URL}{rid}/").status_code == 404
    response = api(tech2).post(
        f"{URL}{rid}/photos/", {"slot": "g_N", "file": str(image(tech2).pk)}
    )
    assert response.json()["code"] == "receipt_not_yours"
    # Photos first: 8 are required.
    photograph(tech, rid, ["g_N", "g_S"])
    response = api(tech).post(
        f"{URL}{rid}/visit/",
        {"readings": dict.fromkeys("NSEW", "2.5"), "street": "N", "bottom": "natural"},
        format="json",
    )
    assert response.json()["fields"]["photos"][0]["code"] == "photos_missing"
    photograph(tech, rid)
    response = api(tech).post(
        f"{URL}{rid}/visit/",
        {
            "readings": {"N": "2.5", "S": "0", "E": "2.5", "W": "2.5"},
            "street": "N",
            "bottom": "natural",
        },
        format="json",
    )
    assert response.json()["fields"]["readings"][0]["code"] == "readings_invalid"
    key = str(uuid.uuid4())
    done = visit(tech, rid, ("2.50", "2.52", "2.48", "2.50"), client_uuid=key)
    assert done["state"] == "decided"
    assert done["comparison"] == "match"
    assert done["decision"] == "no_objection"
    assert done["decision_auto"] is True
    assert done["decided_by_name"] == "النظام"
    assert done["visit"]["level"] == "2.50"
    assert done["visit"]["spread"] == "0.04"
    assert len(done["photos"]) == 8
    (final,) = tasks_for(rid, audience="lab.final_approve")
    assert final.text.endswith("— مطابق — السداد: غير مسدد")
    assert not tasks_for(rid, assignee=tech)
    # The offline queue resends: nothing changes.
    again = visit(tech, rid, client_uuid=key)
    assert again["state"] == "decided"
    assert ReceiptVisit.objects.count() == 1
    # The technician no longer sees it.
    assert ok(api(tech).get(f"{URL}mine/")) == []


def test_photos_replace_their_slot_and_resend_safely(
    distributor: User, tech: User
) -> None:
    rid = assigned(distributor, tech, distributor, **external())["id"]
    key = str(uuid.uuid4())
    stored = image(tech)
    for _ in range(2):
        response = api(tech).post(
            f"{URL}{rid}/photos/",
            {"slot": "g_N", "file": str(stored.pk)},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key,
        )
        assert response.status_code == 201
    photograph(tech, rid, ["g_N"])
    receipt = LevelReceipt.objects.get(pk=rid)
    assert receipt.photos.count() == 1
    response = api(tech).post(
        f"{URL}{rid}/photos/",
        {"slot": "g_S", "file": str(image(distributor).pk)},
        format="json",
    )
    assert response.json()["fields"]["file"][0]["code"] == "file_not_usable"
    image_response = api(distributor).get(f"{URL}{rid}/photos/g_N/image/")
    assert image_response.status_code == 200


def test_a_short_level_waits_for_the_distributor(distributor: User, tech: User) -> None:
    rid = assigned(distributor, tech, distributor, **external())["id"]
    photograph(tech, rid)
    note = "الحفر غير مكتمل"
    done = visit(tech, rid, ("1.80", "1.80", "1.80", "1.80"), note=note)
    assert done["state"] == "visited"
    assert (done["comparison"], done["difference"], done["danger"]) == (
        "shallow",
        "-0.20",
        True,
    )
    (task,) = tasks_for(rid, audience="lab.receipts.manage", kind=services.DECIDE_TASK)
    assert task.text.startswith("⚠ قرار استلام MGDL-")
    assert task.text.endswith("— أقل من المطلوب")
    alert = Alert.objects.get(key=f"receipts:check:{rid}", resolved_at=None)
    assert alert.department == "levels"
    # The technician's note joins the thread.
    assert [n["text"] for n in done["notes"]] == [note]
    url = f"{URL}{rid}/decide/"
    # «لا مانع» despite danger needs a reason…
    response = api(distributor).post(url, {"decision": "no_objection"}, format="json")
    assert response.json()["fields"]["reason"][0]["code"] == "receipt_reason_required"
    # …and, against the comparison, edited wording (D-143 #6).
    response = api(distributor).post(
        url,
        {
            "decision": "no_objection",
            "reason": "اعتمد المكتب المشرف",
            "letter_text": done["generated_text"],
        },
        format="json",
    )
    assert response.json()["fields"]["letter_text"][0]["code"] == (
        "letter_text_edit_required"
    )
    decided = ok(
        api(distributor).post(
            url,
            {
                "decision": "no_objection",
                "reason": "اعتمد المكتب المشرف",
                "letter_text": "نص معدل\nسطر ثان",
            },
            format="json",
        )
    )
    assert decided["state"] == "decided"
    assert decided["letter_text"] == "نص معدل\nسطر ثان"
    assert decided["decided_by_name"] == "ashraf تجريبي"
    assert not Alert.objects.filter(key=f"receipts:check:{rid}", resolved_at=None)
    assert tasks_for(rid, audience="lab.final_approve")
    letter = ok(api(distributor).get(f"{URL}{rid}/letter/"))
    assert letter["paragraphs"][1:] == ["نص معدل", "سطر ثان"]


def test_an_objection_on_a_short_level_keeps_the_wording(
    distributor: User, tech: User, executive: User
) -> None:
    rid = assigned(distributor, tech, distributor, **external())["id"]
    photograph(tech, rid)
    visit(tech, rid, ("1.80", "1.80", "1.80", "1.80"))
    response = api(distributor).post(
        f"{URL}{rid}/decide/", {"decision": "objection"}, format="json"
    )
    assert response.json()["fields"]["reason"][0]["code"] == "receipt_reason_required"
    done = ok(
        api(distributor).post(
            f"{URL}{rid}/decide/",
            {"decision": "objection", "reason": "استكمال الحفر 20 سم"},
            format="json",
        )
    )
    expected = "وعليه يلزم: استكمال الحفر 20 سم، ثم طلب إعادة الاستلام."
    assert done["letter_text"].endswith(expected)
    assert done["may_recheck"] is True


def test_an_objection_on_a_match_needs_edited_wording(
    distributor: User, tech: User
) -> None:
    rid = assigned(distributor, tech, distributor, **external())["id"]
    photograph(tech, rid)
    # A wide spread keeps it from the automatic decision.
    done = visit(tech, rid, ("1.90", "2.10", "2.00", "2.00"))
    assert (done["state"], done["comparison"], done["wide"]) == (
        "visited",
        "match",
        True,
    )
    response = api(distributor).post(
        f"{URL}{rid}/decide/",
        {"decision": "objection", "reason": "تفاوت القراءات"},
        format="json",
    )
    assert response.json()["fields"]["letter_text"][0]["code"] == (
        "letter_text_edit_required"
    )


def test_the_bottom_mismatch_switches_the_template(
    distributor: User, tech: User
) -> None:
    rid = assigned(distributor, tech, distributor, **external())["id"]
    photograph(tech, rid)
    done = visit(tech, rid, ("2.00", "2.00", "2.00", "2.00"), bottom="rock")
    assert (done["state"], done["mismatch"]) == ("visited", "rock")
    (task,) = tasks_for(rid, kind=services.DECIDE_TASK)
    assert task.text.endswith("نوع القاع مختلف عن التقرير")
    switched = ok(api(distributor).post(f"{URL}{rid}/switch-base/"))
    assert (switched["kind"], switched["base"], switched["mismatch"]) == (
        "rock",
        "rock",
        "",
    )
    response = api(distributor).post(f"{URL}{rid}/switch-base/")
    assert response.json()["code"] == "no_mismatch"


def test_a_replacement_visit(distributor: User, tech: User) -> None:
    rid = assigned(distributor, tech, distributor, **external(kind="repl"))["id"]
    photograph(tech, rid)
    response = api(tech).post(
        f"{URL}{rid}/visit/",
        {"readings": dict.fromkeys("NSEW", "2.0"), "street": "E", "bottom": "natural"},
        format="json",
    )
    assert response.json()["fields"]["readings"][0]["code"] == "readings_invalid"
    done = visit(tech, rid, ("2.00", "2.00", "2.00", "2.00"), pit_level="3.10")
    assert done["visit"]["level"] == "3.10"
    assert done["visit"]["after"] == "2.00"
    assert done["comparison"] == "match"
    assert done["state"] == "decided"


def test_a_technician_reads_only_their_visit(
    distributor: User, tech: User, tech2: User
) -> None:
    rid = assigned(distributor, tech, distributor, **external())["id"]
    detail = ok(api(tech).get(f"{URL}{rid}/"))
    assert detail["events"] == []  # the log is for the office
    assert api(tech).get(f"{URL}{rid}/letter/").status_code == 403
    assert api(tech2).get(f"{URL}{rid}/notes/").status_code == 404
    response = api(tech).post(f"{URL}{rid}/visit/", {}, format="json")
    assert response.status_code == 400


def test_the_visit_needs_the_assigned_state(distributor: User, tech: User) -> None:
    body = register(distributor, **external())
    receipt = LevelReceipt.objects.get(pk=body["id"])
    receipt.technician = tech
    receipt.save()
    response = api(tech).post(
        f"{URL}{body['id']}/photos/", {"slot": "g_N", "file": str(image(tech).pk)}
    )
    assert response.json()["code"] == "receipt_wrong_state"


# Final approval, payment, the letter and verification ---------------------------------


def decided(distributor: User, tech: User, **data: Any) -> int:
    rid: int = assigned(distributor, tech, distributor, **data)["id"]
    photograph(tech, rid)
    # The typed summary's D is 2.00: a match, decided by the system.
    assert visit(tech, rid, ("2.00", "2.00", "2.00", "2.00"))["state"] == "decided"
    return rid


def test_approve_then_pay_gives_the_clean_letter(
    distributor: User, tech: User, executive: User
) -> None:
    rid = decided(distributor, tech, **external())
    queue = ok(api(executive).get(f"{URL}final/"))
    assert [row["id"] for row in queue] == [rid]
    assert queue[0]["pay_status"] == "unpaid"
    assert api(distributor).post(f"{URL}{rid}/approve/").status_code == 403
    done = ok(api(executive).post(f"{URL}{rid}/approve/"))
    assert done["state"] == "approved"
    assert done["approved_by_name"] == "exec تجريبي"
    assert not tasks_for(rid)
    letter = ok(api(executive).get(f"{URL}{rid}/letter/"))
    assert (letter["watermark"], letter["status"], letter["qr_url"]) == (
        "draft",
        "unpaid",
        None,
    )
    receipt = LevelReceipt.objects.get(pk=rid)
    assert verify.find(receipt.token) is None
    # Payment after approval lifts the watermark (D-015); it is audited.
    paid = ok(
        api(distributor).post(
            f"{URL}{rid}/payment/", {"pay_status": "contract"}, format="json"
        )
    )
    assert paid["is_paid"] is True
    assert "receipts.receipt.payment" in actions(rid)
    letter = ok(api(executive).get(f"{URL}{rid}/letter/"))
    assert (letter["watermark"], letter["status"]) == ("", "approved")
    assert letter["qr_url"].endswith(receipt.token)
    assert letter["title"] == "محضر استلام منسوب التأسيس"
    assert (letter["addressee_prefix"], letter["addressee_suffix"]) == (
        "السادة",
        "المحترمين",
    )
    assert letter["date"] == timezone.localdate().isoformat()
    assert letter["phones"] == ""
    assert letter["assets"]["stamp"] == "/api/v1/receipts/assets/stamp/"
    document = verify.find(receipt.token)
    assert document is not None
    assert document.number == receipt.letter_number
    assert document.file is None
    assert document.customer_name == "شركة البناء"
    assert ("القرار", "لا مانع") in document.details
    # Setting the same payment again changes nothing.
    ok(api(distributor).post(f"{URL}{rid}/payment/", {"pay_status": "contract"}))
    assert actions(rid).count("receipts.receipt.payment") == 1
    response = api(distributor).patch(f"{URL}{rid}/", {"note": "x"}, format="json")
    assert response.json()["code"] == "receipt_approved"


def test_the_public_page_of_a_letter(
    distributor: User, tech: User, executive: User, client: Any
) -> None:
    rid = decided(distributor, tech, **external(is_trial=True, pay_status="paid"))
    ok(api(executive).post(f"{URL}{rid}/approve/"))
    receipt = LevelReceipt.objects.get(pk=rid)
    page = client.get("/mkcl-lab/v.php", {"n": receipt.token})
    html = page.content.decode()
    assert page.status_code == 200
    assert "تجريبي — ليس تقريرًا رسميًا" in html
    assert "TEST-001" in html
    assert "عرض التقرير المعتمد" not in html
    assert "قطعة 45 — مخطط 2200 — حي قباء" in html
    assert "0551111111" not in html
    # Asking for the download shows the page: there is no file.
    page = client.get("/mkcl-lab/v.php", {"n": receipt.token, "dl": "1"})
    assert page.status_code == 200
    data = client.get(f"/api/v1/verify/{receipt.token}/").json()
    assert data["download_url"] is None
    assert data["details"][0]["name"] == "الموقع"
    assert client.get(f"/api/v1/verify/{receipt.token}/download/").status_code == 404
    letter = ok(api(executive).get(f"{URL}{rid}/letter/"))
    assert letter["watermark"] == "trial"
    assert letter["qr_url"]


def test_return_clears_only_the_decision(
    distributor: User, tech: User, executive: User
) -> None:
    rid = decided(distributor, tech, **external())
    response = api(executive).post(f"{URL}{rid}/return/", {"reason": " "})
    assert response.json()["fields"]["reason"][0]["code"] == "receipt_reason_required"
    done = ok(api(executive).post(f"{URL}{rid}/return/", {"reason": "راجع الصور"}))
    assert done["state"] == "visited"
    assert (done["decision"], done["return_reason"]) == ("", "راجع الصور")
    assert done["visit"] is not None
    (task,) = tasks_for(rid, kind=services.DECIDE_TASK)
    assert task.text == f"أعاد المدير التنفيذي {done['letter_number']}: راجع الصور"
    response = api(executive).post(f"{URL}{rid}/approve/")
    assert response.json()["code"] == "receipt_wrong_state"


def test_the_re_receipt(
    registrar: User, distributor: User, tech: User, executive: User
) -> None:
    clean = decided(distributor, tech, **external())
    assert api(registrar).post(f"{URL}{clean}/recheck/").json()["code"] == (
        "recheck_not_allowed"
    )
    rid = assigned(distributor, tech, distributor, **external(pay_status="paid"))["id"]
    photograph(tech, rid)
    visit(tech, rid, ("1.50", "1.50", "1.50", "1.50"))
    ok(
        api(distributor).post(
            f"{URL}{rid}/decide/",
            {"decision": "objection", "reason": "استكمال الحفر"},
            format="json",
        )
    )
    ok(api(executive).post(f"{URL}{rid}/approve/"))
    child = ok(api(registrar).post(f"{URL}{rid}/recheck/"), 201)
    parent = LevelReceipt.objects.get(pk=rid)
    assert child["parent"] == rid
    assert child["state"] == "new"
    assert child["number"] != parent.number
    assert child["letter_number"] != parent.letter_number
    assert child["pay_status"] == "paid"
    assert child["visit"] is None and child["decision"] == ""
    assert child["summary_confirmed"] is True
    assert ok(api(registrar).get(f"{URL}{rid}/"))["child"] == child["id"]
    (task,) = tasks_for(child["id"], kind=services.NEW_TASK)
    assert task.text.startswith("إعادة استلام MGDL-")
    response = api(registrar).post(f"{URL}{rid}/recheck/")
    assert response.json()["code"] == "recheck_not_allowed"


def test_notes_reach_the_other_side(distributor: User, tech: User) -> None:
    rid = assigned(distributor, tech, distributor, **external())["id"]
    ok(api(tech).post(f"{URL}{rid}/notes/", {"text": "المالك غير موجود"}), 201)
    (to_office,) = tasks_for(rid, kind=services.NOTE_TASK)
    assert to_office.audience == "lab.receipts.manage"
    assert to_office.text.startswith("ملاحظة من tech1 تجريبي على MGDL-")
    assert to_office.text.endswith(": المالك غير موجود")
    ok(api(distributor).post(f"{URL}{rid}/notes/", {"text": "اتصل به"}), 201)
    replies = tasks_for(rid, kind=services.NOTE_TASK, assignee=tech)
    assert replies[0].text.endswith("لـ tech1 تجريبي: اتصل به")
    notes = ok(api(tech).get(f"{URL}{rid}/notes/"))
    assert [n["author_name"] for n in notes] == ["tech1 تجريبي", "ashraf تجريبي"]
    response = api(tech).post(f"{URL}{rid}/notes/", {"text": " "}, format="json")
    assert response.status_code == 400


# Trial, morning card, past projects, lookup, assets -----------------------------------


def test_trial_delete_removes_receipts_and_their_tasks(
    distributor: User, tech: User, registrar: User
) -> None:
    rid = assigned(distributor, tech, registrar, **external(is_trial=True))["id"]
    assert tasks_for(rid)
    admin = User.objects.create_superuser("root")
    deleted = trial.delete_trial_records(admin, "حذف")
    assert deleted["receipts.levelreceipt"] == 1
    assert not LevelReceipt.objects.exists()
    assert not tasks_for(rid)


def test_the_morning_card(
    distributor: User, tech: User, executive: User, registrar: User
) -> None:
    register(distributor, **external())
    late = register(distributor, **external())
    LevelReceipt.objects.filter(pk=late["id"]).update(
        visit_date=timezone.localdate() - datetime.timedelta(days=2)
    )
    (card,) = lab.today_cards(executive)
    assert card["kind"] == "receipts.morning"
    assert card["data"]["unassigned"] == 2
    assert card["data"]["late"] == 1
    assert lab.today_cards(registrar) == []
    today = ok(api(executive).get("/api/v1/lab/today/"))
    assert today["cards"][0]["kind"] == "receipts.morning"


def test_past_projects(distributor: User, registrar: User) -> None:
    url = f"{URL}past/"
    data = {
        "mg": "4100",
        "client_name": "السيد فهد",
        "plot_number": "77",
        "district": "قربان",
        "depth": "2.00",
        "bearing": "2.15",
        "street": "اسفلت الشارع الشمالي",
    }
    assert api(registrar).post(url, data, format="json").status_code == 403
    made = ok(api(distributor).post(url, data, format="json"), 201)
    assert made["mg"] == "MG-4100"
    response = api(distributor).post(url, data, format="json")
    assert response.json()["fields"]["mg"][0]["code"] == "unique"
    ok(api(distributor).post(url, {**data, "mg": "MG-4200", "plot_number": "5"}), 201)
    assert ok(api(registrar).get(url, {"q": "41"}))["count"] == 1
    assert ok(api(registrar).get(url, {"q": "قطعة 77"}))["count"] == 1
    assert ok(api(registrar).get(url, {"q": "قربان"}))["count"] == 2
    assert ok(api(registrar).get(url))["count"] == 2
    item = f"{url}{made['id']}/"
    assert ok(api(registrar).get(item))["client_name"] == "السيد فهد"
    edited = ok(api(distributor).patch(item, {"note": "منخفضة"}, format="json"))
    assert edited["note"] == "منخفضة"
    response = api(distributor).patch(item, {"mg": "MG-4200"}, format="json")
    assert response.json()["fields"]["mg"][0]["code"] == "unique"
    assert api(distributor).delete(item).status_code == 204
    assert not PastSummary.objects.filter(mg="MG-4100").exists()
    assert AuditEvent.objects.filter(action="receipts.past.deleted").exists()


def test_lookup_by_project_number(
    registrar: User, distributor: User, customer: Customer
) -> None:
    soil_project(customer, mg="MG-7001")
    soil_project(customer, mg="MG-7002", recs=False)
    PastSummary.objects.create(
        mg="MG-5000", client_name="شركة الأفق", depth="3.0", bearing="2.0"
    )
    url = f"{URL}lookup/"
    found = ok(api(registrar).get(url, {"mg": "7001"}))
    assert (found["found"], found["depth"], found["base"]) == (
        "project",
        "2.50",
        "soil",
    )
    found = ok(api(registrar).get(url, {"mg": "MG-7002"}))
    assert (found["found"], found["depth"]) == ("project_no_recommendations", None)
    found = ok(api(distributor).get(url, {"mg": "mg 5000"}))
    assert (found["found"], found["suggested_title"]) == ("past", 3)
    assert ok(api(registrar).get(url, {"mg": "1"}))["found"] == "none"


def test_letter_assets(executive: User, tech: User) -> None:
    response: Any = api(executive).get(f"{URL}assets/stamp/")
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert b"".join(response.streaming_content).startswith(b"\x89PNG")
    assert api(executive).get(f"{URL}assets/logo/").status_code == 404
    assert api(tech).get(f"{URL}assets/stamp/").status_code == 403


def test_the_letter_reads_the_lab_settings(
    distributor: User, tech: User, executive: User
) -> None:
    admin = User.objects.create_superuser("root")
    lab.update_settings(
        admin,
        {
            "letters.phones": "0500000000 / 0511111111",
            "letters.region": "منطقة تبوك",
            "letters.manager_name": "م. فلان",
        },
    )
    rid = decided(distributor, tech, **external())
    letter = ok(api(executive).get(f"{URL}{rid}/letter/"))
    assert letter["phones"] == "0500000000 / 0511111111"
    assert letter["signatory_name"] == "م. فلان"
    assert "- منطقة تبوك -" in letter["paragraphs"][0]


def test_e2e_seed_prints_a_receipt_token(settings: Any, distributor: User) -> None:
    settings.DEBUG = True
    call_command("e2e_seed", stdout=StringIO())
    mine = register(User.objects.get(username="e2e_lab"), **external())
    out = StringIO()
    call_command("e2e_seed", token=mine["letter_number"], stdout=out)
    token = LevelReceipt.objects.get(pk=mine["id"]).token
    assert json.loads(out.getvalue()) == {"token": token}
    theirs = register(distributor, **external())
    with pytest.raises(CommandError):
        call_command("e2e_seed", token=theirs["letter_number"], stdout=StringIO())
