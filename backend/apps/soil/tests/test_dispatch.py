"""P6-T04: the dispatch board «توزيع جسات غدًا» (D-130): lanes per rig, add,
move, swap, delete with a reason, waiting list, rig off, change log, and the
approval gate on unapproved plots."""

import datetime
from typing import Any

import pytest

from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.lab.models import Task
from apps.master import services as master
from apps.master.models import Customer
from apps.soil import dispatch
from apps.soil.models import DispatchChange, Lane, Rig, SoilProject, Stage, Stop

from .conftest import URL, api, person, project, register, tomorrow

pytestmark = pytest.mark.django_db


def board(user: User) -> dict[str, Any]:
    response = api(user).get(f"{URL}dispatch/{tomorrow().isoformat()}/")
    assert response.status_code == 200, response.json()
    body: dict[str, Any] = response.json()
    return body


def lanes(user: User) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = board(user)["lanes"]
    return result


def approve_plot(user: User, pk: int) -> None:
    plot = project(pk).plot
    assert plot is not None
    master.approve_plot(user, plot)


def test_rigs_admin(scheduler: User, registrar: User, driller: User) -> None:
    created = api(scheduler).post(
        f"{URL}rigs/", {"name": "حفارة 1", "driller": driller.pk}, format="json"
    )
    assert created.status_code == 201
    assert created.json()["driller_name"] == "driller تجريبي"
    again = api(scheduler).post(f"{URL}rigs/", {"name": "حفارة 1"}, format="json")
    assert again.json()["fields"]["name"][0]["code"] == "unique"
    assert api(registrar).post(f"{URL}rigs/", {"name": "x"}).status_code == 403
    pk = created.json()["id"]
    changed = api(scheduler).patch(
        f"{URL}rigs/{pk}/", {"is_active": False}, format="json"
    )
    assert changed.json()["is_active"] is False
    assert api(registrar).get(f"{URL}rigs/").json()[0]["name"] == "حفارة 1"
    assert lanes(scheduler) == []  # an inactive rig has no lane


