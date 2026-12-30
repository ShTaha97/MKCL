"""Database cache for hosts without Redis (D-113).

Django's `DatabaseCache.incr` reads, then writes with the default timeout: it
loses concurrent increments and, worse, resets the key's expiry. Login
throttling needs both to hold, so `incr` here locks the row and changes only the
value.
"""

import base64
import pickle

from django.core.cache.backends.db import DatabaseCache as DjangoDatabaseCache
from django.db import connections, router, transaction
from psycopg import sql


class DatabaseCache(DjangoDatabaseCache):
    def incr(self, key: str, delta: int = 1, version: int | None = None) -> int:
        row_key = self.make_and_validate_key(key, version=version)
        database = router.db_for_write(self.cache_model_class)
        table = sql.Identifier(self.cache_model_class._meta.db_table)
        with (
            transaction.atomic(using=database),
            connections[database].cursor() as cursor,
        ):
            cursor.execute(
                sql.SQL("SELECT 1 FROM {} WHERE cache_key = %s FOR UPDATE").format(
                    table
                ),
                [row_key],
            )
            current = self.get(key, version=version)
            if current is None:
                raise ValueError(f"Key '{key}' not found")
            value: int = current + delta
            encoded = base64.b64encode(pickle.dumps(value, self.pickle_protocol))
            cursor.execute(
                sql.SQL("UPDATE {} SET value = %s WHERE cache_key = %s").format(table),
                [encoded.decode("latin1"), row_key],
            )
        return value
