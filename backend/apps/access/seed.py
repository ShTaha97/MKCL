"""Default roles (D-039, D-042, D-047, D-048). Roles only: nobody holds them.

`sync_permissions` creates each role once, by `key`. After that the role belongs
to the admins: later syncs never overwrite their edits. `legacy_key` is what the
importer (Phase 12) maps old account flags to:
`bcr:<n>` = barcode role n, `bcfull` = full rights, `final` = old id 8 (executive
director), `lab` = the lab flag. Superusers need no role: they have every code.
"""

from dataclasses import dataclass

from .catalogue import CODES


@dataclass(frozen=True)
class RoleSpec:
    key: str
    name_en: str
    name_ar: str
    permissions: frozenset[str]
    legacy_key: str = ""


def codes(*items: str) -> frozenset[str]:
    return frozenset(items)


LAB_ALL = frozenset(c for c in CODES if c.startswith("lab."))

BARCODE_MANAGER = codes(
    "barcode.access",
    "barcode.report.view_all",
    "barcode.report.create",
    "barcode.report.manage",
    "master.customer.create",
    "master.customer.view_ids",
)
BARCODE_FULL = codes(
    "barcode.report.edit_people",
    "barcode.report.replace_file",
    "barcode.report.view_versions",
    "barcode.report.delete",
    "master.customer.edit",
    "master.project.delete",
    "master.office.manage",
    "barcode.type.manage",
)

