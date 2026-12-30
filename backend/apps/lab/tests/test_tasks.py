"""P5-T01: typed tasks (D-123) and the «لوحة اليوم» API."""

import datetime

import pytest

from apps.access.tests.conftest import client_for
from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.lab import services
from apps.lab.models import Task
from apps.master import services as master
from apps.master.models import Customer

pytestmark = pytest.mark.django_db

URL = "/api/v1/lab/"


@pytest.fixture
def record(manager: User) -> Customer:
    return master.create_customer(manager, {"name": "عميل تجريبي"})


def test_open_task_needs_one_owner_and_a_known_kind(driller: User) -> None:
    with pytest.raises(ValueError, match="kind"):
        services.open_task("nope", "x", assignee=driller)
    with pytest.raises(ValueError, match="exactly one"):
        services.open_task("manual", "x")
    with pytest.raises(ValueError, match="exactly one"):
        services.open_task("manual", "x", assignee=driller, audience="lab.access")
    with pytest.raises(ValueError, match="permission"):
        services.open_task("manual", "x", audience="lab.nope")


def test_linked_tasks_are_not_doubled_and_close_themselves(
    executive: User, manager: User, record: Customer
) -> None:
    first = services.open_task(
        "lab.final_approval",
        "اعتماد نهائي للمشروع",
        audience="lab.final_approve",
        link=record,
        stage="9",
    )
    again = services.open_task(
        "lab.final_approval",
        "اعتماد نهائي للمشروع",
        audience="lab.final_approve",
        link=record,
        stage="9",
    )
    assert first.pk == again.pk
    assert first.from_label == "النظام"
    other_stage = services.open_task(
        "manual", "x", assignee=manager, link=record, stage="8"
    )
    # The executive holds lab.final_approve; the manager does not (D-123).
    assert list(services.my_tasks(executive)) == [first]
    assert first not in services.my_tasks(manager)

    assert services.close_tasks_for(record, "9") == 1
    first.refresh_from_db()
    assert first.done_at is not None and first.closed_automatically
    assert services.close_tasks_for(record) == 1
    other_stage.refresh_from_db()
    assert other_stage.done_at is not None


def test_assign_and_finish_through_the_api(manager: User, driller: User) -> None:
    api = client_for(manager)
    due = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    response = api.post(
        f"{URL}tasks/",
        {"assignee": driller.pk, "text": " راجع الموقع ", "due": due},
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["text"] == "راجع الموقع"
    assert body["from_label"] == manager.display_name
    assert body["overdue"] is True
    assert AuditEvent.objects.filter(action="lab.task.created").exists()

    mine = client_for(driller).get(f"{URL}tasks/").json()["results"]
    assert [task["id"] for task in mine] == [body["id"]]
    team = api.get(f"{URL}tasks/?scope=team").json()["results"]
    assert [task["id"] for task in team] == [body["id"]]
    assert client_for(driller).get(f"{URL}tasks/?scope=team").json()["results"] == []

    response = client_for(driller).post(f"{URL}tasks/{body['id']}/done/")
    assert response.status_code == 200
    assert response.json()["done_at"] is not None
    again = client_for(driller).post(f"{URL}tasks/{body['id']}/done/")
    assert again.status_code == 409
    assert again.json()["code"] == "already_closed"
    done = client_for(driller).get(f"{URL}tasks/?scope=done").json()["results"]
    assert [task["id"] for task in done] == [body["id"]]


def test_only_assigners_assign_and_only_to_lab_members(
    manager: User, driller: User, outsider: User
) -> None:
    response = client_for(driller).post(
        f"{URL}tasks/", {"assignee": manager.pk, "text": "x"}, format="json"
    )
    assert response.status_code == 403
    response = client_for(manager).post(
        f"{URL}tasks/", {"assignee": outsider.pk, "text": "x"}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["fields"]["assignee"][0]["code"] == "not_lab_member"


def test_others_tasks_are_hidden(manager: User, driller: User, concrete: User) -> None:
    task = services.open_task("manual", "x", assignee=driller)
    assert client_for(concrete).post(f"{URL}tasks/{task.pk}/done/").status_code == 404
    # A manager may close anyone's task.
    assert client_for(manager).post(f"{URL}tasks/{task.pk}/done/").status_code == 200


def test_finish_refuses_a_task_not_owned(driller: User, concrete: User) -> None:
    task = services.open_task("manual", "x", assignee=driller)
    with pytest.raises(services.NotYours):
        services.finish_task(concrete, task)


def test_assignees_lists_active_lab_members(
    manager: User, driller: User, outsider: User
) -> None:
    driller2 = User.objects.create_user("gone", is_active=False)
    response = client_for(manager).get(f"{URL}assignees/")
    ids = {person["id"] for person in response.json()}
    assert {manager.pk, driller.pk} <= ids
    assert outsider.pk not in ids and driller2.pk not in ids
    assert client_for(driller).get(f"{URL}assignees/").status_code == 403


def test_today_board(manager: User, driller: User) -> None:
    services.open_task("manual", "لي", assignee=driller)
    services.raise_alert("soil", "warn", "تنبيه تربة")
    body = client_for(driller).get(f"{URL}today/").json()
    assert [task["text"] for task in body["my_tasks"]] == ["لي"]
    assert body["team_tasks"] is None
    assert [alert["text"] for alert in body["alerts"]] == ["تنبيه تربة"]
    assert body["cards"] == []
    body = client_for(manager).get(f"{URL}today/").json()
    assert [task["text"] for task in body["team_tasks"]] == ["لي"]


def test_today_cards_hook(driller: User) -> None:
    def card(user: User) -> list[dict[str, object]]:
        return [{"kind": "receipts.morning", "data": {"count": 2}}]

    services.register_today_card(card)
    services.register_today_card(card)
    try:
        body = client_for(driller).get(f"{URL}today/").json()
        assert body["cards"] == [{"kind": "receipts.morning", "data": {"count": 2}}]
    finally:
        services._TODAY_CARDS.remove(card)


def test_lab_access_is_required(outsider: User) -> None:
    assert client_for(outsider).get(f"{URL}today/").status_code == 403
    assert client_for(outsider).get(f"{URL}tasks/").status_code == 403


def test_task_link_type_is_shown(manager: User, record: Customer) -> None:
    task = services.open_task("manual", "x", assignee=manager, link=record)
    body = client_for(manager).get(f"{URL}tasks/").json()["results"]
    assert body[0]["link_type"] == "customer"
    assert body[0]["link_id"] == str(record.pk)
    assert Task.objects.get(pk=task.pk).stage == ""
