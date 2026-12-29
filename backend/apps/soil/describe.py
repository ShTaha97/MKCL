"""The engineer's work on the log (P7-T01, D-139 #8): description, samples,
log approval with the recommendations, and the recommendations summary.

Old system: lab.js [SOIL:DESCRIBE] 3463-3927, openApprove 11872, approveLog
14255 and [SOIL:RECS] 15737. The suggestions follow the report's tables:
density or consistency from the layer's SPT N, fracturing from its RQD. The
engineer may choose otherwise; the driller's type is kept in `driller_type`.
"""

import datetime
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ErrorDetail, ValidationError

from apps.access.checks import codes_for
from apps.accounts.models import User
from apps.core import audit
from apps.core.text import to_latin_digits
from apps.lab import services as lab
from apps.settlement import services as settlement
from apps.settlement.models import CalculationSet

from . import workflow
from .errors import (
    DescriptionIncomplete,
    LogNotReviewable,
    NotSamplesHold,
    RecommendationsFrozen,
    RecommendationsMissing,
    SamplesPending,
    StageChanged,
    StageNotAllowed,
    TransitionInvalid,
    field_error,
)
from .field import Missing, kind_of
from .models import (
    Base,
    Borehole,
    BoreholeLog,
    Layer,
    LogLevel,
    LogStatus,
    ProjectLog,
    RecommendationEdit,
    Recommendations,
    SoilProject,
    SptReading,
    Stage,
)

DESCRIBE = "lab.soil.describe"
REVIEW = "lab.soil.review"
FINAL = "lab.final_approve"
SAMPLES_TASK = "soil.samples"
CALC_TASK = "soil.calculation"
SAMPLES_STAGE = "samples"

# The report's tables (lab.js 2579-2602).
DENSITY = ("Very loose", "Loose", "Medium dense", "Dense", "Very dense")
CONSISTENCY = ("Very soft", "Soft", "Medium stiff", "Very stiff", "Hard")
WEATHERING = (
    "Fresh",
    "Slightly weathered",
    "Moderately to slightly weathered",
    "Moderately weathered",
    "Highly to moderately weathered",
    "Highly weathered",
    "Completely to highly weathered",
    "Completely weathered",
)
FRACTURING = (
    "Very highly fractured",
    "Highly fractured",
    "Moderately fractured",
    "Slightly fractured",
    "Massive",
)

# The 6 checks of the log approval (YCHK, lab.js 11742), verbatim.
LOG_CHECKS = (
    "راجعت تصنيف كل الطبقات",
    "منسوب المياه مطابق لقراءة الحفار",
    "حد التأسيس والتحمل مدخلين",
    "سمك الردم الهندسي والبحص مدخلين",
    "عمق الحفر لا يقف داخل طبقة ردم",
    "تأكدت من مناسيب الشوارع ومنسوب الأرض الطبيعية",
)

DESCRIPTION_FIELDS = (
    "soil_type",
    "colour",
    "moisture",
    "density",
    "weathering",
    "fracturing",
    "boulders",
    "boulders_percent",
    "note",
)
# What "copy from another borehole" takes (lab.js 3865).
COPY_FIELDS = (
    "soil_type",
    "colour",
    "density",
    "moisture",
    "boulders",
    "weathering",
    "fracturing",
)

_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_COHESIVE = re.compile(
    r"^(sandy |gravelly )?(lean |fat |silty |elastic )?(clay|silt)\b", re.IGNORECASE
)
_SYMBOL = re.compile(r"\b(C[LH]|M[LH])\b")


def _log_line(project: SoilProject, level: str, text: str) -> None:
    ProjectLog.objects.create(soil_project=project, level=level, text=text[:500])


def _name(user: User | None) -> str:
    if user is None:
        return ""
    return user.display_name or user.username


def fmt(value: Decimal | float | int | None) -> str:
    """Like the old fmtN: at most 3 decimals, no trailing zeros."""
    if value is None:
        return ""
    number = round(float(value), 3)
    return f"{number:g}" if abs(number) < 1e15 else str(number)


def _numbers(text: str) -> list[float]:
    return [float(x) for x in _NUMBER.findall(to_latin_digits(text))]


# Suggestions (lab.js 3471-3540) ----------------------------------------------------


