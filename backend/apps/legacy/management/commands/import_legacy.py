"""Imports the old system's data folder (P4-T03). See apps/legacy/importer.py."""

from argparse import ArgumentParser
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.legacy.importer import run_import
from apps.legacy.oldformat import OldDataError


class Command(BaseCommand):
    help = (
        "Import the old PHP system's data folder. Safe to run again: it updates "
        "what it imported before and never changes records worked on here."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("source", type=Path, help="The old data folder.")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Check everything and report, but write nothing.",
        )
        parser.add_argument(
            "--report",
            type=Path,
            help="Write the counts and warnings here (.json, or .md for Markdown).",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=100,
            help="Records committed together (default 100).",
        )
        parser.add_argument(
            "--max-seconds",
            type=float,
            help="Stop after this long; the next run continues (cron, cPanel).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            result = run_import(
                options["source"],
                dry_run=options["dry_run"],
                batch_size=options["batch_size"],
                max_seconds=options["max_seconds"],
            )
        except OldDataError as error:
            raise CommandError(str(error)) from error
        if options["report"]:
            result.write(options["report"])
        self.stdout.write(result.as_markdown())
        if not result.complete:
            self.stdout.write(
                self.style.WARNING("Stopped at the time limit: run again to continue.")
            )
        elif result.dry_run:
            self.stdout.write(self.style.SUCCESS("Dry run: nothing was written."))
        else:
            self.stdout.write(self.style.SUCCESS("Import finished."))
