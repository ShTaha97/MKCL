"""Shapes of the level-receipts API. Payment is shown only with `lab.money.view`."""

from typing import Any

from rest_framework import serializers

from apps.core.models import StoredFile
from apps.master.models import Customer
from apps.soil.models import SoilProject

from .. import rules, services
from ..models import (
    Base,
    Bottom,
    Decision,
    Kind,
    LevelReceipt,
    PastSummary,
    PayStatus,
    PhotoSlot,
    ReceiptEvent,
    ReceiptNote,
    ReceiptPhoto,
    ReceiptVisit,
    Source,
    State,
    Street,
    Title,
)

MONEY_FIELDS = ("pay_status",)
KIND_CHOICES = [*Kind.choices, ("level", "منسوب")]


def _name(user: Any) -> str:
    return services.who(user) if user is not None else ""


class ReceiptFilterSerializer(serializers.Serializer[Any]):
    q = serializers.CharField(required=False, allow_blank=True)
    state = serializers.ChoiceField(choices=State.choices, required=False)
    day = serializers.DateField(required=False)
    technician = serializers.IntegerField(required=False)
    is_trial = serializers.BooleanField(required=False, allow_null=True, default=None)


class ReceiptSerializer(serializers.ModelSerializer[LevelReceipt]):
    """A request row."""

    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    state_label = serializers.CharField(source="get_state_display", read_only=True)
    technician_name = serializers.SerializerMethodField()
    pay_status = serializers.ChoiceField(
        choices=PayStatus.choices, read_only=True, allow_null=True
    )
    is_paid = serializers.SerializerMethodField()
    has_child = serializers.SerializerMethodField()

    class Meta:
        model = LevelReceipt
        fields = [
            "id",
            "number",
            "letter_number",
            "kind",
            "kind_label",
            "state",
            "state_label",
            "source",
            "mg",
            "title",
            "client_name",
            "plot_number",
            "plan",
            "district",
            "depth",
            "bearing",
            "base",
            "summary_confirmed",
            "visit_date",
            "urgent",
            "exception_reason",
            "technician",
            "technician_name",
            "comparison",
            "difference",
            "danger",
            "wide",
            "mismatch",
            "decision",
            "decision_auto",
            "return_reason",
            "pay_status",
            "is_paid",
            "is_trial",
            "parent",
            "has_child",
            "created_at",
        ]
        read_only_fields = fields

    def get_technician_name(self, receipt: LevelReceipt) -> str:
        return _name(receipt.technician)

    def get_is_paid(self, receipt: LevelReceipt) -> bool | None:
        return receipt.is_paid if self.context.get("money", False) else None

    def get_has_child(self, receipt: LevelReceipt) -> bool:
        return LevelReceipt.objects.filter(parent=receipt).exists()

    def to_representation(self, instance: LevelReceipt) -> dict[str, Any]:
        data = dict(super().to_representation(instance))
        if not self.context.get("money", False):
            for name in MONEY_FIELDS:
                data[name] = None
        return data


class ReceiptVisitSerializer(serializers.ModelSerializer[ReceiptVisit]):
    by_name = serializers.SerializerMethodField()
    street_label = serializers.CharField(source="get_street_display", read_only=True)
    bottom_label = serializers.CharField(source="get_bottom_display", read_only=True)

    class Meta:
        model = ReceiptVisit
        fields = [
            "reading_n",
            "reading_s",
            "reading_e",
            "reading_w",
            "pit_level",
            "level",
            "after",
            "spread",
            "street",
            "street_label",
            "bottom",
            "bottom_label",
            "note",
            "by_name",
            "at",
        ]
        read_only_fields = fields

    def get_by_name(self, visit: ReceiptVisit) -> str:
        return _name(visit.by)


