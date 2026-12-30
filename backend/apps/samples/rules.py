"""The samples catalogue and rules, copied from the old system (Phase 9).

TESTDEF and SAMPTYPE are the old `lab.js` tables (doc80 B3.3, B3.4), word for
word. Pure functions only: no database.
"""

import datetime
from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    name: str
    standard: str


# lab.js:19330 TESTDEF, verbatim.
TESTDEF: dict[str, Spec] = {
    "sieve": Spec("Sieve Analysis — غربلة", "ASTM D6913"),
    "atter": Spec("Atterberg Limits — حدود أتربرج", "ASTM D4318-26"),
    "proctor": Spec("Modified Proctor — بروكتور معدّل", "ASTM D1557-12(2021)"),
    "cbr": Spec("C.B.R", "ASTM D1883"),
    "reldens": Spec("Relative Density — كثافة نسبية", "ASTM D4254"),
    "sandeq": Spec("Sand Equivalent — مكافئ رملي", "ASTM D2419"),
    "thermal": Spec("Thermal Resistivity — مقاومة حرارية", "IEEE 442"),
    "elec": Spec("Electrical Resistivity — مقاومة كهربائية", "ASTM G57"),
    "chem": Spec("Chemical (Chloride + PH) — كيميائي", "—"),
    "organic": Spec("Organic Matter — مواد عضوية", "ASTM D2974"),
    "cure": Spec("Curing — المعالجة", "ASTM C31"),
    "crush": Spec("Compressive Strength — التكسير", "ASTM C39"),
    "ctemp": Spec("Temperature Monitoring — مراقبة الحرارة", "ASTM C1064"),
}


@dataclass(frozen=True)
class SampleType:
    label: str
    prefix: str
    default: tuple[str, ...]
    optional: tuple[str, ...]
    department: str


SOIL = "soil"
ABC = "abc"
SAND = "sand"
AGGREGATE = "aggregate"

# lab.js:19345 SAMPTYPE and sampDept, for the types this app makes. Concrete
# has its own app (Phase 11); stand-alone asphalt samples come later.
SAMPTYPE: dict[str, SampleType] = {
    SOIL: SampleType(
        "تربة", "SL", ("sieve", "atter", "proctor"), ("cbr", "chem"), "تربة"
    ),
    ABC: SampleType(
        "ABC (ركام أساس)",
        "AG",
        ("sieve", "atter", "proctor", "cbr"),
        ("sandeq",),
        "Aggregate",
    ),
    SAND: SampleType(
        "رمل",
        "SA",
        ("sieve", "atter", "reldens"),
        ("sandeq", "thermal", "elec", "chem", "organic"),
        "تربة",
    ),
    AGGREGATE: SampleType(
        "ركام", "AG", ("sieve", "cbr"), ("sandeq", "atter"), "Aggregate"
    ),
}

# Receipt: who brought the sample to the lab.
BY_CLIENT = "client"
BY_TECH = "tech"
DISPOSE_AFTER_DAYS = 15


def counter_key(sample_type: str) -> str:
    """The code counter; abc and aggregate share AG (doc80 B3.4)."""
    return f"SAMPLE:{SAMPTYPE[sample_type].prefix}"


def allowed_tests(sample_type: str) -> tuple[str, ...]:
    kind = SAMPTYPE[sample_type]
    return kind.default + kind.optional


def min_photos(received_mode: str) -> int:
    """1 photo when the client brought it, 2 when the technician did (B5.3)."""
    return 2 if received_mode == BY_TECH else 1


def dispose_on(received_on: datetime.date) -> datetime.date:
    """F04 disposal date: receipt + 15 days, on the local date (B5.4)."""
    return received_on + datetime.timedelta(days=DISPOSE_AFTER_DAYS)


def label_of(key: str) -> str:
    found = TESTDEF.get(key)
    return found.name if found else key
