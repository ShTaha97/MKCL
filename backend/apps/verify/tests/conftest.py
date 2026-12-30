"""Verify tests reuse the barcode people and records (files in memory)."""

from apps.barcode.tests.conftest import (
    _memory_files,
    customer,
    engineer,
    final,
    full,
    manager,
    office,
    outsider,
    project,
    report_type,
)

# Fixtures, made available to this folder's tests.
__all__ = [
    "_memory_files",
    "customer",
    "engineer",
    "final",
    "full",
    "manager",
    "office",
    "outsider",
    "project",
    "report_type",
]
