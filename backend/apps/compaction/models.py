"""Compaction «الدمك» (Phase 10; D-146, D-147): field density requests and contracts.

A `CompactionRequest` (MGFD-n) moves new → paid → assigned → review → decided
→ approved. The assigned technician enters the record (MDD, layer, material)
and the points, each with 1 to 3 photos, then sends it for checking. A
`CompactionContract` (also MGFD-n) is per point or per trip; a trip contract
that includes a sample test creates its linked sample «ضمن العقد». Change all
of it through `apps.compaction.services`.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.idempotency import IdempotentMixin
from apps.core.models import StoredFile
from apps.core.trial import TrialMixin
from apps.master.models import Customer, Project

from . import rules


class Template(models.TextChoices):
    GENERAL = rules.GENERAL, "الأساسي (منسوب تأسيس)"
    COMPANY = rules.COMPANY, "الشركات (+ رقم التصريح)"
    PLAN = rules.PLAN, "المخططات/الطرق (+ المحطة)"


class Source(models.TextChoices):
    LAB = "lab", "مشروع في المختبر"
    EXTERNAL = "ext", "خارجي"


class Material(models.TextChoices):
    ROCKS = "Rocks", "Rocks"
    BACKFILL = "Backfill", "Backfill"
    BASE = "Base", "Base"
    SUBBASE = "Subbase", "Subbase"
    SUBGRADE = "Subgrade", "Subgrade"


class State(models.TextChoices):
    NEW = "new", "طلب جديد"
    PAID = "paid", "بانتظار التوزيع"
    ASSIGNED = "assigned", "موزّع — قيد الاختبار"
    REVIEW = "review", "بانتظار التشييك"
    DECIDED = "decided", "بانتظار الاعتماد النهائي"
    APPROVED = "approved", "صدر"


class PayStatus(models.TextChoices):
    UNPAID = "unpaid", "غير مسدد"
    PAID = "paid", "مسدد"
    CONTRACT = "contract", "ضمن العقد"


class ContractType(models.TextChoices):
    POINT = "point", "بالنقطة (فواتير شهرية)"
    TRIP = "trip", "بالطلعة (عقد يشمل خدمات)"


class SampleType(models.TextChoices):
    SUBGRADE = "subgrade", "Subgrade"
    SUBBASE = "subbase", "Subbase"
    ABC = "abc", "ABC"


class CompactionContract(TrialMixin, IdempotentMixin, models.Model):
    """A compaction contract (the core registry's `dmk` transaction)."""

    number = models.CharField(_("contract number"), max_length=20, unique=True)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="compaction_contracts"
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="compaction_contracts",
    )
    project_text = models.CharField(_("project"), max_length=200, blank=True)
    plot_number = models.CharField(_("plot number"), max_length=50, blank=True)
    ctype = models.CharField(
        max_length=5, choices=ContractType.choices, default=ContractType.POINT
    )
    # Per point: the price of one point and the points done so far.
    point_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    points = models.PositiveIntegerField(default=0)
    # Per trip: the contract value and the number of trips.
    value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    trips = models.PositiveIntegerField(null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    includes_sample = models.BooleanField(default=False)
    sample_type = models.CharField(max_length=8, choices=SampleType.choices, blank=True)
    # The linked sample (apps.samples), kept by id and code.
    sample_id = models.PositiveIntegerField(null=True, blank=True)
    sample_code = models.CharField(max_length=30, blank=True)
    # «استلام منسوب»: the registrar links the receipt later (D-147 #2).
    includes_level = models.BooleanField(default=False)
    receipt = models.OneToOneField(
        "receipts.LevelReceipt",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="compaction_contract",
    )
    note = models.CharField(_("notes"), max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("compaction contract")
        verbose_name_plural = _("compaction contracts")

    def __str__(self) -> str:
        return self.number

    @property
    def total(self) -> Decimal | None:
        if self.ctype == ContractType.TRIP:
            return self.value
        if self.point_price is None:
            return None
        return self.point_price * self.points

    @property
    def pay_label(self) -> str:
        return rules.contract_pay_label(self.total, self.paid_amount)


class CompactionRequest(TrialMixin, IdempotentMixin, models.Model):
    number = models.CharField(_("request number"), max_length=20, unique=True)
    contract = models.ForeignKey(
        CompactionContract,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="requests",
    )
    template = models.CharField(
        max_length=8, choices=Template.choices, default=Template.GENERAL
    )
    source = models.CharField(
        max_length=3, choices=Source.choices, default=Source.EXTERNAL
    )
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="compaction_requests"
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="compaction_requests",
    )
    project_text = models.CharField(_("project"), max_length=200, blank=True)
    address = models.CharField(_("address"), max_length=300, blank=True)
    plot_number = models.CharField(_("plot number"), max_length=50, blank=True)
    permit = models.BooleanField(default=False)
    permit_no = models.CharField(max_length=50, blank=True)
    road_no = models.CharField(max_length=50, blank=True)
    road_len = models.CharField(max_length=50, blank=True)
    station = models.CharField(max_length=50, blank=True)
    road_width = models.CharField(max_length=50, blank=True)
    required = models.PositiveSmallIntegerField(default=rules.DEFAULT_REQUIRED)
    # The technician's record.
    mdd = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    omc = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    layer_thk = models.PositiveSmallIntegerField(default=30)
    material = models.CharField(
        max_length=10, choices=Material.choices, default=Material.SUBGRADE
    )
    surface = models.CharField(max_length=30, default="Leveled")
    test_location = models.CharField(max_length=200, blank=True)
    test_date = models.DateField(null=True, blank=True)
    urgent = models.BooleanField(default=False)
    state = models.CharField(
        max_length=8, choices=State.choices, default=State.NEW, db_index=True
    )
    pay_status = models.CharField(
        max_length=8, choices=PayStatus.choices, default=PayStatus.UNPAID
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="compaction_requests",
    )
    # The idempotency key of the technician's «إرسال للتشييك».
    sent_uuid = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    sent_at = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    checked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    return_reason = models.CharField(max_length=500, blank=True)
    note = models.CharField(_("notes"), max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("compaction request")
        verbose_name_plural = _("compaction requests")

    def __str__(self) -> str:
        return self.number

    @property
    def is_paid(self) -> bool:
        return self.pay_status in (PayStatus.PAID, PayStatus.CONTRACT)


class CompactionPoint(models.Model):
    """One test point: water content % and wet density g/cm³."""

    request = models.ForeignKey(
        CompactionRequest, on_delete=models.CASCADE, related_name="points"
    )
    order = models.PositiveSmallIntegerField(default=1)
    label = models.CharField(max_length=100, blank=True)
    wc = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    wet = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self) -> str:
        return f"{self.request_id}#{self.order}"


class PointPhoto(IdempotentMixin, models.Model):
    point = models.ForeignKey(
        CompactionPoint, on_delete=models.CASCADE, related_name="photos"
    )
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["pk"]

    def __str__(self) -> str:
        return f"photo {self.pk}"


class CompactionEvent(models.Model):
    """One line of the request's log. Append-only."""

    request = models.ForeignKey(
        CompactionRequest, on_delete=models.CASCADE, related_name="events"
    )
    text = models.CharField(max_length=500)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "pk"]

    def __str__(self) -> str:
        return self.text