_DASHED = re.compile(r"\s[\u2014\u2013-]\s")
_LATIN = re.compile(r"[A-Za-z]")


def english(soil_type: str) -> str:
    """The English part of «عربي (English)» or of the driller list's
    «عربي — English», else the whole text (old EN)."""
    found = re.search(r"\((.+)\)", soil_type)
    if found:
        return found.group(1)
    parts = [part.strip() for part in _DASHED.split(soil_type)]
    latin = [part for part in parts[1:] if _LATIN.search(part)]
    return latin[-1] if latin else soil_type


def is_cohesive(soil_type: str) -> bool:
    """Silts and clays take the consistency table; the rest the density one."""
    name = english(soil_type).strip()
    return bool(_SYMBOL.search(soil_type) or _COHESIVE.match(name))


def layer_n_values(layer: Layer, readings: Sequence[SptReading]) -> list[int]:
    """N of the SPT readings that start inside the layer."""
    top = float(layer.depth_from)
    bottom = float(layer.depth_to) if layer.depth_to is not None else float("inf")
    return [
        n
        for r in readings
        if (n := r.n_value) is not None and top <= float(r.depth_from) < bottom
    ]


def _term_index(n: int, cohesive: bool) -> int:
    limits = (2, 5, 10, 30) if cohesive else (4, 10, 30, 50)
    for index, limit in enumerate(limits):
        if n <= limit:
            return index
    return 4


def density_suggestion(layer: Layer, readings: Sequence[SptReading]) -> str | None:
    """«Medium dense» or «Loose to medium dense», from the lowest and highest N."""
    values = layer_n_values(layer, readings)
    if not values:
        return None
    cohesive = is_cohesive(layer.soil_type)
    terms = CONSISTENCY if cohesive else DENSITY
    low = _term_index(min(values), cohesive)
    high = _term_index(max(values), cohesive)
    if low == high:
        return terms[low]
    return f"{terms[low]} to {terms[high].lower()}"


def _fracture_index(rqd: float) -> int:
    for index, limit in enumerate((25, 50, 75, 90)):
        if rqd <= limit:
            return index
    return 4


def fracture_range(low: int, high: int) -> str:
    if low == high:
        return FRACTURING[low]
    if high == 4:
        return f"{FRACTURING[low]} to massive"
    head = FRACTURING[low].removesuffix(" fractured")
    return f"{head} to {FRACTURING[high].lower()}"


@dataclass(frozen=True)
class FractureHint:
    # None when the RQD spans more than two bands: split the layer or choose.
    value: str | None
    low: str
    high: str


def fracturing_suggestion(layer: Layer) -> FractureHint | None:
    values = [x for x in _numbers(layer.rqd) if x <= 100]
    if not values:
        return None
    low = _fracture_index(min(values))
    high = _fracture_index(max(values))
    value = fracture_range(low, high) if high - low <= 1 else None
    return FractureHint(value, FRACTURING[low], FRACTURING[high])


def _end(layer: Layer) -> str:
    return fmt(layer.depth_to) if layer.depth_to is not None else "End"


def description_line(layer: Layer) -> str:
    """The English description (old layerDesc/descLine)."""
    kind = kind_of(layer.soil_type)
    name = english(layer.soil_type).strip()
    colour = layer.colour.lower()
    if kind == "none":
        return "—"
    if kind == "other":
        return "Not classified yet" + (f", {colour}" if colour else "")
    if kind == "fill":
        head = (
            name if re.search("material", name, re.IGNORECASE) else name + " material"
        )
        return head + (f", {colour}" if colour else "")
    if kind == "rock":
        state = " and ".join(
            x for x in (layer.weathering.lower(), layer.fracturing.lower()) if x
        )
        tail = ", ".join(x for x in (colour, state) if x)
        rqd = [x for x in _numbers(layer.rqd) if x <= 100]
        extra = ""
        if rqd:
            low, high = min(rqd), max(rqd)
            extra = (
                f" (RQD={fmt(low)}%)"
                if low == high
                else (f" (RQD={fmt(low)}\u2013{fmt(high)}%)")
            )
        return name + (f", {tail}" if tail else "") + extra
    head = name
    if layer.boulders:
        joint = " and some " if " with " in name else " with some "
        head += joint + layer.boulders
    tail = ", ".join(
        x for x in (layer.density.lower(), colour, layer.moisture.lower()) if x
    )
    return head + (f", {tail}" if tail else "")


