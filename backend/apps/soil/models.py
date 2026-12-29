"""Soil investigation projects, part A: intake to field (Phase 6).

A `SoilProject` is the old `MG-n` record. It moves through the 10 stages of
spec §6 (`Stage`); every move is an append-only `StageEvent`. Tomorrow's
dispatch is a `DispatchDay` with one `Lane` per `Rig` holding `Stop`s; stops
without a lane are the waiting list. On site the driller fills a
`BoreholeLog` (photos, boreholes, layers, SPT). Change all of it through
`apps.soil.services`.
"""

from typing import Any

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.idempotency import IdempotentMixin
from apps.core.models import StoredFile
from apps.core.trial import TrialMixin
from apps.lab.models import InboxItem
from apps.master.models import Customer, EngineeringOffice, Plot, Project


class Stage(models.IntegerChoices):
    """The 10 stages of a soil project (spec §6), with the old Arabic names."""

    AGREEMENT = 1, "الاتفاق مع العميل"
    REGISTRATION = 2, "التسجيل وفتح الملف"
    SCHEDULING = 3, "الجدولة والتوزيع"
    SITE_WORK = 4, "التنفيذ في الموقع"
    DESCRIPTION = 5, "التوصيف والتوصيات"
    LOG_REVIEW = 6, "مراجعة اللوج والحسابات"
    WRITING = 7, "كتابة التقرير"
    REPORT_REVIEW = 8, "مراجعة التقرير"
    FINAL_APPROVAL = 9, "الاعتماد النهائي"
    DELIVERY = 10, "الأرشفة والتسليم"


class PayStatus(models.TextChoices):
    """Payment chips (spec §6)."""

    PAID = "paid", "مسدد"
    PARTLY_PAID = "partly_paid", "مسدد جزئيًا"
    UNPAID = "unpaid", "غير مسدد"
    DEFERRED = "deferred", "آجل على حساب جهة"
    CANCELLED = "cancelled", "ملغي"
    UNKNOWN = "unknown", "غير معروف"


class Priority(models.TextChoices):
    NORMAL = "normal", "عادي"
    URGENT = "urgent", "مستعجل"


class PartyType(models.TextChoices):
    CLIENT = "client", "العميل مباشرة"
    OFFICE = "office", "مكتب هندسي"
    CONTRACTOR = "contractor", "مقاول"


