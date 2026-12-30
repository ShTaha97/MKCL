"""P6-T02/T03: requests and registration, MG numbers, trial numbers, the
automatic pipeline, payment gate, inbox conversion, location, deed and plot."""

import uuid
from decimal import Decimal

import pytest
from django.core.cache import cache

from apps.access.models import RoleAssignment
from apps.access.tests.conftest import make_role
from apps.accounts.models import User
from apps.ai import service as ai
from apps.ai.tests.test_service import KEY, FakeClient, answer
from apps.core import counters, secrets, trial
from apps.core.models import AuditEvent
from apps.lab.models import Alert, InboxItem, Task
from apps.master.models import Customer, Plot, Project
from apps.soil.models import Rig, SoilProject, Stage, StageEvent, Stop

from .conftest import (
    URL,
    api,
    form,
    image,
    pdf,
    person,
    project,
    register,
    tomorrow,
)


def grant_register(user: User) -> None:
    """Registration without `master.customer.create`."""
    role = make_role("reg-only", "lab.access", "lab.soil.view", "lab.soil.register")
    RoleAssignment.objects.create(user=user, role=role)


pytestmark = pytest.mark.django_db


def test_register_gives_the_next_mg_and_runs_the_pipeline(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer, client_attends=True)
    assert body["mg"] == f"MG-{counters.COUNTER_STARTS['MG']}"
    assert body["stage"] == Stage.SCHEDULING
    assert body["stage_label"] == "الجدولة والتوزيع"
    assert body["utm"] == [561929.96, 2706090.45]
    second = register(registrar, customer, plot_number="13")
    assert second["mg"] == f"MG-{counters.COUNTER_STARTS['MG'] + 1}"
    found = project(body["id"])
    # Master links: plot (new, unapproved) and a master project.
    plot = Plot.objects.get(pk=found.plot_id)
    assert (plot.plan, plot.plot_number, plot.approved_at) == ("مخطط 1031", "12", None)
    assert plot.lat == Decimal("24.467200")
    assert Project.objects.get(pk=found.project_id).customer == customer
    # Stage events: agreed, registered, file opened.
    events = list(StageEvent.objects.filter(soil_project=found))
    assert [(e.from_stage, e.to_stage) for e in events] == [(None, 1), (1, 2), (2, 3)]
    # The plot approval task and alert.
    task = Task.objects.get(kind="soil.plot_approval", link_id=str(found.pk))
    assert task.audience == "master.plot.approve"
    assert task.text.startswith(f"اعتماد حدود القطعة — {found.mg}")
    assert Alert.objects.filter(key=f"soil:plot:{plot.pk}").exists()
    # A stop on tomorrow's board, with the attendance note and time.
    stop = Stop.objects.get(soil_project=found)
    assert stop.lane is not None and stop.lane.rig == rigs[0]
    assert (stop.note, stop.time, stop.tag) == ("العميل يريد أن يحضر", "8:00 ص", "جديد")
    texts = [line["text"] for line in body["log_lines"]]
    assert any(
        t.startswith("لوكيشن الموقع: 24.467200, 39.611100 — UTM 37:") for t in texts
    )
    assert any(t.startswith("أضيف إلى توزيع الغد على حفارة 1") for t in texts)
    assert AuditEvent.objects.filter(action="soil.project.created").count() == 2


def _lane_name(pk: int) -> str:
    lane = Stop.objects.get(soil_project_id=pk).lane
    assert lane is not None
    return lane.rig.name


