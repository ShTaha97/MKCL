"""P5-T01: alerts by department, dedupe key and the 24 h red mark (computed on read)."""

import datetime

import pytest
from django.utils import timezone

from apps.access.tests.conftest import client_for
from apps.accounts.models import User
from apps.lab import services
from apps.lab.departments import departments_for
from apps.lab.models import Alert

pytestmark = pytest.mark.django_db

URL = "/api/v1/lab/alerts/"


def test_departments_follow_permissions() -> None:
    assert departments_for(frozenset({"lab.soil.drill"})) == ["soil"]
    assert departments_for(frozenset({"lab.concrete.pour", "lab.finance.manage"})) == [
        "concrete",
        "finance",
    ]
    assert departments_for(frozenset({"lab.access"})) == []


def test_raise_alert_validates() -> None:
    with pytest.raises(ValueError, match="department"):
        services.raise_alert("nope", "bad", "x")
    with pytest.raises(ValueError, match="level"):
        services.raise_alert("soil", "loud", "x")


def test_dedupe_key_updates_the_open_alert_and_keeps_since() -> None:
    first = services.raise_alert("soil", "warn", "قديم", key="pay:MG-1")
    since = first.since
    second = services.raise_alert("soil", "bad", "جديد", key="pay:MG-1")
    assert first.pk == second.pk
    second.refresh_from_db()
    assert (second.text, second.level, second.since) == ("جديد", "bad", since)
    assert services.resolve_alerts("pay:MG-1") == 1
    third = services.raise_alert("soil", "warn", "مرة أخرى", key="pay:MG-1")
    assert third.pk != first.pk


def test_who_sees_what(
    manager: User, driller: User, concrete: User, registrar: User
) -> None:
    services.raise_alert("soil", "warn", "تربة")
    services.raise_alert("concrete", "info", "خرسانة")
    services.raise_alert("asphalt", "info", "أسفلت", recipients=[registrar])

    def texts(user: User) -> set[str]:
        return {alert["text"] for alert in client_for(user).get(URL).json()}

    assert texts(manager) == {"تربة", "خرسانة", "أسفلت"}
    assert texts(driller) == {"تربة"}
    assert texts(concrete) == {"خرسانة"}
    assert texts(registrar) == {"تربة", "أسفلت"}


def test_red_after_24_hours_or_when_bad(driller: User) -> None:
    services.raise_alert("soil", "warn", "حديث")
    old = services.raise_alert("soil", "info", "قديم")
    Alert.objects.filter(pk=old.pk).update(
        since=timezone.now() - datetime.timedelta(hours=25)
    )
    services.raise_alert("soil", "bad", "سيئ")
    body = {a["text"]: a for a in client_for(driller).get(URL).json()}
    assert body["حديث"]["red"] is False
    assert body["قديم"]["red"] is True
    assert body["سيئ"]["red"] is True
    assert body["حديث"]["department_label"] == "دراسات التربة"


def test_managers_resolve(manager: User, driller: User) -> None:
    alert = services.raise_alert("soil", "warn", "x")
    assert client_for(driller).post(f"{URL}{alert.pk}/resolve/").status_code == 403
    assert client_for(manager).post(f"{URL}{alert.pk}/resolve/").status_code == 204
    assert client_for(manager).post(f"{URL}{alert.pk}/resolve/").status_code == 409
    assert client_for(manager).get(URL).json() == []
