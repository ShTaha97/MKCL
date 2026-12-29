"""P1-T11: `manage.py e2e_seed` (D-078). Written first, by Opus.

Creates or resets the accounts the end-to-end tests sign in with, in the local
development database only:
- refuses (CommandError) unless settings.DEBUG is on;
- `e2e_admin`: a superuser (both sections, every permission);
- `e2e_barcode`, `e2e_engineer`, `e2e_final`: each holds exactly one seeded barcode
  role (manager, engineer, final approver), so the approval chain has its people;
- `e2e_lab`, `e2e_labfinal` (P7): the lab manager and the lab executive, for the
  soil lifecycle from registration to the issued report;
- `e2e_tech` (P8): the level-receipt technician;
- every run sets fresh random passwords (set_password, so old sessions end), and
  makes both accounts active with must_change_password False;
- prints only JSON to stdout: {name: {"username", "password"}} for each of them;
- never touches any other account;
- `--token NUMBER` prints the verification token of a report an e2e account added,
  and of no other report; a soil project's MG number gives its soil report's token.
"""

import json
from io import StringIO
from typing import Any

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.management import CommandError, call_command

from apps.access.models import Role, RoleAssignment
from apps.accounts.models import User
from apps.barcode.models import Report, ReportType
from apps.master.models import Customer, Project
from apps.soil.models import SoilProject, SoilReport
from apps.soil.reports import new_token

pytestmark = pytest.mark.django_db

GOOD = "Granite-Slab-Window-3"
ROLES = {
    "barcode": "barcode_manager",
    "engineer": "barcode_engineer",
    "final": "barcode_final_approver",
    "lab": "lab_manager",
    "labfinal": "lab_executive",
    "tech": "receipt_technician",
}
NAMES = {"admin", *ROLES}


def seed() -> dict[str, dict[str, str]]:
    out = StringIO()
    call_command("e2e_seed", stdout=out)
    data: dict[str, dict[str, str]] = json.loads(out.getvalue())
    return data


def test_refuses_outside_development(settings: Any) -> None:
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("e2e_seed", stdout=StringIO())
    assert not User.objects.filter(username__startswith="e2e_").exists()


def test_creates_the_accounts(settings: Any) -> None:
    settings.DEBUG = True
    data = seed()
    assert set(data) == NAMES

    for name in NAMES:
        user = User.objects.get(username=f"e2e_{name}")
        assert data[name]["username"] == user.username
        assert user.check_password(data[name]["password"])
        assert user.is_superuser == (name == "admin")
        assert user.is_active
        assert not user.must_change_password
        validate_password(data[name]["password"])

        roles = RoleAssignment.objects.filter(user=user)
        held = list(roles.values_list("role", flat=True))
        expected = [Role.objects.get(key=ROLES[name]).pk] if name in ROLES else []
        assert held == expected


def test_a_second_run_resets_them(settings: Any) -> None:
    settings.DEBUG = True
    first = seed()
    barcode = User.objects.get(username="e2e_barcode")
    barcode.is_active = False
    barcode.must_change_password = True
    barcode.save()
    RoleAssignment.objects.filter(user=barcode).delete()
    version = barcode.password_version

    second = seed()
    assert second["barcode"]["password"] != first["barcode"]["password"]
    barcode.refresh_from_db()
    assert barcode.is_active
    assert not barcode.must_change_password
    assert barcode.password_version > version
    assert RoleAssignment.objects.filter(user=barcode).count() == 1
    assert User.objects.filter(username__startswith="e2e_").count() == len(NAMES)


def test_never_touches_other_accounts(settings: Any) -> None:
    settings.DEBUG = True
    other = User.objects.create_user("nora", "nora@example.com", GOOD)
    before = (other.password, other.password_version, other.is_active)
    seed()
    other.refresh_from_db()
    assert (other.password, other.password_version, other.is_active) == before


def add_report(number: str, creator: User) -> Report:
    customer = Customer.objects.create(code=number, name="TEST customer")
    return Report.objects.create(
        number=number,
        type=ReportType.objects.create(name=number, code=number),
        project=Project.objects.create(name="TEST project", customer=customer),
        created_by=creator,
    )


def token_of(number: str) -> str:
    out = StringIO()
    call_command("e2e_seed", token=number, stdout=out)
    token: str = json.loads(out.getvalue())["token"]
    return token


def test_prints_the_token_of_an_e2e_report_only(settings: Any) -> None:
    settings.DEBUG = True
    seed()
    mine = add_report("TST-1", User.objects.get(username="e2e_barcode"))
    add_report("TST-2", User.objects.create_user("nora", "nora@example.com", GOOD))
    password = User.objects.get(username="e2e_barcode").password

    assert token_of("TST-1") == mine.token
    with pytest.raises(CommandError):
        token_of("TST-2")
    # Asking for a token resets nothing.
    assert User.objects.get(username="e2e_barcode").password == password


def add_soil_report(creator: User) -> SoilReport:
    customer = Customer.objects.create(code=f"C-{creator.pk}", name="TEST customer")
    project = SoilProject.objects.create(
        mg=f"TEST-{creator.pk}", customer=customer, is_trial=True, created_by=creator
    )
    return SoilReport.objects.create(soil_project=project, token=new_token())


def test_prints_the_token_of_an_e2e_soil_report_only(settings: Any) -> None:
    settings.DEBUG = True
    seed()
    mine = add_soil_report(User.objects.get(username="e2e_lab"))
    theirs = add_soil_report(User.objects.create_user("nora", "nora@example.com", GOOD))

    assert token_of(mine.soil_project.mg) == mine.token
    with pytest.raises(CommandError):
        token_of(theirs.soil_project.mg)
