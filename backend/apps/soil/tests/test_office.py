"""P7: the office part of a soil project (D-139): description with suggestions,
samples, log approval with recommendations and a settlement set, the summary
and its edits, the report flow with its gates, final approval with the lab
stamp and the public QR page, corrections, the queue and the log sheet."""

import datetime
from decimal import Decimal
from typing import Any

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.storage import default_storage
from django.utils import timezone

from apps.accounts.models import User
from apps.barcode.models import new_token
from apps.barcode.tests.pdfs import make_pdf
from apps.core import files, trial
from apps.core.models import AuditEvent, StoredFile
from apps.lab import labsettings
from apps.lab.models import Alert, LabSetting, Task
from apps.master.models import Customer
from apps.settlement import services as settlement
from apps.settlement.models import CalculationSet
from apps.soil import describe, reports
from apps.soil.models import (
    Borehole,
    BoreholeLog,
    Layer,
    LogStatus,
    RecommendationEdit,
    SitePhoto,
    SoilProject,
    SoilReport,
    SptReading,
    Stage,
)

from .conftest import PNG, URL, api, person, project, register

pytestmark = pytest.mark.django_db

VERIFY = "/api/v1/verify/"
MESSAGE = "التأسيس 1.5 التحمل 2 Es 10000 H 5 قواعد 2\u00d72 و 2.5x3"


# Helpers --------------------------------------------------------------------------


def _layer(
    hole: Borehole, top: str, bottom: str | None, kind: str, **extra: Any
) -> Layer:
    return Layer.objects.create(
        borehole=hole,
        position=hole.layers.count(),
        depth_from=Decimal(top),
        depth_to=Decimal(bottom) if bottom else None,
        soil_type=kind,
        **extra,
    )


def _spt(hole: Borehole, depth: str, n2: int, n3: int) -> None:
    SptReading.objects.create(
        borehole=hole, depth_from=Decimal(depth), n1=5, n2=n2, n3=n3
    )


SAND = "رمل سلتي (Silty sand)"
CLAY = "طين قليل اللدونة (Lean clay)"
BASALT = "بازلت (Basalt)"


def at_description(registrar: User, customer: Customer, **extra: Any) -> int:
    """A project at stage 5 with a submitted log: B1 sand over basalt, B2 clay."""
    pk = int(register(registrar, customer, **extra)["id"])
    found = project(pk)
    found.stage = Stage.DESCRIPTION
    found.save()
    log = BoreholeLog.objects.create(
        soil_project=found,
        status=LogStatus.REVIEW,
        ground_level="مستوي",
        submitted_at=timezone.now(),
    )
    one = Borehole.objects.create(log=log, name="B1", position=0, water_depth="2.5")
    _layer(one, "0", "3", SAND, colour="Brown", moisture="Dry")
    _layer(one, "3", "6", BASALT, colour="Grey", rqd="60 70")
    _spt(one, "1.5", 6, 8)
    two = Borehole.objects.create(log=log, name="B2", position=1, water_depth="لا")
    _layer(two, "0", "3", CLAY, colour="Brown", moisture="Moist")
    _layer(two, "3", "6", BASALT, colour="Grey", rqd="20 95")
    _spt(two, "1.5", 2, 3)
    return pk


def describe_all(user: User, pk: int) -> dict[str, Any]:
    body = {
        "boreholes": [
            {
                "name": "B1",
                "layers": [
                    {"density": "Medium dense"},
                    {"weathering": "Slightly weathered", "fracturing": "Massive"},
                ],
            },
            {
                "name": "B2",
                "layers": [
                    {"density": "Medium stiff"},
                    {"weathering": "Fresh", "fracturing": "Massive"},
                ],
            },
        ]
    }
    response = api(user).put(f"{URL}projects/{pk}/description/", body, format="json")
    assert response.status_code == 200, response.json()
    result: dict[str, Any] = response.json()
    return result


def approve_body(**extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "depth": "1.5",
        "bearing": "2",
        "fill_cm": "30",
        "gravel_cm": "10",
        "water_depth": "2.5",
        "base": "soil",
        "checks": [True] * 6,
        "engineer_message": MESSAGE,
    }
    body.update(extra)
    return body


def approved(reviewer: User, registrar: User, customer: Customer, **extra: Any) -> int:
    pk = at_description(registrar, customer, **extra)
    describe_all(reviewer, pk)
    response = api(reviewer).post(
        f"{URL}projects/{pk}/log/approve/", approve_body(), format="json"
    )
    assert response.status_code == 200, response.json()
    return pk


def real_pdf(user: User, name: str = "report.pdf") -> StoredFile:
    return files.store_bytes(make_pdf(2), name=name, kind="pdf", user=user)


def sheet(user: User) -> StoredFile:
    return files.store_bytes(
        b"PK\x03\x04" + b"0" * 64, name="calc.xlsx", kind="xlsx", user=user
    )