class SoilProject(TrialMixin, IdempotentMixin, models.Model):
    mg = models.CharField(_("file number"), max_length=20, unique=True)
    stage = models.PositiveSmallIntegerField(
        choices=Stage.choices, default=Stage.AGREEMENT, db_index=True
    )
    delivered_at = models.DateTimeField(null=True, blank=True)
    opened_on = models.DateField(_("opened on"), default=timezone.localdate)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="soil_projects"
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="soil_projects",
    )
    plot = models.ForeignKey(
        Plot,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="soil_projects",
    )
    office = models.ForeignKey(
        EngineeringOffice,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="soil_projects",
    )
    inbox_item = models.ForeignKey(
        InboxItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="soil_projects",
    )
    party_type = models.CharField(
        max_length=12, choices=PartyType.choices, default=PartyType.CLIENT
    )
    party_name = models.CharField(_("office or contractor"), max_length=200, blank=True)
    agreed_by = models.CharField(_("agreed by"), max_length=150, blank=True)
    building_type = models.CharField(_("building type"), max_length=100, blank=True)
    floors = models.CharField(_("floors"), max_length=100, blank=True)
    city = models.CharField(_("city"), max_length=100, blank=True)
    district = models.CharField(_("district"), max_length=100, blank=True)
    plan = models.CharField(_("plan"), max_length=100, blank=True)
    plot_number = models.CharField(_("plot number"), max_length=50, blank=True)
    boreholes = models.PositiveSmallIntegerField(_("boreholes"), default=3)
    borehole_plan = models.CharField(_("borehole plan"), max_length=500, blank=True)
    priority = models.CharField(
        max_length=6, choices=Priority.choices, default=Priority.NORMAL
    )
    is_big = models.BooleanField(_("big project"), default=False)
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    pay_status = models.CharField(
        max_length=12, choices=PayStatus.choices, default=PayStatus.UNKNOWN
    )
    pay_exception = models.CharField(_("payment exception"), max_length=300, blank=True)
    client_attends = models.BooleanField(default=False)
    consultant_attends = models.BooleanField(default=False)
    consultant_number = models.CharField(max_length=50, blank=True)
    bentonite = models.BooleanField(default=False)
    engineer_attends = models.BooleanField(default=False)
    notes = models.CharField(_("notes"), max_length=1000, blank=True)
    # Location (D-129): a point, maybe the map's view centre.
    lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_approximate = models.BooleanField(default=False)
    # The deed: the file, what Claude read, and what staff confirmed.
    deed_file = models.ForeignKey(
        StoredFile, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    deed_reading = models.JSONField(default=dict, blank=True)
    deed_confirmed = models.JSONField(default=dict, blank=True)
    deed_confirmed_at = models.DateTimeField(null=True, blank=True)
    deed_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("soil project")
        verbose_name_plural = _("soil projects")

    def __str__(self) -> str:
        return self.mg

    @property
    def priority_label(self) -> str:
        return str(Priority(self.priority).label)

    @property
    def is_paid_for_dispatch(self) -> bool:
        """The payment gate (spec §6.1 step 6): paid, deferred, or an exception."""
        return self.pay_status in (PayStatus.PAID, PayStatus.DEFERRED) or bool(
            self.pay_exception.strip()
        )

    @property
    def visit_notes(self) -> str:
        """The stop note built from the attendance flags (spec 30 §5.12)."""
        parts = []
        if self.client_attends:
            parts.append("العميل يريد أن يحضر")
        if self.consultant_attends:
            text = "استشاري بيحضر"
            if self.consultant_number:
                text += f" — {self.consultant_number}"
            parts.append(text)
        if self.bentonite:
            parts.append("بنتونايت")
        if self.engineer_attends:
            parts.append("حضور مهندس مطلوب")
        return " + ".join(parts)


class StageEvent(models.Model):
    """One stage move (P6-T01). Append-only: a step back adds a row."""

    soil_project = models.ForeignKey(
        SoilProject, on_delete=models.CASCADE, related_name="stage_events"
    )
    from_stage = models.PositiveSmallIntegerField(null=True, blank=True)
    to_stage = models.PositiveSmallIntegerField()
    action = models.CharField(max_length=40)
    note = models.CharField(max_length=500, blank=True)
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
        return f"{self.soil_project_id}: {self.from_stage}->{self.to_stage}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise RuntimeError("Stage events are append-only")
        super().save(*args, **kwargs)


class LogLevel(models.TextChoices):
    OK = "ok", "ok"
    WARN = "warn", "warn"
    BAD = "bad", "bad"
    INFO = "info", "info"
    MSG = "msg", "msg"


class ProjectLog(models.Model):
    """«ما أنجزه النظام تلقائيًا»: what the system and people did, line by line."""

    soil_project = models.ForeignKey(
        SoilProject, on_delete=models.CASCADE, related_name="log_lines"
    )
    level = models.CharField(max_length=4, choices=LogLevel.choices)
    text = models.CharField(max_length=500)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "pk"]

    def __str__(self) -> str:
        return self.text


# Dispatch (P6-T04) ---------------------------------------------------------------


class Rig(models.Model):
    """A drilling rig: one lane on the board (D-130)."""

    name = models.CharField(_("name"), max_length=100, unique=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    # Who drives it; without one, its tasks go to every driller.
    driller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="soil_rigs",
    )

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self) -> str:
        return self.name


