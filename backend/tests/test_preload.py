import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import db as db_module
from app.config import Settings
from app.schemas import PreloadStatusSchema
from app.services.preload import (
    build_refine_test,
    check_preload_readiness,
    find_matching_archives,
    find_matching_index_entries,
    inspect_preload_status,
)


def test_check_preload_readiness_requires_both_traj_and_refine_test(tmp_path: Path):
    task_root = tmp_path / "task"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "a.jsonl").write_text("{}")

    ready, reason = check_preload_readiness(task_root)

    assert ready is False
    assert reason == "missing_refine_test"


def test_check_preload_readiness_is_ready_when_both_assets_exist(tmp_path: Path):
    task_root = tmp_path / "task"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "a.jsonl").write_text("{}")
    (task_root / "refine_test.md").write_text("tests/test_outputs.py::test_a\n")

    ready, reason = check_preload_readiness(task_root)

    assert ready is True
    assert reason == "ready"


def test_build_refine_test_uses_always_failing_tests_only(tmp_path: Path):
    source = tmp_path / "index.json"
    payload = [
        {
            "task_id": "task-a",
            "always_failing_tests": [
                "tests/test_outputs.py::test_a",
                "tests/test_outputs.py::test_b",
            ],
            "failing_tests": ["tests/test_outputs.py::test_not_allowed"],
        }
    ]
    source.write_text(json.dumps(payload))

    output = tmp_path / "refine_test.md"
    build_refine_test(source, "task-a", output)

    assert output.read_text().splitlines() == [
        "tests/test_outputs.py::test_a",
        "tests/test_outputs.py::test_b",
    ]


def test_build_refine_test_allows_explicit_empty_always_failing_tests(tmp_path: Path):
    source = tmp_path / "index.json"
    source.write_text(json.dumps([{"task_id": "task-a", "always_failing_tests": []}]))

    output = tmp_path / "refine_test.md"
    build_refine_test(source, "task-a", output)

    assert output.read_text() == ""


def test_build_refine_test_rejects_when_matching_entry_is_missing(tmp_path: Path):
    source = tmp_path / "index.json"
    source.write_text(
        json.dumps([{"task_id": "task-b", "always_failing_tests": ["tests/test_b.py::test_one"]}])
    )

    with pytest.raises(ValueError, match="matching index entry not found"):
        build_refine_test(source, "task-a", tmp_path / "refine_test.md")


def test_build_refine_test_rejects_when_multiple_matching_entries_exist(tmp_path: Path):
    source = tmp_path / "index.json"
    source.write_text(
        json.dumps(
            [
                {"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]},
                {"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_two"]},
            ]
        )
    )

    with pytest.raises(ValueError, match="multiple matching index entries found"):
        build_refine_test(source, "task-a", tmp_path / "refine_test.md")


@pytest.mark.parametrize(
    "entry",
    [
        {"task_id": "task-a"},
        {"task_id": "task-a", "always_failing_tests": None},
        {"task_id": "task-a", "always_failing_tests": False},
        {"task_id": "task-a", "always_failing_tests": 0},
        {"task_id": "task-a", "always_failing_tests": ""},
    ],
)
def test_build_refine_test_rejects_non_list_always_failing_tests(
    tmp_path: Path,
    entry: dict[str, object],
):
    source = tmp_path / "index.json"
    source.write_text(json.dumps([entry]))

    with pytest.raises(ValueError, match="always_failing_tests must be a list of strings"):
        build_refine_test(source, "task-a", tmp_path / "refine_test.md")


def test_build_refine_test_rejects_non_string_always_failing_test_entries(tmp_path: Path):
    source = tmp_path / "index.json"
    source.write_text(
        json.dumps(
            [
                {
                    "task_id": "task-a",
                    "always_failing_tests": ["tests/test_a.py::test_one", 7],
                }
            ]
        )
    )

    with pytest.raises(ValueError, match="always_failing_tests must be a list of strings"):
        build_refine_test(source, "task-a", tmp_path / "refine_test.md")