def calc_set(pk: int) -> CalculationSet:
    owner_type = ContentType.objects.get_for_model(SoilProject)
    return CalculationSet.objects.get(owner_type=owner_type, owner_id=pk)


def post(user: User, pk: int, path: str, body: dict[str, Any] | None = None) -> Any:
    return api(user).post(f"{URL}projects/{pk}/{path}", body or {}, format="json")


def to_review(pk: int, reviewer: User, writer: User) -> None:
    due = (timezone.localdate() + datetime.timedelta(days=2)).isoformat()
    assigned = post(reviewer, pk, "report/assign/", {"writer": writer.pk, "due": due})
    assert assigned.status_code == 200, assigned.json()
    upload = post(
        writer,
        pk,
        "report/upload/",
        {"file": str(real_pdf(writer).pk), "checks": [True] * 9},
    )
    assert upload.status_code == 200, upload.json()


def to_final(pk: int, reviewer: User, writer: User) -> None:
    to_review(pk, reviewer, writer)
    done = post(reviewer, pk, "report/approve/", {"checks": [True] * 10})
    assert done.status_code == 200, done.json()


# Suggestions (lab.js 3471-3540) -------------------------------------------------------


@pytest.mark.parametrize(
    ("soil_type", "name", "cohesive"),
    [
        ("طين قليل اللدونة (Lean clay)", "Lean clay", True),
        ("طين — Clay", "Clay", True),
        ("طمي (Silt)", "Silt", True),
        ("طمي — Silt", "Silt", True),
        ("رمل سلتي (Silty sand)", "Silty sand", False),
        ("رمل — Sand", "Sand", False),
        ("رمل طيني — Clayey Sand", "Clayey Sand", False),
        ("رمل طميي — Silty Sand", "Silty Sand", False),
        ("طين \u2013 Clay", "Clay", True),
        ("رمل", "رمل", False),
    ],
)
def test_soil_types_in_both_written_forms(
    soil_type: str, name: str, cohesive: bool
) -> None:
    """«عربي (English)» and the driller list's «عربي — English» read alike."""
    assert describe.english(soil_type) == name
    assert describe.is_cohesive(soil_type) is cohesive


@pytest.mark.parametrize(
    ("soil_type", "term", "missing"),
    [
        ("طين — Clay", "Very stiff", "القوام"),
        ("طمي — Silt", "Very stiff", "القوام"),
        ("رمل — Sand", "Medium dense", "الكثافة"),
        ("طين قليل اللدونة (Lean clay)", "Very stiff", "القوام"),
        ("رمل سلتي (Silty sand)", "Medium dense", "الكثافة"),
    ],
)
def test_the_driller_list_forms_get_the_right_table(
    registrar: User,
    reviewer: User,
    customer: Customer,
    soil_type: str,
    term: str,
    missing: str,
) -> None:
    pk = at_description(registrar, customer)
    layer = Layer.objects.get(
        borehole__log__soil_project_id=pk, borehole__name="B1", position=0
    )
    layer.soil_type = soil_type
    layer.save()
    hole = layer.borehole
    hole.spt.all().delete()
    _spt(hole, "1.5", 7, 9)  # N 16
    body = api(reviewer).get(f"{URL}projects/{pk}/description/").json()
    first = body["boreholes"][0]["layers"][0]
    assert first["suggested_density"] == term
    assert first["cohesive"] is (missing == "القوام")
    texts = [m["text"] for m in body["missing"] if m["borehole"] == "B1"]
    assert any(text.endswith(missing) and "(0\u20133 m)" in text for text in texts)


