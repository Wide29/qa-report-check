from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.config import RunnerProvider


def to_camel(value: str) -> str:
    parts = value.split("_")
    return parts[0] + "".join(part.capitalize() for part in parts[1:])


class ORMModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        alias_generator=to_camel,
        populate_by_name=True,
    )


class TaskImportSchema(ORMModel):
    id: int
    zip_name: str
    zip_path: str
    extraction_path: str
    task_root_path: Optional[str] = None


class AuditTaskSchema(ORMModel):
    id: int
    task_import_id: int
    task_name: str
    qa_report_present: bool
    readiness_state: str
    execution_state: str


class AuditRunSchema(ORMModel):
    id: int
    audit_task_id: int
    status: str
    provider: Optional[str] = None
    model: Optional[str] = None
    verdict: Optional[str] = None
    score: Optional[float] = None
    summary: Optional[str] = None
    raw_response_path: Optional[str] = None
    evidence_manifest_path: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class AuditStartRequestSchema(ORMModel):
    task_ids: list[int]
    provider: Optional[RunnerProvider] = None


class AuditStartItemSchema(ORMModel):
    task_id: int
    run_id: Optional[int] = None
    status: str
    execution_state: str


class AuditStartBatchSchema(ORMModel):
    items: list[AuditStartItemSchema]


class AuditTaskListItemSchema(ORMModel):
    task_id: int
    task_name: str
    readiness_state: str
    execution_state: str
    qa_report_state: str
    task_root_path: Optional[str] = None
    latest_run_id: Optional[int] = None
    latest_provider: Optional[str] = None
    latest_model: Optional[str] = None
    latest_verdict: Optional[str] = None
    latest_score: Optional[float] = None
    latest_summary: Optional[str] = None
    latest_log: Optional[str] = None
    latest_review_decision: Optional[str] = None
    latest_review_rationale: Optional[str] = None


class AuditTaskListSchema(ORMModel):
    items: list[AuditTaskListItemSchema]


class ProviderConfigStateSchema(ORMModel):
    configured: bool
    missing: list[str]
    model: Optional[str] = None
    base_url: Optional[str] = None


class ProviderConfigSchema(ORMModel):
    current_provider: str
    providers: dict[str, ProviderConfigStateSchema]


class ReviewDecisionSchema(ORMModel):
    id: int
    audit_run_id: int
    decision: str
    rationale: Optional[str] = None
    created_at: datetime


class ReviewDecisionCreateSchema(ORMModel):
    decision: str
    rationale: Optional[str] = None


class ImportedTaskSchema(ORMModel):
    task_import: TaskImportSchema
    audit_task: AuditTaskSchema


class ImportBatchSchema(ORMModel):
    items: list[ImportedTaskSchema]


class PreloadStatusReason(str, Enum):
    READY = "ready"
    MISSING_REFINE_ASSETS = "missing_refine_assets"
    MISSING_REFINE_TEST = "missing_refine_test"
    SOURCE_CONFLICT = "source_conflict"


class PreloadStatusSchema(ORMModel):
    task_name: str
    task_root_path: str
    ready: bool
    reason: PreloadStatusReason
    refine_traj_present: bool
    refine_test_present: bool
    archive_matches: list[str]
    index_matches: list[str]
    has_source_conflict: bool
    matched_archive_path: Optional[str] = None
    matched_index_path: Optional[str] = None
