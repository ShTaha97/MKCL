"""Level receipts «استلام المنسوب» (Phase 8; D-015, D-143).

A `LevelReceipt` is the old `RC-n` request with its `MGDL-n` letter number,
both taken at registration. It moves new → assigned → visited → decided →
approved; a return from final approval goes back to visited and clears only
the decision. The technician's `ReceiptVisit` (4 readings, 8 photos) is
submitted once, offline-safe. Every step is a `ReceiptEvent` line; people talk
in `ReceiptNote`s. `PastSummary` holds the summaries of old projects (D-143 #5,
starting empty). Change all of it through `apps.receipts.services`.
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


class Kind(models.TextChoices):
    SOIL = rules.SOIL, rules.KIND_LABELS[rules.SOIL]
    ROCK = rules.ROCK, rules.KIND_LABELS[rules.ROCK]
    PIT = rules.PIT, rules.KIND_LABELS[rules.PIT]
    REPL = rules.REPL, rules.KIND_LABELS[rules.REPL]


class Source(models.TextChoices):
    """Where the summary (D, q, base) comes from."""

    PROJECT = "project", "مشروع تربة في النظام"
    PAST = "past", "مشروع سابق"
    EXTERNAL = "external", "تقرير مكتب آخر"
    MANUAL = "manual", "إدخال يدوي برقم MG"


class Base(models.TextChoices):
    SOIL = rules.BASE_SOIL, "تربة"
    ROCK = rules.BASE_ROCK, "صخر"


class State(models.TextChoices):
    NEW = "new", "بانتظار التوزيع"
    ASSIGNED = "assigned", "موزع على فني"
    VISITED = "visited", "بانتظار قرار المهندس"
    DECIDED = "decided", "بانتظار الاعتماد النهائي"
    APPROVED = "approved", "معتمد"


class PayStatus(models.TextChoices):
    UNPAID = "unpaid", "غير مسدد"
    PAID = "paid", "مسدد"
    CONTRACT = "contract", "ضمن عقد دمك واختبارات دفان"


class Title(models.IntegerChoices):
    MR = 1, "السيد"
    MRS = 2, "السيدة"
    MESSRS = 3, "السادة"


class Comparison(models.TextChoices):
    MATCH = rules.MATCH, rules.COMPARISON_LABELS[rules.MATCH]
    DEEPER = rules.DEEPER, rules.COMPARISON_LABELS[rules.DEEPER]
    SHALLOW = rules.SHALLOW, rules.COMPARISON_LABELS[rules.SHALLOW]
    BAD = rules.BAD, rules.COMPARISON_LABELS[rules.BAD]


class Decision(models.TextChoices):
    NO_OBJECTION = rules.NO_OBJECTION, "لا مانع"
    OBJECTION = rules.OBJECTION, "يوجد مانع"


class Street(models.TextChoices):
    NORTH = "N", rules.STREET_LABELS["N"]
    SOUTH = "S", rules.STREET_LABELS["S"]
    EAST = "E", rules.STREET_LABELS["E"]
    WEST = "W", rules.STREET_LABELS["W"]


class Bottom(models.TextChoices):
    NATURAL = rules.NATURAL, rules.BOTTOM_LABELS[rules.NATURAL]
    ROCK = rules.BOTTOM_ROCK, rules.BOTTOM_LABELS[rules.BOTTOM_ROCK]
    FILL = rules.FILL, rules.BOTTOM_LABELS[rules.FILL]
    DEBRIS = rules.DEBRIS, rules.BOTTOM_LABELS[rules.DEBRIS]
    WATER = rules.WATER, rules.BOTTOM_LABELS[rules.WATER]


class PhotoSlot(models.TextChoices):
    """The 8 photos (RVSHOTS): the ground and the staff, in each direction."""

    GROUND_N = "g_N", "الأرض — شمال"
    GROUND_S = "g_S", "الأرض — جنوب"
    GROUND_E = "g_E", "الأرض — شرق"
    GROUND_W = "g_W", "الأرض — غرب"
    STAFF_N = "m_N", "المتر — شمال"
    STAFF_S = "m_S", "المتر — جنوب"
    STAFF_E = "m_E", "المتر — شرق"
    STAFF_W = "m_W", "المتر — غرب"


class PastSummary(models.Model):
    """An old project's summary «المشاريع السابقة» (D-143 #5)."""

    mg = models.CharField(_("project number"), max_length=20, unique=True)
    client_name = models.CharField(_("client"), max_length=200)
    plot_number = models.CharField(_("plot number"), max_length=50, blank=True)
    plan = models.CharField(_("plan"), max_length=100, blank=True)
    district = models.CharField(_("district"), max_length=100, blank=True)
    depth = models.DecimalField(_("founding depth (m)"), max_digits=6, decimal_places=2)
    bearing = models.DecimalField(
        _("bearing capacity (kg/cm2)"), max_digits=6, decimal_places=2
    )
    street = models.CharField(_("reference street"), max_length=100, blank=True)
    base = models.CharField(max_length=4, choices=Base.choices, default=Base.SOIL)
    note = models.CharField(_("notes"), max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["-mg"]
        verbose_name = _("past project summary")
        verbose_name_plural = _("past project summaries")

    def __str__(self) -> str:
        return self.mg


class LevelReceipt(TrialMixin, IdempotentMixin, models.Model):
    number = models.CharField(_("request number"), max_length=20, unique=True)
    letter_number = models.CharField(_("letter number"), max_length=20, unique=True)
    # The QR's random code (D-013); it verifies only the clean letter.
    token = models.CharField(max_length=20, unique=True)
    kind = models.CharField(max_length=4, choices=Kind.choices)
    state = models.CharField(
        max_length=8, choices=State.choices, default=State.NEW, db_index=True
    )
    source = models.CharField(max_length=8, choices=Source.choices)
    soil_project = models.ForeignKey(
        "soil.SoilProject",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="level_receipts",
    )
    past_summary = models.ForeignKey(
        PastSummary,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="receipts",
    )
    customer = models.ForeignKey(
        Customer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="level_receipts",
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="level_receipts",
    )
    mg = models.CharField(_("project number"), max_length=20, blank=True)
    report_ref = models.CharField(_("soil report number"), max_length=100, blank=True)
    office_name = models.CharField(_("report office"), max_length=200, blank=True)
    external_file = models.ForeignKey(
        StoredFile, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # As written in the letter.
    title = models.PositiveSmallIntegerField(choices=Title.choices, default=Title.MR)
    client_name = models.CharField(_("client"), max_length=200)
    phone = models.CharField(_("phone"), max_length=32, blank=True)
    plot_number = models.CharField(_("plot number"), max_length=50)
    plan = models.CharField(_("plan"), max_length=100, blank=True)
    district = models.CharField(_("district"), max_length=100)
    # The summary: founding depth D (m below the lowest street), bearing q.
    depth = models.DecimalField(_("founding depth (m)"), max_digits=6, decimal_places=2)
    bearing = models.DecimalField(
        _("bearing capacity (kg/cm2)"), max_digits=6, decimal_places=2
    )
    base = models.CharField(max_length=4, choices=Base.choices, default=Base.SOIL)
    summary_confirmed = models.BooleanField(default=True)
    summary_confirmed_at = models.DateTimeField(null=True, blank=True)
    summary_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    note = models.CharField(_("notes"), max_length=500, blank=True)
    # Scheduling.
    visit_date = models.DateField(_("visit date"), db_index=True)
    urgent = models.BooleanField(default=False)
    exception_reason = models.CharField(max_length=300, blank=True)
    exception_from = models.DateField(null=True, blank=True)
    exception_at = models.DateTimeField(null=True, blank=True)
    exception_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="level_receipts",
    )
    # The comparison, kept from the visit (and the base switch).
    comparison = models.CharField(max_length=8, choices=Comparison.choices, blank=True)
    difference = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    danger = models.BooleanField(default=False)
    mismatch = models.CharField(max_length=4, blank=True)
    wide = models.BooleanField(default=False)
    # The decision: blank before it; `decided_by` null + auto = «النظام».
    decision = models.CharField(max_length=12, choices=Decision.choices, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True)
    decision_auto = models.BooleanField(default=False)
    # The edited letter body; blank when the generated text is used.
    letter_text = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    return_reason = models.CharField(max_length=500, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    returned_by = models.ForeignKey(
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
    pay_status = models.CharField(
        max_length=8, choices=PayStatus.choices, default=PayStatus.UNPAID
    )
    pay_changed_at = models.DateTimeField(null=True, blank=True)
    pay_changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # A re-receipt: one child per parent.
    parent = models.OneToOneField(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="child",
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="level_receipts_created",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("level receipt")
        verbose_name_plural = _("level receipts")

    def __str__(self) -> str:
        return self.number

    @property
    def is_paid(self) -> bool:
        return rules.is_paid(self.pay_status)

    @property
    def is_clean(self) -> bool:
        return rules.is_clean_letter(
            approved=self.state == State.APPROVED, paid=self.is_paid
        )


class ReceiptVisit(IdempotentMixin, models.Model):
    """The technician's readings, in metres below the chosen street's asphalt."""

    receipt = models.OneToOneField(
        LevelReceipt, on_delete=models.CASCADE, related_name="visit"
    )
    reading_n = models.DecimalField(max_digits=6, decimal_places=2)
    reading_s = models.DecimalField(max_digits=6, decimal_places=2)
    reading_e = models.DecimalField(max_digits=6, decimal_places=2)
    reading_w = models.DecimalField(max_digits=6, decimal_places=2)
    # After replacement only: the pit bottom before the layers.
    pit_level = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    # The 4-reading average (or the pit level, after replacement).
    level = models.DecimalField(max_digits=6, decimal_places=2)
    # After replacement only: the 4-reading average after the layers.
    after = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    spread = models.DecimalField(max_digits=6, decimal_places=2)
    street = models.CharField(max_length=1, choices=Street.choices)
    bottom = models.CharField(max_length=8, choices=Bottom.choices)
    note = models.CharField(max_length=500, blank=True)
    by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"visit {self.receipt_id}"


class ReceiptPhoto(IdempotentMixin, models.Model):
    """One of the 8 visit photos; a new one replaces its slot."""

    receipt = models.ForeignKey(
        LevelReceipt, on_delete=models.CASCADE, related_name="photos"
    )
    slot = models.CharField(max_length=3, choices=PhotoSlot.choices)
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    taken_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["slot", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["receipt", "slot"], name="receipts_one_photo_per_slot"
            )
        ]

    def __str__(self) -> str:
        return self.slot


class ReceiptEvent(models.Model):
    """One line of the request's log (the old `log[]`). Append-only."""

    receipt = models.ForeignKey(
        LevelReceipt, on_delete=models.CASCADE, related_name="events"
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


class ReceiptNote(IdempotentMixin, models.Model):
    """The notes thread between the technician and the distributor."""

    receipt = models.ForeignKey(
        LevelReceipt, on_delete=models.CASCADE, related_name="notes"
    )
    text = models.CharField(max_length=1000)
    author = models.ForeignKey(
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
        return self.text[:50]
