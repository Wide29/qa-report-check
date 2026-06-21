from __future__ import annotations

import sqlite3
from collections.abc import Generator
from functools import lru_cache
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings, get_settings


class Base(DeclarativeBase):
    pass


def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
    if not isinstance(dbapi_connection, sqlite3.Connection):
        return

    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


@lru_cache(maxsize=None)
def build_engine(database_path: Path) -> Engine:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def get_engine(settings: Optional[Settings] = None) -> Engine:
    active_settings = settings or get_settings()
    return build_engine(active_settings.database_path)


@lru_cache(maxsize=None)
def build_session_factory(database_path: Path) -> sessionmaker:
    return sessionmaker(
        bind=build_engine(database_path),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_session_factory(settings: Optional[Settings] = None) -> sessionmaker:
    active_settings = settings or get_settings()
    return build_session_factory(active_settings.database_path)


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def _migrate_sqlite_audit_runs(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    expected_columns = {
        "provider": "VARCHAR(64)",
        "model": "TEXT",
        "verdict": "VARCHAR(64)",
        "score": "FLOAT",
        "summary": "TEXT",
        "raw_response_path": "TEXT",
        "evidence_manifest_path": "TEXT",
    }

    with engine.begin() as connection:
        existing_columns = {
            row[1]
            for row in connection.exec_driver_sql("PRAGMA table_info(audit_runs)")
        }
        if not existing_columns:
            return

        for column_name, column_type in expected_columns.items():
            if column_name in existing_columns:
                continue
            connection.exec_driver_sql(
                f"ALTER TABLE audit_runs ADD COLUMN {column_name} {column_type}"
            )


def initialize_database(settings: Optional[Settings] = None) -> None:
    from app import models  # noqa: F401

    engine = get_engine(settings)
    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_audit_runs(engine)
