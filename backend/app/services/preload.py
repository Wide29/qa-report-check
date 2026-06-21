from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import Settings
from app.schemas import PreloadStatusReason


@dataclass(frozen=True)
class IndexEntryMatch:
    source_path: Path
    entry: dict[str, Any]


@dataclass(frozen=True)
class PreloadStatus:
    task_name: str
    task_root_path: str
    ready: bool
    reason: PreloadStatusReason
    refine_traj_present: bool
    refine_test_present: bool
    archive_matches: list[str]
    index_matches: list[str]
    has_source_conflict: bool
    matched_archive_path: str | None = None
    matched_index_path: str | None = None


class InvalidTaskRootPathError(ValueError):
    def __init__(self, *, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class InvalidTaskNameError(ValueError):
    def __init__(self, detail: str = "task name must not be empty") -> None:
        super().__init__(detail)
        self.status_code = 400
        self.detail = detail


def check_preload_readiness(task_root: Path) -> tuple[bool, PreloadStatusReason]:
    has_traj = _has_refine_traj(task_root)
    has_refine_test = _has_refine_test(task_root)
    return _readiness_from_flags(has_traj, has_refine_test)


def validate_task_root(task_root: Path) -> Path:
    if not task_root.exists():
        raise InvalidTaskRootPathError(
            status_code=404,
            detail="task root path does not exist",
        )
    if not task_root.is_dir():
        raise InvalidTaskRootPathError(
            status_code=400,
            detail="task root path must be a directory",
        )
    return task_root


def parse_task_root_path(task_root_path: str) -> Path:
    if not task_root_path.strip():
        raise InvalidTaskRootPathError(
            status_code=400,
            detail="task root path must not be empty",
        )
    return Path(task_root_path)


def parse_task_name(task_name: str) -> str:
    normalized_task_name = task_name.strip()
    if not normalized_task_name:
        raise InvalidTaskNameError()
    return normalized_task_name


def _readiness_from_flags(
    has_traj: bool,
    has_refine_test: bool,
) -> tuple[bool, PreloadStatusReason]:
    if has_traj and has_refine_test:
        return True, PreloadStatusReason.READY
    if has_traj and not has_refine_test:
        return False, PreloadStatusReason.MISSING_REFINE_TEST
    return False, PreloadStatusReason.MISSING_REFINE_ASSETS


def find_matching_archives(task_name: str, roots: list[Path]) -> list[Path]:
    normalized_task_name = _normalize_task_name(task_name)
    if not normalized_task_name:
        return []

    matches: set[Path] = set()
    for root in _iter_unique_existing_roots(roots):
        if not root.exists():
            continue
        for candidate in root.rglob("*.zip"):
            if _path_matches_task_name(candidate.relative_to(root), normalized_task_name):
                matches.add(candidate.resolve())
    return sorted(matches, key=str)


def find_matching_index_entries(
    task_name: str,
    roots: list[Path],
) -> list[IndexEntryMatch]:
    normalized_task_name = _normalize_task_name(task_name)
    if not normalized_task_name:
        return []

    matches: list[IndexEntryMatch] = []
    for candidate in _iter_unique_index_json_paths(roots):
        matches.extend(_find_matching_entries_in_file(candidate, normalized_task_name))
    return sorted(
        matches,
        key=lambda match: (
            str(match.source_path),
            json.dumps(match.entry, sort_keys=True, ensure_ascii=False),
        ),
    )


def build_refine_test(index_json_path: Path, task_name: str, output_path: Path) -> None:
    matches = _find_matching_entries_in_file(index_json_path, task_name)
    if not matches:
        raise ValueError("matching index entry not found")
    if len(matches) > 1:
        raise ValueError("multiple matching index entries found")

    always_failing_tests = _validated_always_failing_tests(matches[0].entry)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    contents = "\n".join(always_failing_tests)
    if contents:
        contents = f"{contents}\n"
    output_path.write_text(contents, encoding="utf-8")


def inspect_preload_status(
    *,
    settings: Settings,
    task_name: str,
    task_root: Path,
) -> PreloadStatus:
    task_name = parse_task_name(task_name)
    task_root = validate_task_root(task_root)
    has_traj = _has_refine_traj(task_root)
    has_refine_test = _has_refine_test(task_root)
    readiness_ready, readiness_reason = _readiness_from_flags(has_traj, has_refine_test)
    archive_matches = find_matching_archives(task_name, settings.trajectory_roots)
    index_entry_matches = find_matching_index_entries(task_name, settings.failing_index_roots)
    usable_index_entry_matches = [
        match for match in index_entry_matches if _has_usable_always_failing_tests(match.entry)
    ]
    index_source_matches = _unique_index_source_paths(index_entry_matches)
    has_index_conflict = _has_index_entry_conflict(index_entry_matches)

    has_source_conflict = len(archive_matches) > 1 or has_index_conflict
    ready = readiness_ready and not has_source_conflict
    reason = PreloadStatusReason.SOURCE_CONFLICT if has_source_conflict else readiness_reason

    return PreloadStatus(
        task_name=task_name,
        task_root_path=str(task_root),
        ready=ready,
        reason=reason,
        refine_traj_present=has_traj,
        refine_test_present=has_refine_test,
        archive_matches=[str(path) for path in archive_matches],
        index_matches=[str(path) for path in index_source_matches],
        has_source_conflict=has_source_conflict,
        matched_archive_path=str(archive_matches[0]) if len(archive_matches) == 1 else None,
        matched_index_path=(
            str(usable_index_entry_matches[0].source_path)
            if len(index_entry_matches) == 1 and len(usable_index_entry_matches) == 1
            else None
        ),
    )


def _has_refine_traj(task_root: Path) -> bool:
    traj_dir = task_root / "refine_traj"
    return traj_dir.is_dir() and any(path.is_file() for path in traj_dir.glob("*.jsonl"))


def _has_refine_test(task_root: Path) -> bool:
    return (task_root / "refine_test.md").is_file()


def _path_matches_task_name(path: Path, task_name: str) -> bool:
    normalized_task_name = _normalize_task_name(task_name)
    if not normalized_task_name:
        return False

    return bool(_task_name_search_pattern(normalized_task_name).search(path.as_posix().casefold()))


def _find_matching_entries_in_file(
    source_path: Path,
    task_name: str,
) -> list[IndexEntryMatch]:
    try:
        payload = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return []

    matches: list[IndexEntryMatch] = []
    for entry in _iter_index_entries(payload):
        if _entry_matches_task_name(entry, task_name):
            matches.append(IndexEntryMatch(source_path=source_path, entry=entry))
    return matches


def _iter_unique_index_json_paths(roots: list[Path]) -> list[Path]:
    candidates: set[Path] = set()
    for root in _iter_unique_existing_roots(roots):
        for candidate in root.rglob("*.json"):
            candidates.add(candidate.resolve())
    return sorted(candidates, key=str)


def _unique_index_source_paths(matches: list[IndexEntryMatch]) -> list[Path]:
    return sorted({match.source_path for match in matches}, key=str)


def _has_index_entry_conflict(matches: list[IndexEntryMatch]) -> bool:
    return len(matches) > 1


def _validated_always_failing_tests(entry: dict[str, Any]) -> list[str]:
    always_failing_tests = entry.get("always_failing_tests")
    if not isinstance(always_failing_tests, list) or any(
        not isinstance(item, str) for item in always_failing_tests
    ):
        raise ValueError("always_failing_tests must be a list of strings")
    return always_failing_tests


def _has_usable_always_failing_tests(entry: dict[str, Any]) -> bool:
    try:
        _validated_always_failing_tests(entry)
    except ValueError:
        return False
    return True


def _iter_index_entries(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [entry for entry in payload if isinstance(entry, dict)]

    if isinstance(payload, dict):
        for key in ("items", "tasks", "entries"):
            value = payload.get(key)
            if isinstance(value, list):
                return [entry for entry in value if isinstance(entry, dict)]

        if any(key in payload for key in ("task_id", "task_name", "always_failing_tests")):
            return [payload]

    return []


def _entry_matches_task_name(entry: dict[str, Any], task_name: str) -> bool:
    normalized_task_name = _normalize_task_name(task_name)
    for key in ("task_id", "task_name", "id"):
        candidate = entry.get(key)
        if candidate is not None and str(candidate).strip().casefold() == normalized_task_name:
            return True
    return False


def _normalize_task_name(task_name: str) -> str:
    return task_name.strip().casefold()


def _iter_unique_existing_roots(roots: list[Path]) -> list[Path]:
    normalized_roots: set[Path] = set()
    for root in roots:
        if root.exists():
            normalized_roots.add(root.resolve())
    return sorted(normalized_roots, key=str)


def _task_name_search_pattern(normalized_task_name: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<![a-z0-9]){re.escape(normalized_task_name)}(?![a-z0-9])"
    )