def test_preload_status_schema_rejects_unknown_reason():
    with pytest.raises(ValidationError):
        PreloadStatusSchema.model_validate(
            {
                "task_name": "task-a",
                "task_root_path": "/tmp/task-a",
                "ready": False,
                "reason": "unknown_reason",
                "refine_traj_present": False,
                "refine_test_present": False,
                "archive_matches": [],
                "index_matches": [],
                "has_source_conflict": False,
                "matched_archive_path": None,
                "matched_index_path": None,
            }
        )


def test_find_matching_archives_flags_conflicts(tmp_path: Path):
    root = tmp_path / "exam_item"
    root.mkdir()
    (root / "task-a-1.zip").write_text("zip")
    (root / "nested").mkdir()
    (root / "nested" / "task-a-2.zip").write_text("zip")

    matches = find_matching_archives("task-a", [root])

    assert matches == sorted(matches)
    assert len(matches) == 2


def test_find_matching_archives_matches_token_bounded_name_anywhere_in_path(
    tmp_path: Path,
):
    root = tmp_path / "exam_item"
    root.mkdir()
    filename_match = root / "2026-task-a-results.zip"
    filename_match.write_text("zip")
    (root / "task-aa.zip").write_text("zip")
    parent_dir = root / "task-a-parent"
    parent_dir.mkdir()
    parent_dir_match = parent_dir / "archive.zip"
    parent_dir_match.write_text("zip")
    non_boundary_dir = root / "beforetask-a"
    non_boundary_dir.mkdir()
    (non_boundary_dir / "archive.zip").write_text("zip")

    matches = find_matching_archives("task-a", [root])

    assert matches == [filename_match, parent_dir_match]


def test_find_matching_archives_does_not_match_task_name_only_from_source_root_path(
    tmp_path: Path,
):
    root = tmp_path / "task-a-source-root"
    root.mkdir()
    (root / "archive.zip").write_text("zip")

    matches = find_matching_archives("task-a", [root])

    assert matches == []


def test_find_matching_archives_deduplicates_alias_roots_by_real_path(tmp_path: Path):
    source_parent = tmp_path / "sources"
    real_root = source_parent / "exam_item"
    real_root.mkdir(parents=True)
    (source_parent / "alias-holder").mkdir()
    alias_root = source_parent / "alias-holder" / ".." / "exam_item"
    archive = real_root / "task-a.zip"
    archive.write_text("zip")

    matches = find_matching_archives("task-a", [real_root, alias_root])

    assert matches == [archive]


