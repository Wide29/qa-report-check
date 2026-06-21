import csv
import io
import json
import sqlite3
import sys
from pathlib import Path
from typing import Optional
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app.config import Settings


def _write_sample_task_zip(zip_path: Path, *, task_name: str = "task-e2e") -> None:
    with ZipFile(zip_path, "w") as archive:
        prefix = f"uploaded/{task_name}"
        archive.writestr(f"{prefix}/instruction.md", "solve the task\n")
        archive.writestr(f"{prefix}/task.toml", f"name = '{task_name}'\n")
        archive.writestr(
            f"{prefix}/tests/test_sample.py",
            "def test_sample():\n    assert True\n",
        )
        archive.writestr(f"{prefix}/qa_report.md", "# qa report\n")
        archive.writestr(f"{prefix}/refine_traj/a.jsonl", '{"event":"seed"}\n')
        archive.writestr(f"{prefix}/refine_traj/b.jsonl", '{"event":"followup"}\n')
        archive.writestr(f"{prefix}/refine_test.md", "tests/test_sample.py::test_sample\n")


@pytest.fixture
def configured_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake_runner = Path(__file__).parent / "fixtures" / "fake_codewiz_cc.py"
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_command=[sys.executable, str(fake_runner)],
        total_timeout_seconds=5,
    )

    import app.main as main_module

    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(db_module, "get_settings", lambda: settings)

    with TestClient(main_module.app) as client:
        yield client, settings


def test_end_to_end_import_start_review_and_export(configured_client, tmp_path: Path):
    client, settings = configured_client
    provider_config_response = client.get("/api/audits/provider-config")

    assert provider_config_response.status_code == 200
    provider_config = provider_config_response.json()
    assert provider_config["currentProvider"] == "cli"
    assert provider_config["providers"]["cli"] == {"configured": True, "missing": []}
    assert "apiKey" not in provider_config_response.text

    zip_path = tmp_path / "task-e2e.zip"
    _write_sample_task_zip(zip_path)

    with zip_path.open("rb") as file_handle:
        import_response = client.post(
            "/api/import-zips",
            files={"files": ("task-e2e.zip", file_handle, "application/zip")},
        )

    assert import_response.status_code == 200
    task_id = import_response.json()["items"][0]["auditTask"]["id"]

    start_response = client.post("/api/audits/start", json={"taskIds": [task_id]})

    assert start_response.status_code == 200
    start_payload = start_response.json()
    assert len(start_payload["items"]) == 1
    run_result = start_payload["items"][0]
    assert run_result["taskId"] == task_id
    assert run_result["runId"] is not None
    assert run_result["status"] == "completed"
    assert run_result["executionState"] == "待人工复核"

    review_response = client.post(
        f"/api/runs/{run_result['runId']}/review",
        json={"decision": "人工确认退回", "rationale": "需要补充边界条件说明"},
    )

    assert review_response.status_code == 200
    assert review_response.json()["decision"] == "人工确认退回"

    export_response = client.get("/api/exports/tasks.csv")

    assert export_response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(export_response.text)))
    assert rows == [
        {
            "task_name": "task-e2e",
            "readiness_state": "ready",
            "execution_state": "待人工复核",
            "latest_review_decision": "人工确认退回",
        }
    ]

    with sqlite3.connect(settings.database_path) as connection:
        stored_run = connection.execute(
            """
            SELECT
                status,
                provider,
                model,
                verdict,
                score,
                summary,
                raw_response_path,
                evidence_manifest_path
            FROM audit_runs
            WHERE id = ?
            """,
            (run_result["runId"],),
        ).fetchone()
        stored_task = connection.execute(
            "SELECT readiness_state, execution_state FROM audit_tasks WHERE id = ?",
            (task_id,),
        ).fetchone()

    assert stored_run is not None
    assert stored_run[0] == "completed"
    assert stored_run[1] == "cli"
    assert stored_run[2] == f"{sys.executable} {Path(__file__).parent / 'fixtures' / 'fake_codewiz_cc.py'}"
    assert stored_run[3] == "approve"
    assert stored_run[4] is None
    assert stored_run[5] == "completed: approve"
    assert stored_run[6] == str(
        settings.state_dir / "audit-raw-responses" / f"task-e2e-{run_result['runId']}.txt"
    )
    assert stored_run[7] == str(
        settings.state_dir
        / "audit-evidence-manifests"
        / f"task-e2e-{run_result['runId']}.json"
    )
    assert stored_task == ("ready", "待人工复核")


