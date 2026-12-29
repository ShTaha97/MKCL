"""The pour's nine states, the age reports and who may do each step."""

import datetime
from typing import Any

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.concrete.models import AgeReport, Pour, Specimen
from apps.core.models import AuditEvent
from apps.lab.models import Task
from apps.master.models import Customer

from .conftest import (
    URL,
    api,
    coded,
    crush_photos,
    extracted,
    fresh_uuid,
    image,
    in_tank,
    new_pour,
    ok,
    person,
    post,
    results,
)

pytestmark = pytest.mark.django_db


def test_a_new_pour_is_numbered_and_raises_the_distribution_task(
    officer: User, customer: Customer
) -> None:
    body = new_pour(officer, customer)
    year = timezone.localdate().year
    assert body["ref"] == f"P-{year}-0001"
    assert body["state"] == "new"
    assert body["state_label"] == "بانتظار التوزيع"
    assert body["customer_code"] == customer.code
    task = Task.objects.get(kind="concrete.distribute")
    assert task.audience == "lab.concrete.manage"
    assert "عمارة تجريبية" in task.text
    assert new_pour(officer, customer)["ref"] == f"P-{year}-0002"


def test_a_resent_request_makes_one_pour(officer: User, customer: Customer) -> None:
    key = fresh_uuid()
    client = api(officer)
    data = {"customer": customer.pk}
    first = client.post(URL, data, format="json", HTTP_IDEMPOTENCY_KEY=key)
    again = client.post(URL, data, format="json", HTTP_IDEMPOTENCY_KEY=key)
    assert (first.status_code, again.status_code) == (201, 200)
    assert Pour.objects.count() == 1


def test_trial_pours_take_trial_numbers(officer: User, customer: Customer) -> None:
    body = new_pour(officer, customer, is_trial=True)
    assert body["ref"].startswith("TEST-")
    assert body["is_trial"] is True


def test_the_whole_path_codes_specimens_by_age(
    officer: User, customer: Customer
) -> None:
    body = coded(officer, customer, cylinders="3")
    today = timezone.localdate()
    assert body["state"] == "coded"
    assert body["cast_date"] == today.isoformat()
    assert body["code"] == f"CN{today.year % 100:02d}004782"
    specimens = body["specimens"]
    assert [(s["sid"], s["age"]) for s in specimens] == [
        ("S1", 7),
        ("S2", 28),
        ("S3", 7),
    ]
    assert specimens[0]["code"] == f"{body['code']}-S1"
    assert specimens[0]["crush_date"] == (today + datetime.timedelta(7)).isoformat()
    assert [r["age"] for r in body["reports"]] == [7, 28]
    kinds = set(
        Task.objects.filter(done_at__isnull=True).values_list("kind", flat=True)
    )
    assert {"concrete.tank", "concrete.extract", "concrete.crush"} <= kinds
    assert {p["stage"] for p in body["photos"]} == {"site", "receive", "code"}
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert "concrete.pour.coded" in actions


def test_steps_refuse_the_wrong_state(officer: User, customer: Customer) -> None:
    pour = new_pour(officer, customer)
    response = api(officer).post(
        f"{URL}{pour['id']}/deliver/", {"photos": [image(officer)]}, format="json"
    )
    assert response.status_code == 409
    assert response.json()["code"] == "pour_wrong_state"


def test_execution_needs_a_photo_and_cylinders(
    officer: User, customer: Customer
) -> None:
    pour = new_pour(officer, customer)
    at = f"{URL}{pour['id']}/"
    post(officer, f"{at}distribute/", {"technician": officer.pk, "planned_count": 2})
    no_cyl = api(officer).post(
        f"{at}execute/",
        {"loads": [{"mixer": "M1"}], "photos": [image(officer)]},
        format="json",
    )
    assert no_cyl.json()["fields"]["loads"][0]["code"] == "pour_cylinders_missing"
    no_photo = api(officer).post(
        f"{at}execute/", {"loads": [{"cylinders": "2"}], "photos": []}, format="json"
    )
    assert no_photo.json()["fields"]["photos"][0]["code"] == "pour_photo_missing"


