"""Writes a fake old data folder for testing the importer (P4-T02)."""

from argparse import ArgumentParser
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.legacy.generator import Counts, generate


class Command(BaseCommand):
    help = (
        "Write a fake old-system data folder (invented data, names marked "
        "«تجريبي») into an empty or new folder."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("out_dir", type=Path)
        parser.add_argument("--seed", type=int, default=1)
        defaults = Counts()
        for name in ("users", "types", "offices", "customers", "projects", "reports"):
            parser.add_argument(
                f"--{name}", type=int, default=getattr(defaults, name), metavar="N"
            )

    def handle(self, *args: Any, **options: Any) -> None:
        counts = Counts(
            **{
                name: max(1, int(options[name]))
                for name in ("users", "types", "offices", "customers", "projects")
            },
            reports=max(0, int(options["reports"])),
        )
        try:
            out = generate(options["out_dir"], counts=counts, seed=options["seed"])
        except FileExistsError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(f"Fake old data written to {out}"))
