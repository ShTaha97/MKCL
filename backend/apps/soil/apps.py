from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SoilConfig(AppConfig):
    """Soil lifecycle part A: intake to field (Phase 6)."""

    name = "apps.soil"
    label = "soil"
    verbose_name = _("soil investigations")

    def ready(self) -> None:
        from apps.core import trial
        from apps.lab import services as lab

        from . import describe, dispatch, field, reports, services, workflow
        from .models import SoilProject

        trial.register(SoilProject)
        # Reports, versions and recommendations go with the project (cascade);
        # its settlement sets are linked generically, so they are removed here.
        trial.register_link_cleaner(services.remove_trial_calculations)
        lab.register_task_kinds(
            workflow.STAGE_TASK,
            services.PLOT_TASK,
            services.PLOT_FIX_TASK,
            dispatch.ROUTE_TASK,
            dispatch.ROUTE_CHANGE_TASK,
            dispatch.ENGINEER_TASK,
            field.ARRIVED_TASK,
            field.HOLD_TASK,
            field.CLAY_TASK,
            field.WATER_TASK,
            describe.SAMPLES_TASK,
            describe.CALC_TASK,
            reports.WRITE_TASK,
            reports.WORKING_TASK,
        )
