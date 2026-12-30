"""Locations for soil projects (P6-T03, D-129).

- `parse_location`: coordinates from pasted text or a Google/Apple Maps link
  (spec 20 §5.4). Only points inside Saudi Arabia count; a map's view centre
  (`@lat,lng`) is marked approximate.
- `to_utm` / `from_utm`: UTM zone 37N on WGS84 with the Krüger series to the
  third order, exactly as the old system (spec 20 §5.3).

Short map links are not expanded here (that needs an outgoing request); the
person pastes the full link or the coordinates.
"""

import math
import re
from dataclasses import dataclass
from urllib.parse import unquote

from apps.core.text import to_latin_digits

# Saudi Arabia, roughly (spec 20 §5.4; the same box as master plots).
LAT_RANGE = (15.0, 33.5)
LNG_RANGE = (34.0, 56.5)
# A manual UTM entry is plausible inside these (spec 30 §5.10).
EASTING_RANGE = (166_000.0, 834_000.0)
NORTHING_RANGE = (1_650_000.0, 3_700_000.0)

ZONE = 37
_A = 6378137.0
_F = 1 / 298.257223563
_N = _F / (2 - _F)
_E = math.sqrt(_F * (2 - _F))
_K0 = 0.9996
_RECT = _A / (1 + _N) * (1 + _N**2 / 4 + _N**4 / 64) * _K0
_LAMBDA0 = math.radians(ZONE * 6 - 183)
_FALSE_EASTING = 500_000.0

_ALPHA = (
    _N / 2 - 2 * _N**2 / 3 + 5 * _N**3 / 16,
    13 * _N**2 / 48 - 3 * _N**3 / 5,
    61 * _N**3 / 240,
)
_BETA = (
    _N / 2 - 2 * _N**2 / 3 + 37 * _N**3 / 96,
    _N**2 / 48 + _N**3 / 15,
    17 * _N**3 / 480,
)
_DELTA = (
    2 * _N - 2 * _N**2 / 3 - 2 * _N**3,
    7 * _N**2 / 3 - 8 * _N**3 / 5,
    56 * _N**3 / 15,
)


@dataclass(frozen=True)
class Point:
    lat: float
    lng: float
    approximate: bool = False


def inside_ksa(lat: float, lng: float) -> bool:
    return LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LNG_RANGE[0] <= lng <= LNG_RANGE[1]


def to_utm(lat: float, lng: float) -> tuple[float, float]:
    """(easting, northing) in zone 37N."""
    phi = math.radians(lat)
    lam = math.radians(lng) - _LAMBDA0
    t = math.sinh(math.atanh(math.sin(phi)) - _E * math.atanh(_E * math.sin(phi)))
    xi_p = math.atan2(t, math.cos(lam))
    eta_p = math.atanh(math.sin(lam) / math.sqrt(1 + t * t))
    xi = xi_p
    eta = eta_p
    for j, alpha in enumerate(_ALPHA, start=1):
        xi += alpha * math.sin(2 * j * xi_p) * math.cosh(2 * j * eta_p)
        eta += alpha * math.cos(2 * j * xi_p) * math.sinh(2 * j * eta_p)
    return _FALSE_EASTING + _RECT * eta, _RECT * xi


def from_utm(easting: float, northing: float) -> tuple[float, float]:
    """(lat, lng) from zone 37N."""
    xi = northing / _RECT
    eta = (easting - _FALSE_EASTING) / _RECT
    xi_p = xi
    eta_p = eta
    for j, beta in enumerate(_BETA, start=1):
        xi_p -= beta * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        eta_p -= beta * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    chi = math.asin(math.sin(xi_p) / math.cosh(eta_p))
    phi = chi
    for j, delta in enumerate(_DELTA, start=1):
        phi += delta * math.sin(2 * j * chi)
    lng = _LAMBDA0 + math.atan2(math.sinh(eta_p), math.cos(xi_p))
    return math.degrees(phi), math.degrees(lng)


def utm_plausible(easting: float, northing: float) -> bool:
    return (
        math.isfinite(easting)
        and math.isfinite(northing)
        and EASTING_RANGE[0] <= easting <= EASTING_RANGE[1]
        and NORTHING_RANGE[0] <= northing <= NORTHING_RANGE[1]
    )


_NUM = r"(-?\d{1,3}\.\d{3,})"
_DMS = re.compile(
    "(\\d{1,2})°\\s*(\\d{1,2})['\u2032\u2019]\\s*([\\d.]+)[\"\u2033\u201d]\\s*([NS])"
    "[\\s,]*(\\d{1,3})°\\s*(\\d{1,2})['\u2032\u2019]\\s*([\\d.]+)[\"\u2033\u201d]"
    "\\s*([EW])",
    re.IGNORECASE,
)
_PATTERNS: tuple[tuple[re.Pattern[str], bool], ...] = (
    (re.compile(r"!3d" + _NUM + r"!4d" + _NUM), False),
    (
        re.compile(
            r"[?&](?:q|query|ll|sll|daddr|destination|center|loc|coordinate)="
            r"(?:loc:)?\s*" + _NUM + r"\s*,\s*" + _NUM
        ),
        False,
    ),
    (re.compile(r"/(?:search|place|dir)/\s*" + _NUM + r"\s*,\s*" + _NUM), False),
    (re.compile(r"@" + _NUM + r"\s*,\s*" + _NUM), True),
    (re.compile(r"(?:^|[^\d.])" + _NUM + r"\s*[,;\s]\s*" + _NUM + r"(?!\d)"), False),
)


def _accept(a: float, b: float, approximate: bool) -> Point | None:
    if inside_ksa(a, b):
        return Point(a, b, approximate)
    if inside_ksa(b, a):
        return Point(b, a, approximate)
    return None


def _normalise(text: str) -> str:
    value = text.strip()
    for _round in range(2):
        decoded = unquote(value)
        if decoded == value:
            break
        value = decoded
    value = to_latin_digits(value)
    return value.replace("\u066b", ".").replace("،", ",").replace("+", " ")


def parse_location(text: str) -> Point | None:
    """A point in Saudi Arabia from pasted coordinates or a map link, or None."""
    value = _normalise(text)
    dms = _DMS.search(value)
    if dms:
        parts = dms.groups()
        lat = int(parts[0]) + int(parts[1]) / 60 + float(parts[2]) / 3600
        lng = int(parts[4]) + int(parts[5]) / 60 + float(parts[6]) / 3600
        if parts[3].upper() == "S":
            lat = -lat
        if parts[7].upper() == "W":
            lng = -lng
        found = _accept(lat, lng, False)
        if found:
            return found
    for pattern, approximate in _PATTERNS:
        match = pattern.search(value)
        if match:
            found = _accept(float(match[1]), float(match[2]), approximate)
            if found:
                return found
    return None