def test_density_and_consistency_come_from_the_layer_spt(
    registrar: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    log = BoreholeLog.objects.get(soil_project_id=pk)
    sand = Layer.objects.get(borehole__log=log, borehole__name="B1", position=0)
    clay = Layer.objects.get(borehole__log=log, borehole__name="B2", position=0)
    readings_one = list(sand.borehole.spt.all())
    assert describe.density_suggestion(sand, readings_one) == "Medium dense"  # N 14
    assert describe.is_cohesive(CLAY) and not describe.is_cohesive(SAND)
    assert describe.density_suggestion(clay, list(clay.borehole.spt.all())) == "Soft"
    _spt(sand.borehole, "2.5", 3, 3)  # N 6: loose
    readings_one = list(sand.borehole.spt.all())
    assert describe.density_suggestion(sand, readings_one) == ("Loose to medium dense")
    assert describe.density_suggestion(sand, []) is None


def test_fracturing_comes_from_rqd_and_wide_spans_need_a_choice(
    registrar: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    rock = Layer.objects.get(
        borehole__log__soil_project_id=pk, borehole__name="B1", position=1
    )
    hint = describe.fracturing_suggestion(rock)
    assert hint is not None and hint.value == "Moderately fractured"
    rock.rqd = "60 80"
    assert describe.fracturing_suggestion(rock) == describe.FractureHint(
        "Moderately to slightly fractured", "Moderately fractured", "Slightly fractured"
    )
    rock.rqd = "85 95"
    hint = describe.fracturing_suggestion(rock)
    assert hint is not None and hint.value == "Slightly fractured to massive"
    rock.rqd = "20 95"
    hint = describe.fracturing_suggestion(rock)
    assert hint is not None and hint.value is None  # split the layer or choose
    rock.rqd = ""
    assert describe.fracturing_suggestion(rock) is None


def test_the_english_description_line() -> None:
    soil = Layer(
        soil_type=SAND,
        colour="Brown",
        moisture="Dry",
        density="Medium dense",
        boulders="cobbles",
        depth_from=Decimal(0),
    )
    assert describe.description_line(soil) == (
        "Silty sand with some cobbles, medium dense, brown, dry"
    )
    rock = Layer(
        soil_type=BASALT,
        colour="Grey",
        weathering="Fresh",
        fracturing="Massive",
        rqd="92 96",
        depth_from=Decimal(3),
    )
    assert describe.description_line(rock) == (
        "Basalt, grey, fresh and massive (RQD=92\u201396%)"
    )
    fill = Layer(soil_type="ردم نظيف (Clean fill)", depth_from=Decimal(0))
    assert describe.description_line(fill) == "Clean fill material"
    assert describe.description_line(Layer(soil_type="")) == "—"


def test_parse_the_engineers_message_with_text_rules() -> None:
    found = describe.parse_message(
        "التأسيس \u0661\u066b\u0665 — التحمل 2 — Es=12000 — H 4 — "
        "المياه على 3.2 — قواعد 2\u00d72 و 3x2.5 مع ميد، يوجد بدروم"
    )
    assert found == {
        "depth": 1.5,
        "bearing": 2.0,
        "es": 12000.0,
        "thickness": 4.0,
        "water_depth": 3.2,
        "sizes": [{"width": 2.0, "length": 2.0}, {"width": 2.5, "length": 3.0}],
        "kind": "rigid",
        "basement": True,
    }
    assert describe.parse_message("لبشة")["kind"] == "mat"
    assert describe.parse_message("على صخر")["kind"] == "rock"
    assert describe.parse_message("نص عادي") == {}


# Describing ---------------------------------------------------------------------------


def test_description_lists_missing_items_and_keeps_the_driller_type(
    registrar: User, reviewer: User, writer: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    body = api(reviewer).get(f"{URL}projects/{pk}/description/").json()
    codes = sorted({item["code"] for item in body["missing"]})
    assert codes == [
        "layer_consistency",
        "layer_density",
        "layer_fracturing",
        "layer_weathering",
    ]
    first = body["boreholes"][0]["layers"][0]
    assert first["suggested_density"] == "Medium dense"
    assert first["n_values"] == [14]
    assert body["boreholes"][0]["layers"][1]["suggested_fracturing"]["value"] == (
        "Moderately fractured"
    )
    assert body["water"] == {"measured_in": "B1 — 2.5", "depth": "2.50"}
    assert len(body["log_checks"]) == 6
    assert "Loose to medium dense" in body["terms"]["density"]

    refused = api(writer).put(
        f"{URL}projects/{pk}/description/", {"boreholes": []}, format="json"
    )
    assert refused.status_code == 403
    wrong = api(reviewer).put(
        f"{URL}projects/{pk}/description/",
        {"boreholes": [{"name": "B1", "layers": [{"density": "Loose"}]}]},
        format="json",
    )
    assert wrong.json()["fields"]["boreholes"][0]["code"] == "layers_mismatch"

    saved = describe_all(reviewer, pk)
    assert saved["missing"] == []
    changed = (
        api(reviewer)
        .put(
            f"{URL}projects/{pk}/description/",
            {
                "boreholes": [
                    {"name": "B2", "layers": [{"soil_type": SAND}, {"colour": "Black"}]}
                ]
            },
            format="json",
        )
        .json()
    )
    layer = changed["boreholes"][1]["layers"][0]
    assert layer["soil_type"] == SAND and layer["driller_type"] == CLAY
    assert AuditEvent.objects.filter(action="soil.description.saved").count() == 2


def test_copy_a_description_from_another_borehole(
    registrar: User, reviewer: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    describe_all(reviewer, pk)
    body = post(
        reviewer, pk, "description/copy/", {"copy_from": "B1", "copy_to": "B2"}
    ).json()
    target = body["boreholes"][1]["layers"]
    assert target[0]["soil_type"] == SAND
    assert target[0]["driller_type"] == CLAY
    assert target[0]["density"] == "Medium dense"
    assert target[1]["weathering"] == "Slightly weathered"
    same = post(reviewer, pk, "description/copy/", {"copy_from": "B1", "copy_to": "B1"})
    assert same.json()["fields"]["copy_from"][0]["code"] == "invalid_choice"


def test_samples_hold_the_log_until_they_arrive(
    registrar: User, reviewer: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    describe_all(reviewer, pk)
    due = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
    body = post(
        reviewer, pk, "samples/request/", {"what": "عينة من B1 على 1.5 م", "due": due}
    ).json()
    assert body["status"] == "samples" and body["samples_due"] == due
    task = Task.objects.get(kind="soil.samples", link_id=str(pk))
    assert task.audience == "lab.soil.drill" and str(task.due) == due
    assert task.text.startswith(f"اجلب عينات من موقع {project(pk).mg}")
    assert Alert.objects.filter(key=f"soil:samples:{pk}", resolved_at=None).exists()
    held = post(reviewer, pk, "log/approve/", approve_body())
    assert held.json()["code"] == "samples_pending"
    detail = api(reviewer).get(f"{URL}projects/{pk}/").json()
    assert detail["log_status"] == "samples"

    back = post(reviewer, pk, "samples/arrived/").json()
    assert back["status"] == "review"
    task.refresh_from_db()
    assert task.done_at is not None
    assert not Alert.objects.filter(key=f"soil:samples:{pk}", resolved_at=None).exists()
    again = post(reviewer, pk, "samples/arrived/")
    assert again.json()["code"] == "not_samples_hold"


# Log approval -------------------------------------------------------------------------


def test_log_approval_gates(
    registrar: User, reviewer: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    incomplete = post(reviewer, pk, "log/approve/", approve_body())
    assert incomplete.json()["code"] == "description_incomplete"
    describe_all(reviewer, pk)
    unticked = post(reviewer, pk, "log/approve/", approve_body(checks=[True] * 5))
    assert unticked.json()["fields"]["checks"][0]["code"] == "checklist_incomplete"
    no_depth = post(reviewer, pk, "log/approve/", approve_body(depth="0"))
    assert no_depth.json()["fields"]["depth"][0]["code"] == "invalid"
    stale = post(reviewer, pk, "log/approve/", approve_body(expected=4))
    assert stale.json()["code"] == "stage_changed"
    manual = post(reviewer, pk, "stage/", {"to": 6})
    assert manual.json()["code"] == "stage_transition_not_manual"


def test_log_approval_makes_recommendations_tasks_and_a_settlement_set(
    registrar: User, reviewer: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    found = project(pk)
    assert found.stage == Stage.LOG_REVIEW
    recs = found.recommendations
    assert recs.excavation == Decimal("1.90")  # 1.5 + 0.30 + 0.10
    assert recs.water_below == Decimal("1.00")
    assert recs.water_source == "B1 — 2.5"
    assert recs.parsed["es"] == 10000.0
    assert len(recs.checks) == 6
    assert describe.summary_text(recs) == (
        "التأسيس 1.5 م من أخفض شارع — التحمل 2 كجم/سم² — على تربة — "
        "المياه على عمق 2.5 م (أسفل التأسيس 1 م) — ردم هندسي 30 سم — بحص 10 سم"
    )
    calc = Task.objects.get(kind="soil.calculation", link_id=str(pk))
    assert calc.audience == "lab.soil.calculate" and calc.stage == "6"
    calc_set_ = calc_set(pk)
    assert calc_set_.reference == found.mg
    assert (calc_set_.bearing, calc_set_.depth, calc_set_.water_depth) == (2, 1.5, 2.5)
    assert calc_set_.es == 10000 and calc_set_.thickness == 5
    assert calc_set_.header_district == found.district
    sizes = sorted((f.width, f.length) for f in calc_set_.footings.all())
    assert sizes == [(2.0, 2.0), (2.5, 3.0)]
    detail = api(reviewer).get(f"{URL}projects/{pk}/").json()
    assert detail["recommendations"]["summary"].startswith("التأسيس 1.5 م")
    assert detail["moves"] == [
        {"to": 5, "action": "returned_to_description", "needs_note": True}
    ]
    assert AuditEvent.objects.filter(action="soil.log.approved").exists()


def test_water_above_founding_is_flagged_and_no_water_reads_so(
    registrar: User, reviewer: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    describe_all(reviewer, pk)
    post(reviewer, pk, "log/approve/", approve_body(water_depth="1", depth="1.5"))
    found = project(pk)
    assert found.recommendations.water_below == Decimal("0.00")
    assert found.recommendations.water_source == "أدخله المراجع"
    assert found.log_lines.filter(text__contains="المياه فوق منسوب التأسيس").exists()
    edited = (
        api(reviewer)
        .patch(
            f"{URL}projects/{pk}/recommendations/",
            {"water_depth": None, "reason": "لا توجد مياه"},
            format="json",
        )
        .json()
    )
    assert "لا يوجد مياه" in edited["summary"]


def test_summary_edits_need_a_reason_and_are_logged(
    registrar: User, reviewer: User, writer: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    url = f"{URL}projects/{pk}/recommendations/"
    assert api(writer).patch(url, {"bearing": "3", "reason": "x"}).status_code == 403
    no_reason = api(reviewer).patch(url, {"bearing": "3"}, format="json")
    assert no_reason.json()["fields"]["reason"][0]["code"] == "required"
    body = (
        api(reviewer)
        .patch(
            url,
            {"bearing": "2.5", "base": "rock", "reason": "تعديل المهندس"},
            format="json",
        )
        .json()
    )
    assert body["edited"] is True
    assert "التحمل 2.5 كجم/سم² — على صخر" in body["summary"]
    edit = RecommendationEdit.objects.get()
    assert edit.reason == "تعديل المهندس"
    assert "التحمل 2 كجم" in edit.before_text and "التحمل 2.5" in edit.after_text
    assert body["edits"][0]["actor_name"] == "ibrahim تجريبي"
    manager = person("manager", "lab_manager")
    assert api(manager).patch(url, {"fill_cm": "20", "reason": "م"}).status_code == 200


# The report flow ----------------------------------------------------------------------


def test_writer_needs_a_calculation_first(
    registrar: User, reviewer: User, writer: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    due = timezone.localdate().isoformat()
    calc_set_ = calc_set(pk)
    calc_set_.footings.update(settlement=None)
    blocked = post(reviewer, pk, "report/assign/", {"writer": writer.pk, "due": due})
    assert blocked.json()["code"] == "calculation_required"
    assert (
        api(reviewer).get(f"{URL}projects/{pk}/").json()["calculation_ready"] is False
    )
    not_writer = post(
        reviewer, pk, "report/assign/", {"writer": registrar.pk, "due": due}
    )
    assert not_writer.json()["fields"]["writer"][0]["code"] == "invalid_writer"
    settlement.attach_file(reviewer, calc_set_, sheet(reviewer))
    assert (
        post(
            reviewer, pk, "report/assign/", {"writer": writer.pk, "due": due}
        ).status_code
        == 200
    )


def test_rock_needs_the_uploaded_file(
    registrar: User, reviewer: User, writer: User, customer: Customer
) -> None:
    pk = at_description(registrar, customer)
    describe_all(reviewer, pk)
    post(reviewer, pk, "log/approve/", approve_body(base="rock"))
    calc_set_ = calc_set(pk)
    assert calc_set_.kind == "rock"
    due = timezone.localdate().isoformat()
    blocked = post(reviewer, pk, "report/assign/", {"writer": writer.pk, "due": due})
    assert blocked.json()["code"] == "rock_file_required"
    settlement.attach_file(reviewer, calc_set_, sheet(reviewer))
    done = post(reviewer, pk, "report/assign/", {"writer": writer.pk, "due": due})
    assert done.status_code == 200


def test_computed_footings_open_the_writer_step(
    registrar: User, reviewer: User, writer: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    assert any(f.settlement is not None for f in calc_set(pk).footings.all())
    writers = api(reviewer).get(f"{URL}writers/").json()
    assert [w["id"] for w in writers] == [writer.pk]
    due = (timezone.localdate() + datetime.timedelta(days=2)).isoformat()
    body = post(
        reviewer,
        pk,
        "report/assign/",
        {"writer": writer.pk, "due": due, "note": "مستعجل"},
    ).json()
    assert body["stage"] == Stage.WRITING
    assert body["report"]["writer_name"] == "writer تجريبي"
    assert body["report"]["verify_url"] == ""
    task = Task.objects.get(kind="soil.write", link_id=str(pk))
    assert task.assignee == writer and str(task.due) == due
    assert "مستعجل" in task.text
    assert not Task.objects.filter(kind="soil.stage", stage="7").exists()
    other = person("writer2", "soil_writer")
    post(reviewer, pk, "report/assign/", {"writer": other.pk, "due": due})
    task.refresh_from_db()
    assert task.done_at is not None
    assert Task.objects.get(kind="soil.write", done_at=None).assignee == other


def test_upload_review_return_and_working_file(
    registrar: User, reviewer: User, writer: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    due = timezone.localdate().isoformat()
    post(reviewer, pk, "report/assign/", {"writer": writer.pk, "due": due})
    other = person("writer2", "soil_writer")
    stranger = post(
        other,
        pk,
        "report/upload/",
        {"file": str(real_pdf(other).pk), "checks": [True] * 9},
    )
    assert stranger.json()["code"] == "report_not_writer"
    unticked = post(
        writer,
        pk,
        "report/upload/",
        {"file": str(real_pdf(writer).pk), "checks": [True] * 8},
    )
    assert unticked.json()["fields"]["checks"][0]["code"] == "checklist_incomplete"
    foreign = post(
        writer,
        pk,
        "report/upload/",
        {"file": str(real_pdf(other).pk), "checks": [True] * 9},
    )
    assert foreign.json()["fields"]["file"][0]["code"] == "file_not_usable"
    first = post(
        writer,
        pk,
        "report/upload/",
        {"file": str(real_pdf(writer).pk), "checks": [True] * 9},
    ).json()
    assert first["stage"] == Stage.REPORT_REVIEW
    assert first["report"]["current_number"] == 1

    no_note = post(reviewer, pk, "report/return/", {"note": " "})
    assert no_note.status_code == 400
    back = post(reviewer, pk, "report/return/", {"note": "عدّل الشوارع"}).json()
    assert back["stage"] == Stage.WRITING and back["report"]["returns"] == 1
    fix = Task.objects.get(kind="soil.write", done_at=None)
    assert fix.text.startswith(f"عدّل تقرير {project(pk).mg}: عدّل الشوارع")
    post(
        writer,
        pk,
        "report/upload/",
        {"file": str(real_pdf(writer).pk), "checks": [True] * 9},
    )
    # The generic stage endpoint's send-back is the same action.
    generic = post(reviewer, pk, "stage/", {"to": 7, "note": "مرة أخرى"}).json()
    assert generic["report"]["returns"] == 2
    post(
        writer,
        pk,
        "report/upload/",
        {"file": str(real_pdf(writer).pk), "checks": [True] * 9},
    )
    short = post(reviewer, pk, "report/approve/", {"checks": [True] * 9})
    assert short.json()["fields"]["checks"][0]["code"] == "checklist_incomplete"
    done = post(reviewer, pk, "report/approve/", {"checks": [True] * 10}).json()
    assert done["stage"] == Stage.FINAL_APPROVAL
    assert done["report"]["current_number"] == 3
    assert done["report"]["working_needed"] is True
    assert done["report"]["working_red"] is False
    working = Task.objects.get(kind="soil.working_file", done_at=None)
    assert working.assignee == writer
    alert = Alert.objects.get(key=f"soil:working:{pk}", resolved_at=None)
    assert list(alert.recipients.all()) == [writer]
    SoilReport.objects.filter(soil_project_id=pk).update(
        working_since=timezone.now() - datetime.timedelta(hours=25)
    )
    late = api(reviewer).get(f"{URL}projects/{pk}/").json()["report"]
    assert late["working_red"] is True
    final_task = Task.objects.get(kind="lab.final_approval", link_id=str(pk))
    assert final_task.done_at is None

    word = files.store_bytes(
        b"PK\x03\x04" + b"1" * 64, name="work.xlsx", kind="xlsx", user=writer
    )
    added = post(writer, pk, "report/working-files/", {"file": str(word.pk)}).json()
    assert added["report"]["working_needed"] is False
    assert added["report"]["working_files"][0]["name"] == "work.xlsx"
    working.refresh_from_db()
    assert working.done_at is not None
    alert.refresh_from_db()
    assert alert.resolved_at is not None
    row = added["report"]["working_files"][0]["id"]
    download = api(reviewer).get(f"{URL}projects/{pk}/report/working-files/{row}/")
    assert download.status_code == 200
    original = api(reviewer).get(f"{URL}projects/{pk}/report/versions/1/")
    assert original.status_code == 200
    assert original.getvalue().startswith(b"%PDF")


# Final approval, stamp and QR (P7-T04) ------------------------------------------------


def _pages(data: bytes) -> Any:
    import io

    from pypdf import PdfReader

    return PdfReader(io.BytesIO(data)).pages


def _stamped_bytes(pk: int, number: int) -> bytes:
    version = SoilReport.objects.get(soil_project_id=pk).versions.get(number=number)
    assert version.stamped is not None
    with default_storage.open(version.stamped.storage_key, "rb") as source:
        data: bytes = source.read()
    return data


def _link_rects(data: bytes) -> list[list[tuple[float, ...]]]:
    rects = []
    for page in _pages(data):
        found = []
        for ref in page.get("/Annots") or []:
            annot = ref.get_object()
            found.append(tuple(float(x) for x in annot["/Rect"]))
        rects.append(found)
    return rects


def test_final_approval_stamps_freezes_and_resolves_on_the_qr_page(
    registrar: User, reviewer: User, writer: User, executive: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    to_final(pk, reviewer, writer)
    found = project(pk)
    found.pay_status = "unpaid"
    found.save()
    unpaid = post(executive, pk, "final/approve/")
    assert unpaid.json()["fields"]["reason"][0]["code"] == "payment_reason_required"
    assert post(reviewer, pk, "final/approve/").status_code == 403
    body = post(executive, pk, "final/approve/", {"reason": "عميل دائم"}).json()
    assert body["stage"] == Stage.DELIVERY
    report = SoilReport.objects.get(soil_project_id=pk)
    assert report.unpaid_reason == "عميل دائم" and report.issued_by == executive
    assert body["report"]["verify_url"].endswith(report.token)
    assert body["recommendations"]["frozen_at"] is not None
    version = report.served_version
    assert version is not None and version.number == 1
    today = timezone.localdate().isoformat()
    assert version.stamp == {
        "size": 60,
        "corner": "bottom-left",
        "pages": "first",
        "margin": 18,
        "caption": f"{found.mg} {today}",
        "version": 3,
    }
    stamped = _stamped_bytes(pk, 1)
    rects = _link_rects(stamped)
    assert len(rects[0]) == 1 and rects[1] == []  # the first page only
    x1, y1, _x2, _y2 = rects[0][0]
    assert (round(x1), round(y1)) == (18, 18)  # bottom-left, 18 pt margin
    frozen = api(reviewer).patch(
        f"{URL}projects/{pk}/recommendations/",
        {"bearing": "3", "reason": "متأخر"},
        format="json",
    )
    assert frozen.json()["code"] == "recommendations_frozen"

    public = api(registrar).get(f"{VERIFY}{report.token}/").json()
    assert public["number"] == found.mg
    assert public["type"] == "تقرير دراسة تربة"
    assert public["is_trial"] is False
    raw = str(public)
    assert customer.mobile not in raw
    page = api(registrar).get(f"/mkcl-lab/v.php?n={report.token}")
    assert page.status_code == 200
    assert "تقرير صادر ومعتمد" in page.content.decode()
    download = api(registrar).get(f"{VERIFY}{report.token}/download/")
    assert download.getvalue() == stamped
    assert AuditEvent.objects.filter(action="soil.report.issued").exists()


def test_settings_change_only_later_issues_and_corrections_keep_the_token(
    registrar: User, reviewer: User, writer: User, executive: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    to_final(pk, reviewer, writer)
    post(executive, pk, "final/approve/")
    report = SoilReport.objects.get(soil_project_id=pk)
    first = _stamped_bytes(pk, 1)
    LabSetting.objects.create(key="stamp.position", value="top-right")
    LabSetting.objects.create(key="stamp.pages", value="all")
    assert labsettings.value("stamp.position") == "top-right"
    assert _stamped_bytes(pk, 1) == first  # no re-stamp

    not_final = post(
        writer, pk, "final/correct/", {"file": str(real_pdf(writer).pk), "reason": "x"}
    )
    assert not_final.status_code == 403
    fixed = post(
        executive,
        pk,
        "final/correct/",
        {"file": str(real_pdf(executive).pk), "reason": "تصحيح اسم المالك"},
    ).json()
    assert fixed["report"]["served_number"] == 2
    report.refresh_from_db()
    second = report.versions.get(number=2)
    assert second.is_correction and second.stamp["corner"] == "top-right"
    rects = _link_rects(_stamped_bytes(pk, 2))
    assert all(len(page) == 1 for page in rects)
    public = api(registrar).get(f"{VERIFY}{report.token}/download/")
    assert public.getvalue() == _stamped_bytes(pk, 2)
    assert report.token == SoilReport.objects.get(soil_project_id=pk).token


def test_trial_reports_say_trial_on_the_stamp_and_the_page(
    registrar: User, reviewer: User, writer: User, executive: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer, is_trial=True)
    found = project(pk)
    assert found.is_trial and found.mg.startswith("TEST-")
    to_final(pk, reviewer, writer)
    post(executive, pk, "final/approve/")
    report = SoilReport.objects.get(soil_project_id=pk)
    assert report.served_version is not None
    assert report.served_version.stamp["caption"].startswith(f"TRIAL {found.mg} ")
    public = api(registrar).get(f"{VERIFY}{report.token}/").json()
    assert public["is_trial"] is True
    page = api(registrar).get(f"/mkcl-lab/v.php?n={report.token}").content.decode()
    assert "تجريبي — ليس تقريرًا رسميًا" in page
    assert "تقرير صادر ومعتمد" not in page

    owner_type = ContentType.objects.get_for_model(SoilProject)
    assert CalculationSet.objects.filter(owner_type=owner_type, owner_id=pk).exists()
    deleted = trial.delete_trial_records(executive, "حذف")
    assert deleted["soil.soilproject"] == 1
    assert not CalculationSet.objects.filter(
        owner_type=owner_type, owner_id=pk
    ).exists()
    assert not SoilReport.objects.filter(token=report.token).exists()
    assert api(registrar).get(f"{VERIFY}{report.token}/").status_code == 404


def test_final_reject_goes_back_to_review_and_the_queue(
    registrar: User, reviewer: User, writer: User, executive: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    to_final(pk, reviewer, writer)
    queue = api(executive).get(f"{URL}final/").json()
    assert [c["id"] for c in queue] == [pk]
    card = queue[0]
    assert card["writer_name"] == "writer تجريبي"
    assert card["late"] is False and card["returns"] == 0
    assert card["paid"] is True and card["pay_status"] == "paid"
    assert card["state"] == "wait"
    assert card["served_number"] is None
    assert card["site_date"] == timezone.localdate().isoformat()
    assert card["days_to_site"] == 0
    assert card["writing_seconds"] is not None
    assert api(reviewer).get(f"{URL}final/").status_code == 403

    no_reason = post(executive, pk, "final/reject/", {"reason": " "})
    assert no_reason.status_code == 400
    body = post(executive, pk, "final/reject/", {"reason": "راجع التحمل"}).json()
    assert body["stage"] == Stage.REPORT_REVIEW
    assert body["report"]["final_reject_reason"] == "راجع التحمل"
    assert Task.objects.filter(
        kind="soil.stage", stage="8", link_id=str(pk), done_at=None
    ).exists()
    rejected = api(executive).get(f"{URL}final/?state=rejected").json()
    assert rejected[0]["final_reject_reason"] == "راجع التحمل"
    assert rejected[0]["state"] == "rejected"
    # Back through review: no new working-file task (only the first approval).
    post(reviewer, pk, "report/approve/", {"checks": [True] * 10})
    assert Task.objects.filter(kind="soil.working_file").count() == 1
    post(executive, pk, "final/approve/")
    issued = api(executive).get(f"{URL}final/?state=issued").json()
    assert issued[0]["state"] == "issued" and issued[0]["issued_at"]
    assert issued[0]["served_number"] == 1
    generic = post(executive, pk, "stage/", {"to": 9})
    assert generic.json()["code"] == "stage_transition_invalid"


def test_correction_needs_an_issued_report(
    registrar: User, reviewer: User, writer: User, executive: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    to_final(pk, reviewer, writer)
    early = post(
        executive,
        pk,
        "final/correct/",
        {"file": str(real_pdf(executive).pk), "reason": "x"},
    )
    assert early.json()["code"] == "report_not_issued"


def test_a_broken_pdf_is_not_issued(
    registrar: User, reviewer: User, writer: User, executive: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    due = timezone.localdate().isoformat()
    post(reviewer, pk, "report/assign/", {"writer": writer.pk, "due": due})
    broken = files.store_bytes(
        b"%PDF-1.4\nbroken", name="r.pdf", kind="pdf", user=writer
    )
    post(writer, pk, "report/upload/", {"file": str(broken.pk), "checks": [True] * 9})
    post(reviewer, pk, "report/approve/", {"checks": [True] * 10})
    refused = post(executive, pk, "final/approve/")
    assert refused.status_code == 422
    assert refused.json()["code"] == "pdf_unreadable"
    assert project(pk).stage == Stage.FINAL_APPROVAL


def test_soil_tokens_are_80_bits_and_unique() -> None:
    token = reports.new_token()
    assert len(token) == 20 and int(token, 16) >= 0
    assert token != new_token()


# The log sheet (D-139 #1) -------------------------------------------------------------


def test_the_log_sheet_has_what_the_print_page_needs(
    registrar: User, reviewer: User, customer: Customer
) -> None:
    pk = approved(reviewer, registrar, customer)
    body = api(registrar).get(f"{URL}projects/{pk}/log-sheet/").json()
    assert body["project"]["mg"] == project(pk).mg
    assert body["project"]["utm"] is not None
    assert [b["name"] for b in body["log"]["boreholes"]] == ["B1", "B2"]
    layer = body["log"]["boreholes"][0]["layers"][0]
    assert layer["english"] == "Silty sand, medium dense, brown, dry"
    assert body["log"]["boreholes"][0]["spt"][0]["n"] == 14
    assert body["site_photo_slots"] == ["N", "S", "E", "W"]
    assert body["recommendations"]["summary"].startswith("التأسيس 1.5 م")
    assert body["site_date"] == timezone.localdate().isoformat()
    driller = person("drill", "driller")
    assert api(driller).get(f"{URL}projects/{pk}/log-sheet/").status_code == 403


def test_the_log_sheet_orders_the_photos(
    registrar: User, reviewer: User, customer: Customer
) -> None:
    """N, S, E, W, then each borehole's photos in borehole order (D-140)."""
    pk = approved(reviewer, registrar, customer)
    log = BoreholeLog.objects.get(soil_project_id=pk)
    for slot, hole in [
        ("B", "B2"),
        ("W", ""),
        ("B", "B1"),
        ("N", ""),
        ("E", ""),
        ("B", "B2"),
        ("S", ""),
    ]:
        stored = files.store_bytes(PNG, name="p.png", kind="image")
        SitePhoto.objects.create(log=log, slot=slot, borehole_name=hole, file=stored)
    body = api(registrar).get(f"{URL}projects/{pk}/log-sheet/").json()
    order = [(p["slot"], p["borehole_name"]) for p in body["photos"]]
    assert order == [
        ("N", ""),
        ("S", ""),
        ("E", ""),
        ("W", ""),
        ("B", "B1"),
        ("B", "B2"),
        ("B", "B2"),
    ]
