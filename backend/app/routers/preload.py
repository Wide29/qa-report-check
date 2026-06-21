from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.schemas import PreloadStatusSchema
from app.services.preload import (
    InvalidTaskNameError,
    InvalidTaskRootPathError,
    inspect_preload_status,
    parse_task_name,
    parse_task_root_path,
)


router = APIRouter()

ERROR_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"detail": {"type": "string"}},
    "required": ["detail"],
}


@router.get(
    "/api/preload/status",
    response_model=PreloadStatusSchema,
    responses={
        400: {
            "description": "Bad preload request parameters",
            "content": {"application/json": {"schema": ERROR_RESPONSE_SCHEMA}},
        },
        404: {
            "description": "Task root path not found",
            "content": {"application/json": {"schema": ERROR_RESPONSE_SCHEMA}},
        },
    },
)
def preload_status(
    request: Request,
    task_name: str,
    task_root_path: str,
) -> PreloadStatusSchema:
    try:
        preload_details = inspect_preload_status(
            settings=request.app.state.settings,
            task_name=parse_task_name(task_name),
            task_root=parse_task_root_path(task_root_path),
        )
    except (InvalidTaskNameError, InvalidTaskRootPathError) as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return PreloadStatusSchema.model_validate(preload_details)