def test_board_and_the_approval_gate(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    first = register(registrar, customer)
    second = register(registrar, customer, district="حي آخر", plot_number="40")
    view = board(scheduler)
    assert [len(lane["stops"]) for lane in view["lanes"]] == [1, 1]
    assert sorted(view["unapproved_plots"]) == sorted([first["mg"], second["mg"]])
    stop = view["lanes"][0]["stops"][0]
    assert (stop["code"], stop["plot_approved"], stop["tag"]) == (
        first["mg"],
        False,
        "جديد",
    )
    url = f"{URL}dispatch/{tomorrow().isoformat()}/approve/"
    assert api(registrar).post(url).status_code == 403
    refused = api(scheduler).post(url)
    assert refused.status_code == 409
    assert refused.json()["code"] == "dispatch_plots_unapproved"
    approve_plot(scheduler, first["id"])
    approve_plot(scheduler, second["id"])
    approved = api(scheduler).post(url)
    assert approved.status_code == 200, approved.json()
    assert approved.json()["approved_at"] is not None
    assert project(first["id"]).stage == Stage.SITE_WORK
    route = Task.objects.filter(kind="soil.route").order_by("text")
    assert [t.text for t in route] == [
        f"حفارة 1: 1) {first['mg']} — عميل تجريبي — حي تجريبي",
        f"حفارة 2: 1) {second['mg']} — عميل تجريبي — حي آخر",
    ]
    assert all(t.audience == "lab.soil.drill" for t in route)
    assert Stop.objects.filter(tag="").count() == 2
    assert AuditEvent.objects.filter(action="soil.dispatch.approved").exists()


def test_empty_board_and_off_lane(
    registrar: User, scheduler: User, customer: Customer, rigs: list[Rig]
) -> None:
    url = f"{URL}dispatch/{tomorrow().isoformat()}/approve/"
    assert api(scheduler).post(url).json()["code"] == "dispatch_empty"
    body = register(registrar, customer)
    approve_plot(scheduler, body["id"])
    lane = Lane.objects.get(stops__soil_project_id=body["id"])
    off = api(scheduler).post(
        f"{URL}dispatch/lanes/{lane.pk}/off/", {"off": True}, format="json"
    )
    assert off.status_code == 200
    assert api(scheduler).post(url).json()["code"] == "rig_off"
    other = Lane.objects.exclude(pk=lane.pk).get()
    stop = Stop.objects.get(soil_project_id=body["id"])
    to_off = api(scheduler).post(
        f"{URL}dispatch/stops/{stop.pk}/move/", {"lane": lane.pk}, format="json"
    )
    assert to_off.json()["code"] == "rig_off"
    moved = api(scheduler).post(
        f"{URL}dispatch/stops/{stop.pk}/move/", {"lane": other.pk}, format="json"
    )
    assert moved.status_code == 200
    assert api(scheduler).post(url).status_code == 200
    # A new project after approval reopens the board.
    register(registrar, customer, plot_number="77")
    assert board(scheduler)["approved_at"] is None


def test_add_temporary_and_project_stops(
    registrar: User, scheduler: User, customer: Customer, rigs: list[Rig]
) -> None:
    board(scheduler)
    lane = Lane.objects.get(day__day=tomorrow(), rig=rigs[1])
    url = f"{URL}dispatch/lanes/{lane.pk}/stops/"
    missing = api(scheduler).post(url, {"time": "9:00 ص"}, format="json")
    assert missing.json()["fields"]["temp_name"][0]["code"] == "required"
    temp = api(scheduler).post(
        url, {"temp_name": "موعد مؤقت", "time": "9:00 ص", "note": "اتصل"}, format="json"
    )
    assert temp.status_code == 201
    stop = Stop.objects.get(temp_name="موعد مؤقت")
    assert stop.temp_code.startswith("TMP-") and stop.tag == "مؤقت"
    assert (stop.time, stop.note) == ("9:00 ص", "اتصل")
    unpaid = register(registrar, customer, pay_status="unpaid")
    refused = api(scheduler).post(url, {"soil_project": unpaid["id"]}, format="json")
    assert refused.json()["code"] == "payment_required"
    big = register(registrar, customer, is_big=True)
    refused = api(scheduler).post(url, {"soil_project": big["id"]}, format="json")
    assert refused.json()["code"] == "not_schedulable"
    placed = register(registrar, customer, plot_number="50")
    refused = api(scheduler).post(url, {"soil_project": placed["id"]}, format="json")
    assert refused.json()["code"] == "already_scheduled"
    texts = [c["text"] for c in board(scheduler)["changes"]]
    assert any(t.startswith("أضيف موعد TMP-") for t in texts)


def test_move_swap_remove_and_waiting_list(
    registrar: User, scheduler: User, customer: Customer, rigs: list[Rig]
) -> None:
    a = register(registrar, customer)
    b = register(registrar, customer, plot_number="41")
    lane1, lane2 = (Lane.objects.get(day__day=tomorrow(), rig=r) for r in rigs)
    stop_a = Stop.objects.get(soil_project_id=a["id"])
    stop_b = Stop.objects.get(soil_project_id=b["id"])
    assert stop_a.lane == stop_b.lane == lane1  # same district
    # Reorder inside the lane.
    api(scheduler).post(
        f"{URL}dispatch/stops/{stop_b.pk}/move/",
        {"lane": lane1.pk, "position": 0},
        format="json",
    )
    stop_a.refresh_from_db()
    assert stop_a.position == 1
    moved = api(scheduler).post(
        f"{URL}dispatch/stops/{stop_a.pk}/move/", {"lane": lane2.pk}, format="json"
    )
    assert moved.status_code == 200
    assert DispatchChange.objects.filter(
        text=f"نقل {a['mg']} من حفارة 1 إلى حفارة 2"
    ).exists()
    # Remove with a reason: the stop waits.
    url = f"{URL}dispatch/stops/{stop_a.pk}/remove/"
    assert api(scheduler).post(url, {}, format="json").status_code == 400
    removed = api(scheduler).post(url, {"reason": "طلب العميل"}, format="json")
    assert removed.status_code == 200
    waiting = removed.json()["waiting"]
    assert [(w["code"], w["wait_reason"]) for w in waiting] == [(a["mg"], "طلب العميل")]
    again = api(scheduler).post(url, {"reason": "x"}, format="json")
    assert again.json()["code"] == "stop_not_on_board"
    # Swap b with the waiting a: b waits, a takes its place.
    swap = api(scheduler).post(
        f"{URL}dispatch/stops/{stop_b.pk}/swap/",
        {"soil_project": a["id"], "reason": "تأجيل"},
        format="json",
    )
    assert swap.status_code == 200, swap.json()
    stop_a.refresh_from_db()
    stop_b.refresh_from_db()
    assert (stop_a.lane_id, stop_b.lane_id) == (lane1.pk, None)
    assert stop_b.wait_reason == "تأجيل"
    # Place the waiting b on lane 2.
    placed = api(scheduler).post(
        f"{URL}dispatch/stops/{stop_b.pk}/place/", {"lane": lane2.pk}, format="json"
    )
    assert placed.status_code == 200
    stop_b.refresh_from_db()
    assert stop_b.lane == lane2
    not_waiting = api(scheduler).post(
        f"{URL}dispatch/stops/{stop_b.pk}/place/", {"lane": lane2.pk}, format="json"
    )
    assert not_waiting.json()["code"] == "stop_not_waiting"
    # A temporary stop is deleted, not kept waiting.
    temp = Stop.objects.create(lane=lane2, temp_code="TMP-AAAA", temp_name="مؤقت")
    api(scheduler).post(
        f"{URL}dispatch/stops/{temp.pk}/remove/", {"reason": "ألغي"}, format="json"
    )
    assert not Stop.objects.filter(pk=temp.pk).exists()


def test_stop_details_and_merged_groups(
    registrar: User,
    scheduler: User,
    reviewer: User,
    customer: Customer,
    rigs: list[Rig],
) -> None:
    a = register(registrar, customer)
    b = register(registrar, customer, plot_number="41")
    for pk in (a["id"], b["id"]):
        approve_plot(scheduler, pk)
    stop_b = Stop.objects.get(soil_project_id=b["id"])
    stop_a = Stop.objects.get(soil_project_id=a["id"])
    response = api(scheduler).patch(
        f"{URL}dispatch/stops/{stop_b.pk}/",
        {
            "merged_with_previous": True,
            "engineer": reviewer.pk,
            "engineer_check": "الردم",
        },
        format="json",
    )
    assert response.status_code == 200
    api(scheduler).patch(
        f"{URL}dispatch/stops/{stop_a.pk}/",
        {"total_boreholes": 5, "total_cores": 1},
        format="json",
    )
    api(scheduler).post(f"{URL}dispatch/{tomorrow().isoformat()}/approve/")
    route = Task.objects.get(kind="soil.route")
    assert route.text == (
        f"حفارة 1: 1) موقع مدموج — {a['mg']} + {b['mg']} — سوّي 5 جسة، خرم 1"
    )
    engineer = Task.objects.get(kind="soil.engineer_visit")
    assert engineer.assignee == reviewer
    assert "الردم — تتحرك مع الحفار" in engineer.text


def test_changes_after_approval_tell_the_driller(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    rigs[0].driller = driller
    rigs[0].save()
    a = register(registrar, customer)
    approve_plot(scheduler, a["id"])
    api(scheduler).post(f"{URL}dispatch/{tomorrow().isoformat()}/approve/")
    stop = Stop.objects.get(soil_project_id=a["id"])
    assert Task.objects.get(kind="soil.route").assignee == driller
    lane2 = Lane.objects.get(day__day=tomorrow(), rig=rigs[1])
    api(scheduler).post(
        f"{URL}dispatch/stops/{stop.pk}/move/", {"lane": lane2.pk}, format="json"
    )
    told = Task.objects.filter(kind="soil.route_change")
    assert {t.text for t in told} == {
        f"تعديل على مسار غدًا: نقل {a['mg']} من حفارة 1 إلى حفارة 2 — أزيل من مسارك",
        f"تعديل على مسار غدًا: نقل {a['mg']} من حفارة 1 إلى حفارة 2",
    }
    # Removing it from the approved board takes the project back to scheduling.
    api(scheduler).post(
        f"{URL}dispatch/stops/{stop.pk}/remove/", {"reason": "مطر"}, format="json"
    )
    assert project(a["id"]).stage == Stage.SCHEDULING
    assert SoilProject.objects.get(pk=a["id"]).log_lines.filter(
        text__contains="أزيل موعد"
    )


def test_move_to_another_day(
    registrar: User, scheduler: User, customer: Customer, rigs: list[Rig]
) -> None:
    a = register(registrar, customer)
    later = dispatch.get_day(tomorrow() + datetime.timedelta(days=1))
    lane = later.lanes.get(rig=rigs[0])
    stop = Stop.objects.get(soil_project_id=a["id"])
    api(scheduler).post(
        f"{URL}dispatch/stops/{stop.pk}/move/", {"lane": lane.pk}, format="json"
    )
    assert DispatchChange.objects.filter(text__contains=" يوم ").exists()
    bad_day = api(scheduler).get(f"{URL}dispatch/2026-13-45/")
    assert bad_day.status_code == 404


# P6-F1 (D-138) ------------------------------------------------------------------


def test_drillers_list_for_the_scheduler(
    scheduler: User, registrar: User, driller: User
) -> None:
    relief = person("relief", "field_technician")
    gone = person("gone", "driller")
    gone.is_active = False
    gone.save()
    response = api(scheduler).get(f"{URL}drillers/")
    assert response.status_code == 200
    people = response.json()
    ids = [row["id"] for row in people]
    assert set(ids) == {driller.pk, relief.pk}
    assert {"id": driller.pk, "name": "driller تجريبي"} in people
    # Only the scheduling role reads it.
    assert api(registrar).get(f"{URL}drillers/").status_code == 403
    assert api(driller).get(f"{URL}drillers/").status_code == 403
    # The scheduler sets a rig's driller from it.
    rig = api(scheduler).post(
        f"{URL}rigs/", {"name": "حفارة 9", "driller": relief.pk}, format="json"
    )
    assert rig.json()["driller_name"] == "relief تجريبي"


def test_engineers_list_for_the_scheduler(
    scheduler: User, registrar: User, driller: User, writer: User
) -> None:
    """D-140 #1: describe or review holders, active only, for the scheduler."""
    describer = person("desc", "soil_description")
    reviewer = person("rev", "soil_review")
    gone = person("gone", "soil_review")
    gone.is_active = False
    gone.save()
    only_dispatch = person("sched", "soil_scheduling")
    response = api(only_dispatch).get(f"{URL}engineers/")
    assert response.status_code == 200
    people = response.json()
    assert {row["id"] for row in people} == {describer.pk, reviewer.pk, scheduler.pk}
    assert {"id": describer.pk, "name": "desc تجريبي"} in people
    # Only the dispatch right reads it.
    for other in (registrar, driller, writer, describer):
        assert api(other).get(f"{URL}engineers/").status_code == 403


def test_a_driller_reads_the_active_rigs(
    scheduler: User, driller: User, registrar: User, rigs: list[Rig]
) -> None:
    dispatch.save_rig(scheduler, {"is_active": False}, rigs[1])
    response = api(driller).get(f"{URL}rigs/")
    assert response.status_code == 200
    assert [row["name"] for row in response.json()] == ["حفارة 1"]
    # Viewers still see every rig; nobody else may read them, and a driller
    # may not change them.
    assert len(api(scheduler).get(f"{URL}rigs/").json()) == 2
    assert api(registrar).get(f"{URL}rigs/").status_code == 200
    outsider = User.objects.create_user("nobody")
    assert api(outsider).get(f"{URL}rigs/").status_code == 403
    assert api(driller).post(f"{URL}rigs/", {"name": "x"}).status_code == 403
    assert (
        api(driller)
        .patch(f"{URL}rigs/{rigs[0].pk}/", {"is_active": False}, format="json")
        .status_code
        == 403
    )


def test_board_and_route_show_the_stops_engineer(
    registrar: User,
    scheduler: User,
    reviewer: User,
    driller: User,
    customer: Customer,
    rigs: list[Rig],
) -> None:
    body = register(registrar, customer)
    approve_plot(scheduler, body["id"])
    stop = Stop.objects.get(soil_project_id=body["id"])
    api(scheduler).patch(
        f"{URL}dispatch/stops/{stop.pk}/",
        {"engineer": reviewer.pk, "engineer_check": "الردم"},
        format="json",
    )
    card = lanes(scheduler)[0]["stops"][0]
    assert card["engineer"] == reviewer.pk
    assert card["engineer_name"] == "ibrahim تجريبي"
    assert card["engineer_check"] == "الردم"
    api(scheduler).post(f"{URL}dispatch/{tomorrow().isoformat()}/approve/")
    route = api(driller).get(f"{URL}field/route/?date={tomorrow().isoformat()}")
    on_route = route.json()["stops"][0]
    assert on_route["engineer_name"] == "ibrahim تجريبي"
    assert on_route["engineer_check"] == "الردم"
