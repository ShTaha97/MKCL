"""The lab's typed settings (spec §5.1 `settings`: stamp, templates, receipts).

Each key has a type, a default and its limits. Stored values live in
`LabSetting`; a key never set reads as its default. P7 (lab stamp) and P8
(level receipts) read them with `value(key)`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ErrorDetail, ValidationError

from .models import LabSetting


@dataclass(frozen=True)
class SettingSpec:
    key: str
    kind: str  # "int" | "decimal" | "choice" | "text" | "bool"
    default: Any
    group: str
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] = field(default_factory=tuple)
    max_length: int = 200


SPECS: tuple[SettingSpec, ...] = (
    # Lab stamp (spec §14: 60 pt, first page, bottom-left by default).
    SettingSpec("stamp.size_pt", "int", 60, "stamp", minimum=30, maximum=150),
    SettingSpec("stamp.pages", "choice", "first", "stamp", choices=("first", "all")),
    SettingSpec(
        "stamp.position",
        "choice",
        "bottom-left",
        "stamp",
        choices=("bottom-left", "bottom-right", "top-left", "top-right"),
    ),
    SettingSpec("stamp.margin_pt", "int", 18, "stamp", minimum=0, maximum=144),
    # Letters and reports are signed by the lab manager (spec §3.3, §7).
    SettingSpec("letters.manager_name", "text", "", "letters", max_length=150),
    SettingSpec("letters.manager_title", "text", "مدير المختبر", "letters"),
    # The level-receipt letter (D-143 #2): its mobiles, and the region in its
    # first paragraph. No numbers by default: the lab types its own.
    SettingSpec("letters.phones", "text", "", "letters"),
    SettingSpec(
        "letters.region", "text", "منطقة المدينة المنورة", "letters", max_length=100
    ),
    # Level receipts (spec §7); P8 uses these.
    SettingSpec("receipts.cutoff_hour", "int", 11, "receipts", minimum=0, maximum=23),
    SettingSpec("receipts.skip_friday", "bool", True, "receipts"),
    SettingSpec(
        "receipts.tolerance_m", "decimal", 0.05, "receipts", minimum=0, maximum=1
    ),
    SettingSpec(
        "receipts.max_spread_m", "decimal", 0.1, "receipts", minimum=0, maximum=2
    ),
    SettingSpec(
        "receipts.photos_required", "int", 8, "receipts", minimum=0, maximum=12
    ),
)
BY_KEY: dict[str, SettingSpec] = {spec.key: spec for spec in SPECS}


def value(key: str) -> Any:
    spec = BY_KEY[key]
    row = LabSetting.objects.filter(key=key).first()
    return spec.default if row is None else row.value


def all_values() -> dict[str, Any]:
    stored = dict(LabSetting.objects.values_list("key", "value"))
    return {spec.key: stored.get(spec.key, spec.default) for spec in SPECS}


def _error(key: str, code: str, message: Any) -> ValidationError:
    return ValidationError({key: [ErrorDetail(str(message), code=code)]})


def clean(values: Mapping[str, Any]) -> dict[str, Any]:
    """Checks each value against its key's type and limits; unknown keys fail."""
    cleaned: dict[str, Any] = {}
    for key, raw in values.items():
        spec = BY_KEY.get(key)
        if spec is None:
            raise _error(key, "unknown_setting", _("This setting does not exist."))
        cleaned[key] = _clean_one(spec, raw)
    return cleaned


def _clean_one(spec: SettingSpec, raw: Any) -> Any:
    if spec.kind == "bool":
        if not isinstance(raw, bool):
            raise _error(spec.key, "invalid", _("Choose yes or no."))
        return raw
    if spec.kind == "choice":
        if raw not in spec.choices:
            raise _error(spec.key, "invalid_choice", _("Choose one of the options."))
        return raw
    if spec.kind == "text":
        if not isinstance(raw, str) or len(raw.strip()) > spec.max_length:
            raise _error(spec.key, "invalid", _("The text is too long."))
        return raw.strip()
    number = _number(spec, raw)
    if (spec.minimum is not None and number < spec.minimum) or (
        spec.maximum is not None and number > spec.maximum
    ):
        raise _error(
            spec.key,
            "out_of_range",
            _("Enter a value from %(min)s to %(max)s.")
            % {"min": spec.minimum, "max": spec.maximum},
        )
    return number


def _number(spec: SettingSpec, raw: Any) -> float | int:
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        raise _error(spec.key, "invalid", _("Enter a number."))
    if spec.kind == "int":
        if raw != int(raw):
            raise _error(spec.key, "invalid", _("Enter a whole number."))
        return int(raw)
    return float(raw)