def missing(log: BoreholeLog) -> list[Missing]:
    """Layers not fully described (old descMissing): approval waits for them."""
    items: list[Missing] = []
    for hole in log.boreholes.prefetch_related("layers"):
        for layer in hole.layers.all():
            items.extend(_layer_missing(hole, layer))
    return items


def _layer_missing(hole: Borehole, layer: Layer) -> list[Missing]:
    kind = kind_of(layer.soil_type)
    where = f"{hole.name} ({fmt(layer.depth_from)}\u2013{_end(layer)} m)"
    if kind == "fill":
        return []
    if kind in ("none", "other"):
        return [Missing("layer_class", f"{where} التصنيف", hole.name)]
    items = []
    if not layer.colour:
        items.append(Missing("layer_colour", f"{where} اللون", hole.name))
    if kind == "soil":
        if not layer.density:
            if is_cohesive(layer.soil_type):
                items.append(Missing("layer_consistency", f"{where} القوام", hole.name))
            else:
                items.append(Missing("layer_density", f"{where} الكثافة", hole.name))
        if not layer.moisture:
            items.append(Missing("layer_moisture", f"{where} الرطوبة", hole.name))
    else:
        if not layer.weathering:
            items.append(Missing("layer_weathering", f"{where} التجوية", hole.name))
        if not layer.fracturing:
            items.append(Missing("layer_fracturing", f"{where} التشقق", hole.name))
    return items


# Describing -----------------------------------------------------------------------


def _log_of(project: SoilProject, *, lock: bool = True) -> BoreholeLog:
    rows = BoreholeLog.objects.filter(soil_project=project)
    if lock:
        rows = rows.select_for_update()
    log = rows.first()
    if log is None:
        raise LogNotReviewable()
    return log


def _describable(project: SoilProject, actor: User) -> BoreholeLog:
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    if DESCRIBE not in codes_for(actor):
        raise StageNotAllowed()
    if project.stage != Stage.DESCRIPTION:
        raise TransitionInvalid()
    log = _log_of(project)
    if log.status not in (LogStatus.REVIEW, LogStatus.SAMPLES):
        raise LogNotReviewable()
    return log


def _reclassify(layer: Layer, soil_type: str) -> None:
    """Keeps the driller's type the first time the engineer changes it."""
    soil_type = soil_type.strip()
    if soil_type != layer.soil_type and not layer.driller_type:
        layer.driller_type = layer.soil_type
    layer.soil_type = soil_type


@transaction.atomic
def describe(
    actor: User,
    project: SoilProject,
    boreholes: Sequence[Mapping[str, Any]],
    *,
    request: Any = None,
) -> BoreholeLog:
    """Saves the description of the named boreholes' layers, in order. Depths
    stay as the driller measured them."""
    log = _describable(project, actor)
    holes = {h.name: h for h in log.boreholes.all()}
    for data in boreholes:
        hole = holes.get(str(data["name"]))
        if hole is None:
            raise field_error("boreholes", "invalid_choice", "Choose a borehole.")
        layers = list(hole.layers.all())
        given = list(data.get("layers", []))
        if len(given) != len(layers):
            raise field_error(
                "boreholes", "layers_mismatch", "Describe each of the layers."
            )
        for layer, values in zip(layers, given, strict=True):
            for name in DESCRIPTION_FIELDS:
                if name not in values:
                    continue
                value = values[name]
                if name == "soil_type":
                    _reclassify(layer, str(value))
                else:
                    setattr(
                        layer, name, value.strip() if isinstance(value, str) else value
                    )
            layer.save()
    audit.record(
        "soil.description.saved",
        actor=actor,
        request=request,
        target=log.soil_project,
        meta={"boreholes": [str(b["name"]) for b in boreholes]},
    )
    return log


