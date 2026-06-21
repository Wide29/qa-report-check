from __future__ import annotations

import shutil
from pathlib import Path
from typing import BinaryIO
from zipfile import BadZipFile, ZipFile

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AuditTask, TaskImport


TASK_SIGNATURE = {"instruction.md", "task.toml", "tests"}
MISSING_QA_REPORT_STATE = "缺 qa_report"
PENDING_PRELOAD_STATE = "待预加载"
INVALID_ZIP_ARCHIVE_ERROR = "invalid zip archive"


def detect_task_root(extracted_root: Path) -> Path | None:
    search_root = _resolve_search_root(extracted_root)
    candidates = [
        path
        for path in [search_root, *_walk_directories(search_root)]
        if _has_task_signature(path)
    ]

    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        return None
    raise ValueError("multiple task roots detected")


def import_task_archive(
    session: Session,
    *,
    settings: Settings,
    filename: str,
    fileobj: BinaryIO,
) -> tuple[TaskImport, AuditTask]:
    zip_name = _normalize_filename(filename)
    task_import = TaskImport(
        zip_name=zip_name,
        zip_path="",
        extraction_path="",
        task_root_path=None,
    )
    session.add(task_import)
    session.flush()

    zip_path = settings.app_data_root / "imports" / f"{task_import.id}-{zip_name}"
    extraction_path = settings.app_data_root / "tasks" / str(task_import.id) / "workspace"

    try:
        copy_zip_to_storage(fileobj, zip_path)
        extract_zip_to_workspace(zip_path, extraction_path)
        task_root = detect_task_root(extraction_path)
        if task_root is None:
            raise ValueError("no task root detected")

        qa_report_present = (task_root / "qa_report.md").is_file()
        task_import.zip_path = str(zip_path)
        task_import.extraction_path = str(extraction_path)
        task_import.task_root_path = str(task_root)

        audit_task = AuditTask(
            task_import_id=task_import.id,
            task_name=task_root.name,
            qa_report_present=qa_report_present,
            readiness_state=(
                PENDING_PRELOAD_STATE if qa_report_present else MISSING_QA_REPORT_STATE
            ),
            execution_state="未开始",
        )
        session.add(audit_task)
        session.flush()
        return task_import, audit_task
    except BadZipFile as exc:
        cleanup_import_artifacts(
            settings.app_data_root,
            zip_path=zip_path,
            extraction_path=extraction_path,
        )
        raise ValueError(INVALID_ZIP_ARCHIVE_ERROR) from exc
    except Exception:
        cleanup_import_artifacts(
            settings.app_data_root,
            zip_path=zip_path,
            extraction_path=extraction_path,
        )
        raise


def copy_zip_to_storage(fileobj: BinaryIO, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fileobj.seek(0)
    with destination.open("wb") as output_handle:
        shutil.copyfileobj(fileobj, output_handle)
    return destination


def extract_zip_to_workspace(zip_path: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    resolved_destination = destination.resolve()

    with ZipFile(zip_path) as archive:
        for member in archive.infolist():
            member_path = (destination / member.filename).resolve()
            if member_path != resolved_destination and resolved_destination not in member_path.parents:
                raise ValueError("zip contains unsafe paths")
        archive.extractall(destination)

    return destination


def cleanup_import_artifacts(
    app_data_root: Path,
    *,
    zip_path: Path | str | None,
    extraction_path: Path | str | None,
) -> None:
    normalized_zip_path = Path(zip_path) if zip_path else None
    normalized_extraction_path = Path(extraction_path) if extraction_path else None

    if normalized_extraction_path is not None:
        shutil.rmtree(normalized_extraction_path, ignore_errors=True)

    if normalized_zip_path is not None:
        try:
            normalized_zip_path.unlink()
        except FileNotFoundError:
            pass

    for candidate in (
        normalized_zip_path.parent if normalized_zip_path is not None else None,
        normalized_extraction_path if normalized_extraction_path is not None else None,
    ):
        if candidate is not None:
            _prune_empty_directories(candidate, stop_at=app_data_root)


def _resolve_search_root(extracted_root: Path) -> Path:
    children = sorted(extracted_root.iterdir(), key=lambda path: path.name)
    directories = [child for child in children if child.is_dir()]
    files = [child for child in children if child.is_file()]

    if len(directories) == 1 and not files:
        return directories[0]
    return extracted_root


def _walk_directories(search_root: Path) -> list[Path]:
    return sorted(
        (path for path in search_root.rglob("*") if path.is_dir()),
        key=lambda path: (len(path.relative_to(search_root).parts), str(path)),
    )


def _has_task_signature(path: Path) -> bool:
    return (
        (path / "instruction.md").is_file()
        and (path / "task.toml").is_file()
        and (path / "tests").is_dir()
    )


def _normalize_filename(filename: str) -> str:
    normalized = Path(filename or "upload.zip").name
    return normalized or "upload.zip"


def _prune_empty_directories(path: Path, *, stop_at: Path) -> None:
    current = path
    resolved_stop_at = stop_at.resolve()

    while True:
        try:
            resolved_current = current.resolve()
        except FileNotFoundError:
            resolved_current = current.parent.resolve()
            current = current.parent

        if resolved_current == resolved_stop_at:
            return

        try:
            current.rmdir()
        except FileNotFoundError:
            current = current.parent
        except OSError:
            return
        else:
            current = current.parent
