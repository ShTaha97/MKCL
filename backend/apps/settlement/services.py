"""Changing calculation sets (P7-T02): validation, recomputing, audit."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.accounts.models import User
from apps.core import audit
from apps.core.models import FileKind, StoredFile

from . import calc, workbook
from .models import CalcMode, CalculationSet, Footing, SetFile

HttpLike = HttpRequest | Request | None

SET_FIELDS = (
    "reference",
    "tag",
    "kind",
    "mode",
    "header_project",
    "header_district",
    "header_client",
    "header_date",
    "bearing",
    "es",
    "depth",
    "thickness",
    "water_depth",
    "rock_cd",
    "rock_q",
    "rock_v",
    "rock_j",
    "rock_mr",
    "rock_qun",
)


class NoWorkbook(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "no_workbook"
    default_detail = _(
        "Only automatic soil calculations have a workbook; upload the file instead."
    )


class InputsIncomplete(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "inputs_incomplete"
    default_detail = _("This footing has no result yet: complete the inputs.")


class HeaderNotEnglish(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "header_not_english"
    default_detail = _(
        "The header must be in English before the file can be downloaded."
    )


def _field_error(field: str, code: str, message: Any) -> ValidationError:
    return ValidationError({field: [ErrorDetail(str(message), code=code)]})


# Computing ------------------------------------------------------------------------


@dataclass(frozen=True)
class SetInputs:
    """What a footing's result depends on, from a saved set or a preview."""

    kind: calc.Kind
    bearing: float | None = None
    es: float | None = None
    depth: float | None = None
    thickness: float | None = None
    water_depth: float | None = None
    rock_cd: float | None = None
    rock_q: float = 0.27
    rock_v: float = 0.2
    rock_j: float = 0.1
    rock_mr: float = 250.0
    rock_qun: float = 25.0

    @classmethod
    def of(cls, values: Mapping[str, Any]) -> "SetInputs":
        names = cls.__dataclass_fields__
        kept = {name: values[name] for name in names if name in values}
        kept["kind"] = calc.Kind(values["kind"])
        return cls(**kept)

    @classmethod
    def of_set(cls, calc_set: CalculationSet) -> "SetInputs":
        return cls.of(
            {name: getattr(calc_set, name) for name in cls.__dataclass_fields__}
        )

    @property
    def template(self) -> calc.Template | None:
        if self.kind == calc.Kind.ROCK:
            return None
        return calc.choose_template(self.kind, self.water_depth is not None)

    def soil(self, width: float, length: float) -> calc.SoilInputs:
        if self.bearing is None or self.es is None or self.depth is None:
            raise calc.CalcError(
                "inputs_missing", "Bearing capacity, Es and founding depth are needed."
            )
        template = self.template
        water = template is not None and calc.TEMPLATES[template].water
        return calc.SoilInputs(
            q0=calc.contact_pressure(self.bearing),
            es=self.es,
            depth=self.depth,
            width=width,
            length=length,
            thickness=(
                self.thickness if self.thickness is not None else calc.DEFAULT_THICKNESS
            ),
            water_below=(
                calc.water_below_founding(self.water_depth, self.depth)
                if water and self.water_depth is not None
                else None
            ),
        )

    def rock(self, width: float, length: float) -> calc.RockInputs:
        return calc.RockInputs(
            width=width,
            length=length,
            cd=self.rock_cd,
            q=self.rock_q,
            v=self.rock_v,
            j=self.rock_j,
            mr=self.rock_mr,
            qun=self.rock_qun,
        )


def footing_size(width: float, length: float) -> tuple[float, float]:
    """B is the smaller side (the old parseSizes)."""
    return min(width, length), max(width, length)


def compute(inputs: SetInputs, width: float, length: float) -> dict[str, Any]:
    """The result of one footing as stored in `Footing.details`.

    Never raises for bad inputs: `error` then holds the code and `settlement` is
    None.
    """
    width, length = footing_size(width, length)
    base: dict[str, Any] = {"width": width, "length": length, "error": ""}
    try:
        if inputs.kind == calc.Kind.ROCK:
            rock = calc.rock_settlement(inputs.rock(width, length))
            return {
                **base,
                "template": None,
                "case": "Rock",
                "final_cell": "G19",
                "settlement": rock.settlement,
                "em": rock.em,
                "ratio": rock.ratio,
                "cd": rock.cd,
                "cd_from_table": rock.cd_from_table,
            }
        soil_inputs = inputs.soil(width, length)
        template = calc.choose_template(inputs.kind, inputs.water_depth is not None)
        result = calc.soil_settlement(soil_inputs, template)
    except calc.CalcError as error:
        return {**base, "settlement": None, "error": error.code}
    return {
        **base,
        "template": template.value,
        "case": calc.TEMPLATES[template].case,
        "final_cell": result.final_cell,
        "settlement": result.settlement,
        "delta_h": result.delta_h,
        "water_factor": result.water_factor,
        "depth_factor": result.depth_factor,
        "i1": result.i1,
        "i2": result.i2,
        "q0": soil_inputs.q0,
        "thickness": soil_inputs.thickness,
        "thickness_default": inputs.thickness is None,
        "water_below": soil_inputs.water_below,
        "water_ignored": template == calc.Template.MAT
        and inputs.water_depth is not None,
    }


