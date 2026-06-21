import io
import sqlite3
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app.config import Settings
from app.services.imports import detect_task_root


def _write_task_zip(
    zip_path: Path,
    *,
    task_name: str = "task-a",
    include_qa_report: bool,
) -> None:
    with ZipFile(zip_path, "w") as archive:
        prefix = f"uploaded/{task_name}"
        archive.writestr(f"{prefix}/instruction.md", "instruction")
        archive.writestr(f"{prefix}/task.toml", f"name = '{task_name}'")
        archive.writestr(f"{prefix}/tests/test_sample.py", "def test_sample():\n    assert True\n")
        if include_qa_report:
            archive.writestr(f"{prefix}/qa_report.md", "# QA report\n")


def test_detect_task_root_finds_real_task_root_inside_extracted_content(tmp_path: Path):
    extracted = tmp_path / "bundle"
    task_root = extracted / "uploaded" / "task-a"
    (task_root / "tests").mkdir(parents=True)
    (task_root / "instruction.md").write_text("instruction")
    (task_root / "task.toml").write_text("name='task-a'")

    detected = detect_task_root(extracted)

    assert detected == task_root


def test_detect_task_root_returns_none_when_signature_is_missing(tmp_path: Path):
    extracted = tmp_path / "bundle"
    extracted.mkdir()

    assert detect_task_root(extracted) is None


def test_detect_task_root_raises_when_multiple_candidates_exist(tmp_path: Path):
    extracted = tmp_path / "bundle"
    for task_name in ("task-a", "task-b"):
        task_root = extracted / "uploaded" / task_name
        (task_root / "tests").mkdir(parents=True)
        (task_root / "instruction.md").write_text("instruction")
        (task_root / "task.toml").write_text(f"name='{task_name}'")

    with pytest.raises(ValueError, match="multiple task roots detected"):
        detect_task_root(extracted)


@pytest.fixture
def configured_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    settings = Settings(app_data_root=tmp_path / "app_data")

    import app.main as main_module

    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(db_module, "get_settings", lambda: settings)

    with TestClient(main_module.app) as client:
        yield client, settings


def test_import_api_persists_ready_task_with_detected_root(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    zip_path = tmp_path / "task-a.zip"
    _write_task_zip(zip_path, include_qa_report=True)

    with zip_path.open("rb") as file_handle:
        response = client.post(
            "/api/import-zips",
            files={"files": ("task-a.zip", file_handle, "application/zip")},
        )

    assert response.status_code == 200
    payload = response.json()
    item = payload["items"][0]
    assert item["taskImport"]["zipName"] == "task-a.zip"
    assert item["taskImport"]["taskRootPath"].endswith("uploaded/task-a")
    assert item["auditTask"]["taskName"] == "task-a"
    assert item["auditTask"]["qaReportPresent"] is True
    assert item["auditTask"]["readinessState"] == "待预加载"
    assert item["auditTask"]["executionState"] == "未开始"

    with sqlite3.connect(settings.database_path) as connection:
        stored_import = connection.execute(
            "SELECT zip_name, task_root_path FROM task_imports"
        ).fetchone()
        stored_task = connection.execute(
            "SELECT task_name, qa_report_present, readiness_state FROM audit_tasks"
        ).fetchone()

    assert stored_import == ("task-a.zip", item["taskImport"]["taskRootPath"])
    assert stored_task == ("task-a", 1, "待预加载")


def test_import_api_marks_missing_qa_report_as_missing(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    zip_path = tmp_path / "task-b.zip"
    _write_task_zip(zip_path, task_name="task-b", include_qa_report=False)

    with zip_path.open("rb") as file_handle:
        response = client.post(
            "/api/import-zips",
            files={"files": ("task-b.zip", file_handle, "application/zip")},
        )

    assert response.status_code == 200
    payload = response.json()
    item = payload["items"][0]
    assert item["auditTask"]["taskName"] == "task-b"
    assert item["auditTask"]["qaReportPresent"] is False
    assert item["auditTask"]["readinessState"] == "缺 qa_report"

    with sqlite3.connect(settings.database_path) as connection:
        stored_task = connection.execute(
            "SELECT task_name, qa_report_present, readiness_state FROM audit_tasks"
        ).fetchone()

    assert stored_task == ("task-b", 0, "缺 qa_report")


def test_import_api_rejects_invalid_zip_with_controlled_client_error(
    configured_client,
):
    client, settings = configured_client

    response = client.post(
        "/api/import-zips",
        files={"files": ("broken.zip", io.BytesIO(b"not a zip archive"), "application/zip")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "invalid zip archive"}
    assert not (settings.app_data_root / "imports").exists()
    assert not (settings.app_data_root / "tasks").exists()

    with sqlite3.connect(settings.database_path) as connection:
        import_count = connection.execute("SELECT COUNT(*) FROM task_imports").fetchone()[0]
        task_count = connection.execute("SELECT COUNT(*) FROM audit_tasks").fetchone()[0]

    assert import_count == 0
    assert task_count == 0


def test_import_api_rolls_back_batch_and_cleans_artifacts_when_any_file_fails(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    valid_zip_path = tmp_path / "task-c.zip"
    _write_task_zip(valid_zip_path, task_name="task-c", include_qa_report=True)

    with valid_zip_path.open("rb") as valid_file_handle:
        response = client.post(
            "/api/import-zips",
            files=[
                ("files", ("task-c.zip", valid_file_handle, "application/zip")),
                ("files", ("broken.zip", io.BytesIO(b"not a zip archive"), "application/zip")),
            ],
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "invalid zip archive"}
    assert not (settings.app_data_root / "imports").exists()
    assert not (settings.app_data_root / "tasks").exists()

    with sqlite3.connect(settings.database_path) as connection:
        import_count = connection.execute("SELECT COUNT(*) FROM task_imports").fetchone()[0]
        task_count = connection.execute("SELECT COUNT(*) FROM audit_tasks").fetchone()[0]

    assert import_count == 0
    assert task_count == 0