class ReceiptPhotoSerializer(serializers.ModelSerializer[ReceiptPhoto]):
    slot_label = serializers.CharField(source="get_slot_display", read_only=True)
    url = serializers.SerializerMethodField()

    class Meta:
        model = ReceiptPhoto
        fields = ["id", "slot", "slot_label", "taken_at", "url"]
        read_only_fields = fields

    def get_url(self, photo: ReceiptPhoto) -> str:
        return f"/api/v1/receipts/{photo.receipt_id}/photos/{photo.slot}/image/"


class ReceiptEventSerializer(serializers.ModelSerializer[ReceiptEvent]):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = ReceiptEvent
        fields = ["id", "text", "actor_name", "at"]
        read_only_fields = fields

    def get_actor_name(self, event: ReceiptEvent) -> str:
        return _name(event.actor)


class ReceiptNoteSerializer(serializers.ModelSerializer[ReceiptNote]):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = ReceiptNote
        fields = ["id", "text", "author_name", "at"]
        read_only_fields = fields

    def get_author_name(self, note: ReceiptNote) -> str:
        return _name(note.author)


class ReceiptDetailSerializer(ReceiptSerializer):
    """A request with its visit, photos, decision, notes and log."""

    external_file = serializers.UUIDField(source="external_file_id", read_only=True)
    decided_by_name = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()
    child = serializers.SerializerMethodField()
    visit = serializers.SerializerMethodField()
    photos = ReceiptPhotoSerializer(many=True, read_only=True)
    notes = ReceiptNoteSerializer(many=True, read_only=True)
    events = serializers.SerializerMethodField()
    letter_text = serializers.SerializerMethodField()
    generated_text = serializers.SerializerMethodField()
    may_recheck = serializers.SerializerMethodField()

    class Meta(ReceiptSerializer.Meta):
        fields = [
            *ReceiptSerializer.Meta.fields,
            "phone",
            "report_ref",
            "office_name",
            "note",
            "soil_project",
            "past_summary",
            "customer",
            "external_file",
            "exception_from",
            "decision_reason",
            "decided_by_name",
            "decided_at",
            "approved_by_name",
            "approved_at",
            "child",
            "visit",
            "photos",
            "notes",
            "events",
            "letter_text",
            "generated_text",
            "may_recheck",
        ]
        read_only_fields = fields

    def get_decided_by_name(self, receipt: LevelReceipt) -> str:
        if receipt.decision_auto:
            return services.SYSTEM
        return _name(receipt.decided_by)

    def get_approved_by_name(self, receipt: LevelReceipt) -> str:
        return _name(receipt.approved_by)

    def get_child(self, receipt: LevelReceipt) -> int | None:
        child = LevelReceipt.objects.filter(parent=receipt).first()
        return child.pk if child else None

    def get_visit(self, receipt: LevelReceipt) -> dict[str, Any] | None:
        visit = getattr(receipt, "visit", None)
        return dict(ReceiptVisitSerializer(visit).data) if visit else None

    def get_events(self, receipt: LevelReceipt) -> list[dict[str, Any]]:
        # The log is for the final approvers and the distributor (old canFinal).
        if not self.context.get("log", False):
            return []
        rows = receipt.events.select_related("actor")
        return [dict(row) for row in ReceiptEventSerializer(rows, many=True).data]

    def get_letter_text(self, receipt: LevelReceipt) -> str:
        """The letter's editable body as it stands (edited, or generated)."""
        return rules.body(services.letter_input(receipt))

    def get_generated_text(self, receipt: LevelReceipt) -> str:
        """The body before any edit; the decision form compares against it."""
        return rules.generated_body(services.letter_input(receipt, generated=True))

    def get_may_recheck(self, receipt: LevelReceipt) -> bool:
        return services.may_recheck(receipt)