def test_same_district_goes_to_the_same_lane(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    first = register(registrar, customer)
    other = register(registrar, customer, district="حي آخر", plot_number="20")
    same = register(registrar, customer, plot_number="30")
    lane_of = {b["id"]: _lane_name(b["id"]) for b in (first, other, same)}
    assert lane_of[first["id"]] == "حفارة 1"
    assert lane_of[other["id"]] == "حفارة 2"  # fewest stops
    assert lane_of[same["id"]] == "حفارة 1"  # same district


def test_trial_projects_take_test_numbers(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    before = counters.peek("MG")
    body = register(registrar, customer, is_trial=True)
    assert body["mg"] == "TEST-001"
    assert body["is_trial"] is True
    assert counters.peek("MG") == before
    assert project(body["id"]).project is None  # no master project for practice
    assert "soil.soilproject" in trial.registered()
    deleted = trial.delete_trial_records(registrar, "حذف")
    assert deleted["soil.soilproject"] == 1
    assert not SoilProject.objects.exists()
    assert not Task.objects.filter(link_id=str(body["id"]), kind="soil.plot_approval")


def test_register_is_idempotent(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    key = str(uuid.uuid4())
    client = api(registrar)
    one = client.post(
        f"{URL}projects/", form(customer), format="json", HTTP_IDEMPOTENCY_KEY=key
    )
    two = client.post(
        f"{URL}projects/", form(customer), format="json", HTTP_IDEMPOTENCY_KEY=key
    )
    assert (one.status_code, two.status_code) == (201, 200)
    assert one.json()["mg"] == two.json()["mg"]
    assert SoilProject.objects.count() == 1


def test_permissions(
    registrar: User, driller: User, writer: User, customer: Customer, rigs: list[Rig]
) -> None:
    assert api(driller).get(f"{URL}projects/").status_code == 403
    assert api(writer).get(f"{URL}projects/").status_code == 200
    response = api(writer).post(f"{URL}projects/", form(customer), format="json")
    assert response.status_code == 403
    body = register(registrar, customer)
    # The writer does not see money.
    seen = api(writer).get(f"{URL}projects/{body['id']}/").json()
    assert (seen["price"], seen["pay_status"]) == (None, None)
    assert (
        api(registrar).get(f"{URL}projects/{body['id']}/").json()["price"] == "1600.00"
    )


def test_new_customer_inline(registrar: User, rigs: list[Rig]) -> None:
    data = form(Customer(pk=0))
    del data["customer"]
    data["new_customer"] = {"kind": "individual", "name": "عميل جديد"}
    response = api(registrar).post(f"{URL}projects/", data, format="json")
    assert response.status_code == 201
    assert response.json()["customer_name"] == "عميل جديد"
    del data["new_customer"]
    response = api(registrar).post(f"{URL}projects/", data, format="json")
    assert response.json()["fields"]["customer"][0]["code"] == "required"
    data["new_customer"] = {"kind": "individual", "name": "عميل آخر"}
    no_customer_right = person("reg2", "soil_scheduling")
    grant_register(no_customer_right)
    response = api(no_customer_right).post(f"{URL}projects/", data, format="json")
    assert response.status_code == 403


def test_unpaid_waits_for_payment(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer, pay_status="unpaid")
    found = project(body["id"])
    assert found.stage == Stage.SCHEDULING
    assert not Stop.objects.filter(soil_project=found).exists()
    alert = Alert.objects.get(key=f"soil:unpaid:{found.pk}")
    assert alert.level == "bad"
    board = api(registrar).get(f"{URL}dispatch/{tomorrow().isoformat()}/")
    assert [p["mg"] for p in board.json()["waiting_payment"]] == [found.mg]
    response = api(registrar).patch(
        f"{URL}projects/{found.pk}/", {"pay_status": "paid"}, format="json"
    )
    assert response.status_code == 200
    assert Stop.objects.filter(soil_project=found).exists()
    alert.refresh_from_db()
    assert alert.resolved_at is not None


def test_exception_passes_the_gate(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(
        registrar, customer, pay_status="unpaid", pay_exception="فاتورة شهرية للمكتب"
    )
    assert Stop.objects.filter(soil_project_id=body["id"]).exists()


def test_big_project_waits_at_registration(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer, is_big=True, boreholes=10)
    assert body["stage"] == Stage.REGISTRATION
    assert not Stop.objects.filter(soil_project_id=body["id"]).exists()
    assert Task.objects.filter(
        kind="soil.stage", stage="2", link_id=str(body["id"]), done_at__isnull=True
    ).exists()
    moved = api(registrar).post(
        f"{URL}projects/{body['id']}/stage/", {"to": 3, "expected": 2}, format="json"
    )
    assert moved.status_code == 200, moved.json()
    assert moved.json()["stage"] == Stage.SCHEDULING
    assert Stop.objects.filter(soil_project_id=body["id"]).exists()
    again = api(registrar).post(
        f"{URL}projects/{body['id']}/stage/", {"to": 4, "expected": 2}, format="json"
    )
    assert again.json()["code"] == "stage_changed"


def test_inbox_conversion(registrar: User, customer: Customer, rigs: list[Rig]) -> None:
    item = InboxItem.objects.create(text="رسالة تجريبية", created_by=registrar)
    url = f"{URL}inbox/{item.pk}/convert/"
    data = form(customer)
    response = api(registrar).post(url, data, format="json")
    assert response.status_code == 201, response.json()
    item.refresh_from_db()
    assert item.status == "handled"
    assert item.customer == customer
    assert project(response.json()["id"]).inbox_item == item
    again = api(registrar).post(url, data, format="json")
    assert again.status_code == 409
    assert again.json()["code"] == "inbox_not_open"


def test_location_endpoint_and_geo_convert(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer, location="")
    pk = body["id"]
    texts = [line["text"] for line in body["log_lines"]]
    assert "لا يوجد لوكيشن للموقع: يضاف من ملف المشروع" in texts
    url = f"{URL}projects/{pk}/location/"
    bad = api(registrar).post(url, {"location": "لا شيء"}, format="json")
    assert bad.json()["fields"]["location"][0]["code"] == "location_not_found"
    bad = api(registrar).post(
        url, {"easting": 5619, "northing": 2706090}, format="json"
    )
    assert bad.json()["fields"]["easting"][0]["code"] == "utm_invalid"
    bad = api(registrar).post(url, {"lat": 51.5, "lng": -0.1}, format="json")
    assert bad.json()["fields"]["lat"][0]["code"] == "outside_ksa"
    assert api(registrar).post(url, {}, format="json").status_code == 400
    ok = api(registrar).post(
        url,
        {"location": "https://www.google.com/maps/@24.4672,39.6111,15z"},
        format="json",
    )
    assert ok.status_code == 200
    assert ok.json()["location_approximate"] is True
    found = project(pk)
    assert found.plot is not None and found.plot.lat == Decimal("24.467200")
    ok = api(registrar).post(
        url, {"easting": 561929.96, "northing": 2706090.45}, format="json"
    )
    assert ok.json()["lat"] == "24.467200"
    converted = api(registrar).post(
        f"{URL}geo/convert/", {"location": "24.467200, 39.611100"}, format="json"
    )
    assert converted.json()["easting"] == 561929.96
    empty = api(registrar).post(f"{URL}geo/convert/", {}, format="json")
    assert empty.json()["fields"]["location"][0]["code"] == "required"


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    cache.clear()
    client = FakeClient()
    monkeypatch.setattr(ai, "_client", lambda api_key, timeout: client)
    return client


def test_deed_attach_read_confirm(
    registrar: User, customer: Customer, rigs: list[Rig], fake: FakeClient
) -> None:
    body = register(registrar, customer, plan="", plot_number="")
    pk = body["id"]
    client = api(registrar)
    assert (
        client.post(f"{URL}projects/{pk}/deed/read/").json()["code"] == "deed_missing"
    )
    assert client.get(f"{URL}projects/{pk}/deed/").status_code == 409
    other = person("other", "soil_registration")
    foreign = pdf(other)
    bad = client.post(f"{URL}projects/{pk}/deed/", {"file": foreign.pk}, format="json")
    assert bad.json()["fields"]["deed_file"][0]["code"] == "file_not_usable"
    deed = pdf(registrar)
    ok = client.post(f"{URL}projects/{pk}/deed/", {"file": deed.pk}, format="json")
    assert ok.status_code == 200
    assert client.get(f"{URL}projects/{pk}/deed/").status_code == 200
    # Without a key the AI is not configured.
    assert client.post(f"{URL}projects/{pk}/deed/read/").json()["code"] == (
        "ai_not_configured"
    )
    secrets.set_secret(ai.KEY_NAME, KEY, actor=registrar)
    fake.response = answer(
        {
            "deed_number": "4123",
            "deed_date": "1445/01/01",
            "owner": "مالك تجريبي",
            "city": "المدينة المنورة",
            "district": "حي الصك",
            "plan": "مخطط 770",
            "plot": "5",
            "block": "",
            "area": "400",
            "notes": "",
        }
    )
    read = client.post(f"{URL}projects/{pk}/deed/read/")
    assert read.status_code == 200, read.json()
    assert read.json()["deed_reading"]["plan"] == "مخطط 770"
    values = {**read.json()["deed_reading"], "notes": "هوية 1234567890"}
    confirmed = client.post(
        f"{URL}projects/{pk}/deed/confirm/", {"values": values}, format="json"
    )
    assert confirmed.status_code == 200
    data = confirmed.json()
    assert "1234567890" not in data["deed_confirmed"]["notes"]
    assert (data["plan"], data["plot_number"]) == ("مخطط 770", "5")
    unknown = client.post(
        f"{URL}projects/{pk}/deed/confirm/", {"values": {"id": "1"}}, format="json"
    )
    assert unknown.status_code == 400
    # Now the plot can be linked; the confirmed deed fills it.
    linked = client.post(f"{URL}projects/{pk}/plot/link/")
    assert linked.status_code == 200, linked.json()
    plot = Plot.objects.get(pk=linked.json()["plot"])
    assert plot.key
    assert Task.objects.filter(kind="soil.plot_approval", link_id=str(pk)).exists()


def test_deed_fills_an_unapproved_plot(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer, deed_file=str(pdf(registrar).pk))
    found = project(body["id"])
    found.deed_reading = {"deed_number": "99", "area": "450"}
    found.save()
    values = {"deed_number": "99", "area": "450", "plan": "x"}
    response = api(registrar).post(
        f"{URL}projects/{found.pk}/deed/confirm/", {"values": values}, format="json"
    )
    assert response.status_code == 200
    plot = Plot.objects.get(pk=found.plot_id)
    assert (plot.deed_number, plot.area_m2) == ("99", Decimal("450.00"))


def test_plot_approval_and_return(
    registrar: User, reviewer: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer)
    pk = body["id"]
    second = register(registrar, customer)  # the same plot
    assert project(second["id"]).plot_id == project(pk).plot_id
    assert api(registrar).post(f"{URL}projects/{pk}/plot/approve/").status_code == 403
    back = api(reviewer).post(
        f"{URL}projects/{pk}/plot/return/", {"reason": "الأطوال ناقصة"}, format="json"
    )
    assert back.status_code == 200
    fix = Task.objects.get(kind="soil.plot_correction")
    assert fix.text == f"تصحيح حدود القطعة — {body['mg']}: الأطوال ناقصة"
    ok = api(reviewer).post(f"{URL}projects/{pk}/plot/approve/")
    assert ok.status_code == 200
    assert ok.json()["plot_info"]["approved"] is True
    # One approval covers both projects; their tasks close, the alert resolves.
    assert not Task.objects.filter(
        kind="soil.plot_approval", done_at__isnull=True
    ).exists()
    assert not Alert.objects.filter(key__startswith="soil:plot:", resolved_at=None)


def test_plot_actions_need_a_plot(
    registrar: User, reviewer: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer, plan="", plot_number="")
    pk = body["id"]
    assert api(reviewer).post(f"{URL}projects/{pk}/plot/approve/").json()["code"] == (
        "plot_missing"
    )
    response = api(reviewer).post(
        f"{URL}projects/{pk}/plot/return/", {"reason": "x"}, format="json"
    )
    assert response.json()["code"] == "plot_missing"
    link = api(registrar).post(f"{URL}projects/{pk}/plot/link/")
    assert link.json()["fields"]["plot_number"][0]["code"] == "invalid_plot"


def test_archived_customer_and_office(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    from apps.master import services as master

    office = master.create_office(registrar, {"name": "مكتب تجريبي"})
    master.archive(registrar, office)
    response = api(registrar).post(
        f"{URL}projects/", form(customer, office=office.pk), format="json"
    )
    assert response.json()["fields"]["office"][0]["code"] == "archived"
    body = register(registrar, customer)
    response = api(registrar).patch(
        f"{URL}projects/{body['id']}/", {"office": office.pk}, format="json"
    )
    assert response.json()["fields"]["office"][0]["code"] == "archived"
    master.archive(registrar, customer)
    response = api(registrar).post(f"{URL}projects/", form(customer), format="json")
    assert response.json()["fields"]["customer"][0]["code"] == "archived"


def test_list_filters(registrar: User, customer: Customer, rigs: list[Rig]) -> None:
    register(registrar, customer)
    register(registrar, customer, is_big=True)
    client = api(registrar)
    assert client.get(f"{URL}projects/?stage=2").json()["count"] == 1
    assert client.get(f"{URL}projects/?q=MG-").json()["count"] == 2
    assert client.get(f"{URL}projects/?q=عميل").json()["count"] == 2
    assert client.get(f"{URL}projects/?q=غير").json()["count"] == 0


def test_no_rig_puts_the_stop_on_the_waiting_list(
    registrar: User, customer: Customer
) -> None:
    body = register(registrar, customer)
    stop = Stop.objects.get(soil_project_id=body["id"])
    assert stop.lane is None
    assert stop.wait_reason == "لا توجد حفارة متاحة"


def test_image_deed_and_photo_kind(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer, deed_file=str(image(registrar).pk))
    assert body["deed_file"] is not None
