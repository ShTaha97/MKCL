"""Lab departments (spec §3.3), used to address alerts.

A person belongs to a department when they hold one of its permission codes, so
no separate membership list has to be kept. Managers (`lab.alerts.view_all`)
see every department.
"""

from apps.access.catalogue import CODES

_PREFIXES: dict[str, tuple[str, ...]] = {
    "soil": ("lab.soil.",),
    "levels": ("lab.receipts.",),
    "concrete": ("lab.concrete.",),
    "compaction": ("lab.compaction.",),
    "field": ("lab.field.",),
    "calib": ("lab.calibration.",),
    "finance": ("lab.finance.",),
    # No permission yet: only managers and explicit recipients see these.
    "asphalt": (),
}

DEPARTMENTS: dict[str, str] = {
    "soil": "دراسات التربة",
    "levels": "استلام المنسوب",
    "concrete": "الخرسانة",
    "compaction": "الدمك",
    "field": "الاختبارات الحقلية",
    "calib": "المعايرة",
    "finance": "المالية",
    "asphalt": "الأسفلت",
}

DEPARTMENT_CODES: dict[str, frozenset[str]] = {
    name: frozenset(c for c in CODES if c.startswith(prefixes))
    if prefixes
    else frozenset()
    for name, prefixes in _PREFIXES.items()
}


def departments_for(codes: frozenset[str]) -> list[str]:
    return [name for name, wanted in DEPARTMENT_CODES.items() if codes & wanted]