def test_find_matching_index_entries_flags_conflicts(tmp_path: Path):
    root = tmp_path / "traj"
    root.mkdir()
    first = root / "index-a.json"
    second = root / "index-b.json"
    payload = [{"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]}]
    first.write_text(json.dumps(payload))
    second.write_text(json.dumps(payload))

    matches = find_matching_index_entries("task-a", [root])

    assert [match.source_path for match in matches] == [first, second]


def test_find_matching_index_entries_deduplicates_alias_roots_by_real_path(tmp_path: Path):
    source_parent = tmp_path / "sources"
    real_root = source_parent / "traj"
    real_root.mkdir(parents=True)
    (source_parent / "alias-holder").mkdir()
    alias_root = source_parent / "alias-holder" / ".." / "traj"
    index_path = real_root / "index.json"
    index_path.write_text(
        json.dumps(
            [{"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]}]
        )
    )

    matches = find_matching_index_entries("task-a", [real_root, alias_root])

    assert len(matches) == 1
    assert matches[0].source_path == index_path


def test_inspect_preload_status_refreshes_source_discovery_after_conflict_resolution(
    tmp_path: Path,
):
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")
    (task_root / "refine_test.md").write_text("tests/test_a.py::test_one\n")

    trajectory_root = tmp_path / "exam_item"
    trajectory_root.mkdir()
    first_archive = trajectory_root / "task-a-1.zip"
    second_archive = trajectory_root / "task-a-2.zip"
    first_archive.write_text("zip")
    second_archive.write_text("zip")

    index_root = tmp_path / "traj"
    index_root.mkdir()
    first_index = index_root / "index-a.json"
    second_index = index_root / "index-b.json"
    first_index.write_text(
        json.dumps(
            [{"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]}]
        )
    )
    second_index.write_text(
        json.dumps(
            [{"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_two"]}]
        )
    )

    settings = Settings(
        app_data_root=tmp_path / "app_data",
        trajectory_roots=[trajectory_root],
        failing_index_roots=[index_root],
    )

    first = inspect_preload_status(
        settings=settings,
        task_name="task-a",
        task_root=task_root,
    )
    second_archive.unlink()
    second_index.unlink()

    second = inspect_preload_status(
        settings=settings,
        task_name="task-a",
        task_root=task_root,
    )

    assert first.ready is False
    assert first.reason == "source_conflict"
    assert second.ready is True
    assert second.reason == "ready"
    assert second.archive_matches == [str(first_archive)]
    assert second.index_matches == [str(first_index)]


def test_inspect_preload_status_reports_duplicate_matches_in_one_json_as_conflict(
    tmp_path: Path,
):
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")
    (task_root / "refine_test.md").write_text("tests/test_a.py::test_one\n")

    trajectory_root = tmp_path / "exam_item"
    trajectory_root.mkdir()
    archive = trajectory_root / "task-a.zip"
    archive.write_text("zip")

    index_root = tmp_path / "traj"
    index_root.mkdir()
    index_path = index_root / "index.json"
    index_path.write_text(
        json.dumps(
            [
                {"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]},
                {"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_two"]},
            ]
        )
    )

    settings = Settings(
        app_data_root=tmp_path / "app_data",
        trajectory_roots=[trajectory_root],
        failing_index_roots=[index_root],
    )

    status = inspect_preload_status(
        settings=settings,
        task_name="task-a",
        task_root=task_root,
    )

    assert status.ready is False
    assert status.reason == "source_conflict"
    assert status.has_source_conflict is True
    assert status.matched_archive_path == str(archive)
    assert status.index_matches == [str(index_path)]
    assert status.matched_index_path is None


def test_inspect_preload_status_does_not_treat_invalid_unique_index_entry_as_usable(
    tmp_path: Path,
):
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")

    trajectory_root = tmp_path / "exam_item"
    trajectory_root.mkdir()
    archive = trajectory_root / "task-a.zip"
    archive.write_text("zip")

    index_root = tmp_path / "traj"
    index_root.mkdir()
    index_path = index_root / "index.json"
    index_path.write_text(
        json.dumps([{"task_id": "task-a", "always_failing_tests": "tests/test_a.py::test_one"}])
    )

    settings = Settings(
        app_data_root=tmp_path / "app_data",
        trajectory_roots=[trajectory_root],
        failing_index_roots=[index_root],
    )

    status = inspect_preload_status(
        settings=settings,
        task_name="task-a",
        task_root=task_root,
    )

    assert status.ready is False
    assert status.reason == "missing_refine_test"
    assert status.has_source_conflict is False
    assert status.archive_matches == [str(archive)]
    assert status.index_matches == [str(index_path)]
    assert status.matched_archive_path == str(archive)
    assert status.matched_index_path is None


def test_inspect_preload_status_ignores_duplicate_index_discovery_from_overlapping_roots(
    tmp_path: Path,
):
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")
    (task_root / "refine_test.md").write_text("tests/test_a.py::test_one\n")

    trajectory_root = tmp_path / "exam_item"
    trajectory_root.mkdir()
    archive = trajectory_root / "task-a.zip"
    archive.write_text("zip")

    index_parent_root = tmp_path / "traj"
    index_child_root = index_parent_root / "nested"
    index_child_root.mkdir(parents=True)
    index_path = index_child_root / "index.json"
    index_path.write_text(
        json.dumps(
            [{"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]}]
        )
    )

    settings = Settings(
        app_data_root=tmp_path / "app_data",
        trajectory_roots=[trajectory_root],
        failing_index_roots=[index_parent_root, index_child_root, index_child_root],
    )

    status = inspect_preload_status(
        settings=settings,
        task_name="task-a",
        task_root=task_root,
    )

    assert status.ready is True
    assert status.reason == "ready"
    assert status.has_source_conflict is False
    assert status.archive_matches == [str(archive)]
    assert status.index_matches == [str(index_path)]
    assert status.matched_archive_path == str(archive)
    assert status.matched_index_path == str(index_path)


@pytest.fixture
def configured_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        trajectory_roots=[tmp_path / "exam_item"],
        failing_index_roots=[tmp_path / "traj"],
    )

    import app.main as main_module

    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(db_module, "get_settings", lambda: settings)

    with TestClient(main_module.app) as client:
        yield client, settings


def test_preload_status_endpoint_reports_source_conflicts(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")
    (task_root / "refine_test.md").write_text("tests/test_a.py::test_one\n")

    trajectory_root = settings.trajectory_roots[0]
    trajectory_root.mkdir(parents=True)
    (trajectory_root / "task-a-1.zip").write_text("zip")
    (trajectory_root / "task-a-2.zip").write_text("zip")

    index_root = settings.failing_index_roots[0]
    index_root.mkdir(parents=True)
    (index_root / "index.json").write_text(
        json.dumps(
            [{"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]}]
        )
    )

    response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": str(task_root)},
    )

    assert response.status_code == 200
    assert response.json() == {
        "taskName": "task-a",
        "taskRootPath": str(task_root),
        "ready": False,
        "reason": "source_conflict",
        "refineTrajPresent": True,
        "refineTestPresent": True,
        "archiveMatches": [
            str(trajectory_root / "task-a-1.zip"),
            str(trajectory_root / "task-a-2.zip"),
        ],
        "indexMatches": [str(index_root / "index.json")],
        "hasSourceConflict": True,
        "matchedArchivePath": None,
        "matchedIndexPath": str(index_root / "index.json"),
    }


def test_preload_status_endpoint_rejects_missing_task_root_path(
    configured_client, tmp_path: Path
):
    client, _ = configured_client
    missing_task_root = tmp_path / "missing-task"

    response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": str(missing_task_root)},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "task root path does not exist"}


@pytest.mark.parametrize("task_name", ["", "   "])
def test_preload_status_endpoint_rejects_empty_task_name(
    configured_client,
    tmp_path: Path,
    task_name: str,
):
    client, _ = configured_client
    task_root = tmp_path / "task-a"
    task_root.mkdir()

    response = client.get(
        "/api/preload/status",
        params={"task_name": task_name, "task_root_path": str(task_root)},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "task name must not be empty"}


def test_preload_status_endpoint_rejects_non_directory_task_root_path(
    configured_client, tmp_path: Path
):
    client, _ = configured_client
    task_root_file = tmp_path / "task-root.txt"
    task_root_file.write_text("not a directory")

    response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": str(task_root_file)},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "task root path must be a directory"}


@pytest.mark.parametrize("task_root_path", ["", "   "])
def test_preload_status_endpoint_rejects_empty_task_root_path(
    configured_client,
    task_root_path: str,
):
    client, _ = configured_client

    response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": task_root_path},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "task root path must not be empty"}


def test_preload_status_endpoint_reflects_source_changes_without_restart(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")
    (task_root / "refine_test.md").write_text("tests/test_a.py::test_one\n")

    trajectory_root = settings.trajectory_roots[0]
    trajectory_root.mkdir(parents=True)
    first_archive = trajectory_root / "task-a-1.zip"
    second_archive = trajectory_root / "task-a-2.zip"
    first_archive.write_text("zip")
    second_archive.write_text("zip")

    index_root = settings.failing_index_roots[0]
    index_root.mkdir(parents=True)
    first_index = index_root / "index-a.json"
    second_index = index_root / "index-b.json"
    payload = [{"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]}]
    first_index.write_text(json.dumps(payload))
    second_index.write_text(json.dumps(payload))

    conflict_response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": str(task_root)},
    )

    second_archive.unlink()
    second_index.unlink()

    resolved_response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": str(task_root)},
    )

    assert conflict_response.status_code == 200
    assert conflict_response.json()["reason"] == "source_conflict"
    assert resolved_response.status_code == 200
    assert resolved_response.json()["ready"] is True
    assert resolved_response.json()["reason"] == "ready"
    assert resolved_response.json()["archiveMatches"] == [str(first_archive)]
    assert resolved_response.json()["indexMatches"] == [str(first_index)]


def test_preload_status_endpoint_reports_duplicate_index_entries_as_conflict(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")
    (task_root / "refine_test.md").write_text("tests/test_a.py::test_one\n")

    trajectory_root = settings.trajectory_roots[0]
    trajectory_root.mkdir(parents=True)
    archive = trajectory_root / "task-a.zip"
    archive.write_text("zip")

    index_root = settings.failing_index_roots[0]
    index_root.mkdir(parents=True)
    index_path = index_root / "index.json"
    index_path.write_text(
        json.dumps(
            [
                {"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_one"]},
                {"task_id": "task-a", "always_failing_tests": ["tests/test_a.py::test_two"]},
            ]
        )
    )

    response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": str(task_root)},
    )

    assert response.status_code == 200
    assert response.json()["ready"] is False
    assert response.json()["reason"] == "source_conflict"
    assert response.json()["archiveMatches"] == [str(archive)]
    assert response.json()["indexMatches"] == [str(index_path)]
    assert response.json()["matchedArchivePath"] == str(archive)
    assert response.json()["matchedIndexPath"] is None


def test_preload_status_endpoint_does_not_report_invalid_unique_index_entry_as_matched(
    configured_client, tmp_path: Path
):
    client, settings = configured_client
    task_root = tmp_path / "task-a"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "refine_traj" / "source.jsonl").write_text("{}")

    trajectory_root = settings.trajectory_roots[0]
    trajectory_root.mkdir(parents=True)
    archive = trajectory_root / "task-a.zip"
    archive.write_text("zip")

    index_root = settings.failing_index_roots[0]
    index_root.mkdir(parents=True)
    index_path = index_root / "index.json"
    index_path.write_text(
        json.dumps([{"task_id": "task-a", "always_failing_tests": False}])
    )

    response = client.get(
        "/api/preload/status",
        params={"task_name": "task-a", "task_root_path": str(task_root)},
    )

    assert response.status_code == 200
    assert response.json() == {
        "taskName": "task-a",
        "taskRootPath": str(task_root),
        "ready": False,
        "reason": "missing_refine_test",
        "refineTrajPresent": True,
        "refineTestPresent": False,
        "archiveMatches": [str(archive)],
        "indexMatches": [str(index_path)],
        "hasSourceConflict": False,
        "matchedArchivePath": str(archive),
        "matchedIndexPath": None,
    }


def test_preload_status_openapi_declares_documented_400_and_404_responses(
    configured_client,
):
    client, _ = configured_client

    response = client.get("/openapi.json")

    assert response.status_code == 200
    responses = response.json()["paths"]["/api/preload/status"]["get"]["responses"]
    for status_code in ("400", "404"):
        assert responses[status_code]["description"]
        assert responses[status_code]["content"]["application/json"]["schema"] == {
            "type": "object",
            "properties": {"detail": {"type": "string"}},
            "required": ["detail"],
        }
