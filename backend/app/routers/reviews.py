from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import ReviewDecisionCreateSchema, ReviewDecisionSchema
from app.services.reviews import (
    ReviewRunNotFoundError,
    create_review_decision,
)


router = APIRouter(prefix="/api/runs", tags=["reviews"])


@router.post("/{run_id}/review", response_model=ReviewDecisionSchema)
def review_run(
    run_id: int,
    payload: ReviewDecisionCreateSchema,
    db: Session = Depends(get_db),
) -> ReviewDecisionSchema:
    try:
        review = create_review_decision(
            db,
            run_id=run_id,
            decision=payload.decision,
            rationale=payload.rationale,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ReviewRunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return ReviewDecisionSchema.model_validate(review)
