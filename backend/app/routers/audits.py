from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.logging_utils import get_logger
from app.models import AuditRun, AuditTask, ReviewDecision, TaskImport
from app.schemas import (
    AuditStartBatchSchema,
    AuditStartItemSchema,
    AuditStartRequestSchema,
    AuditTaskListItemSchema,
    AuditTaskListSchema,
    ProviderConfigSchema,
    ProviderConfigStateSchema,
)
from app.services.preload import (
    InvalidTaskNameError,
    InvalidTaskRootPathError,
    inspect_preload_status,
    parse_task_name,
    parse_task_root_path,
)
from app.services.runner import run_audit


router = APIRouter(prefix="/api/audits", tags=["audits"])

COMPLETED_EXECUTION_STATE = "待人工复核"
FAILED_EXECUTION_STATE = "失败"
PROVIDER_NAMES = ("cli", "openai", "claude", "deepseek")
LOGGER = get_logger()


@router.get("/tasks", response_model=AuditTaskListSchema, response_model_exclude_none=True)
def list_audit_tasks(db: Session = Depends(get_db)) -> AuditTaskListSchema:
    items: list[AuditTaskListItemSchema] = []
    for audit_task in db.query(AuditTask).order_by(AuditTask.id).all():
        task_import = db.get(TaskImport, audit_task.task_import_id)
        latest_run = (
            db.query(AuditRun)
            .filter(AuditRun.audit_task_id == audit_task.id)
            .order_by(AuditRun.id.desc())
            .first()
        )
        latest_review = None
        if latest_run is not None:
            latest_review = (
                db.query(ReviewDecision)
                .filter(ReviewDecision.audit_run_id == latest_run.id)
                .order_by(ReviewDecision.id.desc())
                .first()
            )

        items.append(
            AuditTaskListItemSchema(
                task_id=audit_task.id,
                task_name=audit_task.task_name,
                readiness_state=audit_task.readiness_state,
                execution_state=audit_task.execution_state,
                qa_report_state="已提供" if audit_task.qa_report_present else "缺失",
                task_root_path=task_import.task_root_path if task_import is not None else None,
                latest_run_id=latest_run.id if latest_run is not None else None,
                latest_provider=latest_run.provider if latest_run is not None else None,
                latest_model=latest_run.model if latest_run is not None else None,
                latest_verdict=latest_run.verdict if latest_run is not None else None,
                latest_score=latest_run.score if latest_run is not None else None,
                latest_summary=latest_run.summary if latest_run is not None else None,
                latest_log=_read_latest_log_text(latest_run),
                latest_review_decision=latest_review.decision if latest_review is not None else None,
                latest_review_rationale=latest_review.rationale if latest_review is not None else None,
            )
        )

    return AuditTaskListSchema(items=items)


@router.get("/queue-config")
def get_queue_config(request: Request) -> dict[str, int]:
    return request.app.state.queue_manager.describe()


@router.get("/provider-config", response_model=ProviderConfigSchema, response_model_exclude_none=True)
def get_provider_config(request: Request) -> ProviderConfigSchema:
    settings = request.app.state.settings
    providers = {
        "cli": ProviderConfigStateSchema(**settings.provider_config_status("cli")),
        "openai": ProviderConfigStateSchema(
            **settings.provider_config_status("openai"),
            model=settings.openai_model or None,
            base_url=settings.openai_base_url or None,
        ),
        "claude": ProviderConfigStateSchema(
            **settings.provider_config_status("claude"),
            model=settings.anthropic_model or None,
            base_url=settings.anthropic_base_url or None,
        ),
        "deepseek": ProviderConfigStateSchema(
            **settings.provider_config_status("deepseek"),
            model=settings.deepseek_model or None,
            base_url=settings.deepseek_base_url or None,
        ),
    }
    return ProviderConfigSchema(
        current_provider=settings.runner_provider,
        providers={provider_name: providers[provider_name] for provider_name in PROVIDER_NAMES},
    )


