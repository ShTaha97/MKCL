"""The master data both sections share (D-012, D-082..D-095).

Change these records through `apps.master.services`, which holds the rules and
writes the audit log. Every record keeps its old-system ids for the importer.
"""

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, ClassVar

from django.conf import settings
from django.db import models
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext_lazy as _

from apps.core import secrets as vault
from apps.core.text import phone_key, plot_key, search_key

DEFAULT_CITY = "المدينة المنورة"


def id_number_hash(digits: str) -> str:
    """Matches equal ID/CR numbers without storing them readably (D-095)."""
    return salted_hmac(
        "mkcl.master.customer.id", digits, algorithm="sha256"
    ).hexdigest()


def _with_keys(
    update_fields: Iterable[str] | None, keys: dict[str, str]
) -> list[str] | None:
    """`update_fields` plus the keys derived from the fields being saved."""
    if update_fields is None:
        return None
    fields = set(update_fields)
    fields.update(key for key, source in keys.items() if source in fields)
    return sorted(fields)


class Record(models.Model):
    """What every master record carries."""

    is_archived = models.BooleanField(_("archived"), default=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("updated by"),
    )

    if TYPE_CHECKING:
        # Every concrete subclass has one; the type stubs cannot infer that.
        objects: ClassVar[models.Manager[Any]]

    class Meta:
        abstract = True


class EngineeringOffice(Record):
    name = models.CharField(_("name"), max_length=200)
    name_key = models.CharField(max_length=600, editable=False, default="")
    cr = models.CharField(_("commercial registration"), max_length=32, blank=True)
    contact = models.CharField(_("contact person"), max_length=150, blank=True)
    phone = models.CharField(_("phone"), max_length=32, blank=True)
    email = models.EmailField(_("e-mail"), blank=True)
    legacy_id = models.PositiveIntegerField(
        _("old system id"), null=True, blank=True, unique=True
    )

    class Meta:
        verbose_name = _("engineering office")
        verbose_name_plural = _("engineering offices")
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name_key = search_key(self.name)
        if "update_fields" in kwargs:
            keys = {"name_key": "name"}
            kwargs["update_fields"] = _with_keys(kwargs["update_fields"], keys)
        super().save(*args, **kwargs)


class Customer(Record):
    class Kind(models.TextChoices):
        INDIVIDUAL = "individual", _("Individual")
        COMPANY = "company", _("Company")
        GOVERNMENT = "government", _("Government")
        OFFICE = "office", _("Engineering office")
        OTHER = "other", _("Other")

    # Random and permanent (D-082).
    code = models.CharField(_("code"), max_length=9, unique=True, editable=False)
    kind = models.CharField(
        _("kind"), max_length=16, choices=Kind.choices, default=Kind.INDIVIDUAL
    )
    name = models.CharField(_("name"), max_length=200)
    # Longer than `name`: case folding can lengthen a few characters.
    name_key = models.CharField(max_length=600, editable=False, db_index=True)
    mobile = models.CharField(_("mobile"), max_length=32, blank=True)
    mobile_key = models.CharField(
        max_length=32, blank=True, editable=False, db_index=True
    )
    mobile2 = models.CharField(_("second mobile"), max_length=32, blank=True)
    mobile2_key = models.CharField(
        max_length=32, blank=True, editable=False, db_index=True
    )
    email = models.EmailField(_("e-mail"), blank=True)
    usual_office = models.ForeignKey(
        EngineeringOffice,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="usual_customers",
        verbose_name=_("usual engineering office"),
    )
    notes = models.TextField(_("notes"), blank=True)
    # The ID or CR number, never stored readably (D-095).
    id_ciphertext = models.TextField(blank=True, editable=False)
    id_hash = models.CharField(max_length=64, blank=True, editable=False)
    legacy_barcode_id = models.PositiveIntegerField(
        _("old barcode id"), null=True, blank=True, unique=True
    )
    legacy_lab_code = models.CharField(_("old lab code"), max_length=32, blank=True)

    class Meta:
        verbose_name = _("customer")
        verbose_name_plural = _("customers")
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["id_hash"],
                condition=~models.Q(id_hash=""),
                name="master_customer_id_hash_unique",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name_key = search_key(self.name)
        self.mobile_key = phone_key(self.mobile)
        self.mobile2_key = phone_key(self.mobile2)
        keys = {"name_key": "name", "mobile_key": "mobile", "mobile2_key": "mobile2"}
        if "update_fields" in kwargs:
            kwargs["update_fields"] = _with_keys(kwargs["update_fields"], keys)
        super().save(*args, **kwargs)

    @property
    def id_number(self) -> str:
        if not self.id_ciphertext:
            return ""
        return vault.decrypt(self.id_ciphertext, label=f"customer {self.pk}")

    @property
    def id_masked(self) -> str:
        """The last 4 digits only: what people without `view_ids` see (D-083)."""
        number = self.id_number
        return "•" * (len(number) - 4) + number[-4:] if number else ""

    def set_id_number(self, digits: str) -> None:
        """`digits` is already normalised and valid, or empty to clear it."""
        self.id_ciphertext = vault.encrypt(digits) if digits else ""
        self.id_hash = id_number_hash(digits) if digits else ""


