import csv
import io
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app.config import Settings
from app.db import get_session_factory
from app.models import AuditRun, AuditTask, TaskImport
from app.services.reviews import normalize_review_decision


@pytest.fixture
def configured_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    settings = Settings(app_data_root=tmp_path / "app_data")

    import app.main as main_module

    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(db_module, "get_settings", lambda: settings)

    with TestClient(main_module.app) as client:
        yield client, settings


def _seed_run(settings: Settings) -> int:
    session = get_session_factory(settings)()
    try:
        task_import = TaskImport(
            zip_name="task-a.zip",
            zip_path="/tmp/task-a.zip",
            extraction_path="/tmp/task-a",
            task_root_path="/tmp/task-a/workspace",
        )
        session.add(task_import)
        session.flush()

        audit_task = AuditTask(
            task_import_id=task_import.id,
            task_name="task-a",
            qa_report_present=True,
            readiness_state="待复核",
            execution_state="已完成",
        )
        session.add(audit_task)
        session.flush()

        audit_run = AuditRun(audit_task_id=audit_task.id, status="completed")
        session.add(audit_run)
        session.commit()
        return audit_run.id
    finally:
        session.close()


def test_normalize_review_decision_accepts_only_expected_values():
    assert normalize_review_decision("人工确认通过") == "人工确认通过"
    assert normalize_review_decision("人工确认退回") == "人工确认退回"

    with pytest.raises(ValueError, match="decision must be one of"):
        normalize_review_decision("approve")


def test_post_review_persists_decision_and_returns_schema(configured_client):
    client, settings = configured_client
    run_id = _seed_run(settings)

    response = client.post(
        f"/api/runs/{run_id}/review",
        json={"decision": "人工确认通过", "rationale": "抽检通过"},
    )

    assert response.status_code == 200
    assert response.json()["auditRunId"] == run_id
    assert response.json()["decision"] == "人工确认通过"
    assert response.json()["rationale"] == "抽检通过"
    assert response.json()["createdAt"]

    with sqlite3.connect(settings.database_path) as connection:
        stored = connection.execute(
            """
            SELECT audit_run_id, decision, rationale
            FROM review_decisions
            """
        ).fetchone()

    assert stored == (run_id, "人工确认通过", "抽检通过")


def test_post_review_returns_400_for_invalid_decision(configured_client):
    client, settings = configured_client
    run_id = _seed_run(settings)

    response = client.post(
        f"/api/runs/{run_id}/review",
        json={"decision": "approve", "rationale": "bad"},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "decision must be one of: 人工确认通过, 人工确认退回"
    }


def test_post_review_returns_404_for_unknown_run(configured_client):
    client, _settings = configured_client

    response = client.post(
        "/api/runs/999/review",
        json={"decision": "人工确认通过", "rationale": "missing"},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "audit run 999 not found"}


def test_export_tasks_csv_includes_basic_columns_and_latest_review_decision(
    configured_client,
):
    client, settings = configured_client
    run_id = _seed_run(settings)

    first_review = client.post(
        f"/api/runs/{run_id}/review",
        json={"decision": "人工确认通过", "rationale": "初审"},
    )
    assert first_review.status_code == 200

    second_review = client.post(
        f"/api/runs/{run_id}/review",
        json={"decision": "人工确认退回", "rationale": "复审退回"},
    )
    assert second_review.status_code == 200

    response = client.get("/api/exports/tasks.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")

    rows = list(csv.DictReader(io.StringIO(response.text)))

    assert rows == [
        {
            "task_name": "task-a",
            "readiness_state": "待复核",
            "execution_state": "已完成",
            "latest_review_decision": "人工确认退回",
        }
    ]


def test_list_audit_tasks_includes_latest_run_summary_log_and_review_rationale(
    configured_client,
):
    client, settings = configured_client
    session = get_session_factory(settings)()
    try:
        task_import = TaskImport(
            zip_name="task-real.zip",
            zip_path="/tmp/task-real.zip",
            extraction_path="/tmp/task-real",
            task_root_path="/tmp/task-real/workspace",
        )
        session.add(task_import)
        session.flush()

        audit_task = AuditTask(
            task_import_id=task_import.id,
            task_name="task-real",
            qa_report_present=True,
            readiness_state="ready",
            execution_state="待人工复核",
        )
        session.add(audit_task)
        session.flush()

        log_path = settings.state_dir / "audit-logs" / "task-real-1.log"
        raw_path = settings.state_dir / "audit-raw-responses" / "task-real-1.txt"
        manifest_path = settings.state_dir / "audit-evidence-manifests" / "task-real-1.json"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("第一行中文日志\n第二行中文日志\n", encoding="utf-8")
        raw_path.write_text('{"verdict":"FAIL"}\n', encoding="utf-8")
        manifest_path.write_text(
            json.dumps({"log_path": str(log_path)}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        audit_run = AuditRun(
            audit_task_id=audit_task.id,
            status="completed",
            provider="deepseek",
            model="deepseek-v4-flash",
            verdict="FAIL",
            summary="这是后端聚合出来的审查摘要。",
            raw_response_path=str(raw_path),
            evidence_manifest_path=str(manifest_path),
        )
        session.add(audit_run)
        session.flush()
        run_id = audit_run.id
        session.commit()
    finally:
        session.close()

    review_response = client.post(
        f"/api/runs/{run_id}/review",
        json={"decision": "人工确认退回", "rationale": "请补充调整依据"},
    )
    assert review_response.status_code == 200

    response = client.get("/api/audits/tasks")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 1
    assert payload["items"][0] == {
        "taskId": audit_task.id,
        "taskName": "task-real",
        "qaReportState": "已提供",
        "readinessState": "ready",
        "executionState": "待人工复核",
        "taskRootPath": "/tmp/task-real/workspace",
        "latestRunId": run_id,
        "latestProvider": "deepseek",
        "latestModel": "deepseek-v4-flash",
        "latestVerdict": "FAIL",
        "latestSummary": "这是后端聚合出来的审查摘要。",
        "latestLog": "第一行中文日志\n第二行中文日志",
        "latestReviewDecision": "人工确认退回",
        "latestReviewRationale": "请补充调整依据",
    }