def test_repeated_start_creates_unique_artifacts_per_audit_run(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    zip_path = tmp_path / "task-repeat.zip"
    _write_sample_task_zip(zip_path, task_name="task-repeat")

    with zip_path.open("rb") as file_handle:
        import_response = client.post(
            "/api/import-zips",
            files={"files": ("task-repeat.zip", file_handle, "application/zip")},
        )

    assert import_response.status_code == 200
    task_id = import_response.json()["items"][0]["auditTask"]["id"]

    first_response = client.post("/api/audits/start", json={"taskIds": [task_id]})
    second_response = client.post("/api/audits/start", json={"taskIds": [task_id]})

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_run_id = first_response.json()["items"][0]["runId"]
    second_run_id = second_response.json()["items"][0]["runId"]
    assert first_run_id != second_run_id

    with sqlite3.connect(settings.database_path) as connection:
        stored_runs = connection.execute(
            """
            SELECT id, raw_response_path, evidence_manifest_path
            FROM audit_runs
            WHERE audit_task_id = ?
            ORDER BY id
            """,
            (task_id,),
        ).fetchall()

    assert len(stored_runs) == 2
    assert stored_runs[0][0] == first_run_id
    assert stored_runs[1][0] == second_run_id
    assert stored_runs[0][1] != stored_runs[1][1]
    assert stored_runs[0][2] != stored_runs[1][2]

    log_paths = sorted((settings.state_dir / "audit-logs").glob("task-repeat-*.log"))
    raw_paths = sorted(
        (settings.state_dir / "audit-raw-responses").glob("task-repeat-*.txt")
    )
    manifest_paths = sorted(
        (settings.state_dir / "audit-evidence-manifests").glob("task-repeat-*.json")
    )

    assert len(log_paths) == 2
    assert len(raw_paths) == 2
    assert len(manifest_paths) == 2


def test_start_uses_request_provider_override_for_this_run(
    configured_client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    client, settings = configured_client
    zip_path = tmp_path / "task-provider-override.zip"
    _write_sample_task_zip(zip_path, task_name="task-provider-override")

    with zip_path.open("rb") as file_handle:
        import_response = client.post(
            "/api/import-zips",
            files={"files": ("task-provider-override.zip", file_handle, "application/zip")},
        )

    assert import_response.status_code == 200
    task_id = import_response.json()["items"][0]["auditTask"]["id"]

    import app.routers.audits as audits_router

    captured = {}

    def fake_run_audit(
        *,
        task_root: Path,
        settings: Settings,
        task_name: Optional[str] = None,
        artifact_key: Optional[str] = None,
    ):
        captured["runner_provider"] = settings.runner_provider
        captured["artifact_key"] = artifact_key

        raw_response_path = (
            settings.state_dir
            / "audit-raw-responses"
            / f"task-provider-override-{artifact_key}.txt"
        )
        evidence_manifest_path = (
            settings.state_dir
            / "audit-evidence-manifests"
            / f"task-provider-override-{artifact_key}.json"
        )
        log_path = (
            settings.state_dir / "audit-logs" / f"task-provider-override-{artifact_key}.log"
        )
        raw_response_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_manifest_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        raw_response_path.write_text("approve", encoding="utf-8")
        evidence_manifest_path.write_text(
            json.dumps({"task_root": str(task_root), "log_path": str(log_path)}) + "\n",
            encoding="utf-8",
        )
        log_path.write_text("log", encoding="utf-8")

        return {
            "provider": settings.runner_provider,
            "model": "override-model",
            "persisted_model": "override-model",
            "status": "completed",
            "exit_code": 0,
            "log_path": str(log_path),
            "prompt": "prompt",
            "verdict": "approve",
            "score": 9.1,
            "summary": "completed: approve",
            "raw_response_path": str(raw_response_path),
            "evidence_manifest_path": str(evidence_manifest_path),
        }

    monkeypatch.setattr(audits_router, "run_audit", fake_run_audit)

    start_response = client.post(
        "/api/audits/start",
        json={"taskIds": [task_id], "provider": "deepseek"},
    )

    assert start_response.status_code == 200
    assert captured["runner_provider"] == "deepseek"
    assert settings.runner_provider == "cli"

    run_id = start_response.json()["items"][0]["runId"]
    with sqlite3.connect(settings.database_path) as connection:
        stored_run = connection.execute(
            "SELECT provider, model FROM audit_runs WHERE id = ?",
            (run_id,),
        ).fetchone()

    assert stored_run == ("deepseek", "override-model")


def test_start_commits_each_task_before_later_task_failure(
    configured_client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    client, settings = configured_client
    first_zip_path = tmp_path / "task-first.zip"
    second_zip_path = tmp_path / "task-second.zip"
    _write_sample_task_zip(first_zip_path, task_name="task-first")
    _write_sample_task_zip(second_zip_path, task_name="task-second")

    with first_zip_path.open("rb") as file_handle:
        first_import_response = client.post(
            "/api/import-zips",
            files={"files": ("task-first.zip", file_handle, "application/zip")},
        )
    with second_zip_path.open("rb") as file_handle:
        second_import_response = client.post(
            "/api/import-zips",
            files={"files": ("task-second.zip", file_handle, "application/zip")},
        )

    assert first_import_response.status_code == 200
    assert second_import_response.status_code == 200
    first_task_id = first_import_response.json()["items"][0]["auditTask"]["id"]
    second_task_id = second_import_response.json()["items"][0]["auditTask"]["id"]

    import app.routers.audits as audits_router

    invocation_count = {"value": 0}

    def fake_run_audit(
        *,
        task_root: Path,
        settings: Settings,
        task_name: Optional[str] = None,
        artifact_key: Optional[str] = None,
    ):
        invocation_count["value"] += 1
        if invocation_count["value"] == 2:
            raise RuntimeError("boom")

        assert artifact_key == "1"

        raw_response_path = (
            settings.state_dir / "audit-raw-responses" / f"task-first-{artifact_key}.txt"
        )
        evidence_manifest_path = (
            settings.state_dir
            / "audit-evidence-manifests"
            / f"task-first-{artifact_key}.json"
        )
        log_path = settings.state_dir / "audit-logs" / f"task-first-{artifact_key}.log"
        raw_response_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_manifest_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        raw_response_path.write_text("approve", encoding="utf-8")
        evidence_manifest_path.write_text(
            json.dumps({"task_root": str(task_root), "log_path": str(log_path)}) + "\n",
            encoding="utf-8",
        )
        log_path.write_text("log", encoding="utf-8")

        return {
            "provider": "cli",
            "model": None,
            "persisted_model": "fake runner",
            "status": "completed",
            "exit_code": 0,
            "log_path": str(log_path),
            "prompt": "prompt",
            "verdict": "approve",
            "score": None,
            "summary": "completed: approve",
            "raw_response_path": str(raw_response_path),
            "evidence_manifest_path": str(evidence_manifest_path),
        }

    monkeypatch.setattr(audits_router, "run_audit", fake_run_audit)

    with pytest.raises(RuntimeError, match="boom"):
        client.post("/api/audits/start", json={"taskIds": [first_task_id, second_task_id]})

    with sqlite3.connect(settings.database_path) as connection:
        stored_runs = connection.execute(
            """
            SELECT audit_task_id, status, raw_response_path, evidence_manifest_path
            FROM audit_runs
            ORDER BY id
            """
        ).fetchall()
        stored_tasks = connection.execute(
            """
            SELECT id, execution_state
            FROM audit_tasks
            WHERE id IN (?, ?)
            ORDER BY id
            """,
            (first_task_id, second_task_id),
        ).fetchall()

    assert stored_runs == [
        (
            first_task_id,
            "completed",
            str(settings.state_dir / "audit-raw-responses" / "task-first-1.txt"),
            str(settings.state_dir / "audit-evidence-manifests" / "task-first-1.json"),
        )
    ]
    assert Path(stored_runs[0][2]).is_file()
    assert Path(stored_runs[0][3]).is_file()
    assert stored_tasks == [
        (first_task_id, "待人工复核"),
        (second_task_id, "未开始"),
    ]