SEEDED_ROLES: tuple[RoleSpec, ...] = (
    # --- Administration ---------------------------------------------------------
    RoleSpec(
        "administrator",
        "Administrator",
        "مدير النظام",
        frozenset(c for c in CODES if c.startswith("admin.")),
    ),
    # --- Barcode (spec §3.2; numbers kept from the old system) ------------------
    RoleSpec(
        "barcode_approver",
        "Barcode: approver",
        "الباركود: المعتمد",
        BARCODE_MANAGER,
        "bcr:0",
    ),
    RoleSpec(
        "barcode_department_manager",
        "Barcode: department manager",
        "الباركود: مدير قسم",
        BARCODE_MANAGER,
        "bcr:2",
    ),
    RoleSpec(
        "barcode_accountant",
        "Barcode: accountant",
        "الباركود: محاسب",
        BARCODE_MANAGER - {"barcode.report.manage"},
        "bcr:3",
    ),
    RoleSpec(
        "barcode_engineer",
        "Barcode: engineer",
        "الباركود: مهندس",
        codes("barcode.access", "barcode.report.create"),
        "bcr:4",
    ),
    RoleSpec(
        "barcode_manager",
        "Barcode: manager",
        "الباركود: مدير",
        BARCODE_MANAGER,
        "bcr:5",
    ),
    RoleSpec(
        "barcode_full",
        "Barcode: full rights",
        "الباركود: صلاحيات كاملة",
        BARCODE_FULL,
        "bcfull",
    ),
    RoleSpec(
        "barcode_final_approver",
        "Barcode: final approver",
        "الباركود: الاعتماد النهائي",
        # Final users are also "full" users (spec §3.2).
        BARCODE_FULL
        | codes(
            "barcode.access",
            "barcode.report.view_all",
            "barcode.report.final_approve",
            "barcode.report.restamp",
        ),
        "final",
    ),
    # --- Lab, by duty (spec §3.3, D-047) ----------------------------------------
    RoleSpec(
        "lab_access", "Lab access", "الدخول إلى المختبر", codes("lab.access"), "lab"
    ),
    RoleSpec(
        "lab_manager",
        "Lab manager",
        "مدير المختبر",
        (LAB_ALL - {"lab.final_approve"})
        | codes("master.plot.edit", "master.plot.approve", "master.customer.create"),
    ),
    RoleSpec(
        "lab_executive",
        "Lab: executive (final approval)",
        "المختبر: الاعتماد النهائي",
        codes(
            "lab.access",
            "lab.final_approve",
            "lab.alerts.view_all",
            "lab.tasks.assign",
            "lab.money.view",
            "lab.soil.view",
            "lab.settings.manage",
            "master.plot.approve",
            # The final list of level-receipt letters (D-143 #3).
            "lab.receipts.view",
            # Assign sample tests, approve extra tests, issue (D-147 #1).
            "lab.samples.manage",
            "lab.samples.approve",
        ),
    ),
    RoleSpec(
        "soil_registration",
        "Soil: project registration",
        "التربة: تسجيل المشاريع",
        codes(
            "lab.access",
            "lab.soil.view",
            "lab.soil.register",
            "lab.soil.deliver",
            "lab.money.view",
            "lab.inbox.manage",
            "master.customer.create",
            "master.plot.edit",
            # They registered level receipts in the old system (D-143 #3).
            "lab.receipts.register",
        ),
    ),
    RoleSpec(
        "soil_scheduling",
        "Soil: scheduling",
        "التربة: الجدولة والتوزيع",
        codes(
            "lab.access",
            "lab.soil.view",
            "lab.soil.dispatch",
            "lab.money.view",
            # The dispatch approval needs every stop's plot approved (D-140).
            "master.plot.approve",
            "lab.receipts.register",
        ),
    ),
    RoleSpec(
        "soil_description",
        "Soil: description",
        "التربة: التوصيف والتوصيات",
        codes("lab.access", "lab.soil.view", "lab.soil.describe"),
    ),
    RoleSpec(
        "soil_review",
        "Soil: review",
        "التربة: المراجعة والحسابات",
        codes(
            "lab.access",
            "lab.soil.view",
            "lab.soil.describe",
            "lab.soil.review",
            "lab.soil.calculate",
            "lab.money.view",
            "master.plot.approve",
            "lab.receipts.register",
        ),
    ),
    RoleSpec(
        "soil_writer",
        "Soil: report writer",
        "التربة: كاتب التقارير",
        codes("lab.access", "lab.soil.view", "lab.soil.write"),
    ),
    RoleSpec("driller", "Driller", "الحفار", codes("lab.access", "lab.soil.drill")),
    RoleSpec(
        "field_technician",
        "Field technician",
        "فني ميداني",
        codes("lab.access", "lab.soil.drill", "lab.samples.manage"),
    ),
    RoleSpec(
        "contracts_distribution",
        "Contracts & distribution",
        "العقود والتوزيع",
        codes(
            "lab.access",
            "lab.money.view",
            "lab.receipts.view",
            "lab.receipts.register",
            "lab.receipts.manage",
            "lab.compaction.manage",
            "lab.samples.manage",
            "lab.samples.approve",
            "lab.concrete.manage",
        ),
    ),
    RoleSpec(
        "receipt_technician",
        "Level-receipt technician",
        "فني استلام المنسوب",
        codes("lab.access", "lab.receipts.perform"),
    ),
    RoleSpec(
        "compaction_field_lead",
        "Compaction & field lead",
        "مسؤول الدمك والاختبارات الحقلية",
        codes("lab.access", "lab.compaction.manage", "lab.field.manage"),
    ),
    RoleSpec(
        "concrete_officer",
        "Concrete officer",
        "مسؤول الخرسانة",
        codes(
            "lab.access",
            "lab.money.view",
            *(c for c in CODES if c.startswith("lab.concrete.")),
        ),
    ),
    RoleSpec(
        "concrete_pouring",
        "Concrete: pouring technician",
        "الخرسانة: فني الصب",
        codes("lab.access", "lab.concrete.pour"),
    ),
    RoleSpec(
        "concrete_receiving",
        "Concrete: receiving technician",
        "الخرسانة: فني الاستلام",
        codes("lab.access", "lab.concrete.receive"),
    ),
    RoleSpec(
        "concrete_coding",
        "Concrete: coding engineer",
        "الخرسانة: مهندس الترميز",
        codes("lab.access", "lab.concrete.code"),
    ),
    RoleSpec(
        "concrete_storage",
        "Concrete: storage & extraction",
        "الخرسانة: التخزين والاستخراج",
        codes("lab.access", "lab.concrete.store"),
    ),
    RoleSpec(
        "concrete_crushing",
        "Concrete: crushing technician",
        "الخرسانة: فني الكسر",
        codes("lab.access", "lab.concrete.crush"),
    ),
    RoleSpec(
        "calibration",
        "Calibration",
        "المعايرة",
        codes("lab.access", "lab.calibration.manage"),
    ),
    RoleSpec(
        "finance",
        "Finance",
        "المالية",
        codes(
            "lab.access",
            "lab.finance.manage",
            "lab.money.view",
            "lab.soil.view",
            "lab.receipts.view",
        ),
    ),
)
