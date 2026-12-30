"""Checks an import against the old folder (P4-T04). Exit code 1 on a mismatch."""

import json
from argparse import ArgumentParser
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.legacy.checker import check
from apps.legacy.oldformat import OldDataError


class Command(BaseCommand):
    help = (
        "Compare the imported data with the old folder: counts, every verification "
        "code, and the stamped copy of every approved report."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("source", type=Path, help="The old data folder.")
        parser.add_argument("--report", type=Path, help="Write the result as JSON.")

    def handle(self, *args: Any, **options: Any) -> None:
        source: Path = options["source"]
        if not source.is_dir():
            raise CommandError(f"{source} is not a folder")
        try:
            result = check(source)
        except OldDataError as error:
            raise CommandError(str(error)) from error
        if options["report"]:
            options["report"].write_text(
                json.dumps(result.as_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        for kind, pair in result.counts.items():
            self.stdout.write(f"{kind}: old {pair['old']}, new {pair['new']}")
        self.stdout.write(f"codes checked: {result.tokens_checked}")
        self.stdout.write(f"approved reports checked: {result.approved_checked}")
        if not result.ok:
            for problem in result.problems:
                self.stderr.write(problem)
            raise CommandError(f"{len(result.problems)} problem(s) found")
        self.stdout.write(self.style.SUCCESS("The import matches the old data."))
