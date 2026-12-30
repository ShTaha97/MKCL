"""Reachability checks for PostgreSQL, Redis and the file store.

`MKCL_HEALTH_CHECKS` names the ones this hosting profile uses (D-108).

Every check uses short timeouts, so a dead dependency cannot hang the endpoint.
"""

import logging
import os
import tempfile
from functools import cache
from typing import Any

import boto3
from botocore.config import Config
from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage
from django.db import connection
from redis import Redis

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 2


def check_database() -> bool:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        return bool(cursor.fetchone() == (1,))


def check_redis() -> bool:
    with Redis.from_url(
        settings.REDIS_URL,
        socket_connect_timeout=TIMEOUT_SECONDS,
        socket_timeout=TIMEOUT_SECONDS,
    ) as client:
        return bool(client.ping())


@cache
def storage_client() -> Any:
    """One S3 client per process: creating a boto3 session costs ~0.2 s of CPU,
    which piled up under concurrent health checks (found in P0-T07)."""
    options = settings.STORAGES["default"]["OPTIONS"]
    return boto3.session.Session().client(
        "s3",
        endpoint_url=options["endpoint_url"],
        aws_access_key_id=options["access_key"],
        aws_secret_access_key=options["secret_key"],
        region_name=options["region_name"],
        config=Config(
            connect_timeout=TIMEOUT_SECONDS,
            read_timeout=TIMEOUT_SECONDS,
            retries={"total_max_attempts": 1},
            signature_version=options["signature_version"],
            s3={"addressing_style": options["addressing_style"]},
        ),
    )


def check_storage() -> bool:
    """On disk: a file can be written in the folder. On S3: ask for the bucket
    itself, so a missing bucket or bad keys also fail."""
    if isinstance(default_storage, FileSystemStorage):
        os.makedirs(default_storage.location, mode=0o700, exist_ok=True)
        with tempfile.TemporaryFile(dir=default_storage.location):
            return True
    bucket = settings.STORAGES["default"]["OPTIONS"]["bucket_name"]
    storage_client().head_bucket(Bucket=bucket)
    return True


def run_checks() -> dict[str, str]:
    """Run the profile's checks. Failures are logged, never described to callers."""
    # Built at call time so that tests can replace a single check.
    checks = {
        "database": check_database,
        "redis": check_redis,
        "storage": check_storage,
    }
    results: dict[str, str] = {}
    for name in settings.MKCL_HEALTH_CHECKS:
        try:
            ok = checks[name]()
        except Exception:
            logger.exception("Health check %r raised", name)
            ok = False
        results[name] = "ok" if ok else "error"
    return results
