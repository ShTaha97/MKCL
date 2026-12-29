"""Concrete pours «الخرسانة» (Phase 11; D-146, D-147).

A `Pour` is one pour request, numbered P-YYYY-NNNN at creation. It moves
through the nine old states: new → distributed → executed (cast) → receiver
assigned → delivered to the lab → coded (or non-conforming, then fixed) → in
the tank → issued. Coding makes the `Specimen`s S1..Sn (odd 7 days, even 28)
and one `AgeReport` per age; each age is extracted, crushed and reported
draft → review → final → done. The pour is issued when every age is done.
Every stage photo is a `PourPhoto`. A technician's resent submission is
recognised by its `Submission` UUID. Change all of it through
`apps.concrete.services`.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.idempotency import IdempotentMixin
from apps.core.models import StoredFile
from apps.core.trial import TrialMixin
from apps.master.models import Customer, Project

USER = settings.AUTH_USER_MODEL


class State(models.TextChoices):
    NEW = "new", "بانتظار التوزيع"
    DISTRIBUTED = "distributed", "موزّعة"
    EXECUTED = "executed", "بانتظار توزيع الاستلام"
    ASSIGNED = "assigned", "بانتظار الاستلام بالمختبر"
    DELIVERED = "delivered", "بانتظار التكويد"
    NONCONFORMING = "nc", "غير مطابقة"
    CODED = "coded", "مكوّدة"
    TANK = "tank", "بالحوض"
    ISSUED = "issued", "صدر"


class Shape(models.TextChoices):
    CYLINDER = "cylinder", "أسطوانة"
    CUBE = "cube", "مكعب"


class Path(models.TextChoices):
    FULL = "full", "استلام + معالجة + تكسير"
    CURE_CRUSH = "cc", "معالجة + تكسير فقط"


class PhotoStage(models.TextChoices):
    SITE = "site", "الموقع"
    RECEIVE = "receive", "التسليم للمختبر"
    CODE = "code", "التكويد"
    TANK = "tank", "الحوض"
    EXTRACT = "extract", "الإخراج من الحوض"
    MACHINE = "machine", "قراءة الماكينة"
    WEIGHT = "weight", "الوزن"
    SIZE = "size", "الأبعاد"


class ReportStatus(models.TextChoices):
    DRAFT = "draft", "مسودة"
    REVIEW = "review", "قيد المراجعة"
    FINAL = "final", "بانتظار الاعتماد النهائي"
    DONE = "done", "معتمد"


class Pour(TrialMixin, IdempotentMixin, models.Model):
    ref = models.CharField(_("pour number"), max_length=20, unique=True)
    state = models.CharField(
        max_length=12, choices=State.choices, default=State.NEW, db_index=True
    )
    # The request (doc90:110-138); free text as in the old form.
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="pours"
    )
    project = models.ForeignKey(
        Project, null=True, blank=True, on_delete=models.SET_NULL, related_name="pours"
    )
    project_text = models.CharField(_("project"), max_length=200, blank=True)
    consultant = models.CharField(_("consultant"), max_length=200, blank=True)
    address = models.CharField(_("address"), max_length=300, blank=True)
    pour_location = models.CharField(_("pour location"), max_length=200, blank=True)
    sta = models.CharField("STA", max_length=50, blank=True)
    cement_type = models.CharField(_("cement type"), max_length=20, blank=True)
    strength = models.CharField(_("design strength"), max_length=30, blank=True)
    cement_content = models.CharField(_("cement content"), max_length=30, blank=True)
    batching_plant = models.CharField(_("batching plant"), max_length=200, blank=True)
    appointment = models.DateTimeField(_("appointment"), null=True, blank=True)
    shape = models.CharField(
        _("specimen type"), max_length=8, choices=Shape.choices, default=Shape.CYLINDER
    )
    drawing = models.ForeignKey(
        StoredFile, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # Distribution.
    pour_tech = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    approved_appointment = models.DateTimeField(null=True, blank=True)
    planned_count = models.PositiveSmallIntegerField(default=6)
    distributed_at = models.DateTimeField(null=True, blank=True)
    # Execution: the cast date is the day the pour is finished.
    cast_date = models.DateField(null=True, blank=True, db_index=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    executed_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # Receipt at the lab.
    receiver = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    received_at = models.DateTimeField(null=True, blank=True)
    received_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # Coding.
    code = models.CharField(max_length=20, blank=True, db_index=True)
    path = models.CharField(max_length=4, choices=Path.choices, blank=True)
    received_count = models.PositiveSmallIntegerField(null=True, blank=True)
    coded_at = models.DateTimeField(null=True, blank=True)
    coded_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # Non-conformity; the last one stays on record after its fix.
    nc_reason = models.CharField(max_length=500, blank=True)
    nc_at = models.DateTimeField(null=True, blank=True)
    nc_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    nc_fix = models.CharField(max_length=500, blank=True)
    nc_fixed_at = models.DateTimeField(null=True, blank=True)
    nc_fixed_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # The tank.
    tank_at = models.DateTimeField(null=True, blank=True)
    tank_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    issued_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("concrete pour")
        verbose_name_plural = _("concrete pours")

    def __str__(self) -> str:
        return self.ref


class PourLoad(models.Model):
    """One batch (truck) of the pour (POUR_LOADF); all free text."""

    pour = models.ForeignKey(Pour, on_delete=models.CASCADE, related_name="loads")
    order = models.PositiveSmallIntegerField(default=0)
    mixer = models.CharField(max_length=50, blank=True)
    ticket = models.CharField(max_length=50, blank=True)
    qty = models.CharField(max_length=20, blank=True)
    dispatch = models.CharField(max_length=20, blank=True)
    arrival = models.CharField(max_length=20, blank=True)
    start = models.CharField(max_length=20, blank=True)
    end = models.CharField(max_length=20, blank=True)
    ambient_temp = models.CharField(max_length=20, blank=True)
    concrete_temp = models.CharField(max_length=20, blank=True)
    slump = models.CharField(max_length=20, blank=True)
    air = models.CharField(max_length=20, blank=True)
    unit_weight = models.CharField(max_length=20, blank=True)
    cylinders = models.CharField(max_length=10, blank=True)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self) -> str:
        return f"{self.pour_id}/{self.order}"


class Specimen(models.Model):
    """One specimen S1..Sn of a coded pour (its own model, not apps.samples)."""

    pour = models.ForeignKey(Pour, on_delete=models.CASCADE, related_name="specimens")
    index = models.PositiveSmallIntegerField()
    sid = models.CharField(max_length=6)
    code = models.CharField(max_length=30)
    age = models.PositiveSmallIntegerField()
    crush_date = models.DateField(db_index=True)
    in_tank = models.BooleanField(default=False)
    tank_date = models.DateField(null=True, blank=True)
    extracted = models.BooleanField(default=False)
    extracted_at = models.DateTimeField(null=True, blank=True)
    extracted_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    crushed = models.BooleanField(default=False)
    weight = models.DecimalField(max_digits=8, decimal_places=1, null=True, blank=True)
    diameter = models.DecimalField(
        max_digits=6, decimal_places=1, null=True, blank=True
    )
    length = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    load = models.DecimalField(max_digits=7, decimal_places=1, null=True, blank=True)
    fracture = models.PositiveSmallIntegerField(null=True, blank=True)
    area = models.DecimalField(max_digits=9, decimal_places=1, null=True, blank=True)
    density = models.PositiveIntegerField(null=True, blank=True)
    mpa = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    kgf = models.DecimalField(max_digits=7, decimal_places=1, null=True, blank=True)
    crushed_at = models.DateTimeField(null=True, blank=True)
    crushed_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["index"]
        constraints = [
            models.UniqueConstraint(
                fields=["pour", "index"], name="concrete_one_specimen_per_index"
            )
        ]

    def __str__(self) -> str:
        return self.code


class AgeReport(models.Model):
    """One age group's extraction and C39 report (`p.rep[age]`, `p.early[age]`)."""

    pour = models.ForeignKey(Pour, on_delete=models.CASCADE, related_name="reports")
    age = models.PositiveSmallIntegerField()
    crush_date = models.DateField()
    status = models.CharField(
        max_length=8, choices=ReportStatus.choices, default=ReportStatus.DRAFT
    )
    note = models.CharField(_("return reason"), max_length=500, blank=True)
    early_reason = models.CharField(max_length=500, blank=True)
    early_at = models.DateTimeField(null=True, blank=True)
    early_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    extracted_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    sent_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    checked_at = models.DateTimeField(null=True, blank=True)
    checked_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    number = models.CharField(_("report number"), max_length=20, blank=True)

    class Meta:
        ordering = ["age"]
        constraints = [
            models.UniqueConstraint(
                fields=["pour", "age"], name="concrete_one_report_per_age"
            )
        ]

    def __str__(self) -> str:
        return f"{self.pour_id}/{self.age}"


class PourPhoto(models.Model):
    """A stage photo; the 3 crush photos belong to one specimen each."""

    pour = models.ForeignKey(Pour, on_delete=models.CASCADE, related_name="photos")
    stage = models.CharField(max_length=8, choices=PhotoStage.choices)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    specimen = models.ForeignKey(
        Specimen,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    taken_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["taken_at", "pk"]

    def __str__(self) -> str:
        return f"{self.pour_id}/{self.stage}"


class Submission(IdempotentMixin, models.Model):
    """A technician's submission, so a resent copy changes nothing (D-022)."""

    pour = models.ForeignKey(Pour, on_delete=models.CASCADE, related_name="submissions")
    step = models.CharField(max_length=20)
    at = models.DateTimeField(default=timezone.now)
    by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    def __str__(self) -> str:
        return f"{self.pour_id}/{self.step}"