def test_distribution_needs_a_pour_technician(
    officer: User, customer: Customer
) -> None:
    pour = new_pour(officer, customer)
    outsider = person("other", "receipt_technician")
    response = api(officer).post(
        f"{URL}{pour['id']}/distribute/",
        {"technician": outsider.pk, "planned_count": 2},
        format="json",
    )
    assert response.json()["fields"]["technician"][0]["code"] == "pour_person_invalid"


def test_a_resent_execution_changes_nothing(officer: User, customer: Customer) -> None:
    pour = new_pour(officer, customer)
    at = f"{URL}{pour['id']}/"
    post(officer, f"{at}distribute/", {"technician": officer.pk, "planned_count": 2})
    key = fresh_uuid()
    data = {"loads": [{"cylinders": "2"}], "photos": [image(officer)]}
    post(officer, f"{at}execute/", data, HTTP_IDEMPOTENCY_KEY=key)
    again = post(officer, f"{at}execute/", data, HTTP_IDEMPOTENCY_KEY=key)
    assert again["state"] == "executed"
    assert len(again["photos"]) == 1


def test_coding_needs_both_checks(officer: User, customer: Customer) -> None:
    pour = new_pour(officer, customer)
    at = f"{URL}{pour['id']}/"
    post(officer, f"{at}distribute/", {"technician": officer.pk, "planned_count": 2})
    post(
        officer,
        f"{at}execute/",
        {"loads": [{"cylinders": "2"}], "photos": [image(officer)]},
    )
    post(officer, f"{at}assign-receiver/", {"receiver": officer.pk})
    post(officer, f"{at}deliver/", {"photos": [image(officer)]})
    response = api(officer).post(
        f"{at}code/", {"labels_match": True, "photos": [image(officer)]}, format="json"
    )
    assert response.json()["fields"]["checks"][0]["code"] == "pour_checks_missing"


def test_a_nonconformity_stops_until_its_fix(officer: User, customer: Customer) -> None:
    pour = new_pour(officer, customer)
    at = f"{URL}{pour['id']}/"
    post(officer, f"{at}distribute/", {"technician": officer.pk, "planned_count": 2})
    post(
        officer,
        f"{at}execute/",
        {"loads": [{"cylinders": "2"}], "photos": [image(officer)]},
    )
    post(officer, f"{at}assign-receiver/", {"receiver": officer.pk})
    post(officer, f"{at}deliver/", {"photos": [image(officer)]})
    empty = api(officer).post(f"{at}nc/", {"reason": " "}, format="json")
    assert empty.json()["fields"]["reason"][0]["code"] == "pour_reason_required"
    stopped = post(officer, f"{at}nc/", {"reason": "عينات مكسورة"})
    assert stopped["state"] == "nc"
    fixed = post(officer, f"{at}nc-fix/", {"decision": "قبول بعد التواصل مع العميل"})
    assert fixed["state"] == "delivered"
    assert fixed["nc_reason"] == "عينات مكسورة"


def test_an_age_is_extracted_only_when_due(officer: User, customer: Customer) -> None:
    pour = in_tank(officer, customer)
    assert pour["state"] == "tank"
    assert all(s["in_tank"] for s in pour["specimens"])
    at = f"{URL}{pour['id']}/ages/7/"
    early = api(officer).post(
        f"{at}extract/", {"photos": [image(officer)]}, format="json"
    )
    assert early.json()["code"] == "age_not_due"
    no_reason = api(officer).post(f"{at}early/", {"reason": ""}, format="json")
    assert no_reason.status_code == 400
    post(officer, f"{at}early/", {"reason": "طلب العميل"})
    body = post(officer, f"{at}extract/", {"photos": [image(officer)]})
    s1 = body["specimens"][0]
    assert s1["extracted"] and not s1["in_tank"]


def test_results_need_extraction(officer: User, customer: Customer) -> None:
    pour = in_tank(officer, customer)
    response = api(officer).post(
        f"{URL}{pour['id']}/ages/7/results/", {"rows": []}, format="json"
    )
    assert response.json()["code"] == "age_not_extracted"


