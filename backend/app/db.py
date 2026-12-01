"""SQLAlchemy database engine, SQLite FK enforcement, session management, and health checks."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Declarative base for all Rashan360 SQLAlchemy ORM models."""


def create_db_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine with SQLite foreign key enforcement."""
    connect_args: dict[str, Any] = {}
    is_sqlite = database_url.startswith("sqlite")
    if is_sqlite:
        connect_args["check_same_thread"] = False

    engine = create_engine(
        database_url,
        connect_args=connect_args,
        future=True,
        pool_pre_ping=True,
    )

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA busy_timeout=5000")
            finally:
                cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to the given engine."""
    return sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def check_database_connection(engine: Engine) -> tuple[bool, str]:
    """Execute a lightweight connectivity probe against the configured database."""
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1")).scalar()
            if result == 1:
                return True, "connected"
            return False, "unexpected_probe_result"
    except SQLAlchemyError:
        return False, "connection_error"


def get_alembic_revision(engine: Engine) -> str | None:
    """Return the current Alembic migration revision if alembic_version exists."""
    try:
        with engine.connect() as connection:
            rev = connection.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
            return str(rev) if rev else None
    except SQLAlchemyError:
        return None


def session_generator(
    session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Yield a managed SQLAlchemy session."""
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
