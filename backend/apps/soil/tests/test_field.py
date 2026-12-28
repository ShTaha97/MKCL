"""P6-T05: the driller's API: route, arrived/problem, the 4 mandatory photos,
boreholes with layers, SPT and RQD, the submission gate, and idempotent
submits (D-125)."""

import uuid
from decimal import Decimal
from typing import Any

import pytest

from apps.accounts.models import User
from apps.lab.models import Alert, Task
from apps.master import services as master
from apps.master.models import Customer
from apps.soil import field
from apps.soil.models import (
    BoreholeLog,
    FieldAction,
    Layer,
    Rig,
    SitePhoto,
    SptReading,
    Stage,
    Stop,
)

from .conftest import URL, api, image, person, project, register, tomorrow

pytestmark = pytest.mark.django_db


def ready(registrar: User, scheduler: User, customer: Customer, **extra: Any) -> Stop:
    """A paid project on tomorrow's approved board."""
    body = register(registrar, customer, **extra)
    plot = project(body["id"]).plot
    assert plot is not None
    master.approve_plot(scheduler, plot)
    response = api(scheduler).post(f"{URL}dispatch/{tomorrow().isoformat()}/approve/")
    assert response.status_code == 200, response.json()
    return Stop.objects.get(soil_project_id=body["id"])


def post(user: User, url: str, data: Any = None, key: str | None = None) -> Any:
    if key:
        return api(user).post(
            f"{URL}{url}", data or {}, format="json", HTTP_IDEMPOTENCY_KEY=key
        )
    return api(user).post(f"{URL}{url}", data or {}, format="json")


def full_borehole(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "lat": "24.4672000",
        "lng": "39.6111000",
        "gps_source": "GPS الجهاز",
        "water_depth": "لا يوجد",
        "layers": [
            {
                "depth_from": "0",
                "depth_to": "1",
                "soil_type": "ردم نظيف (Clean fill)",
            },
            {
                "depth_from": "1",
                "depth_to": "4",
                "soil_type": "رمل طيني (Clayey sand)",
                "colour": "Brown",
            },
            {
                "depth_from": "4",
                "depth_to": "7",
                "soil_type": "بازلت (Basalt)",
                "colour": "Grey",
                "rqd": "20، 35",
            },
        ],
        "spt": [{"depth_from": "1.5", "depth_to": "1.95", "n1": 5, "n2": 7, "n3": 9}],
    }