def test_crushing_computes_the_golden_results(
    officer: User, customer: Customer
) -> None:
    pour = in_tank(officer, customer)
    extracted(officer, pour["id"])
    body = results(officer, pour["id"])
    assert body["missing"] == []
    s1 = body["pour"]["specimens"][0]
    assert (s1["mpa"], s1["kgf"], s1["density"], s1["area"]) == (
        "34.0",
        "346.3",
        2360,
        "17671.5",
    )
    assert {p["stage"] for p in body["pour"]["photos"]} >= {"machine", "weight", "size"}


def test_partial_saves_name_what_is_missing(officer: User, customer: Customer) -> None:
    pour = coded(officer, customer, cylinders="3")
    post(officer, f"{URL}{pour['id']}/tank/", {"photos": [image(officer)]})
    extracted(officer, pour["id"])
    data: dict[str, Any] = {
        "rows": [
            {
                "sid": "S1",
                "weight": "12500",
                "diameter": "150",
                "length": "300",
                "load": "600",
                "fracture": 3,
                "photos": crush_photos(officer),
            },
            {"sid": "S3", "weight": "12500", "fracture": 2},
        ]
    }
    body = post(officer, f"{URL}{pour['id']}/ages/7/results/", data)
    assert body["missing"] == ["S3 (قياس)"]
    no_photo = {
        "rows": [
            {
                "sid": "S3",
                "weight": "1",
                "diameter": "1",
                "length": "1",
                "load": "1",
                "fracture": 1,
            }
        ]
    }
    body = post(officer, f"{URL}{pour['id']}/ages/7/results/", no_photo)
    assert body["missing"] == ["S3 (صورة)"]
    assert Specimen.objects.filter(crushed=True).count() == 1


def test_send_needs_every_specimen_of_the_age(
    officer: User, customer: Customer
) -> None:
    pour = coded(officer, customer, cylinders="3")
    post(officer, f"{URL}{pour['id']}/tank/", {"photos": [image(officer)]})
    extracted(officer, pour["id"])
    results(officer, pour["id"])
    response = api(officer).post(f"{URL}{pour['id']}/ages/7/send/")
    assert response.json()["code"] == "age_not_crushed"


def test_results_lock_once_sent_and_unlock_when_sent_back(
    officer: User, customer: Customer
) -> None:
    pour = in_tank(officer, customer)
    extracted(officer, pour["id"])
    results(officer, pour["id"])
    at = f"{URL}{pour['id']}/ages/7/"
    post(officer, f"{at}send/")
    locked = api(officer).post(f"{at}results/", {"rows": []}, format="json")
    assert locked.json()["code"] == "results_locked"
    back = post(officer, f"{at}return/", {"reason": "قراءة الحمل غير واضحة"})
    report = back["reports"][0]
    assert (report["status"], report["note"]) == ("draft", "قراءة الحمل غير واضحة")
    body = results(officer, pour["id"], load="610")
    assert body["pour"]["specimens"][0]["load"] == "610.0"


def test_the_7_day_report_to_final_approval(
    officer: User, executive: User, customer: Customer
) -> None:
    pour = in_tank(officer, customer)
    extracted(officer, pour["id"])
    results(officer, pour["id"])
    at = f"{URL}{pour['id']}/ages/7/"
    post(officer, f"{at}send/")
    reviewed = post(officer, f"{at}review/")
    assert reviewed["reports"][0]["status"] == "final"
    refused = api(officer).post(f"{at}final/")
    assert refused.status_code == 403
    done = post(executive, f"{at}final/")
    report = done["reports"][0]
    assert report["status"] == "done"
    assert report["number"] == f"CN-S-{done['code'][-5:]}"
    # The 28-day report is still open.
    assert done["state"] == "tank"
    assert Task.objects.filter(kind="concrete.final_approval", done_at__isnull=False)


