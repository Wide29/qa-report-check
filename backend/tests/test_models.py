import os
import sqlite3
from pathlib import Path

import app.config as config_module
from app.config import Settings
from app import db as db_module
from app.db import build_engine, get_db, initialize_database
from app.models import AuditRun, AuditTask, Base, TaskImport
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError


def test_settings_default_app_data_root_is_repo_relative(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)

    settings = Settings()

    assert settings.app_data_root == Path(config_module.__file__).resolve().parents[2] / "app_data"


def test_settings_define_fixed_source_roots(tmp_path: Path):
    settings = Settings(app_data_root=tmp_path / "app_data")

    expected_roots = [
        Path("/Users/zhaojiaxiang/exam_item"),
        Path("/Users/zhaojiaxiang/Documents/traj"),
    ]
    assert settings.app_data_root == tmp_path / "app_data"
    assert settings.trajectory_roots == expected_roots
    assert settings.failing_index_roots == expected_roots
    assert settings.startup_timeout_seconds == 30
    assert settings.idle_timeout_seconds == 300
    assert settings.total_timeout_seconds == 1800


def test_settings_allow_source_root_override(tmp_path: Path, monkeypatch):
    override_roots = [
        tmp_path / "override_exam_item",
        tmp_path / "override_traj",
    ]
    monkeypatch.setenv(
        "BATCH_QA_AUDIT_SOURCE_ROOTS",
        os.pathsep.join(str(root) for root in override_roots),
    )

    settings = Settings(app_data_root=tmp_path / "app_data")

    assert settings.trajectory_roots == override_roots
    assert settings.failing_index_roots == override_roots


def test_get_db_uses_runtime_settings_database(tmp_path: Path, monkeypatch):
    settings = Settings(app_data_root=tmp_path / "app_data")
    monkeypatch.setattr(db_module, "get_settings", lambda: settings)

    initialize_database(settings)
    session = next(get_db())
    try:
        assert Path(session.bind.url.database) == settings.database_path
    finally:
        session.close()


def test_database_metadata_creates_expected_tables(tmp_path: Path):
    database_path = tmp_path / "state" / "app.db"
    engine = build_engine(database_path)

    Base.metadata.create_all(engine)

    with sqlite3.connect(database_path) as connection:
        table_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert table_names == {
        "task_imports",
        "audit_tasks",
        "audit_runs",
        "review_decisions",
    }


def test_sqlite_foreign_keys_are_enforced(tmp_path: Path):
    database_path = tmp_path / "state" / "app.db"
    engine = build_engine(database_path)

    Base.metadata.create_all(engine)

    with engine.begin() as connection:
        try:
            connection.exec_driver_sql(
                """
                INSERT INTO audit_tasks (
                    task_import_id,
                    task_name,
                    qa_report_present,
                    readiness_state,
                    execution_state
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (9999, "orphaned-task", False, "待检查", "未开始"),
            )
        except IntegrityError:
            pass
        else:
            raise AssertionError("SQLite foreign key enforcement is not active")


def test_build_engine_sets_fastapi_safe_sqlite_connect_args(tmp_path: Path, monkeypatch):
    database_path = tmp_path / "state" / "app.db"
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_create_engine(url: str, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return sentinel

    def fake_event_listen(target: object, identifier: str, listener: object):
        captured["event"] = (target, identifier, listener)

    build_engine.cache_clear()
    monkeypatch.setattr(db_module, "create_engine", fake_create_engine)
    monkeypatch.setattr(db_module.event, "listen", fake_event_listen)

    try:
        assert build_engine(database_path) is sentinel
    finally:
        build_engine.cache_clear()

    assert captured["url"] == f"sqlite:///{database_path}"
    assert captured["kwargs"] == {
        "connect_args": {"check_same_thread": False},
        "future": True,
    }
    assert captured["event"] == (
        sentinel,
        "connect",
        db_module._enable_sqlite_foreign_keys,
    )


def test_audit_run_persists_provider_metadata_fields(tmp_path: Path):
    database_path = tmp_path / "state" / "app.db"
    engine = build_engine(database_path)

    Base.metadata.create_all(engine)

    with Session(engine) as session:
        task_import = TaskImport(
            zip_name="sample.zip",
            zip_path="/tmp/sample.zip",
            extraction_path="/tmp/extracted",
            task_root_path="/tmp/extracted/task-a",
        )
        session.add(task_import)
        session.flush()

        audit_task = AuditTask(
            task_import_id=task_import.id,
            task_name="task-a",
            qa_report_present=True,
            readiness_state="ready",
            execution_state="待人工复核",
        )
        session.add(audit_task)
        session.flush()

        audit_run = AuditRun(
            audit_task_id=audit_task.id,
            status="completed",
            provider="openai",
            model="gpt-5",
            verdict="approve",
            score=97.5,
            summary="consistent evidence",
            raw_response_path="/tmp/raw/task-a.txt",
            evidence_manifest_path="/tmp/manifest/task-a.json",
        )
        session.add(audit_run)
        session.commit()
        run_id = audit_run.id

    with Session(engine) as session:
        stored_run = session.get(AuditRun, run_id)

    assert stored_run is not None
    assert stored_run.provider == "openai"
    assert stored_run.model == "gpt-5"
    assert stored_run.verdict == "approve"
    assert stored_run.score == 97.5
    assert stored_run.summary == "consistent evidence"
    assert stored_run.raw_response_path == "/tmp/raw/task-a.txt"
    assert stored_run.evidence_manifest_path == "/tmp/manifest/task-a.json"


def test_initialize_database_migrates_legacy_audit_runs_columns(tmp_path: Path):
    settings = Settings(app_data_root=tmp_path / "app_data")
    settings.state_dir.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(settings.database_path) as connection:
        connection.execute(
            """
            CREATE TABLE task_imports (
                id INTEGER PRIMARY KEY,
                zip_name VARCHAR(255) NOT NULL,
                zip_path TEXT NOT NULL,
                extraction_path TEXT NOT NULL,
                task_root_path TEXT NOT NULL,
                imported_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE audit_tasks (
                id INTEGER PRIMARY KEY,
                task_import_id INTEGER NOT NULL,
                task_name VARCHAR(255) NOT NULL,
                qa_report_present BOOLEAN NOT NULL,
                readiness_state VARCHAR(64) NOT NULL,
                execution_state VARCHAR(64) NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                FOREIGN KEY(task_import_id) REFERENCES task_imports (id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE audit_runs (
                id INTEGER PRIMARY KEY,
                audit_task_id INTEGER NOT NULL,
                status VARCHAR(64) NOT NULL,
                started_at DATETIME,
                completed_at DATETIME,
                FOREIGN KEY(audit_task_id) REFERENCES audit_tasks (id)
            )
            """
        )

    initialize_database(settings)

    with sqlite3.connect(settings.database_path) as connection:
        columns = {
            row[1]: row[2]
            for row in connection.execute("PRAGMA table_info(audit_runs)")
        }

    assert columns.keys() >= {
        "id",
        "audit_task_id",
        "status",
        "started_at",
        "completed_at",
        "provider",
        "model",
        "verdict",
        "score",
        "summary",
        "raw_response_path",
        "evidence_manifest_path",
    }


def test_initialize_database_upgrades_repo_bundled_database_schema():
    settings = Settings()

    initialize_database(settings)

    with sqlite3.connect(settings.database_path) as connection:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(audit_runs)")
        }

    assert {
        "provider",
        "model",
        "verdict",
        "score",
        "summary",
        "raw_response_path",
        "evidence_manifest_path",
    } <= columns
