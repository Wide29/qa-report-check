from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TaskImport(Base):
    __tablename__ = "task_imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    zip_name: Mapped[str] = mapped_column(String(255))
    zip_path: Mapped[str] = mapped_column(Text)
    extraction_path: Mapped[str] = mapped_column(Text)
    task_root_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class AuditTask(Base):
    __tablename__ = "audit_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_import_id: Mapped[int] = mapped_column(ForeignKey("task_imports.id"))
    task_name: Mapped[str] = mapped_column(String(255))
    qa_report_present: Mapped[bool] = mapped_column(Boolean, default=False)
    readiness_state: Mapped[str] = mapped_column(String(64), default="待检查")
    execution_state: Mapped[str] = mapped_column(String(64), default="未开始")


class AuditRun(Base):
    __tablename__ = "audit_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    audit_task_id: Mapped[int] = mapped_column(ForeignKey("audit_tasks.id"))
    status: Mapped[str] = mapped_column(String(64), default="queued")
    provider: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    model: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verdict: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_response_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_manifest_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class ReviewDecision(Base):
    __tablename__ = "review_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    audit_run_id: Mapped[int] = mapped_column(ForeignKey("audit_runs.id"))
    decision: Mapped[str] = mapped_column(String(32))
    rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