def test_the_pour_is_issued_when_every_age_is_done(
    officer: User, executive: User, customer: Customer
) -> None:
    pour = in_tank(officer, customer)
    for age, sid in ((7, "S1"), (28, "S2")):
        extracted(officer, pour["id"], age)
        results(officer, pour["id"], sid=sid, age=age)
        at = f"{URL}{pour['id']}/ages/{age}/"
        post(officer, f"{at}send/")
        post(officer, f"{at}review/")
        body = post(executive, f"{at}final/")
    assert body["state"] == "issued"
    assert body["reports"][1]["number"].startswith("CN-TE-")
    assert not Task.objects.filter(done_at__isnull=True, kind__startswith="concrete.")


def test_the_report_prints_the_real_dates(
    officer: User, executive: User, customer: Customer
) -> None:
    pour = in_tank(officer, customer)
    extracted(officer, pour["id"])
    results(officer, pour["id"])
    body = ok(api(executive).get(f"{URL}{pour['id']}/ages/7/report/"))
    today = timezone.localdate().isoformat()
    assert body["cast_date"] == today
    assert body["received_date"] == today
    # Crushed today (opened early), not cast + 7.
    assert body["tested_date"] == today
    assert body["avg_mpa"] == "34.0"
    assert body["spec_strength"] == "35.0"
    assert body["slump"] == "100"
    assert body["performed_by"] == "officer تجريبي"
    assert body["approver_title"] == "مدير المختبر"


def test_the_tank_board(officer: User, customer: Customer) -> None:
    pour = in_tank(officer, customer)
    board = ok(api(officer).get("/api/v1/concrete/tank-board/"))
    assert board["due"] == []
    assert [(row["pour"], row["age"]) for row in board["upcoming"]] == [
        (pour["id"], 7),
        (pour["id"], 28),
    ]
    post(officer, f"{URL}{pour['id']}/ages/7/early/", {"reason": "عاجل"})
    board = ok(api(officer).get("/api/v1/concrete/tank-board/"))
    assert [(row["age"], row["early"]) for row in board["due"]] == [(7, True)]
    AgeReport.objects.filter(age=28).update(
        crush_date=timezone.localdate() - datetime.timedelta(days=1)
    )
    board = ok(api(officer).get("/api/v1/concrete/tank-board/"))
    assert [(row["age"], row["overdue"]) for row in board["due"]] == [
        (28, True),
        (7, False),
    ]


def test_stage_roles_do_only_their_step(customer: Customer, officer: User) -> None:
    pourer = person("pourer", "concrete_pouring")
    crusher = person("crusher", "concrete_crushing")
    outsider = person("outsider", "receipt_technician")
    pour = new_pour(officer, customer)
    at = f"{URL}{pour['id']}/"
    assert api(pourer).post(URL, {"customer": customer.pk}).status_code == 403
    assert api(outsider).get(URL).status_code == 403
    assert api(crusher).get(at).status_code == 200
    post(officer, f"{at}distribute/", {"technician": pourer.pk, "planned_count": 2})
    assert api(crusher).post(f"{at}execute/", {}, format="json").status_code == 403
    post(
        pourer,
        f"{at}execute/",
        {"loads": [{"cylinders": "2"}], "photos": [image(pourer)]},
    )
    people = ok(api(officer).get("/api/v1/concrete/people/?role=pour"))
    assert {"id": pourer.pk, "name": "pourer تجريبي"} in people


def test_someone_elses_upload_is_refused(officer: User, customer: Customer) -> None:
    pour = new_pour(officer, customer)
    at = f"{URL}{pour['id']}/"
    post(officer, f"{at}distribute/", {"technician": officer.pk, "planned_count": 2})
    other = person("other", "concrete_pouring")
    response = api(officer).post(
        f"{at}execute/",
        {"loads": [{"cylinders": "2"}], "photos": [image(other)]},
        format="json",
    )
    assert response.json()["fields"]["photos"][0]["code"] == "file_not_usable"


def test_photos_stream_for_readers(officer: User, customer: Customer) -> None:
    pour = coded(officer, customer)
    url = pour["photos"][0]["url"]
    response: Any = api(officer).get(url)
    assert response.status_code == 200
    assert b"".join(response.streaming_content).startswith(b"\x89PNG")
