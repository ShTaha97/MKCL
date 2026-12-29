"""The 10-stage soil workflow (P6-T01, D-127).

Each stage belongs to one permission; whoever holds it does that stage's work
and gets its tasks (no named people). A move is one row in `TRANSITIONS`:
forward to the next stage, or back with a reason. Moves that other screens
make (dispatch approval 3→4, the driller's log 4→5, a site problem 4→3) are
`manual=False`: the generic stage endpoint refuses them. From the log on
(stages 5-9) only the real actions move a project forward (D-139 #2): log
approval (`describe`), assigning the writer, the upload, the review and the
final approval (`reports`). The send-backs with a reason stay manual; the
stage endpoint hands 8→7 and 9→8 to `reports`, which keeps their counter.

Every move is an append-only `StageEvent`, closes the tasks of the stage it
leaves and opens the task of the stage it enters.
"""

from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.access.checks import codes_for
from apps.accounts.models import User
from apps.core import audit
from apps.lab import services as lab

from .errors import (
    AlreadyDelivered,
    StageChanged,
    StageNotAllowed,
    TransitionInvalid,
    TransitionNotManual,
    field_error,
)
from .models import SoilProject, Stage, StageEvent

# Who does the work of each stage (D-127).
STAGE_PERMISSION: dict[int, str] = {
    Stage.AGREEMENT: "lab.soil.register",
    Stage.REGISTRATION: "lab.soil.register",
    Stage.SCHEDULING: "lab.soil.dispatch",
    Stage.SITE_WORK: "lab.soil.drill",
    Stage.DESCRIPTION: "lab.soil.describe",
    Stage.LOG_REVIEW: "lab.soil.review",
    Stage.WRITING: "lab.soil.write",
    Stage.REPORT_REVIEW: "lab.soil.review",
    Stage.FINAL_APPROVAL: "lab.final_approve",
    Stage.DELIVERY: "lab.soil.deliver",
}

STAGE_TASK = "soil.stage"
FINAL_TASK = "lab.final_approval"
# Stages whose task the workflow opens. Scheduling has the board; site work
# gets its tasks from the approved dispatch.
_TASK_STAGES = frozenset(
    {
        Stage.REGISTRATION,
        Stage.DESCRIPTION,
        Stage.LOG_REVIEW,
        # Writing: the assigned writer gets their own task (`reports`).
        Stage.REPORT_REVIEW,
        Stage.FINAL_APPROVAL,
        Stage.DELIVERY,
    }
)


@dataclass(frozen=True)
class Transition:
    action: str
    # The permission of the stage being left (forward) or judged (back).
    permission: str
    manual: bool = True
    needs_note: bool = False


_S = Stage
TRANSITIONS: dict[tuple[int, int], Transition] = {
    (_S.AGREEMENT, _S.REGISTRATION): Transition("registered", "lab.soil.register"),
    # A big project waits at registration for its quotation and contract.
    (_S.REGISTRATION, _S.SCHEDULING): Transition("file_opened", "lab.soil.register"),
    (_S.SCHEDULING, _S.SITE_WORK): Transition(
        "dispatched", "lab.soil.dispatch", manual=False
    ),
    (_S.SITE_WORK, _S.SCHEDULING): Transition(
        "returned_to_dispatch", "lab.soil.dispatch", manual=False, needs_note=True
    ),
    (_S.SITE_WORK, _S.DESCRIPTION): Transition(
        "log_submitted", "lab.soil.drill", manual=False
    ),
    (_S.DESCRIPTION, _S.LOG_REVIEW): Transition(
        "described", "lab.soil.describe", manual=False
    ),
    (_S.LOG_REVIEW, _S.DESCRIPTION): Transition(
        "returned_to_description", "lab.soil.review", needs_note=True
    ),
    (_S.LOG_REVIEW, _S.WRITING): Transition(
        "writer_assigned", "lab.soil.review", manual=False
    ),
    (_S.WRITING, _S.REPORT_REVIEW): Transition(
        "report_uploaded", "lab.soil.write", manual=False
    ),
    (_S.REPORT_REVIEW, _S.WRITING): Transition(
        "returned_to_writer", "lab.soil.review", needs_note=True
    ),
    (_S.REPORT_REVIEW, _S.FINAL_APPROVAL): Transition(
        "report_approved", "lab.soil.review", manual=False
    ),
    (_S.FINAL_APPROVAL, _S.REPORT_REVIEW): Transition(
        "final_rejected", "lab.final_approve", needs_note=True
    ),
    (_S.FINAL_APPROVAL, _S.DELIVERY): Transition(
        "final_approved", "lab.final_approve", manual=False
    ),
}


