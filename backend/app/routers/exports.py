from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db


router = APIRouter(prefix="/api/exports", tags=["exports"])


@router.get("/tasks.csv")
def export_tasks_csv(db: Session = Depends(get_db)) -> Response:
    rows = db.execute(
        text(
            """
            SELECT
                audit_tasks.task_name,
                audit_tasks.readiness_state,
                audit_tasks.execution_state,
                (
                    SELECT review_decisions.decision
                    FROM audit_runs
                    JOIN review_decisions
                        ON review_decisions.audit_run_id = audit_runs.id
                    WHERE audit_runs.audit_task_id = audit_tasks.id
                    ORDER BY review_decisions.id DESC
                    LIMIT 1
                ) AS latest_review_decision
            FROM audit_tasks
            ORDER BY audit_tasks.id
            """
        )
    ).mappings()

    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=[
            "task_name",
            "readiness_state",
            "execution_state",
            "latest_review_decision",
        ],
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                "task_name": row["task_name"],
                "readiness_state": row["readiness_state"],
                "execution_state": row["execution_state"],
                "latest_review_decision": row["latest_review_decision"] or "",
            }
        )

    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tasks.csv"'},
    )
