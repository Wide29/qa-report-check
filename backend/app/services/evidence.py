from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AuditTrajectory:
    file_name: str
    content: str


@dataclass(frozen=True)
class AuditEvidence:
    task_name: str
    task_root: Path
    qa_report: str
    refine_tests: list[str]
    trajectories: list[AuditTrajectory]


def collect_audit_evidence(*, task_name: str, task_root: Path) -> AuditEvidence:
    qa_report_text = (task_root / "qa_report.md").read_text(encoding="utf-8")
    refine_test_text = (task_root / "refine_test.md").read_text(encoding="utf-8")
    trajectories = [
        AuditTrajectory(file_name=path.name, content=path.read_text(encoding="utf-8"))
        for path in sorted((task_root / "refine_traj").glob("*.jsonl"), key=lambda path: path.name)
        if path.is_file()
    ]

    return AuditEvidence(
        task_name=task_name,
        task_root=task_root,
        qa_report=qa_report_text,
        refine_tests=refine_test_text.splitlines(),
        trajectories=trajectories,
    )
