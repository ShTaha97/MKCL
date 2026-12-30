"""Lab samples «العينات» (Phase 9; D-147).

A `Sample` is the old SL/AG/SA record. It only moves forward:
new → in_lab (receipt with photos) → testing (first test assigned) → checking
(every test done) → issued (the engineer). Change it through
`apps.samples.services`.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.idempotency import IdempotentMixin
from apps.core.models import StoredFile
from apps.core.trial import TrialMixin
from apps.master.models import Customer, Project

from . import rules


class SampleType(models.TextChoices):
    SOIL = rules.SOIL, rules.SAMPTYPE[rules.SOIL].label
    ABC = rules.ABC, rules.SAMPTYPE[rules.ABC].label
    SAND = rules.SAND, rules.SAMPTYPE[rules.SAND].label
    AGGREGATE = rules.AGGREGATE, rules.SAMPTYPE[rules.AGGREGATE].label


class State(models.TextChoices):
    NEW = "new", "جديد — بانتظار الاستلام"
    IN_LAB = "in_lab", "بالمختبر"
    TESTING = "testing", "قيد الاختبار"
    CHECKING = "checking", "بانتظار التشييك"
    ISSUED = "issued", "صدر"


class PayStatus(models.TextChoices):
    UNPAID = "unpaid", "غير مسدد"
    PAID = "paid", "مسدد"
    CONTRACT = "contract", "ضمن العقد"


class Delivery(models.TextChoices):
    TAKEN = "taken", "مأخوذة"
    SENT = "sent", "مرسلة"


class SentBy(models.TextChoices):
    NONE = "", "—"
    OWNER = "owner", "المالك"
    CONTRACTOR = "contractor", "المقاول"


class MaterialSource(models.TextChoices):
    EXCAVATED = "excavated", "ناتج حفر"
    SUPPLIED = "supplied", "موردة"


class ReceivedMode(models.TextChoices):
    NONE = "", "—"
    CLIENT = rules.BY_CLIENT, "أحضرها العميل"
    TECH = rules.BY_TECH, "أحضرها الفني"


class ExtraState(models.TextChoices):
    PENDING = "pending", "بانتظار الاعتماد"
    APPROVED = "approved", "معتمد"
    REJECTED = "rejected", "مرفوض"


class Sample(TrialMixin, IdempotentMixin, models.Model):
    code = models.CharField(_("sample code"), max_length=20, unique=True)
    sample_type = models.CharField(max_length=12, choices=SampleType.choices)
    state = models.CharField(
        max_length=10, choices=State.choices, default=State.NEW, db_index=True
    )
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="lab_samples"
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="lab_samples",
    )
    project_text = models.CharField(_("project / plot"), max_length=200, blank=True)
    material = models.CharField(_("material"), max_length=100, blank=True)
    material_source = models.CharField(
        max_length=10,
        choices=MaterialSource.choices,
        default=MaterialSource.EXCAVATED,
    )
    delivery = models.CharField(
        max_length=6, choices=Delivery.choices, default=Delivery.SENT
    )
    sent_by = models.CharField(
        max_length=10, choices=SentBy.choices, default=SentBy.NONE, blank=True
    )
    quantity = models.CharField(_("quantity"), max_length=50, default="1 عينة")
    sampled_by = models.CharField(_("sampled by"), max_length=200, blank=True)
    sampled_at = models.DateTimeField(_("sampled at"), null=True, blank=True)
    location = models.CharField(_("location"), max_length=200, blank=True)
    transport = models.CharField(_("transport"), max_length=100, blank=True)
    phone = models.CharField(_("phone"), max_length=32, blank=True)
    request_no = models.CharField(_("request number"), max_length=20, blank=True)
    report_no = models.CharField(_("report number"), max_length=20, blank=True)
    pay_status = models.CharField(
        max_length=8, choices=PayStatus.choices, default=PayStatus.UNPAID
    )
    # Who made it: "request" (the form) or another module, e.g. "compaction",
    # with that module's reference (no foreign key: samples import nothing).
    origin = models.CharField(max_length=20, default="request")
    origin_ref = models.CharField(max_length=50, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    received_mode = models.CharField(
        max_length=6, choices=ReceivedMode.choices, default="", blank=True
    )
    received_on = models.DateField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    issued_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("lab sample")
        verbose_name_plural = _("lab samples")

    def __str__(self) -> str:
        return self.code


class SampleTest(models.Model):
    sample = models.ForeignKey(Sample, on_delete=models.CASCADE, related_name="tests")
    key = models.CharField(max_length=10)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    done = models.BooleanField(default=False)
    result_file = models.ForeignKey(
        StoredFile, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    added = models.BooleanField(default=False)
    reason = models.CharField(max_length=300, blank=True)
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["sample", "key"], name="sample_test_once")
        ]

    def __str__(self) -> str:
        return f"{self.sample_id}:{self.key}"


class ExtraTestRequest(models.Model):
    sample = models.ForeignKey(
        Sample, on_delete=models.CASCADE, related_name="extra_requests"
    )
    key = models.CharField(max_length=10)
    reason = models.CharField(max_length=300)
    state = models.CharField(
        max_length=8, choices=ExtraState.choices, default=ExtraState.PENDING
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    requested_at = models.DateTimeField(default=timezone.now)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self) -> str:
        return f"{self.sample_id}:{self.key}"


class SamplePhoto(models.Model):
    sample = models.ForeignKey(Sample, on_delete=models.CASCADE, related_name="photos")
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["pk"]

    def __str__(self) -> str:
        return str(self.file_id)