def _apply(footing: Footing, inputs: SetInputs) -> None:
    details = compute(inputs, footing.width, footing.length)
    footing.details = details
    footing.settlement = details["settlement"]
    footing.error_code = details["error"]


def recompute(calc_set: CalculationSet) -> None:
    inputs = SetInputs.of_set(calc_set)
    for footing in calc_set.footings.all():
        _apply(footing, inputs)
        footing.save(update_fields=["details", "settlement", "error_code"])


# Sets ---------------------------------------------------------------------------


def _snapshot(calc_set: CalculationSet) -> dict[str, Any]:
    values = {name: getattr(calc_set, name) for name in SET_FIELDS}
    values["header_date"] = calc_set.header_date.isoformat()
    return values


def _check_numbers(values: Mapping[str, Any]) -> None:
    for name in ("bearing", "es", "depth", "thickness", "water_depth", "rock_cd"):
        value = values.get(name)
        if value is not None and not math.isfinite(value):
            raise _field_error(name, "invalid", _("Enter a number."))


def _clean(values: Mapping[str, Any]) -> dict[str, Any]:
    cleaned = dict(values)
    _check_numbers(cleaned)
    if "tag" in cleaned:
        cleaned["tag"] = workbook.clean_tag(cleaned["tag"])
    if "reference" in cleaned:
        cleaned["reference"] = cleaned["reference"].strip().upper()
    for name in ("header_project", "header_district", "header_client"):
        if name in cleaned:
            cleaned[name] = " ".join(cleaned[name].split())
    return cleaned


@transaction.atomic
def create_set(
    actor: User, values: Mapping[str, Any], *, request: HttpLike = None
) -> CalculationSet:
    cleaned = _clean(values)
    sizes = cleaned.pop("footings", [])
    calc_set = CalculationSet.objects.create(created_by=actor, **cleaned)
    inputs = SetInputs.of_set(calc_set)
    seen: set[tuple[float, float]] = set()
    for size in sizes:
        width, length = footing_size(size["width"], size["length"])
        if (width, length) in seen:
            continue
        seen.add((width, length))
        footing = Footing(calc_set=calc_set, width=width, length=length)
        _apply(footing, inputs)
        footing.save()
    audit.record(
        "settlement.set.created",
        actor=actor,
        request=request,
        target=calc_set,
        after={**_snapshot(calc_set), "footings": sorted(seen)},
    )
    return calc_set


