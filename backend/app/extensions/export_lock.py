"""One export across API processes, without keeping a DB transaction during PDF."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import Connection, Engine, text

_local_export = Lock()
_EXPORT_LOCK = 1746534209


@contextmanager
def export_guard(engine: Engine | Connection) -> Iterator[None]:
    engine = engine.engine
    if engine.dialect.name != "postgresql":
        if not _local_export.acquire(blocking=False):
            raise HTTPException(429, "Отчёт уже формируется. Повторите позже.")
        try:
            yield
        finally:
            _local_export.release()
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        acquired = connection.scalar(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": _EXPORT_LOCK}
        )
        if not acquired:
            raise HTTPException(429, "Отчёт уже формируется. Повторите позже.")
        try:
            yield
        finally:
            connection.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": _EXPORT_LOCK}
            )
