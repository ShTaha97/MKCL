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


def test_the_office_path_moves_only_through_its_actions(
    registrar: User,
    reviewer: User,
    writer: User,
    executive: User,
    customer: Customer,
    rigs: list[Rig],
) -> None:
    """D-139 #2: stages 5-9 move forward only through their real actions
    (tested in test_office); the stage endpoint keeps the send-backs."""
    pk = register(registrar, customer)["id"]
    for stage, user in (
        (Stage.DESCRIPTION, reviewer),
        (Stage.LOG_REVIEW, reviewer),
        (Stage.WRITING, writer),
        (Stage.REPORT_REVIEW, reviewer),
        (Stage.FINAL_APPROVAL, executive),
    ):
        _at(pk, stage)
        refused = _move(user, pk, stage + 1)
        assert refused["code"] == "stage_transition_not_manual", stage
        assert api(user).get(f"{URL}projects/{pk}/").json()["moves"] in (
            [],
            [
                {
                    "to": stage - 1,
                    "action": "returned_to_description",
                    "needs_note": True,
                }
            ],
            [{"to": stage - 1, "action": "returned_to_writer", "needs_note": True}],
            [{"to": stage - 1, "action": "final_rejected", "needs_note": True}],
        )
    # A send-back with a reason stays (6→5).
    _at(pk, Stage.LOG_REVIEW)
    blank = api(reviewer).post(f"{URL}projects/{pk}/stage/", {"to": 5}, format="json")
    assert blank.json()["fields"]["note"][0]["code"] == "required"
    assert _move(writer, pk, 5, note="x")["code"] == "stage_not_allowed"
    assert _move(reviewer, pk, 5, note="أعد التوصيف")["status"] == 200
    task = Task.objects.get(kind="soil.stage", stage="5", link_id=str(pk))
    assert task.audience == "lab.soil.describe"
    # Delivery (stage 10) is still its own action.
    _at(pk, Stage.DELIVERY)
    deliver = api(registrar).post(f"{URL}projects/{pk}/deliver/")
    assert deliver.status_code == 200
    assert deliver.json()["delivered_at"] is not None
    again = api(registrar).post(f"{URL}projects/{pk}/deliver/")
    assert again.json()["code"] == "already_delivered"
    assert AuditEvent.objects.filter(action="soil.stage.changed").count() >= 2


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
    assert {m["to"] for m in detail["moves"]} == {5}
    assert detail["stamps"] == []  # only final approvers see who did what
    workflow.move(reviewer, project(pk), Stage.WRITING, system=True)
    stamps = api(executive).get(f"{URL}projects/{pk}/").json()["stamps"]
    assert [s["stage"] for s in stamps] == [1, 2, 6]
    assert stamps[-1]["by"] == "ibrahim تجريبي"


def test_a_step_back_drops_later_stamps(
    registrar: User, reviewer: User, customer: Customer, rigs: list[Rig]
) -> None:
    pk = register(registrar, customer)["id"]
    found = _at(pk, Stage.LOG_REVIEW)
    workflow.move(reviewer, found, Stage.WRITING, system=True)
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