@transaction.atomic
def copy_description(
    actor: User, project: SoilProject, source: str, target: str, *, request: Any = None
) -> BoreholeLog:
    """«انسخ توصيف»: the source borehole's layer descriptions, layer by layer."""
    log = _describable(project, actor)
    holes = {h.name: h for h in log.boreholes.all()}
    if source not in holes or target not in holes or source == target:
        raise field_error("copy_from", "invalid_choice", "Choose another borehole.")
    sources = list(holes[source].layers.all())
    for index, layer in enumerate(holes[target].layers.all()):
        if index >= len(sources):
            break
        original = sources[index]
        for name in COPY_FIELDS:
            value = getattr(original, name)
            if value in ("", None):
                continue
            if name == "soil_type":
                _reclassify(layer, value)
            else:
                setattr(layer, name, value)
        layer.save()
    audit.record(
        "soil.description.copied",
        actor=actor,
        request=request,
        target=log.soil_project,
        meta={"source": source, "target": target},
    )
    return log


# Samples (lab.js 3789) ---------------------------------------------------------------


def _samples_key(project: SoilProject) -> str:
    return f"soil:samples:{project.pk}"


@transaction.atomic
def request_samples(
    actor: User,
    project: SoilProject,
    what: str,
    due: datetime.date,
    *,
    request: Any = None,
) -> BoreholeLog:
    """«طلب عينات»: the log waits, and the driller gets a dated task."""
    log = _describable(project, actor)
    what = what.strip()
    if not what:
        raise field_error("what", "required", "Write which samples are needed.")
    log.status = LogStatus.SAMPLES
    log.samples_request = what[:300]
    log.samples_due = due
    log.save(update_fields=["status", "samples_request", "samples_due"])
    project = log.soil_project
    driller = None
    if log.stop is not None and log.stop.lane is not None:
        driller = log.stop.lane.rig.driller
    owner: dict[str, Any] = (
        {"assignee": driller} if driller else {"audience": "lab.soil.drill"}
    )
    lab.open_task(
        SAMPLES_TASK,
        f"اجلب عينات من موقع {project.mg}: {what}"[:500],
        link=project,
        stage=SAMPLES_STAGE,
        due=due,
        from_user=actor,
        **owner,
    )
    lab.raise_alert(
        "soil",
        "bad",
        f"مطلوب عينات من الموقع — {project.mg} — {what}"[:500],
        key=_samples_key(project),
        record=project,
    )
    _log_line(project, LogLevel.WARN, f"طلب {_name(actor)} عينات: {what} — قبل {due}")
    audit.record(
        "soil.samples.requested",
        actor=actor,
        request=request,
        target=project,
        meta={"what": what, "due": due.isoformat()},
    )
    return log


@transaction.atomic
def samples_arrived(
    actor: User, project: SoilProject, *, request: Any = None
) -> BoreholeLog:
    """«وصلت العينات»: back to review; the task and the alert close."""
    log = _describable(project, actor)
    if log.status != LogStatus.SAMPLES:
        raise NotSamplesHold()
    log.status = LogStatus.REVIEW
    log.save(update_fields=["status"])
    project = log.soil_project
    lab.close_tasks_for(project, SAMPLES_STAGE)
    lab.resolve_alerts(_samples_key(project))
    _log_line(project, LogLevel.OK, f"وصلت العينات ({log.samples_request})")
    audit.record("soil.samples.arrived", actor=actor, request=request, target=project)
    return log


# The engineer's message (parseEngMsg, lab.js 11717) ----------------------------------


def _first(pattern: str, text: str, flags: int = 0) -> str | None:
    found = re.search(pattern, text, flags)
    return found.group(1) if found else None


def parse_sizes(text: str) -> list[tuple[float, float]]:
    """«2x2.5» pairs, the smaller side first (old parseSizes)."""
    text = to_latin_digits(text).replace("\u066b", ".")
    sizes = []
    for a, b in re.findall(r"(\d+(?:\.\d+)?)\s*[\u00d7xX*]\s*(\d+(?:\.\d+)?)", text):
        low, high = sorted((float(a), float(b)))
        if low > 0:
            sizes.append((low, high))
    return sizes


