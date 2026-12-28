"""The stored search keys follow edits, and an empty query key matches nothing."""

import pytest

from apps.accounts.models import User
from apps.master import search, services
from apps.master.models import EngineeringOffice, Plot, Project

pytestmark = pytest.mark.django_db


def test_keys_follow_edits() -> None:
    actor = User.objects.create_user("seed")
    customer = services.create_customer(actor, {"name": "سالم"})
    office = services.create_office(actor, {"name": "مكتب قديم"})
    plot = services.create_plot(actor, {"plan": "3412", "plot_number": "7"})
    project = services.create_project(actor, {"name": "فيلا", "customer": customer})

    services.update_office(actor, office, {"name": "مكتب الإعمار"})
    services.update_plot(actor, plot, {"district": "العزيزيّة"})
    services.set_owner(actor, plot, "أحمد")
    services.update_project(actor, project, {"name": "عمارة"})

    assert search.offices(EngineeringOffice.objects.all(), "الاعمار").exists()
    for query in ["العزيزيه", "احمد", "٣٤١٢", "3412#7"]:
        assert search.plots(Plot.objects.all(), query).exists(), query
    assert search.projects(Project.objects.all(), "عماره").exists()


def test_a_query_of_only_marks_matches_nothing() -> None:
    actor = User.objects.create_user("seed")
    services.create_office(actor, {"name": "مكتب"})
    assert not search.offices(EngineeringOffice.objects.all(), "ـ").exists()
