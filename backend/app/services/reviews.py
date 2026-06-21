from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditRun, ReviewDecision


ALLOWED_REVIEW_DECISIONS = ("人工确认通过", "人工确认退回")


class ReviewRunNotFoundError(LookupError):
    pass


def normalize_review_decision(decision: str) -> str:
    normalized = decision.strip()
    if normalized not in ALLOWED_REVIEW_DECISIONS:
        allowed = ", ".join(ALLOWED_REVIEW_DECISIONS)
        raise ValueError(f"decision must be one of: {allowed}")
    return normalized


def create_review_decision(
    session: Session,
    *,
    run_id: int,
    decision: str,
    rationale: str | None,
) -> ReviewDecision:
    normalized_decision = normalize_review_decision(decision)
    audit_run = session.get(AuditRun, run_id)
    if audit_run is None:
        raise ReviewRunNotFoundError(f"audit run {run_id} not found")

    review = ReviewDecision(
        audit_run_id=audit_run.id,
        decision=normalized_decision,
        rationale=rationale,
    )
    session.add(review)
    session.commit()
    session.refresh(review)
    return review