def parse_message(message: str) -> dict[str, Any]:
    """Reads the engineer's pasted WhatsApp message with text rules (no AI):
    depth, bearing, Es, H, water, footing sizes, footing case, basement."""
    text = to_latin_digits(message).replace("\u066b", ".")
    found: dict[str, Any] = {}
    sep = r"\s*[:;=\-]?\s*"
    rules = {
        "depth": (rf"(?:التأسيس|تأسيس|Df){sep}(\d+(?:\.\d+)?)", re.IGNORECASE),
        "bearing": (rf"(?:التحمل|تحمل|qall){sep}(\d+(?:\.\d+)?)", re.IGNORECASE),
        "es": (rf"(?:^|[^A-Za-z])E\s?s{sep}(\d+(?:\.\d+)?)", re.IGNORECASE),
        "thickness": (rf"(?:^|[^A-Za-z])H{sep}(\d+(?:\.\d+)?)", 0),
        "water_depth": (
            rf"(?:منسوب المياه|المياه|مياه)\s*(?:على|عند)?{sep}(\d+(?:\.\d+)?)",
            0,
        ),
    }
    for name, (pattern, flags) in rules.items():
        value = _first(pattern, text, flags)
        if value is not None:
            found[name] = float(value)
    sizes = parse_sizes(text)
    if sizes:
        found["sizes"] = [{"width": w, "length": length} for w, length in sizes]
    if re.search(r"لبش|raft|\bmat\b", text, re.IGNORECASE):
        found["kind"] = "mat"
    elif re.search(r"ميد|جسر|شداد|rigid", text, re.IGNORECASE):
        found["kind"] = "rigid"
    elif re.search(r"على صخر|rock", text, re.IGNORECASE):
        found["kind"] = "rock"
    if re.search(r"بدروم|قبو|basement", text, re.IGNORECASE):
        found["basement"] = True
    return found


# Log approval (approveLog, lab.js 14255) --------------------------------------------


def _round2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def excavation(depth: Decimal, fill_cm: Decimal, gravel_cm: Decimal) -> Decimal:
    """round2(D + fill/100 + gravel/100) (old excDepth)."""
    return _round2(depth + fill_cm / 100 + gravel_cm / 100)


def water_below(water: Decimal | None, depth: Decimal) -> Decimal | None:
    """max(0, Dw - D); None without water."""
    if water is None:
        return None
    return max(Decimal(0), _round2(water - depth))


def borehole_water(log: BoreholeLog) -> tuple[str, Decimal] | None:
    """The shallowest water the driller measured (old waterDepth)."""
    dry = re.compile(r"^(لا|لا يوجد|ما فيه|ما في|none|no|-|—)$", re.IGNORECASE)
    best: tuple[str, Decimal] | None = None
    for hole in log.boreholes.all():
        text = hole.water_depth.strip()
        if not text or dry.match(text):
            continue
        numbers = _numbers(text)
        if not numbers:
            continue
        depth = Decimal(str(numbers[0]))
        if best is None or depth < best[1]:
            best = (f"{hole.name} — {text}", depth)
    return best


def summary_values(recs: Recommendations) -> dict[str, Any]:
    return {
        "depth": str(recs.depth),
        "bearing": str(recs.bearing),
        "base": recs.base,
        "fill_cm": str(recs.fill_cm),
        "gravel_cm": str(recs.gravel_cm),
        "excavation": str(recs.excavation),
        "water_depth": None if recs.water_depth is None else str(recs.water_depth),
        "water_below": None if recs.water_below is None else str(recs.water_below),
        "note": recs.note,
    }


def summary_text(recs: Recommendations) -> str:
    """«ملخص الاستلام» (old sumText, lab.js 15756), verbatim."""
    parts = [
        f"التأسيس {fmt(recs.depth)} م من أخفض شارع",
        f"التحمل {fmt(recs.bearing)} كجم/سم²",
        f"على {Base(recs.base).label}",
    ]
    if recs.water_depth is not None:
        parts.append(
            f"المياه على عمق {fmt(recs.water_depth)} م "
            f"(أسفل التأسيس {fmt(recs.water_below)} م)"
        )
    else:
        parts.append("لا يوجد مياه")
    if recs.fill_cm:
        parts.append(f"ردم هندسي {fmt(recs.fill_cm)} سم")
    if recs.gravel_cm:
        parts.append(f"بحص {fmt(recs.gravel_cm)} سم")
    return " — ".join(parts)


def current_summary(recs: Recommendations) -> str:
    return recs.frozen_text or summary_text(recs)