class DispatchDay(models.Model):
    """The board for one execution day («توزيع جسات غدًا»)."""

    day = models.DateField(unique=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["-day"]

    def __str__(self) -> str:
        return self.day.isoformat()


class Lane(models.Model):
    day = models.ForeignKey(DispatchDay, on_delete=models.CASCADE, related_name="lanes")
    rig = models.ForeignKey(Rig, on_delete=models.PROTECT, related_name="lanes")
    is_off = models.BooleanField(default=False)

    class Meta:
        ordering = ["rig__order", "rig_id"]
        constraints = [
            models.UniqueConstraint(fields=["day", "rig"], name="soil_lane_day_rig")
        ]

    def __str__(self) -> str:
        return f"{self.day} {self.rig}"


class StopState(models.TextChoices):
    PLANNED = "planned", "planned"
    ARRIVED = "arrived", "arrived"
    PROBLEM = "problem", "problem"
    DONE = "done", "done"


class Stop(models.Model):
    """A visit on a lane, or on the waiting list when it has no lane."""

    lane = models.ForeignKey(
        Lane, null=True, blank=True, on_delete=models.CASCADE, related_name="stops"
    )
    position = models.PositiveIntegerField(default=0)
    soil_project = models.ForeignKey(
        SoilProject,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="stops",
    )
    # A temporary appointment without a project (TMP-xxxx).
    temp_code = models.CharField(max_length=12, blank=True)
    temp_name = models.CharField(max_length=200, blank=True)
    district = models.CharField(max_length=100, blank=True)
    priority = models.CharField(
        max_length=6, choices=Priority.choices, default=Priority.NORMAL
    )
    note = models.CharField(max_length=500, blank=True)
    time = models.CharField(max_length=20, blank=True)
    tag = models.CharField(max_length=20, blank=True)
    engineer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    engineer_check = models.CharField(max_length=300, blank=True)
    merged_with_previous = models.BooleanField(default=False)
    total_boreholes = models.PositiveSmallIntegerField(null=True, blank=True)
    total_cores = models.PositiveSmallIntegerField(null=True, blank=True)
    wait_reason = models.CharField(max_length=300, blank=True)
    state = models.CharField(
        max_length=8, choices=StopState.choices, default=StopState.PLANNED
    )
    problem = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self) -> str:
        return self.code

    @property
    def code(self) -> str:
        return self.soil_project.mg if self.soil_project else self.temp_code

    @property
    def client(self) -> str:
        return self.soil_project.customer.name if self.soil_project else self.temp_name


class DispatchChange(models.Model):
    """«سجل تعديلات المواعيد»: the board's change log. Append-only."""

    day = models.ForeignKey(
        DispatchDay,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="changes",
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
        ordering = ["-at", "-pk"]

    def __str__(self) -> str:
        return self.text

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise RuntimeError("Dispatch changes are append-only")
        super().save(*args, **kwargs)


# Field (P6-T05) -----------------------------------------------------------------


class LogStatus(models.TextChoices):
    WORK = "work", "work"
    HOLD = "hold", "hold"
    REVIEW = "review", "review"
    # The engineer asked the driller for samples (P7-T01); held until they come.
    SAMPLES = "samples", "samples"


class BoreholeLog(models.Model):
    """The driller's site record for one project (the old draft and SUB)."""

    soil_project = models.OneToOneField(
        SoilProject, on_delete=models.CASCADE, related_name="borehole_log"
    )
    stop = models.ForeignKey(
        Stop, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(
        max_length=10, choices=LogStatus.choices, default=LogStatus.WORK
    )
    ground_level = models.CharField(
        _("ground level vs street"), max_length=100, blank=True
    )
    street_levels = models.JSONField(default=dict, blank=True)
    notes = models.CharField(max_length=1000, blank=True)
    hold_reason = models.CharField(max_length=300, blank=True)
    hold_since = models.DateTimeField(null=True, blank=True)
    clay_sample_requested = models.BooleanField(default=False)
    # «طلب عينات» (P7-T01): what the engineer asked for, and by when.
    samples_request = models.CharField(max_length=300, blank=True)
    samples_due = models.DateField(null=True, blank=True)
    arrived_at = models.DateTimeField(default=timezone.now)
    arrived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"log {self.soil_project_id}"


class Borehole(models.Model):
    log = models.ForeignKey(
        BoreholeLog, on_delete=models.CASCADE, related_name="boreholes"
    )
    name = models.CharField(max_length=10)
    position = models.PositiveSmallIntegerField(default=0)
    lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    gps_accuracy = models.DecimalField(
        max_digits=7, decimal_places=1, null=True, blank=True
    )
    gps_source = models.CharField(max_length=20, blank=True)
    outside_reason = models.CharField(max_length=300, blank=True)
    water_depth = models.CharField(max_length=50, blank=True)
    water_reference = models.CharField(max_length=10, blank=True)
    water_remeasure = models.BooleanField(default=False)
    ground_level = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["log", "name"], name="soil_borehole_name")
        ]

    def __str__(self) -> str:
        return self.name


