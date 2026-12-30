"""Stored search keys for offices, plot districts, owners and projects."""

from typing import Any

from django.db import migrations, models

from apps.core.text import search_key

_KEYS = [
    ("EngineeringOffice", "name", "name_key"),
    ("Plot", "district", "district_key"),
    ("PlotOwner", "name", "name_key"),
    ("Project", "name", "name_key"),
]


def fill_keys(apps: Any, schema_editor: Any) -> None:
    for model_name, source, key in _KEYS:
        model = apps.get_model("master", model_name)
        rows = list(model.objects.all())
        for row in rows:
            setattr(row, key, search_key(getattr(row, source)))
        model.objects.bulk_update(rows, [key], batch_size=500)


class Migration(migrations.Migration):
    dependencies = [("master", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="engineeringoffice",
            name="name_key",
            field=models.CharField(default="", editable=False, max_length=600),
        ),
        migrations.AddField(
            model_name="plot",
            name="district_key",
            field=models.CharField(default="", editable=False, max_length=300),
        ),
        migrations.AddField(
            model_name="plotowner",
            name="name_key",
            field=models.CharField(default="", editable=False, max_length=600),
        ),
        migrations.AddField(
            model_name="project",
            name="name_key",
            field=models.CharField(default="", editable=False, max_length=600),
        ),
        migrations.RunPython(fill_keys, migrations.RunPython.noop),
    ]