@router.post("/start", response_model=AuditStartBatchSchema)
def start_audits(
    payload: AuditStartRequestSchema,
    request: Request,
    db: Session = Depends(get_db),
) -> AuditStartBatchSchema:
    items: list[AuditStartItemSchema] = []
    settings = request.app.state.settings
    effective_settings = (
        settings.model_copy(update={"runner_provider": payload.provider})
        if payload.provider is not None
        else settings
    )
    LOGGER.info(
        "开始批量审查：任务数=%s，执行 Provider=%s",
        len(payload.task_ids),
        effective_settings.runner_provider,
    )

    for task_id in payload.task_ids:
        try:
            audit_task = db.get(AuditTask, task_id)
            if audit_task is None:
                LOGGER.warning("任务不存在，跳过执行：task_id=%s", task_id)
                items.append(
                    AuditStartItemSchema(
                        task_id=task_id,
                        run_id=None,
                        status="task_not_found",
                        execution_state="不存在",
                    )
                )
                continue

            task_import = db.get(TaskImport, audit_task.task_import_id)
            task_root_path = task_import.task_root_path if task_import is not None else ""

            try:
                preload_status = inspect_preload_status(
                    settings=settings,
                    task_name=parse_task_name(audit_task.task_name),
                    task_root=parse_task_root_path(task_root_path),
                )
            except (InvalidTaskNameError, InvalidTaskRootPathError):
                audit_task.execution_state = FAILED_EXECUTION_STATE
                items.append(
                    AuditStartItemSchema(
                        task_id=audit_task.id,
                        run_id=None,
                        status="preload_check_failed",
                        execution_state=audit_task.execution_state,
                    )
                )
                db.commit()
                LOGGER.warning("预检查失败，跳过执行：任务=%s", audit_task.task_name)
                continue

            audit_task.readiness_state = preload_status.reason.value

            if not preload_status.ready:
                items.append(
                    AuditStartItemSchema(
                        task_id=audit_task.id,
                        run_id=None,
                        status=f"skipped_{preload_status.reason.value}",
                        execution_state=audit_task.execution_state,
                    )
                )
                db.commit()
                LOGGER.info(
                    "任务未通过预加载检查，跳过执行：任务=%s，原因=%s",
                    audit_task.task_name,
                    preload_status.reason.value,
                )
                continue

            if not audit_task.qa_report_present:
                items.append(
                    AuditStartItemSchema(
                        task_id=audit_task.id,
                        run_id=None,
                        status="skipped_missing_qa_report",
                        execution_state=audit_task.execution_state,
                    )
                )
                db.commit()
                LOGGER.info("任务缺少 qa_report，跳过执行：任务=%s", audit_task.task_name)
                continue

            audit_run = AuditRun(
                audit_task_id=audit_task.id,
                status="running",
                started_at=datetime.utcnow(),
            )
            db.add(audit_run)
            db.flush()
            LOGGER.info(
                "任务通过检查，开始执行：任务=%s，run_id=%s",
                audit_task.task_name,
                audit_run.id,
            )

            request.app.state.queue_manager.submitted_count += 1
            result = run_audit(
                task_root=parse_task_root_path(task_root_path),
                settings=effective_settings,
                artifact_key=str(audit_run.id),
            )
            audit_run.status = result["status"]
            audit_run.provider = result["provider"]
            audit_run.model = result["persisted_model"]
            audit_run.verdict = result["verdict"]
            audit_run.score = result["score"]
            audit_run.summary = result["summary"]
            audit_run.raw_response_path = result["raw_response_path"]
            audit_run.evidence_manifest_path = result["evidence_manifest_path"]
            audit_run.completed_at = datetime.utcnow()
            audit_task.execution_state = (
                COMPLETED_EXECUTION_STATE
                if result["status"] == "completed"
                else FAILED_EXECUTION_STATE
            )

            items.append(
                AuditStartItemSchema(
                    task_id=audit_task.id,
                    run_id=audit_run.id,
                    status=audit_run.status,
                    execution_state=audit_task.execution_state,
                )
            )
            db.commit()
            LOGGER.info(
                "任务执行结束：任务=%s，run_id=%s，状态=%s",
                audit_task.task_name,
                audit_run.id,
                audit_run.status,
            )
        except Exception:
            db.rollback()
            raise
    return AuditStartBatchSchema(items=items)


def _read_latest_log_text(audit_run: AuditRun | None) -> str | None:
    if audit_run is None or not audit_run.evidence_manifest_path:
        return None

    try:
        manifest_payload = json.loads(
            Path(audit_run.evidence_manifest_path).read_text(encoding="utf-8")
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None

    if not isinstance(manifest_payload, dict):
        return None

    log_path = manifest_payload.get("log_path")
    if not isinstance(log_path, str) or not log_path.strip():
        return None

    try:
        return Path(log_path).read_text(encoding="utf-8").rstrip("\n")
    except OSError:
        return None
