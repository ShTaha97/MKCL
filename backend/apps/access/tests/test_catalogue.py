"""P1-T03: the permission catalogue and default roles are well-formed (D-049)."""

import re

from apps.access.catalogue import CATALOGUE, CODES, MODULES
from apps.access.seed import SEEDED_ROLES

CODE = re.compile(r"^[a-z]+(\.[a-z_]+){1,2}$")


def test_codes_are_unique_and_well_formed() -> None:
    codes = [p.code for p in CATALOGUE]
    assert len(codes) == len(set(codes))
    for code in codes:
        assert CODE.match(code), code


def test_every_code_belongs_to_a_known_module_and_has_both_labels() -> None:
    for spec in CATALOGUE:
        assert spec.module in MODULES
        assert spec.label_en.strip()
        assert spec.label_ar.strip()


def test_seeded_roles_use_only_catalogue_codes() -> None:
    for role in SEEDED_ROLES:
        assert role.permissions, role.key
        assert role.permissions <= CODES, role.permissions - CODES


def test_seeded_role_keys_and_names_are_unique() -> None:
    for attribute in ("key", "name_en", "name_ar"):
        values = [getattr(role, attribute) for role in SEEDED_ROLES]
        assert len(values) == len(set(values)), attribute


def test_every_old_account_flag_has_exactly_one_role() -> None:
    """The importer (Phase 12) maps old flags to these (D-042)."""
    legacy = [role.legacy_key for role in SEEDED_ROLES if role.legacy_key]
    assert sorted(legacy) == sorted(
        ["bcr:0", "bcr:2", "bcr:3", "bcr:4", "bcr:5", "bcfull", "final", "lab"]
    )


def by_key(key: str) -> frozenset[str]:
    return next(role.permissions for role in SEEDED_ROLES if role.key == key)


def test_barcode_engineer_matches_the_spec() -> None:
    """Spec §3.2: own reports only, no new customers, customer IDs hidden."""
    engineer = by_key("barcode_engineer")
    assert engineer == {"barcode.access", "barcode.report.create"}


def test_barcode_managers_see_all_and_the_accountant_is_not_a_manager() -> None:
    for key in ("barcode_approver", "barcode_department_manager", "barcode_manager"):
        assert {"barcode.report.view_all", "barcode.report.manage"} <= by_key(key)
    accountant = by_key("barcode_accountant")
    assert "barcode.report.view_all" in accountant
    assert "barcode.report.manage" not in accountant


def test_final_approvers_are_also_full_users() -> None:
    assert by_key("barcode_full") < by_key("barcode_final_approver")
    assert "barcode.report.final_approve" in by_key("barcode_final_approver")
    assert "barcode.report.final_approve" not in by_key("barcode_full")


def test_nobody_but_admins_sees_deleted_reports() -> None:
    for role in SEEDED_ROLES:
        assert "barcode.report.view_deleted" not in role.permissions


def test_writers_drillers_and_technicians_do_not_see_money() -> None:
    for key in (
        "soil_writer",
        "driller",
        "field_technician",
        "receipt_technician",
        "concrete_pouring",
        "concrete_receiving",
        "concrete_coding",
        "concrete_storage",
        "concrete_crushing",
    ):
        assert "lab.money.view" not in by_key(key), key


def test_only_the_executive_gives_lab_final_approval() -> None:
    holders = {r.key for r in SEEDED_ROLES if "lab.final_approve" in r.permissions}
    assert holders == {"lab_executive"}


def test_admin_codes_are_only_in_the_administrator_role() -> None:
    for role in SEEDED_ROLES:
        admin_codes = {c for c in role.permissions if c.startswith("admin.")}
        if role.key == "administrator":
            assert admin_codes == {c for c in CODES if c.startswith("admin.")}
        else:
            assert not admin_codes, role.key


def test_soil_staff_hold_the_master_data_rights_their_duty_needs() -> None:
    """D-140: dispatch approval needs approved plots; registration may add a
    customer while registering."""
    approvers = {r.key for r in SEEDED_ROLES if "master.plot.approve" in r.permissions}
    assert {"soil_scheduling", "lab_manager"} <= approvers
    adders = {r.key for r in SEEDED_ROLES if "master.customer.create" in r.permissions}
    assert {"soil_registration", "lab_manager"} <= adders
