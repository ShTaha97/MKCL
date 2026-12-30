"""The message codes and the exact parameter names each one takes.

Modules add their kinds here; the frontend holds the ar/en text for each kind.
"""

_NUMBER = frozenset({"number"})

KINDS: dict[str, frozenset[str]] = {
    "system.notice": frozenset({"text"}),
    # Barcode & reports (spec §4.2; old texts in docs/rebuild A0 §4.5).
    "barcode.report.new_for_you": _NUMBER,
    "barcode.report.responsible_assigned": _NUMBER,
    "barcode.report.approver_assigned": _NUMBER,
    "barcode.report.needs_review": _NUMBER,
    "barcode.report.awaiting_final": _NUMBER,
    "barcode.report.rejected": _NUMBER,
    "barcode.report.approved_yours": _NUMBER,
    "barcode.report.approved": _NUMBER,
    "barcode.report.note_added": _NUMBER,
    "barcode.bulk.finished": frozenset({"action", "done", "failed"}),
}
