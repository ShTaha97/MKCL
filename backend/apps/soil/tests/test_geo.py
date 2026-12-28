"""P6-T03: UTM zone 37N and location parsing (spec 20 §5.3, §5.4)."""

import math

import pytest

from apps.soil import geo


def _meridian_arc(lat: float) -> float:
    """Distance along the meridian from the equator, by Simpson's rule:
    independent of the series the module uses."""
    a = 6378137.0
    f = 1 / 298.257223563
    e2 = f * (2 - f)
    phi = math.radians(lat)
    steps = 2000
    h = phi / steps
    total = 0.0
    for i in range(steps + 1):
        x = i * h
        value = a * (1 - e2) / (1 - e2 * math.sin(x) ** 2) ** 1.5
        weight = 1 if i in (0, steps) else (4 if i % 2 else 2)
        total += weight * value
    return total * h / 3


def test_the_old_systems_example_point() -> None:
    # Al-Madinah: the old error message's example, Easting 561930 and
    # Northing 2706090 (spec 30 §5.10).
    easting, northing = geo.to_utm(24.4672, 39.6111)
    assert round(easting) == 561930
    assert round(northing) == 2706090
    assert easting == pytest.approx(561929.96, abs=0.01)
    assert northing == pytest.approx(2706090.45, abs=0.01)


@pytest.mark.parametrize("lat", [0.0, 16.5, 24.0, 33.0])
def test_central_meridian_is_the_scaled_meridian_arc(lat: float) -> None:
    easting, northing = geo.to_utm(lat, 39.0)
    assert easting == pytest.approx(500000.0, abs=1e-6)
    assert northing == pytest.approx(0.9996 * _meridian_arc(lat), abs=0.001)


@pytest.mark.parametrize(
    ("lat", "lng", "east", "north"),
    [
        # Values from the classic Snyder (USGS) series, agreeing to < 1 cm.
        (21.4225, 39.8262, 585624.217, 2369133.529),
        (28.3835, 36.5662, 261515.592, 3142094.577),
    ],
)
def test_known_points(lat: float, lng: float, east: float, north: float) -> None:
    easting, northing = geo.to_utm(lat, lng)
    assert easting == pytest.approx(east, abs=0.01)
    assert northing == pytest.approx(north, abs=0.01)


@pytest.mark.parametrize(
    ("lat", "lng"), [(24.4672, 39.6111), (16.9, 42.6), (31.9, 35.9), (26.3, 50.2)]
)
def test_round_trip(lat: float, lng: float) -> None:
    back = geo.from_utm(*geo.to_utm(lat, lng))
    assert back[0] == pytest.approx(lat, abs=1e-7)
    assert back[1] == pytest.approx(lng, abs=1e-7)


def test_utm_plausibility() -> None:
    assert geo.utm_plausible(561930, 2706090)
    assert not geo.utm_plausible(56193, 2706090)
    assert not geo.utm_plausible(561930, 270609)
    assert not geo.utm_plausible(float("nan"), 2706090)


@pytest.mark.parametrize(
    ("text", "lat", "lng", "approximate"),
    [
        ("24.467200, 39.611100", 24.4672, 39.6111, False),
        ("39.611100 24.467200", 24.4672, 39.6111, False),
        ("٢٤\u066b٤٦٧٢٠٠، ٣٩\u066b٦١١١٠٠", 24.4672, 39.6111, False),
        (
            "https://www.google.com/maps/place/x/@24.4672,39.6111,17z/"
            "data=!3m1!4b1!4m6!3m5!3d24.468100!4d39.612200",
            24.4681,
            39.6122,
            False,
        ),
        ("https://maps.google.com/?q=24.467200,39.611100", 24.4672, 39.6111, False),
        ("https://maps.apple.com/?ll=24.467200,39.611100", 24.4672, 39.6111, False),
        (
            "https://www.google.com/maps/search/24.467200,+39.611100",
            24.4672,
            39.6111,
            False,
        ),
        ("https://www.google.com/maps/@24.4672,39.6111,15z", 24.4672, 39.6111, True),
        ("https://maps.google.com/?q=24.4672%2C39.6111", 24.4672, 39.6111, False),
        ("24°28'01.9\"N 39°36'40.0\"E", 24.467194, 39.611111, False),
    ],
)
def test_parse_location(text: str, lat: float, lng: float, approximate: bool) -> None:
    point = geo.parse_location(text)
    assert point is not None
    assert point.lat == pytest.approx(lat, abs=1e-5)
    assert point.lng == pytest.approx(lng, abs=1e-5)
    assert point.approximate is approximate


@pytest.mark.parametrize(
    "text",
    [
        "",
        "لا يوجد لوكيشن",
        "24.46, 39.61",  # fewer than 3 decimals
        "51.5074, -0.1278",  # London
        "https://maps.app.goo.gl/AbCdEf",  # a short link is not followed
        "24°28'01.9\"S 39°36'40.0\"W",  # south and west: outside KSA
    ],
)
def test_parse_location_rejects(text: str) -> None:
    assert geo.parse_location(text) is None