class ReceiptCreateSerializer(serializers.Serializer[Any]):
    # Where the summary comes from (the model's `source`).
    summary_source = serializers.ChoiceField(choices=Source.choices)
    kind = serializers.ChoiceField(choices=KIND_CHOICES, default="level")
    soil_project: serializers.PrimaryKeyRelatedField[SoilProject] = (
        serializers.PrimaryKeyRelatedField(
            queryset=SoilProject.objects.select_related("customer", "project"),
            required=False,
            allow_null=True,
        )
    )
    past_summary: serializers.PrimaryKeyRelatedField[PastSummary] = (
        serializers.PrimaryKeyRelatedField(
            queryset=PastSummary.objects.all(), required=False, allow_null=True
        )
    )
    customer: serializers.PrimaryKeyRelatedField[Customer] = (
        serializers.PrimaryKeyRelatedField(
            queryset=Customer.objects.all(), required=False, allow_null=True
        )
    )
    mg = serializers.CharField(max_length=20, required=False, allow_blank=True)
    report_ref = serializers.CharField(max_length=100, required=False, allow_blank=True)
    office_name = serializers.CharField(
        max_length=200, required=False, allow_blank=True
    )
    title = serializers.ChoiceField(choices=Title.choices, required=False)
    client_name = serializers.CharField(
        max_length=200, required=False, allow_blank=True
    )
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    plot_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    plan = serializers.CharField(max_length=100, required=False, allow_blank=True)
    district = serializers.CharField(max_length=100, required=False, allow_blank=True)
    depth = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True
    )
    bearing = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True
    )
    base = serializers.ChoiceField(choices=Base.choices, default=Base.SOIL)
    pay_status = serializers.ChoiceField(
        choices=PayStatus.choices, default=PayStatus.UNPAID
    )
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    is_trial = serializers.BooleanField(default=False)


class ReceiptUpdateSerializer(serializers.Serializer[Any]):
    title = serializers.ChoiceField(choices=Title.choices, required=False)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    external_file = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(), required=False
    )


class AssignSerializer(serializers.Serializer[Any]):
    technician = serializers.IntegerField(allow_null=True)


class ScheduleSerializer(serializers.Serializer[Any]):
    day = serializers.DateField(required=False)
    today_reason = serializers.CharField(
        max_length=300, required=False, allow_blank=True
    )
    urgent = serializers.BooleanField(required=False, allow_null=True, default=None)


class PhotoWriteSerializer(serializers.Serializer[Any]):
    slot = serializers.ChoiceField(choices=PhotoSlot.choices)
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


class ReadingsSerializer(serializers.Serializer[Any]):
    N = serializers.DecimalField(max_digits=6, decimal_places=2)
    S = serializers.DecimalField(max_digits=6, decimal_places=2)
    E = serializers.DecimalField(max_digits=6, decimal_places=2)
    W = serializers.DecimalField(max_digits=6, decimal_places=2)


class VisitWriteSerializer(serializers.Serializer[Any]):
    readings = ReadingsSerializer()
    pit_level = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True
    )
    street = serializers.ChoiceField(choices=Street.choices)
    bottom = serializers.ChoiceField(choices=Bottom.choices)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    client_uuid = serializers.UUIDField(required=False, allow_null=True)


class DecideSerializer(serializers.Serializer[Any]):
    decision = serializers.ChoiceField(choices=Decision.choices)
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)
    letter_text = serializers.CharField(required=False, allow_blank=True)


class ReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, allow_blank=True)


class PaymentSerializer(serializers.Serializer[Any]):
    pay_status = serializers.ChoiceField(choices=PayStatus.choices)


class NoteWriteSerializer(serializers.Serializer[Any]):
    text = serializers.CharField(max_length=1000)
    client_uuid = serializers.UUIDField(required=False, allow_null=True)


class TechnicianSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    name = serializers.CharField()