class Layer(models.Model):
    borehole = models.ForeignKey(
        Borehole, on_delete=models.CASCADE, related_name="layers"
    )
    position = models.PositiveSmallIntegerField(default=0)
    depth_from = models.DecimalField(max_digits=6, decimal_places=2)
    # Empty: to the end of the borehole («نهاية»).
    depth_to = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    soil_type = models.CharField(max_length=200, blank=True)
    colour = models.CharField(max_length=50, blank=True)
    moisture = models.CharField(max_length=50, blank=True)
    boulders = models.CharField(max_length=30, blank=True)
    boulders_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )
    note = models.CharField(max_length=500, blank=True)
    rqd = models.CharField(_("RQD readings"), max_length=200, blank=True)
    core_recovery = models.CharField(max_length=200, blank=True)
    # The engineer's description (P7-T01). Soil: density or consistency; rock:
    # weathering and fracturing. `driller_type` keeps what the driller wrote
    # when the engineer reclassifies the layer.
    density = models.CharField(_("density or consistency"), max_length=60, blank=True)
    weathering = models.CharField(_("weathering"), max_length=60, blank=True)
    fracturing = models.CharField(_("fracturing"), max_length=60, blank=True)
    driller_type = models.CharField(_("driller's type"), max_length=200, blank=True)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self) -> str:
        return self.soil_type


class SptSkip(models.TextChoices):
    """Why an SPT reading was not made (spec 20 §5B.3)."""

    REFUSAL = "ref", "رفض — Refusal"
    BOULDERS = "bld", "حجر أو بولدرز"
    COLLAPSE = "col", "انهيار الحفرة"
    OTHER = "oth", "سبب آخر"


class SptReading(models.Model):
    borehole = models.ForeignKey(Borehole, on_delete=models.CASCADE, related_name="spt")
    depth_from = models.DecimalField(max_digits=6, decimal_places=2)
    depth_to = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    n1 = models.PositiveSmallIntegerField(null=True, blank=True)
    n2 = models.PositiveSmallIntegerField(null=True, blank=True)
    n3 = models.PositiveSmallIntegerField(null=True, blank=True)
    skip = models.CharField(max_length=3, choices=SptSkip.choices, blank=True)
    skip_blows = models.PositiveSmallIntegerField(null=True, blank=True)
    skip_cm = models.PositiveSmallIntegerField(null=True, blank=True)
    skip_text = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["depth_from", "pk"]

    def __str__(self) -> str:
        return f"SPT {self.depth_from}"

    @property
    def n_value(self) -> int | None:
        """N = N2 + N3 (spec 20 §5B.1)."""
        if self.n2 is None or self.n3 is None:
            return None
        return self.n2 + self.n3


class PhotoSlot(models.TextChoices):
    NORTH = "N", "الشمال"
    SOUTH = "S", "الجنوب"
    EAST = "E", "الشرق"
    WEST = "W", "الغرب"
    BOREHOLE = "B", "جسة"


class SitePhoto(IdempotentMixin, models.Model):
    """One of the 4 mandatory site photos, or a borehole photo."""

    log = models.ForeignKey(
        BoreholeLog, on_delete=models.CASCADE, related_name="photos"
    )
    slot = models.CharField(max_length=1, choices=PhotoSlot.choices)
    borehole_name = models.CharField(max_length=10, blank=True)
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    taken_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["slot", "taken_at", "pk"]

    def __str__(self) -> str:
        return f"{self.slot} {self.borehole_name}"


class FieldAction(IdempotentMixin, models.Model):
    """One field submission (arrived, problem, boreholes, submit).

    The `client_uuid` makes a resent offline submission harmless (D-125).
    """

    kind = models.CharField(max_length=20)
    soil_project = models.ForeignKey(
        SoilProject, on_delete=models.CASCADE, related_name="field_actions"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "pk"]

    def __str__(self) -> str:
        return self.kind


# Office (P7) --------------------------------------------------------------------


class Base(models.TextChoices):
    """What the building is founded on («التأسيس على»)."""

    SOIL = "soil", "تربة"
    ROCK = "rock", "صخر"


