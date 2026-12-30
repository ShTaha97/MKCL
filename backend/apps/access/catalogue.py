"""Every permission code in the system (D-003, D-046).

This file is the source of truth. `sync_permissions` (run after every migrate)
copies it into the Permission table; a code removed here is marked inactive there.
A code is `<module>.<area>.<action>` or `<module>.<action>`; the module is the
first part. Later phases add their codes here.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionSpec:
    code: str
    label_en: str
    label_ar: str

    @property
    def module(self) -> str:
        return self.code.split(".", 1)[0]


MODULES: dict[str, tuple[str, str]] = {
    "admin": ("Administration", "الإدارة"),
    "barcode": ("Barcode & reports", "الباركود والتقارير"),
    "lab": ("Internal lab", "المختبر الداخلي"),
    "master": ("Master data", "البيانات الأساسية"),
}

P = PermissionSpec

CATALOGUE: tuple[PermissionSpec, ...] = (
    # --- Administration ---------------------------------------------------------
    P(
        "admin.users.manage",
        "Manage user accounts and their roles",
        "إدارة حسابات المستخدمين وأدوارهم",
    ),
    P(
        "admin.roles.manage",
        "Manage roles and their permissions",
        "إدارة الأدوار وصلاحياتها",
    ),
    P("admin.audit.view", "View the audit log", "عرض سجل التدقيق"),
    P("admin.settings.manage", "Manage system settings", "إدارة إعدادات النظام"),
    P(
        "admin.trial.delete",
        "Delete all trial records",
        "حذف جميع السجلات التجريبية",
    ),
    # --- Master data, shared by both sections (D-090) ---------------------------
    P("master.customer.create", "Add customers", "إضافة العملاء"),
    P(
        "master.customer.edit",
        "Edit and archive customers",
        "تعديل العملاء وأرشفتهم",
    ),
    P(
        "master.customer.view_ids",
        "See customer ID numbers",
        "عرض أرقام هويات العملاء",
    ),
    P(
        "master.project.delete",
        "Delete projects that nothing is linked to",
        "حذف المشاريع غير المرتبطة",
    ),
    P("master.office.manage", "Manage engineering offices", "إدارة المكاتب الهندسية"),
    P("master.plot.edit", "Register and edit plots", "تسجيل القطع وتعديلها"),
    P("master.plot.approve", "Approve plots", "اعتماد القطع"),
    # --- Barcode & reports (spec §3.2, §4) --------------------------------------
    P(
        "barcode.access",
        "Use the barcode & reports section",
        "الدخول إلى قسم الباركود والتقارير",
    ),
    P(
        "barcode.report.view_all",
        "See all reports (otherwise only their own)",
        "عرض جميع التقارير (وإلا تقاريره فقط)",
    ),
    P("barcode.report.view_deleted", "See deleted reports", "عرض التقارير المحذوفة"),
    P("barcode.report.create", "Add reports", "إضافة التقارير"),
    P(
        "barcode.report.manage",
        "Edit any report's number, type, office and project",
        "تعديل رقم ونوع ومكتب ومشروع أي تقرير",
    ),
    P(
        "barcode.report.edit_people",
        "Change the responsible employee and approver of any report",
        "تغيير الموظف المسؤول والمعتمد لأي تقرير",
    ),
    P(
        "barcode.report.replace_file",
        "Replace the file or upload a new version of any report",
        "استبدال ملف أي تقرير أو رفع نسخة جديدة",
    ),
    P("barcode.report.view_versions", "See previous versions", "عرض النسخ السابقة"),
    P(
        "barcode.report.delete",
        "Delete reports and previous versions",
        "حذف التقارير والنسخ السابقة",
    ),
    P(
        "barcode.report.final_approve",
        "Give final approval (and receive its alerts)",
        "الاعتماد النهائي (واستلام تنبيهاته)",
    ),
    P(
        "barcode.report.restamp",
        "Re-stamp approved reports",
        "إعادة ختم التقارير المعتمدة",
    ),
    P("barcode.type.manage", "Manage report types", "إدارة أنواع التقارير"),
    P(
        "barcode.verify_photos.manage",
        "Manage the photos of the public verification page",
        "إدارة صور صفحة التحقق العامة",
    ),
    # --- Internal lab (spec §3.3, §5-§10) ---------------------------------------
    P("lab.access", "Use the internal lab", "الدخول إلى المختبر الداخلي"),
    P("lab.tasks.assign", "Assign tasks to others", "توجيه المهام"),
    P(
        "lab.alerts.view_all",
        "See every department's alerts and tasks",
        "عرض تنبيهات ومهام جميع الأقسام",
    ),
    P("lab.money.view", "See prices and payments", "عرض الأسعار والمدفوعات"),
    P(
        "lab.inbox.manage",
        "Intake inbox: pasted WhatsApp requests",
        "صندوق الطلبات: رسائل الواتساب الملصقة",
    ),
    P(
        "lab.settings.manage",
        "Lab settings: stamp, templates and receipts",
        "إعدادات المختبر: الختم والقوالب والاستلامات",
    ),
    P(
        "lab.final_approve",
        "Give final approval to lab reports",
        "الاعتماد النهائي لتقارير المختبر",
    ),
    P("lab.soil.view", "See soil projects", "عرض مشاريع التربة"),
    P(
        "lab.soil.register",
        "Register soil projects (MG numbers)",
        "تسجيل مشاريع التربة (أرقام MG)",
    ),
    P(
        "lab.soil.dispatch",
        "Schedule boreholes and distribute them to rigs",
        "جدولة الجسات وتوزيعها على الحفارات",
    ),
    P(
        "lab.soil.drill",
        "Driller screens: route and borehole log",
        "شاشات الحفار: المسار واللوج",
    ),
    P(
        "lab.soil.describe",
        "Soil description and recommendations",
        "توصيف التربة والتوصيات",
    ),
    P(
        "lab.soil.review",
        "Review logs, calculations and reports; assign writers",
        "مراجعة اللوج والحسابات والتقارير وتعيين الكاتب",
    ),
    P("lab.soil.calculate", "Run settlement calculations", "حسابات الهبوط"),
    P("lab.soil.write", "Write and upload soil reports", "كتابة تقارير التربة ورفعها"),
    P(
        "lab.soil.deliver",
        "Archive and deliver soil reports",
        "أرشفة تقارير التربة وتسليمها",
    ),
    P("lab.receipts.view", "See level receipts", "عرض استلامات المنسوب"),
    P(
        "lab.receipts.register",
        "Register level-receipt requests and record their payment",
        "تسجيل طلبات استلام المنسوب وسدادها",
    ),
    P(
        "lab.receipts.manage",
        "Distribute level receipts, confirm summaries and decide",
        "توزيع استلامات المنسوب وتأكيد الملخصات والقرار",
    ),
    P(
        "lab.receipts.perform",
        "Level-receipt technician screen",
        "شاشة فني استلام المنسوب",
    ),
    P("lab.compaction.manage", "Compaction tests", "اختبارات الدمك"),
    P("lab.samples.manage", "Samples", "العينات"),
    P(
        "lab.samples.approve",
        "Samples: assign tests, approve extra tests and issue",
        "العينات: توجيه الاختبارات واعتماد الإضافة والإصدار",
    ),
    P(
        "lab.concrete.manage",
        "Concrete: officer (all concrete work)",
        "الخرسانة: المسؤول (جميع الأعمال)",
    ),
    P("lab.concrete.pour", "Concrete: pouring", "الخرسانة: الصب"),
    P(
        "lab.concrete.receive",
        "Concrete: receiving samples",
        "الخرسانة: استلام العينات",
    ),
    P("lab.concrete.code", "Concrete: coding samples", "الخرسانة: ترميز العينات"),
    P(
        "lab.concrete.store",
        "Concrete: storage and extraction",
        "الخرسانة: التخزين والاستخراج",
    ),
    P("lab.concrete.crush", "Concrete: crushing tests", "الخرسانة: اختبار الكسر"),
    P("lab.field.manage", "Field tests", "الاختبارات الحقلية"),
    P("lab.calibration.manage", "Calibration", "المعايرة"),
    P("lab.finance.manage", "Finance", "المالية"),
    P("lab.geo_tools.use", "GeoSystem trial tools", "أدوات GeoSystem التجريبية"),
)

CODES: frozenset[str] = frozenset(p.code for p in CATALOGUE)

# Retired code -> its replacement. The sync moves every role across.
RENAMED: dict[str, str] = {
    "barcode.customer.create": "master.customer.create",
    "barcode.customer.edit": "master.customer.edit",
    "barcode.customer.view_ids": "master.customer.view_ids",
    "barcode.project.delete": "master.project.delete",
    "barcode.office.manage": "master.office.manage",
}