def test_route_needs_an_approved_day(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    register(registrar, customer)
    url = f"{URL}field/route/?date={tomorrow().isoformat()}"
    assert api(driller).get(url).json()["code"] == "dispatch_not_approved"
    assert api(registrar).get(url).status_code == 403


def test_the_drillers_day(
    registrar: User,
    scheduler: User,
    driller: User,
    reviewer: User,
    customer: Customer,
    rigs: list[Rig],
) -> None:
    stop = ready(registrar, scheduler, customer)
    rigs[0].driller = driller
    rigs[0].save()
    route = api(driller).get(f"{URL}field/route/?date={tomorrow().isoformat()}")
    assert route.status_code == 200
    body = route.json()
    assert body["rig"]["name"] == "حفارة 1"
    assert [s["id"] for s in body["stops"]] == [stop.pk]
    assert body["stops"][0]["navigation_url"].endswith(
        "destination=24.467200,39.611100&travelmode=driving"
    )
    assert body["stops"][0]["mobile"] == "0550000001"
    # Arrived: the draft log with 3 boreholes, once per submission id.
    key = str(uuid.uuid4())
    first = post(driller, f"field/stops/{stop.pk}/arrived/", key=key)
    again = post(driller, f"field/stops/{stop.pk}/arrived/", key=key)
    assert first.status_code == again.status_code == 200
    log_id = first.json()["id"]
    assert [b["name"] for b in first.json()["boreholes"]] == ["B1", "B2", "B3"]
    assert FieldAction.objects.filter(kind="arrived").count() == 1
    assert Task.objects.filter(kind="soil.driller_arrived").count() == 1
    missing = {m["code"] for m in first.json()["missing"]}
    assert {"site_photos", "ground_level", "borehole_undescribed"} <= missing
    # The reviewer can read the log; the writer cannot.
    assert api(reviewer).get(f"{URL}field/logs/{log_id}/").status_code == 200
    writer = person("w2", "soil_writer")
    assert api(writer).patch(f"{URL}field/logs/{log_id}/", {}).status_code == 403
    # Submitting too early lists everything missing.
    early = post(driller, f"field/logs/{log_id}/submit/")
    assert early.status_code == 400
    assert early.json()["fields"]["site"][0]["code"] == "site_photos"
    assert early.json()["fields"]["B1"][0]["message"] == "توصيف B1"
    # Ground level and the four site photos.
    api(driller).patch(
        f"{URL}field/logs/{log_id}/", {"ground_level": "نازل 1.60 م"}, format="json"
    )
    for slot in ("N", "S", "E", "W"):
        photo = post(
            driller,
            f"field/logs/{log_id}/photos/",
            {"slot": slot, "file": str(image(driller).pk)},
            key=str(uuid.uuid4()),
        )
        assert photo.status_code == 201
    # A second north photo replaces the first.
    post(
        driller,
        f"field/logs/{log_id}/photos/",
        {"slot": "N", "file": str(image(driller).pk)},
    )
    assert SitePhoto.objects.filter(slot="N").count() == 1
    # Boreholes: two complete ones (B3 dropped).
    saved = api(driller).put(
        f"{URL}field/logs/{log_id}/boreholes/",
        {"boreholes": [full_borehole("B1"), full_borehole("B2")]},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
    )
    assert saved.status_code == 200, saved.json()
    hole = saved.json()["boreholes"][0]
    assert hole["easting"] == 561929.96
    assert hole["spt"][0]["n"] == 16
    # A clayey layer asks for a clay sample once.
    assert Task.objects.filter(kind="soil.clay_sample").count() == 1
    codes = {(m["borehole"], m["code"]) for m in saved.json()["missing"]}
    assert codes == {
        ("B1", "spt_missing"),
        ("B1", "borehole_photos"),
        ("B2", "spt_missing"),
        ("B2", "borehole_photos"),
    }
    spt_text = next(
        m["text"] for m in saved.json()["missing"] if m["code"] == "spt_missing"
    )
    assert spt_text == "ضربات SPT في B1 على عمق 3 م"
    # Fill the SPT at 3 m (refusal counts) and two photos per borehole.
    holes = [full_borehole("B1"), full_borehole("B2")]
    for item in holes:
        item["spt"].append(
            {"depth_from": "3", "skip": "ref", "skip_blows": 50, "skip_cm": 10}
        )
    api(driller).put(
        f"{URL}field/logs/{log_id}/boreholes/", {"boreholes": holes}, format="json"
    )
    for name in ("B1", "B2"):
        for _ in range(2):
            post(
                driller,
                f"field/logs/{log_id}/photos/",
                {"slot": "B", "borehole": name, "file": str(image(driller).pk)},
            )
    log = BoreholeLog.objects.get(pk=log_id)
    assert field.missing(log) == []
    key = str(uuid.uuid4())
    sent = post(driller, f"field/logs/{log_id}/submit/", key=key)
    assert sent.status_code == 200, sent.json()
    assert sent.json()["status"] == "review"
    found = project(stop.soil_project_id or 0)
    assert found.stage == Stage.DESCRIPTION
    assert Task.objects.filter(kind="soil.stage", stage="5").exists()
    assert not Task.objects.filter(kind="soil.route", done_at__isnull=True).exists()
    # The offline queue resends the same submission: harmless.
    assert post(driller, f"field/logs/{log_id}/submit/", key=key).status_code == 200
    # Anything new is refused now.
    late = api(driller).patch(
        f"{URL}field/logs/{log_id}/", {"notes": "x"}, format="json"
    )
    assert late.json()["code"] == "log_not_open"
    photo = SitePhoto.objects.first()
    assert photo is not None
    download = api(reviewer).get(f"{URL}field/logs/{log_id}/photos/{photo.pk}/")
    assert download.status_code == 200


def test_problem_and_return_to_dispatch(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    stop = ready(registrar, scheduler, customer)
    url = f"field/stops/{stop.pk}/problem/"
    assert post(driller, url, {"reason": "bad"}).status_code == 400
    key = str(uuid.uuid4())
    held = post(driller, url, {"reason": "owner_absent", "note": "اتصلنا"}, key=key)
    assert held.status_code == 200
    assert held.json()["status"] == "hold"
    assert held.json()["hold_reason"] == "المالك لم يحضر / لا يوجد دخول — اتصلنا"
    post(driller, url, {"reason": "owner_absent"}, key=key)
    assert Task.objects.filter(kind="soil.site_followup").count() == 1
    pk = stop.soil_project_id
    alert = Alert.objects.get(key=f"soil:hold:{pk}")
    assert alert.level == "bad"
    assert api(driller).post(f"{URL}projects/{pk}/hold/resolve/").status_code == 403
    solved = api(scheduler).post(
        f"{URL}projects/{pk}/hold/resolve/", {"note": "حضر المالك"}, format="json"
    )
    assert solved.status_code == 200
    assert solved.json()["stage"] == Stage.SCHEDULING
    stop.refresh_from_db()
    assert stop.lane is None and stop.wait_reason == "حُلّت المشكلة: حضر المالك"
    alert.refresh_from_db()
    assert alert.resolved_at is not None
    again = api(scheduler).post(f"{URL}projects/{pk}/hold/resolve/")
    assert again.json()["code"] == "not_on_hold"


def test_arrival_rules(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    body = register(registrar, customer)
    stop = Stop.objects.get(soil_project_id=body["id"])
    early = post(driller, f"field/stops/{stop.pk}/arrived/")
    assert early.json()["code"] == "dispatch_not_approved"
    plot = project(body["id"]).plot
    assert plot is not None
    master.approve_plot(scheduler, plot)
    lane = stop.lane
    assert lane is not None
    temp = Stop.objects.create(lane=lane, temp_code="TMP-ZZZZ", temp_name="مؤقت")
    api(scheduler).post(f"{URL}dispatch/{tomorrow().isoformat()}/approve/")
    refused = post(driller, f"field/stops/{temp.pk}/arrived/")
    assert refused.json()["fields"]["stop"][0]["code"] == "temporary_stop"
    log_id = post(driller, f"field/stops/{stop.pk}/arrived/").json()["id"]
    foreign = image(registrar)
    bad = post(
        driller, f"field/logs/{log_id}/photos/", {"slot": "N", "file": str(foreign.pk)}
    )
    assert bad.json()["fields"]["file"][0]["code"] == "file_not_usable"
    bad = post(
        driller,
        f"field/logs/{log_id}/photos/",
        {"slot": "B", "borehole": "B9", "file": str(image(driller).pk)},
    )
    assert bad.json()["fields"]["borehole"][0]["code"] == "invalid_choice"
    for _ in range(3):
        post(
            driller,
            f"field/logs/{log_id}/photos/",
            {"slot": "B", "borehole": "B1", "file": str(image(driller).pk)},
        )
    too_many = post(
        driller,
        f"field/logs/{log_id}/photos/",
        {"slot": "B", "borehole": "B1", "file": str(image(driller).pk)},
    )
    assert too_many.json()["fields"]["borehole"][0]["code"] == "too_many_photos"
    dup = api(driller).put(
        f"{URL}field/logs/{log_id}/boreholes/",
        {"boreholes": [full_borehole("B1"), full_borehole("B1")]},
        format="json",
    )
    assert dup.json()["fields"]["boreholes"][0]["code"] == "unique"
    outside = full_borehole("B1")
    outside["lat"] = "51.5000000"
    response = api(driller).put(
        f"{URL}field/logs/{log_id}/boreholes/", {"boreholes": [outside]}, format="json"
    )
    assert response.status_code == 400
    water = full_borehole("B1")
    water["water_remeasure"] = True
    api(driller).put(
        f"{URL}field/logs/{log_id}/boreholes/", {"boreholes": [water]}, format="json"
    )
    assert Task.objects.filter(kind="soil.water_remeasure", stage="water:B1").exists()


# The rules, one by one (spec 20 §5B) --------------------------------------------


def _layer(top: str, bottom: str | None, kind: str, **extra: Any) -> Layer:
    return Layer(
        depth_from=Decimal(top),
        depth_to=Decimal(bottom) if bottom is not None else None,
        soil_type=kind,
        **extra,
    )


def test_kind_of() -> None:
    assert field.kind_of("") == "none"
    assert field.kind_of("أخرى — اكتب ما رأيته (Other)") == "other"
    assert field.kind_of("ردم ومخلفات (Fill and debris)") == "fill"
    assert field.kind_of("جرانيت (Granite)") == "rock"
    assert field.kind_of("رمل طيني (Clayey sand)") == "soil"


def test_spt_slots_every_one_and_a_half_metres() -> None:
    soil = "رمل (Sand)"
    assert field.spt_slots([_layer("0", "6", soil)], []) == [1.5, 3.0, 4.5]
    # The last half metre of a layer owes nothing.
    assert field.spt_slots([_layer("0", "3.4", soil)], []) == [1.5]
    assert field.spt_slots([_layer("0", "3.6", soil)], []) == [1.5, 3.0]
    # Fill and rock are exempt; an open end goes to the deepest known depth.
    layers = [
        _layer("0", "2", "ردم نظيف (Clean fill)"),
        _layer("2", None, soil),
        _layer("5", "8", "بازلت (Basalt)"),
    ]
    assert field.spt_slots(layers, []) == [3.0, 4.5, 6.0]


def test_spt_missing_and_skips() -> None:
    layers = [_layer("0", "4", "رمل (Sand)")]
    near = SptReading(depth_from=Decimal("1.9"), n2=4, n3=5)
    assert field.spt_missing(layers, [near]) == [3.0]
    blank = SptReading(depth_from=Decimal("3"), n2=4)
    assert field.spt_missing(layers, [near, blank]) == [3.0]
    refusal = SptReading(depth_from=Decimal("3"), skip="ref", skip_blows=50)
    assert field.spt_missing(layers, [near, refusal]) == [3.0]
    other = SptReading(depth_from=Decimal("3"), skip="oth", skip_text="")
    assert field.spt_missing(layers, [near, other]) == [3.0]
    collapse = SptReading(depth_from=Decimal("3"), skip="col")
    assert field.spt_missing(layers, [near, collapse]) == []


def test_rqd_rules() -> None:
    assert field.rqd_needed(_layer("4", "7", "بازلت (Basalt)")) == 2
    assert field.rqd_needed(_layer("4", "4.2", "بازلت (Basalt)")) == 1
    assert field.rqd_needed(_layer("4", None, "بازلت (Basalt)")) == 1
    assert field.rqd_count("٢٠، 35.5") == 2
    assert field.rqd_count("") == 0


def test_layer_gate_messages(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    stop = ready(registrar, scheduler, customer, boreholes=1)
    log_id = post(driller, f"field/stops/{stop.pk}/arrived/").json()["id"]
    hole = {
        "name": "B1",
        "layers": [
            {"depth_from": "0", "depth_to": "1", "soil_type": ""},
            {"depth_from": "1", "depth_to": "2", "soil_type": "أخرى (Other)"},
            {
                "depth_from": "2",
                "depth_to": "3",
                "soil_type": "بازلت (Basalt)",
                "colour": "Grey",
                "boulders": "boulders",
                "boulders_percent": "120",
            },
        ],
    }
    saved = api(driller).put(
        f"{URL}field/logs/{log_id}/boreholes/", {"boreholes": [hole]}, format="json"
    )
    texts = [m["text"] for m in saved.json()["missing"] if m["borehole"] == "B1"]
    assert texts == [
        "نوع طبقة في B1",
        'وصف الطبقة "أخرى" في B1',
        "لون طبقات B1",
        "نسبة الحجارة أو البولدرز في B1",
        "RQD في B1 (كل 1.5 م: طبقة 2\u20133 تحتاج 1)",
        "لوكيشن B1",
        "صور B1 (صورتين على الأقل)",
    ]


# P6-F1 (D-138) ------------------------------------------------------------------


def test_new_boreholes_start_with_an_empty_layer(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    stop = ready(registrar, scheduler, customer, boreholes=2)
    log = post(driller, f"field/stops/{stop.pk}/arrived/").json()
    layers = [hole["layers"] for hole in log["boreholes"]]
    assert len(layers) == 2
    for found in layers:
        assert len(found) == 1
        assert found[0]["depth_from"] == "0.00"
        assert found[0]["depth_to"] is None
        assert found[0]["soil_type"] == ""
    # The empty layer is not a description: the gate still asks for one.
    codes = {(m["borehole"], m["code"]) for m in log["missing"]}
    assert ("B1", "borehole_undescribed") in codes
    assert ("B1", "layer_type") not in codes
    # Arriving again does not add another layer.
    post(driller, f"field/stops/{stop.pk}/arrived/")
    assert Layer.objects.filter(borehole__log_id=log["id"]).count() == 2


def test_project_shows_its_log_and_status(
    registrar: User, scheduler: User, driller: User, customer: Customer, rigs: list[Rig]
) -> None:
    stop = ready(registrar, scheduler, customer)
    pk = stop.soil_project_id
    url = f"{URL}projects/{pk}/"
    before = api(scheduler).get(url).json()
    assert before["log_id"] is None and before["log_status"] is None
    assert before["has_log"] is False
    log_id = post(driller, f"field/stops/{stop.pk}/arrived/").json()["id"]
    working = api(scheduler).get(url).json()
    assert working["log_id"] == log_id and working["log_status"] == "work"
    post(driller, f"field/stops/{stop.pk}/problem/", {"reason": "occupied"})
    held = api(scheduler).get(url).json()
    assert held["log_id"] == log_id and held["log_status"] == "hold"
    api(scheduler).post(f"{URL}projects/{pk}/hold/resolve/", {}, format="json")
    assert api(scheduler).get(url).json()["log_status"] == "work"