def _check_values(data: Mapping[str, Any]) -> None:
    depth, bearing = data.get("depth"), data.get("bearing")
    if depth is None or depth <= 0:
        raise field_error("depth", "invalid", "Enter the founding depth.")
    if bearing is None or bearing <= 0:
        raise field_error("bearing", "invalid", "Enter the bearing capacity.")
    for name in ("fill_cm", "gravel_cm"):
        if data.get(name, 0) < 0:
            raise field_error(name, "invalid", "Enter zero or more.")
    water = data.get("water_depth")
    if water is not None and water <= 0:
        raise field_error("water_depth", "invalid", "Enter the water depth.")


def _apply_values(recs: Recommendations, data: Mapping[str, Any]) -> None:
    recs.depth = data["depth"]
    recs.bearing = data["bearing"]
    recs.fill_cm = data.get("fill_cm") or Decimal(0)
    recs.gravel_cm = data.get("gravel_cm") or Decimal(0)
    recs.base = data.get("base") or Base.SOIL
    recs.note = str(data.get("note", "")).strip()[:500]
    recs.water_depth = data.get("water_depth")
    recs.excavation = excavation(recs.depth, recs.fill_cm, recs.gravel_cm)
    recs.water_below = water_below(recs.water_depth, recs.depth)


def require_checks(checks: Sequence[bool], count: int) -> None:
    """All boxes are required (D-139 #6)."""
    if len(checks) != count or not all(checks):
        raise ValidationError(
            {
                "checks": [
                    ErrorDetail(
                        "Tick every item of the checklist.", code="checklist_incomplete"
                    )
                ]
            }
        )


def owned_sets(project: SoilProject) -> list[CalculationSet]:
    owner_type = ContentType.objects.get_for_model(SoilProject)
    return list(
        CalculationSet.objects.filter(owner_type=owner_type, owner_id=project.pk)
        .prefetch_related("footings", "files")
        .order_by("pk")
    )


def _set_values(project: SoilProject, recs: Recommendations) -> dict[str, Any]:
    parsed = recs.parsed or {}
    kind = parsed.get("kind")
    if recs.base == Base.ROCK:
        kind = "rock"
    elif kind not in ("mat", "rigid", "spread"):
        kind = "spread"
    values: dict[str, Any] = {
        "reference": project.mg[:20],
        "kind": kind,
        "header_district": project.district[:60],
        "bearing": float(recs.bearing),
        "depth": float(recs.depth),
        "water_depth": None if recs.water_depth is None else float(recs.water_depth),
    }
    for name in ("es", "thickness"):
        if name in parsed:
            values[name] = float(parsed[name])
    return values


def _prefill_set(
    actor: User, project: SoilProject, recs: Recommendations, request: Any
) -> CalculationSet:
    """The project's settlement set, made or refreshed from the recommendations."""
    values = _set_values(project, recs)
    existing = owned_sets(project)
    if existing:
        return settlement.update_set(actor, existing[0], values, request=request)
    sizes = (recs.parsed or {}).get("sizes", [])
    created = settlement.create_set(
        actor, {**values, "footings": sizes}, request=request
    )
    created.owner = project
    created.save(update_fields=["owner_type", "owner_id"])
    return created


