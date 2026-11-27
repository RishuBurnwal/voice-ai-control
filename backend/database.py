"""Bounded PostgreSQL connection pool; no schema changes at startup."""

from psycopg_pool import ConnectionPool

from backend.config import Settings


def create_pool(settings: Settings):
    if settings.database_url.get_secret_value().startswith("sqlite:///"):
        from backend.sqlite_database import SQLitePool
        return SQLitePool(settings)
    return ConnectionPool(
        conninfo=settings.database_url.get_secret_value(),
        open=False,
        min_size=1,
        max_size=settings.db_pool_size,
        timeout=settings.db_connect_timeout,
        kwargs={
            "connect_timeout": settings.db_connect_timeout,
            "options": "-c statement_timeout=5000",
        },
        check=ConnectionPool.check_connection,
    )


def check_database(pool: ConnectionPool) -> None:
    with pool.connection() as connection:
        row = connection.execute("SELECT 1").fetchone()
        if row != (1,):
            raise RuntimeError("Unexpected database health response")