def allowed_moves(user: User, project: SoilProject) -> list[dict[str, Any]]:
    """The manual moves this user may make now, for the screen's buttons."""
    codes = codes_for(user)
    moves = []
    for (start, end), step in TRANSITIONS.items():
        if start == project.stage and step.manual and step.permission in codes:
            moves.append(
                {"to": end, "action": step.action, "needs_note": step.needs_note}
            )
    return moves


def record_event(
    project: SoilProject,
    from_stage: int | None,
    to_stage: int,
    action: str,
    actor: User | None,
    note: str = "",
) -> StageEvent:
    return StageEvent.objects.create(
        soil_project=project,
        from_stage=from_stage,
        to_stage=to_stage,
        action=action,
        actor=actor,
        note=note,
    )


def _client(project: SoilProject) -> str:
    return project.customer.name


def open_stage_task(project: SoilProject, stage: int, actor: User | None) -> None:
    if stage not in _TASK_STAGES:
        return
    kind = FINAL_TASK if stage == Stage.FINAL_APPROVAL else STAGE_TASK
    lab.open_task(
        kind,
        f"{Stage(stage).label} — {project.mg} ({_client(project)})",
        audience=STAGE_PERMISSION[stage],
        link=project,
        stage=str(stage),
        due=timezone.localdate(),
        from_user=actor,
    )


@transaction.atomic
def move(
    actor: User | None,
    project: SoilProject,
    to_stage: int,
    *,
    note: str = "",
    expected: int | None = None,
    system: bool = False,
    request: Any = None,
) -> SoilProject:
    """Moves the project one step. `system=True` for moves other services make
    (they have checked their own permission); otherwise the actor must hold
    the step's permission and the step must be a manual one."""
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    if expected is not None and expected != project.stage:
        raise StageChanged()
    start = project.stage
    step = TRANSITIONS.get((start, to_stage))
    if step is None:
        raise TransitionInvalid()
    if not system:
        if not step.manual:
            raise TransitionNotManual()
        if actor is None or step.permission not in codes_for(actor):
            raise StageNotAllowed()
    note = note.strip()
    if step.needs_note and not note:
        raise field_error("note", "required", "Give the reason for sending it back.")
    project.stage = to_stage
    project.save(update_fields=["stage", "updated_at"])
    record_event(project, start, to_stage, step.action, actor, note)
    lab.close_tasks_for(project, str(start))
    open_stage_task(project, to_stage, actor)
    audit.record(
        "soil.stage.changed",
        actor=actor,
        request=request,
        target=project,
        before={"stage": start},
        after={"stage": to_stage},
        meta={"action": step.action, "note": note},
    )
    return project


@transaction.atomic
def deliver(actor: User, project: SoilProject, *, request: Any = None) -> SoilProject:
    """Stage 10 done: archived and handed to the client."""
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    if project.stage != Stage.DELIVERY:
        raise TransitionInvalid()
    if project.delivered_at is not None:
        raise AlreadyDelivered()
    if STAGE_PERMISSION[Stage.DELIVERY] not in codes_for(actor):
        raise StageNotAllowed()
    project.delivered_at = timezone.now()
    project.save(update_fields=["delivered_at", "updated_at"])
    record_event(project, Stage.DELIVERY, Stage.DELIVERY, "delivered", actor)
    lab.close_tasks_for(project, str(Stage.DELIVERY))
    audit.record(
        "soil.stage.changed",
        actor=actor,
        request=request,
        target=project,
        meta={"action": "delivered"},
    )
    return project


def stamps(project: SoilProject) -> dict[int, dict[str, Any]]:
    """Who passed each stage and when (the old `sd[n]`); a step back drops the
    later stamps."""
    result: dict[int, dict[str, Any]] = {}
    for event in project.stage_events.select_related("actor").order_by("at", "pk"):
        start, end = event.from_stage, event.to_stage
        if start is None:
            continue
        who = event.actor.display_name or event.actor.username if event.actor else ""
        if end > start:
            for stage in range(start, end):
                result[stage] = {"by": who, "at": event.at}
        elif end < start:
            for stage in [s for s in result if s >= end]:
                del result[stage]
        elif event.action == "delivered":
            result[end] = {"by": who, "at": event.at}
    return result