@transaction.atomic
def update_set(
    actor: User,
    calc_set: CalculationSet,
    values: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> CalculationSet:
    calc_set = CalculationSet.objects.select_for_update().get(pk=calc_set.pk)
    before = _snapshot(calc_set)
    for name, value in _clean(values).items():
        setattr(calc_set, name, value)
    after = _snapshot(calc_set)
    if after == before:
        return calc_set
    calc_set.updated_at = timezone.now()
    calc_set.save()
    recompute(calc_set)
    changed = [name for name in after if after[name] != before[name]]
    audit.record(
        "settlement.set.updated",
        actor=actor,
        request=request,
        target=calc_set,
        before={name: before[name] for name in changed},
        after={name: after[name] for name in changed},
    )
    return calc_set


@transaction.atomic
def delete_set(
    actor: User, calc_set: CalculationSet, *, request: HttpLike = None
) -> None:
    snapshot = _snapshot(calc_set)
    snapshot["files"] = [str(f.file_id) for f in calc_set.files.all()]
    audit.record(
        "settlement.set.deleted",
        actor=actor,
        request=request,
        target=calc_set,
        before=snapshot,
    )
    calc_set.delete()


# Footings -----------------------------------------------------------------------


def _require_free_size(
    calc_set: CalculationSet, width: float, length: float, exclude: int | None = None
) -> None:
    taken = calc_set.footings.filter(width=width, length=length)
    if exclude is not None:
        taken = taken.exclude(pk=exclude)
    if taken.exists():
        raise _field_error("width", "footing_exists", _("This size is already there."))


def _touch(calc_set: CalculationSet) -> None:
    calc_set.updated_at = timezone.now()
    calc_set.save(update_fields=["updated_at"])


@transaction.atomic
def add_footing(
    actor: User,
    calc_set: CalculationSet,
    width: float,
    length: float,
    *,
    request: HttpLike = None,
) -> Footing:
    width, length = footing_size(width, length)
    _require_free_size(calc_set, width, length)
    footing = Footing(calc_set=calc_set, width=width, length=length)
    _apply(footing, SetInputs.of_set(calc_set))
    footing.save()
    _touch(calc_set)
    audit.record(
        "settlement.footing.created",
        actor=actor,
        request=request,
        target=calc_set,
        after={"footing": footing.pk, "width": width, "length": length},
    )
    return footing


@transaction.atomic
def update_footing(
    actor: User,
    footing: Footing,
    width: float,
    length: float,
    *,
    request: HttpLike = None,
) -> Footing:
    width, length = footing_size(width, length)
    before = {"width": footing.width, "length": footing.length}
    if (width, length) == (footing.width, footing.length):
        return footing
    _require_free_size(footing.calc_set, width, length, exclude=footing.pk)
    footing.width, footing.length = width, length
    _apply(footing, SetInputs.of_set(footing.calc_set))
    footing.save()
    _touch(footing.calc_set)
    audit.record(
        "settlement.footing.updated",
        actor=actor,
        request=request,
        target=footing.calc_set,
        before={"footing": footing.pk, **before},
        after={"footing": footing.pk, "width": width, "length": length},
    )
    return footing


@transaction.atomic
def delete_footing(actor: User, footing: Footing, *, request: HttpLike = None) -> None:
    calc_set = footing.calc_set
    audit.record(
        "settlement.footing.deleted",
        actor=actor,
        request=request,
        target=calc_set,
        before={
            "footing": footing.pk,
            "width": footing.width,
            "length": footing.length,
        },
    )
    footing.delete()
    _touch(calc_set)


# Workbook -----------------------------------------------------------------------


def header_of(calc_set: CalculationSet) -> workbook.Header:
    return workbook.Header(
        project=calc_set.header_project,
        district=calc_set.header_district,
        client=calc_set.header_client,
        date=calc_set.header_date,
        reference=calc_set.reference,
    )


def workbook_name(calc_set: CalculationSet, footing: Footing) -> str | None:
    template = SetInputs.of_set(calc_set).template
    if template is None:
        return None
    return workbook.file_name(
        calc_set.reference, calc_set.tag, footing.width, footing.length, template
    )


def filled_workbook(calc_set: CalculationSet, footing: Footing) -> tuple[str, bytes]:
    """The company's workbook for one footing, as (file name, bytes)."""
    inputs = SetInputs.of_set(calc_set)
    template = inputs.template
    if calc_set.mode != CalcMode.AUTO or template is None:
        raise NoWorkbook
    header = header_of(calc_set)
    if header.arabic_fields():
        raise HeaderNotEnglish
    try:
        soil = inputs.soil(footing.width, footing.length)
        result = calc.soil_settlement(soil, template)
    except calc.CalcError as error:
        raise InputsIncomplete(code=error.code) from error
    name = workbook.file_name(
        calc_set.reference, calc_set.tag, footing.width, footing.length, template
    )
    return name, workbook.fill(header, soil, result)


# Uploaded files -----------------------------------------------------------------


@transaction.atomic
def attach_file(
    actor: User,
    calc_set: CalculationSet,
    stored: StoredFile,
    *,
    request: HttpLike = None,
) -> SetFile:
    """The caller's own finished .xlsx upload, not yet attached anywhere."""
    used = SetFile.objects.filter(file=stored).exists()
    if stored.kind != FileKind.SHEET or stored.created_by_id != actor.pk or used:
        raise _field_error("file", "file_not_usable", _("Upload the Excel file again."))
    attached = SetFile.objects.create(
        calc_set=calc_set, file=stored, name=stored.name, uploaded_by=actor
    )
    _touch(calc_set)
    audit.record(
        "settlement.file.uploaded",
        actor=actor,
        request=request,
        target=calc_set,
        after={"file": str(stored.pk), "name": stored.name},
    )
    return attached


@transaction.atomic
def remove_file(actor: User, attached: SetFile, *, request: HttpLike = None) -> None:
    """Takes the file off the set; the stored bytes stay (files never change)."""
    calc_set = attached.calc_set
    audit.record(
        "settlement.file.removed",
        actor=actor,
        request=request,
        target=calc_set,
        before={"file": str(attached.file_id), "name": attached.name},
    )
    attached.delete()
    _touch(calc_set)