class Recommendations(models.Model):
    """The engineer's recommendations, made when the log is approved (5→6).

    Editable with a reason until final approval, which freezes the summary
    (`frozen_text`); level receipts (P8) read the frozen values.
    """

    soil_project = models.OneToOneField(
        SoilProject, on_delete=models.CASCADE, related_name="recommendations"
    )
    depth = models.DecimalField(_("founding depth (m)"), max_digits=6, decimal_places=2)
    bearing = models.DecimalField(
        _("bearing capacity (kg/cm2)"), max_digits=6, decimal_places=2
    )
    fill_cm = models.DecimalField(
        _("engineered fill (cm)"), max_digits=6, decimal_places=1, default=0
    )
    gravel_cm = models.DecimalField(
        _("gravel (cm)"), max_digits=6, decimal_places=1, default=0
    )
    excavation = models.DecimalField(
        _("excavation depth (m)"), max_digits=6, decimal_places=2
    )
    # From the ground surface; empty: no water.
    water_depth = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    water_below = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    water_source = models.CharField(max_length=100, blank=True)
    base = models.CharField(max_length=4, choices=Base.choices, default=Base.SOIL)
    note = models.CharField(_("notes"), max_length=500, blank=True)
    checks = models.JSONField(default=list, blank=True)
    engineer_message = models.TextField(blank=True)
    parsed = models.JSONField(default=dict, blank=True)
    approved_at = models.DateTimeField(default=timezone.now)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    edited = models.BooleanField(default=False)
    frozen_at = models.DateTimeField(null=True, blank=True)
    frozen_text = models.CharField(max_length=600, blank=True)

    def __str__(self) -> str:
        return f"recs {self.soil_project_id}"


class RecommendationEdit(models.Model):
    """One change to the recommendations, with its reason. Append-only."""

    recommendations = models.ForeignKey(
        Recommendations, on_delete=models.CASCADE, related_name="edits"
    )
    reason = models.CharField(max_length=300)
    before_text = models.CharField(max_length=600)
    after_text = models.CharField(max_length=600)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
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
        return self.reason

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise RuntimeError("Recommendation edits are append-only")
        super().save(*args, **kwargs)


class SoilReport(models.Model):
    """The soil report of a project: writer, versions, review and issue (P7-T03).

    `token` is the random code in the issued copy's QR (D-139 #5); it never
    changes, and the public page serves `served_version`, the latest approved
    (stamped) copy.
    """

    soil_project = models.OneToOneField(
        SoilProject, on_delete=models.CASCADE, related_name="report"
    )
    token = models.CharField(max_length=20, unique=True)
    writer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="soil_reports",
    )
    due = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    assigned_at = models.DateTimeField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    returns = models.PositiveSmallIntegerField(default=0)
    return_note = models.CharField(max_length=500, blank=True)
    current_version = models.ForeignKey(
        "SoilReportVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    served_version = models.ForeignKey(
        "SoilReportVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # The working file is chased after the first review approval (D-139 #2).
    working_since = models.DateTimeField(null=True, blank=True)
    working_done_at = models.DateTimeField(null=True, blank=True)
    final_rejected_at = models.DateTimeField(null=True, blank=True)
    final_reject_reason = models.CharField(max_length=500, blank=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    unpaid_reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"report {self.soil_project_id}"


class SoilReportVersion(models.Model):
    """One uploaded PDF of the report (numbered), and its stamped copy once
    issued. A corrected copy after issue is a new version (`is_correction`)."""

    report = models.ForeignKey(
        SoilReport, on_delete=models.CASCADE, related_name="versions"
    )
    number = models.PositiveSmallIntegerField()
    original = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    original_name = models.CharField(max_length=255, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    uploaded_at = models.DateTimeField(default=timezone.now)
    writer_checks = models.JSONField(default=list, blank=True)
    review_checks = models.JSONField(default=list, blank=True)
    is_correction = models.BooleanField(default=False)
    correction_reason = models.CharField(max_length=300, blank=True)
    stamped = models.ForeignKey(
        StoredFile, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # The stamp as made: size, corner, pages, margin and caption (D-139 #3).
    stamp = models.JSONField(default=dict, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(
                fields=["report", "number"], name="soil_report_version_number"
            )
        ]

    def __str__(self) -> str:
        return f"v{self.number}"


class WorkingFile(models.Model):
    """The writer's working file (Word, Excel, drawings), after review."""

    report = models.ForeignKey(
        SoilReport, on_delete=models.CASCADE, related_name="working_files"
    )
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["pk"]

    def __str__(self) -> str:
        return self.name