class BoardReceiptSerializer(ReceiptSerializer):
    suggested = serializers.SerializerMethodField()
    suggested_name = serializers.SerializerMethodField()

    class Meta(ReceiptSerializer.Meta):
        fields = [*ReceiptSerializer.Meta.fields, "suggested", "suggested_name"]
        read_only_fields = fields

    def get_suggested(self, receipt: LevelReceipt) -> int | None:
        found = self.context.get("suggestions", {}).get(receipt.pk)
        return found.pk if found is not None else None

    def get_suggested_name(self, receipt: LevelReceipt) -> str:
        return _name(self.context.get("suggestions", {}).get(receipt.pk))


class BoardDaySerializer(serializers.Serializer[Any]):
    day = serializers.DateField()
    receipts = BoardReceiptSerializer(many=True)


class BoardSerializer(serializers.Serializer[Any]):
    today = serializers.DateField()
    technicians = TechnicianSerializer(many=True)
    days = BoardDaySerializer(many=True)


class ApplySerializer(serializers.Serializer[Any]):
    day = serializers.DateField(required=False, allow_null=True)


class AppliedSerializer(serializers.Serializer[Any]):
    assigned = serializers.IntegerField()


class LookupFilterSerializer(serializers.Serializer[Any]):
    mg = serializers.CharField()


class LookupSerializer(serializers.Serializer[Any]):
    """«ابحث برقم المشروع»: a soil project, a past project, or nothing."""

    found = serializers.ChoiceField(
        choices=["project", "project_no_recommendations", "past", "none"]
    )
    mg = serializers.CharField()
    soil_project = serializers.IntegerField(allow_null=True)
    past_summary = serializers.IntegerField(allow_null=True)
    client_name = serializers.CharField()
    plot_number = serializers.CharField()
    plan = serializers.CharField()
    district = serializers.CharField()
    depth = serializers.DecimalField(max_digits=6, decimal_places=2, allow_null=True)
    bearing = serializers.DecimalField(max_digits=6, decimal_places=2, allow_null=True)
    base = serializers.ChoiceField(choices=Base.choices, allow_null=True)
    suggested_title = serializers.IntegerField()


class LetterAssetsSerializer(serializers.Serializer[Any]):
    letterhead = serializers.CharField()
    signature = serializers.CharField()
    stamp = serializers.CharField()


class LetterSerializer(serializers.Serializer[Any]):
    """The A4 print page: the Hijri date is made in the browser (Umm al-Qura)."""

    number = serializers.CharField()
    letter_number = serializers.CharField()
    date = serializers.DateField()
    title = serializers.CharField()
    addressee_prefix = serializers.CharField()
    addressee_suffix = serializers.CharField()
    client_name = serializers.CharField()
    greeting = serializers.CharField()
    paragraphs = serializers.ListField(child=serializers.CharField())
    closing = serializers.CharField()
    company_name = serializers.CharField()
    company_short = serializers.CharField()
    signatory_name = serializers.CharField(allow_blank=True)
    signatory_title = serializers.CharField(allow_blank=True)
    phones = serializers.CharField(allow_blank=True)
    watermark = serializers.ChoiceField(
        choices=[("", "none"), ("draft", "مسودة"), ("trial", "تجريبي")],
        allow_blank=True,
    )
    status = serializers.ChoiceField(
        choices=[
            ("not_approved", "مسودة — لم يعتمد بعد"),
            ("unpaid", "مسودة — لم يسدد"),
            ("approved", "معتمد"),
        ]
    )
    is_trial = serializers.BooleanField()
    qr_url = serializers.CharField(allow_null=True)
    assets = LetterAssetsSerializer()


class PastSummarySerializer(serializers.ModelSerializer[PastSummary]):
    class Meta:
        model = PastSummary
        fields = [
            "id",
            "mg",
            "client_name",
            "plot_number",
            "plan",
            "district",
            "depth",
            "bearing",
            "street",
            "base",
            "note",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]
        extra_kwargs: dict[str, dict[str, Any]] = {"mg": {"validators": []}}


class PastFilterSerializer(serializers.Serializer[Any]):
    q = serializers.CharField(required=False, allow_blank=True)
