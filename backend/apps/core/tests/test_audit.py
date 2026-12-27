"""P1-T04: the append-only audit log (D-052, D-054, architecture §5).

`apps.core.audit.record(action, *, actor=None, request=None, target=None,
before=None, after=None, meta=None) -> AuditEvent`
- `action` must be one of `apps.core.audit.ACTIONS`, else ValueError.
- `request` supplies the IP (REMOTE_ADDR) and, when `actor` is not given and the
  request is signed in, the actor.
- `target` is a model instance: stored as `target_type` ("app_label.model") and
  `target_id` (str of the pk).
- The actor is stored as `actor_id` plus `actor_label` (the username at the
  time), with no foreign key, so the row never has to change.
The table refuses UPDATE and DELETE at the database level (a trigger).
"""

import pytest
from django.db import DatabaseError, transaction
from django.test import RequestFactory

from apps.accounts.models import User
from apps.core.audit import ACTIONS, record
from apps.core.models import AuditEvent

pytestmark = pytest.mark.django_db


@pytest.fixture
def nora() -> User:
    return User.objects.create_user("nora")


def test_record_stores_everything(nora: User) -> None:
    target = User.objects.create_user("target")
    event = record(
        "access.user_roles.changed",
        actor=nora,
        target=target,
        before={"roles": []},
        after={"roles": ["driller"]},
        meta={"note": "x"},
    )
    event.refresh_from_db()
    assert event.action == "access.user_roles.changed"
    assert event.actor_id == nora.pk
    assert event.actor_label == "nora"
    assert event.target_type == "accounts.user"
    assert event.target_id == str(target.pk)
    assert event.before == {"roles": []}
    assert event.after == {"roles": ["driller"]}
    assert event.meta == {"note": "x"}
    assert event.at is not None
    assert event.ip is None


def test_request_supplies_ip_and_actor(nora: User) -> None:
    request = RequestFactory().get("/", REMOTE_ADDR="203.0.113.5")
    request.user = nora
    event = record("auth.logout", request=request)
    assert event.ip == "203.0.113.5"
    assert event.actor_id == nora.pk


def test_anonymous_request_has_no_actor() -> None:
    from django.contrib.auth.models import AnonymousUser

    request = RequestFactory().get("/", REMOTE_ADDR="203.0.113.5")
    request.user = AnonymousUser()
    event = record("auth.login.failed", request=request, meta={"login": "ghost"})
    assert event.actor_id is None
    assert event.actor_label == ""


def test_unknown_actions_are_refused() -> None:
    with pytest.raises(ValueError):
        record("auth.login.succeded")


def test_the_action_catalogue_covers_the_security_trail() -> None:
    assert {
        "auth.login.succeeded",
        "auth.login.failed",
        "auth.login.throttled",
        "auth.logout",
        "auth.password.changed",
        "auth.password.temporary_set",
        "accounts.superuser.created",
        "access.role.created",
        "access.role.updated",
        "access.role.deleted",
        "access.user_roles.changed",
        "secrets.set",
        "secrets.deleted",
    } <= ACTIONS


def test_the_actor_label_survives_a_rename(nora: User) -> None:
    event = record("auth.logout", actor=nora)
    nora.username = "nora2"
    nora.save()
    event.refresh_from_db()
    assert event.actor_label == "nora"


# --- Append-only, enforced by the database --------------------------------------


def test_rows_cannot_be_updated(nora: User) -> None:
    event = record("auth.logout", actor=nora)
    with pytest.raises(DatabaseError), transaction.atomic():
        AuditEvent.objects.filter(pk=event.pk).update(action="auth.login.succeeded")


def test_rows_cannot_be_saved_again(nora: User) -> None:
    event = record("auth.logout", actor=nora)
    event.action = "auth.login.succeeded"
    with pytest.raises(DatabaseError), transaction.atomic():
        event.save()


def test_rows_cannot_be_deleted(nora: User) -> None:
    event = record("auth.logout", actor=nora)
    with pytest.raises(DatabaseError), transaction.atomic():
        AuditEvent.objects.filter(pk=event.pk).delete()
    with pytest.raises(DatabaseError), transaction.atomic():
        event.delete()
    assert AuditEvent.objects.filter(pk=event.pk).exists()


def test_deleting_a_user_leaves_their_events(nora: User) -> None:
    record("auth.logout", actor=nora)
    nora.delete()
    assert AuditEvent.objects.filter(actor_label="nora").count() == 1