@transaction.atomic
def approve_log(
    actor: User, project: SoilProject, data: Mapping[str, Any], *, request: Any = None
) -> Recommendations:
    """«اعتماد اللوج والتوصيات» (5→6): the recommendations, the calculation
    task and a settlement set prefilled from them."""
    locked = SoilProject.objects.select_for_update().get(pk=project.pk)
    expected = data.get("expected")
    if expected is not None and expected != locked.stage:
        raise StageChanged()
    log = _describable(locked, actor)
    if log.status == LogStatus.SAMPLES:
        raise SamplesPending()
    gaps = missing(log)
    if gaps:
        raise DescriptionIncomplete()
    require_checks(list(data.get("checks", [])), len(LOG_CHECKS))
    _check_values(data)
    message = str(data.get("engineer_message", "")).strip()
    recs = Recommendations.objects.filter(soil_project=locked).first()
    if recs is None:
        recs = Recommendations(soil_project=locked)
    _apply_values(recs, data)
    found = borehole_water(log)
    if recs.water_depth is None:
        recs.water_source = ""
    elif found is not None and found[1] == recs.water_depth:
        recs.water_source = found[0][:100]
    else:
        recs.water_source = "أدخله المراجع"
    recs.checks = list(LOG_CHECKS)
    recs.engineer_message = message
    recs.parsed = parse_message(message) if message else {}
    recs.approved_at = timezone.now()
    recs.approved_by = actor
    recs.edited = False
    recs.frozen_at = None
    recs.frozen_text = ""
    recs.save()
    workflow.move(actor, locked, Stage.LOG_REVIEW, system=True, request=request)
    calc_set = _prefill_set(actor, locked, recs, request)
    lab.open_task(
        CALC_TASK,
        f"الحسابات — {locked.mg} ({locked.customer.name}): من النظام أو رفع إكسل",
        audience="lab.soil.calculate",
        link=locked,
        stage=str(Stage.LOG_REVIEW),
        due=timezone.localdate(),
        from_user=actor,
    )
    who = _name(actor)
    _log_line(
        locked,
        LogLevel.OK,
        f"اعتمد {who} اللوج والتوصيات، وأشّر قائمة التحقق ({len(LOG_CHECKS)} بنود)",
    )
    _log_line(locked, LogLevel.OK, f"التوصيات: {summary_text(recs)}")
    below = None if recs.water_depth is None else recs.water_depth - recs.depth
    if below is not None and below < 0:
        _log_line(
            locked,
            LogLevel.WARN,
            f"المياه فوق منسوب التأسيس بـ {fmt(-below)} م — راجع التوصية",
        )
    audit.record(
        "soil.log.approved",
        actor=actor,
        request=request,
        target=locked,
        after=summary_values(recs),
        meta={"calc_set": calc_set.pk, "parsed": recs.parsed},
    )
    return recs


# Editing the summary (recsEdit, lab.js 15791) ----------------------------------------


def may_edit_recommendations(user: User) -> bool:
    """Description and review staff, final approvers and the lab manager."""
    codes = codes_for(user)
    return bool({DESCRIBE, REVIEW, FINAL} & codes) or lab.is_manager(user)


@transaction.atomic
def edit_recommendations(
    actor: User,
    project: SoilProject,
    data: Mapping[str, Any],
    reason: str,
    *,
    request: Any = None,
) -> Recommendations:
    if not may_edit_recommendations(actor):
        raise StageNotAllowed()
    recs = (
        Recommendations.objects.select_for_update().filter(soil_project=project).first()
    )
    if recs is None:
        raise RecommendationsMissing()
    if recs.frozen_at is not None:
        raise RecommendationsFrozen()
    reason = reason.strip()
    if not reason:
        raise field_error("reason", "required", "Give the reason for the change.")
    merged = {**_editable(recs), **data}
    _check_values(merged)
    before_values, before_text = summary_values(recs), summary_text(recs)
    _apply_values(recs, merged)
    if recs.water_depth is not None:
        recs.water_source = f"عدّله {_name(actor)}"[:100]
    else:
        recs.water_source = ""
    after_values, after_text = summary_values(recs), summary_text(recs)
    if after_values == before_values:
        return recs
    recs.edited = True
    recs.save()
    RecommendationEdit.objects.create(
        recommendations=recs,
        reason=reason[:300],
        before_text=before_text[:600],
        after_text=after_text[:600],
        before=before_values,
        after=after_values,
        actor=actor,
    )
    _log_line(
        project,
        LogLevel.WARN,
        f"عدّل {_name(actor)} التوصيات ({reason}): «{before_text}» ← «{after_text}»",
    )
    audit.record(
        "soil.recommendations.edited",
        actor=actor,
        request=request,
        target=project,
        before=before_values,
        after=after_values,
        meta={"reason": reason},
    )
    return recs


def _editable(recs: Recommendations) -> dict[str, Any]:
    return {
        "depth": recs.depth,
        "bearing": recs.bearing,
        "base": recs.base,
        "fill_cm": recs.fill_cm,
        "gravel_cm": recs.gravel_cm,
        "water_depth": recs.water_depth,
        "note": recs.note,
    }


def freeze(recs: Recommendations) -> None:
    """Final approval freezes the summary (D-139 #7)."""
    recs.frozen_text = summary_text(recs)[:600]
    recs.frozen_at = timezone.now()
    recs.save(update_fields=["frozen_text", "frozen_at"])
