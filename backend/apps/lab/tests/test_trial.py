"""P5-T05: trial records (D-126): own numbers, "delete all" typed «حذف»."""

import pytest
from django.db import transaction

from apps.access.tests.conftest import client_for, grant
from apps.accounts.models import User
from apps.core import trial
from apps.core.models import AuditEvent
from apps.lab import services
from apps.lab.models import InboxItem, Task

pytestmark = pytest.mark.django_db

URL = "/api/v1/lab/trial/"


@pytest.fixture
def admin() -> User:
    user = User.objects.create_user("sysadmin")
    grant(user, "administrator")
    return user


def test_trial_numbers_have_their_own_counters() -> None:
    with transaction.atomic():
        assert trial.trial_number("TEST") == "TEST-001"
        assert trial.trial_number("TEST") == "TEST-002"
        assert trial.trial_number("RC9") == "RC-9001"
    with pytest.raises(LookupError):
        trial.trial_number("MG")


def test_register_needs_the_flag() -> None:
    with pytest.raises(ValueError, match="is_trial"):
        trial.register(Task)
    assert "lab.inboxitem" in trial.registered()


def test_delete_all_trial_records(admin: User, registrar: User) -> None:
    real = InboxItem.objects.create(text="حقيقي")
    fake = InboxItem.objects.create(text="تجريبي", is_trial=True)
    linked = services.open_task("manual", "مهمة تجريبية", assignee=registrar, link=fake)
    kept = services.open_task("manual", "مهمة", assignee=registrar, link=real)
    services.raise_alert("soil", "info", "تنبيه تجريبي", record=fake)

    api = client_for(admin)
    assert api.get(URL).json() == {"counts": {"lab.inboxitem": 1}}
    wrong = api.post(URL, {"confirm": "نعم"}, format="json")
    assert wrong.status_code == 400
    assert wrong.json()["fields"]["confirm"][0]["code"] == "confirm_word"

    response = api.post(URL, {"confirm": "حذف"}, format="json")
    assert response.json() == {"deleted": {"lab.inboxitem": 1}}
    assert list(InboxItem.objects.all()) == [real]
    assert not Task.objects.filter(pk=linked.pk).exists()
    assert Task.objects.filter(pk=kept.pk).exists()
    event = AuditEvent.objects.get(action="trial.deleted")
    assert event.meta == {"deleted": {"lab.inboxitem": 1}, "linked": 2}


def test_trial_delete_needs_the_admin_code(manager: User) -> None:
    assert client_for(manager).get(URL).status_code == 403
    assert client_for(manager).post(URL, {"confirm": "حذف"}).status_code == 403