class Plot(Record):
    """A piece of land, identified by city and plot key (D-086)."""

    class IdType(models.TextChoices):
        DEED = "deed", _("Deed")
        INVESTMENT = "investment", _("Investment contract")
        PLAN_SITE = "plan_site", _("Plan and site")
        COORDINATES = "coordinates", _("Coordinates only")

    city = models.CharField(_("city"), max_length=100, default=DEFAULT_CITY)
    # D-096: spelling variants of a city name are the same city.
    city_key = models.CharField(max_length=100, editable=False, default="")
    plan = models.CharField(_("plan"), max_length=100)
    plot_number = models.CharField(_("plot number"), max_length=50)
    key = models.CharField(_("plot key"), max_length=200, editable=False)
    district = models.CharField(_("district"), max_length=100, blank=True)
    district_key = models.CharField(max_length=300, editable=False, default="")
    id_type = models.CharField(
        _("identified by"), max_length=16, choices=IdType.choices, blank=True
    )
    deed_number = models.CharField(_("deed number"), max_length=64, blank=True)
    deed_date = models.DateField(_("deed date"), null=True, blank=True)
    area_m2 = models.DecimalField(
        _("area (m²)"), max_digits=12, decimal_places=2, null=True, blank=True
    )
    lat = models.DecimalField(
        _("latitude"), max_digits=9, decimal_places=6, null=True, blank=True
    )
    lng = models.DecimalField(
        _("longitude"), max_digits=9, decimal_places=6, null=True, blank=True
    )
    # Cleared by any edit (D-092). PROTECT: an approval never loses its approver.
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approved by"),
    )
    approved_at = models.DateTimeField(_("approved at"), null=True, blank=True)
    legacy_lab_id = models.CharField(_("old lab id"), max_length=32, blank=True)

    class Meta:
        verbose_name = _("plot")
        verbose_name_plural = _("plots")
        ordering = ["city", "key"]
        constraints = [
            models.UniqueConstraint(
                fields=["city_key", "key"], name="master_plot_city_key_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.city} {self.key}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.key = plot_key(self.plan, self.plot_number) or ""
        self.city_key = search_key(self.city)
        self.district_key = search_key(self.district)
        if "update_fields" in kwargs:
            fields = _with_keys(kwargs["update_fields"], {"key": "plan"})
            fields = _with_keys(fields, {"city_key": "city"})
            fields = _with_keys(fields, {"district_key": "district"})
            kwargs["update_fields"] = _with_keys(fields, {"key": "plot_number"})
        super().save(*args, **kwargs)

    def owners_in_order(self) -> list["PlotOwner"]:
        """The current owner first, then the previous ones, newest first."""
        return list(
            self.owners.select_related("customer").order_by("-is_current", "-pk")
        )


class PlotOwner(models.Model):
    """One link of a plot's owner chain: a name, maybe a customer (D-087)."""

    plot = models.ForeignKey(
        Plot, on_delete=models.CASCADE, related_name="owners", verbose_name=_("plot")
    )
    name = models.CharField(_("name"), max_length=200)
    name_key = models.CharField(max_length=600, editable=False, default="")
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="owned_plots",
        verbose_name=_("customer"),
    )
    since = models.DateField(_("owner since"), null=True, blank=True)
    is_current = models.BooleanField(_("current owner"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )

    class Meta:
        verbose_name = _("plot owner")
        verbose_name_plural = _("plot owners")
        constraints = [
            models.UniqueConstraint(
                fields=["plot"],
                condition=models.Q(is_current=True),
                name="master_plotowner_one_current",
            )
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name_key = search_key(self.name)
        if "update_fields" in kwargs:
            keys = {"name_key": "name"}
            kwargs["update_fields"] = _with_keys(kwargs["update_fields"], keys)
        super().save(*args, **kwargs)


class Project(Record):
    """A customer's job on a plot (D-088)."""

    name = models.CharField(_("name"), max_length=200)
    name_key = models.CharField(max_length=600, editable=False, default="")
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="projects",
        verbose_name=_("customer"),
    )
    office = models.ForeignKey(
        EngineeringOffice,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="projects",
        verbose_name=_("engineering office"),
    )
    plot = models.ForeignKey(
        Plot,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="projects",
        verbose_name=_("plot"),
    )
    district = models.CharField(_("district"), max_length=100, blank=True)
    # The old barcode projects' "land" number (D-132): plain text, no plan, so
    # it cannot make a Plot (D-086).
    land_number = models.CharField(_("land number"), max_length=50, blank=True)
    legacy_barcode_id = models.PositiveIntegerField(
        _("old barcode id"), null=True, blank=True, unique=True
    )
    legacy_lab_id = models.CharField(_("old lab id"), max_length=32, blank=True)

    class Meta:
        verbose_name = _("project")
        verbose_name_plural = _("projects")
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name_key = search_key(self.name)
        if "update_fields" in kwargs:
            keys = {"name_key": "name"}
            kwargs["update_fields"] = _with_keys(kwargs["update_fields"], keys)
        super().save(*args, **kwargs)
