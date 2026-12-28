"""P6-T01: the 10-stage workflow: transitions, permission per stage (D-127),
append-only events, tasks per stage and the stage stamps."""

import pytest

from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.lab.models import Task
from apps.master.models import Customer
from apps.soil import workflow
from apps.soil.models import Rig, SoilProject, Stage, StageEvent

from .conftest import URL, api, project, register

pytestmark = pytest.mark.django_db


def _at(pk: int, stage: int) -> SoilProject:
    found = project(pk)
    found.stage = stage
    found.save()
    return found


def _move(user: User, pk: int, to: int, **extra: object) -> dict[str, object]:
    response = api(user).post(
        f"{URL}projects/{pk}/stage/", {"to": to, **extra}, format="json"
    )
    body: dict[str, object] = response.json()
    body["status"] = response.status_code
    return body


def test_every_stage_has_a_permission_and_the_table_is_closed() -> None:
    assert set(workflow.STAGE_PERMISSION) == set(Stage.values)
    for start, end in workflow.TRANSITIONS:
        assert start in Stage.values and end in Stage.values
        assert abs(start - end) == 1


def test_the_full_office_path(
    registrar: User,
    reviewer: User,
    writer: User,
    executive: User,
    customer: Customer,
    rigs: list[Rig],
) -> None:
    pk = register(registrar, customer)["id"]
    _at(pk, Stage.DESCRIPTION)
    # Describe (5→6) needs lab.soil.describe: the reviewer holds it.
    assert _move(writer, pk, 6)["code"] == "stage_not_allowed"
    assert _move(reviewer, pk, 6, expected=5)["status"] == 200
    task = Task.objects.get(kind="soil.stage", stage="6", link_id=str(pk))
    assert task.audience == "lab.soil.review"
    assert task.text.startswith("مراجعة اللوج والحسابات — ")
    assert _move(reviewer, pk, 7)["status"] == 200
    task.refresh_from_db()
    assert task.done_at is not None and task.closed_automatically
    assert _move(writer, pk, 8)["status"] == 200
    # Back to the writer needs a reason.
    refused = api(reviewer).post(f"{URL}projects/{pk}/stage/", {"to": 7}, format="json")
    assert refused.json()["fields"]["note"][0]["code"] == "required"
    assert _move(reviewer, pk, 7, note="ملاحظات")["status"] == 200
    assert _move(writer, pk, 8)["status"] == 200
    assert _move(reviewer, pk, 9)["status"] == 200
    final = Task.objects.get(kind="lab.final_approval", link_id=str(pk))
    assert final.audience == "lab.final_approve"
    assert _move(reviewer, pk, 10)["code"] == "stage_not_allowed"
    assert _move(executive, pk, 10)["status"] == 200
    deliver = api(registrar).post(f"{URL}projects/{pk}/deliver/")
    assert deliver.status_code == 200
    assert deliver.json()["delivered_at"] is not None
    again = api(registrar).post(f"{URL}projects/{pk}/deliver/")
    assert again.json()["code"] == "already_delivered"
    assert AuditEvent.objects.filter(action="soil.stage.changed").count() >= 8


def test_invalid_and_automatic_moves(
    registrar: User, scheduler: User, customer: Customer, rigs: list[Rig]
) -> None:
    pk = register(registrar, customer)["id"]
    assert _move(scheduler, pk, 6)["code"] == "stage_transition_invalid"
    assert _move(scheduler, pk, 4)["code"] == "stage_transition_not_manual"
    assert _move(scheduler, pk, 4, expected=1)["code"] == "stage_changed"
    not_yet = api(registrar).post(f"{URL}projects/{pk}/deliver/")
    assert not_yet.json()["code"] == "stage_transition_invalid"
    _at(pk, Stage.DELIVERY)
    assert api(scheduler).post(f"{URL}projects/{pk}/deliver/").json()["code"] == (
        "stage_not_allowed"
    )


def test_moves_and_stamps_in_the_detail(
    registrar: User,
    reviewer: User,
    executive: User,
    customer: Customer,
    rigs: list[Rig],
) -> None:
    pk = register(registrar, customer)["id"]
    _at(pk, Stage.LOG_REVIEW)
    detail = api(reviewer).get(f"{URL}projects/{pk}/").json()
    assert {m["to"] for m in detail["moves"]} == {5, 7}
    assert detail["stamps"] == []  # only final approvers see who did what
    _move(reviewer, pk, 7)
    stamps = api(executive).get(f"{URL}projects/{pk}/").json()["stamps"]
    assert [s["stage"] for s in stamps] == [1, 2, 6]
    assert stamps[-1]["by"] == "ibrahim تجريبي"


def test_a_step_back_drops_later_stamps(
    registrar: User, reviewer: User, customer: Customer, rigs: list[Rig]
) -> None:
    pk = register(registrar, customer)["id"]
    found = _at(pk, Stage.LOG_REVIEW)
    _move(reviewer, pk, 7)
    workflow.record_event(found, 7, 5, "returned", reviewer)
    workflow.record_event(found, 5, 6, "described", reviewer)
    stamps = workflow.stamps(found)
    assert sorted(stamps) == [1, 2, 5]


def test_events_are_append_only(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    pk = register(registrar, customer)["id"]
    event = StageEvent.objects.filter(soil_project_id=pk).first()
    assert event is not None
    event.note = "changed"
    with pytest.raises(RuntimeError):
        event.save()


def test_system_moves_need_no_permission(
    registrar: User, customer: Customer, rigs: list[Rig]
) -> None:
    pk = register(registrar, customer)["id"]
    moved = workflow.move(None, project(pk), Stage.SITE_WORK, system=True)
    assert moved.stage == Stage.SITE_WORK
