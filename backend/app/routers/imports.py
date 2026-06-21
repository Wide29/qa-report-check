from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_db
from app.schemas import AuditTaskSchema, ImportBatchSchema, ImportedTaskSchema, TaskImportSchema
from app.services.imports import cleanup_import_artifacts, import_task_archive


router = APIRouter()


@router.post("/api/import-zips", response_model=ImportBatchSchema)
def import_zips(
    request: Request,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
) -> ImportBatchSchema:
    items: list[ImportedTaskSchema] = []
    stored_imports: list[tuple[str, str]] = []
    settings = request.app.state.settings

    try:
        for uploaded_file in files:
            task_import, audit_task = import_task_archive(
                db,
                settings=settings,
                filename=uploaded_file.filename or "upload.zip",
                fileobj=uploaded_file.file,
            )
            items.append(
                ImportedTaskSchema(
                    task_import=TaskImportSchema.model_validate(task_import),
                    audit_task=AuditTaskSchema.model_validate(audit_task),
                )
            )
            stored_imports.append((task_import.zip_path, task_import.extraction_path))
        db.commit()
    except ValueError as exc:
        db.rollback()
        _cleanup_stored_imports(settings=settings, stored_imports=stored_imports)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        db.rollback()
        _cleanup_stored_imports(settings=settings, stored_imports=stored_imports)
        raise
    finally:
        for uploaded_file in files:
            uploaded_file.file.close()

    return ImportBatchSchema(items=items)


def _cleanup_stored_imports(
    *,
    settings: Settings,
    stored_imports: list[tuple[str, str]],
) -> None:
    app_data_root = settings.app_data_root
    for zip_path, extraction_path in stored_imports:
        cleanup_import_artifacts(
            app_data_root,
            zip_path=zip_path,
            extraction_path=extraction_path,
        )
