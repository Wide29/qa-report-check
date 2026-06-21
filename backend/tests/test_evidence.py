from pathlib import Path

from app.services.evidence import collect_audit_evidence


def test_collect_audit_evidence_reads_sorted_trajectories_and_refine_tests(
    tmp_path: Path,
):
    task_root = tmp_path / "task-a"
    traj_dir = task_root / "refine_traj"
    traj_dir.mkdir(parents=True)
    (task_root / "qa_report.md").write_text("# qa report\n", encoding="utf-8")
    (task_root / "refine_test.md").write_text(
        "tests/test_a.py::test_one\n\ntests/test_b.py::test_two\n",
        encoding="utf-8",
    )
    (traj_dir / "b.jsonl").write_text('{"id":"b"}\n', encoding="utf-8")
    (traj_dir / "a.jsonl").write_text('{"id":"a"}\n', encoding="utf-8")

    evidence = collect_audit_evidence(task_name="task-a", task_root=task_root)

    assert evidence.task_name == "task-a"
    assert evidence.task_root == task_root
    assert evidence.qa_report == "# qa report\n"
    assert evidence.refine_tests == [
        "tests/test_a.py::test_one",
        "",
        "tests/test_b.py::test_two",
    ]
    assert [trajectory.file_name for trajectory in evidence.trajectories] == [
        "a.jsonl",
        "b.jsonl",
    ]
    assert [trajectory.content for trajectory in evidence.trajectories] == [
        '{"id":"a"}\n',
        '{"id":"b"}\n',
    ]
