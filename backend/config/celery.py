"""Celery application (D-010)."""

import os

from celery import Celery
from kombu import Exchange, Queue

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("mkcl")
app.config_from_object("django.conf:settings", namespace="CELERY")
# Each queue needs its own exchange and routing key. Without them all three share
# the default binding, and one message is delivered to every queue.
app.conf.task_queues = tuple(
    Queue(name, Exchange(name), routing_key=name) for name in ("default", "pdf", "ai")
)
app.conf.task_default_queue = "default"
app.autodiscover_tasks()
