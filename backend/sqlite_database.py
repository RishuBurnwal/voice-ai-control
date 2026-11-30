"""SQLAlchemy-backed SQLite implementation of the existing store connection contract."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url


class SQLiteResult:
    """Expose the cursor fields existing stores use without changing their responses."""

    def __init__(self, result):
        self.result = result
        self.description = [SimpleNamespace(name=name) for name in result.keys()] if result.returns_rows else []
        self.rowcount = result.rowcount

    def _row(self, row):
        if row is None:
            return None
        return tuple(
            bool(value) if column.name == "memory_enabled" else value
            for column, value in zip(self.description, row, strict=True)
        )

    def fetchone(self):
        return self._row(self.result.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self.result.fetchall()]


class SQLiteConnection:
    """Translate only SQL constructs present in the legacy stores; bind all values."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement: str, params=()):
        # Only the statement is translated; caller text and credentials stay bound values.
        statement = statement.replace("%s", "?").replace("::timestamptz", "")
        statement = statement.replace("GREATEST(", "MAX(")
        return SQLiteResult(self.connection.exec_driver_sql(statement, tuple(params)))

    def transaction(self):
        return self.connection.begin_nested()


class SQLitePool:
    """Bounded native connections; migration and lifecycle match the PostgreSQL pool."""

    dialect = "sqlite"

    def __init__(self, settings):
        url = settings.database_url.get_secret_value()
        database = make_url(url).database
        if not database or database == ":memory:":
            raise ValueError("SQLite requires a persistent database file")
        Path(database).resolve().parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(
            url, pool_size=settings.db_pool_size, max_overflow=0,
            pool_timeout=settings.db_connect_timeout,
            connect_args={"check_same_thread": False, "timeout": settings.db_connect_timeout},
            hide_parameters=True,
        )

        @event.listens_for(self.engine, "connect")
        def configure(connection, _):
            connection.isolation_level = None
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.create_function("NOW", 0, lambda: datetime.now(timezone.utc).isoformat())

        @event.listens_for(self.engine, "begin")
        def begin(connection):
            # Explicit BEGIN makes DDL and savepoints transactional on Python 3.12 too.
            connection.exec_driver_sql("BEGIN")

    def open(self):
        """Connections are created lazily by SQLAlchemy."""

    def wait(self, timeout=None):
        with self.engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")

    @contextmanager
    def connection(self):
        with self.engine.begin() as connection:
            yield SQLiteConnection(connection)

    def migrate(self):
        config = Config()
        config.set_main_option("script_location", str(Path(__file__).with_name("migrations")))
        with self.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

    def close(self):
        self.engine.dispose()
