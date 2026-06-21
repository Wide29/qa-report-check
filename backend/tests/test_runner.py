from __future__ import annotations

import logging
import sys
from pathlib import Path

from app.config import Settings
from app.services.providers.base import AuditProviderResult
from app.services.providers.cli import CliAuditProvider
from app.services.queue import QueueManager
from app.services.runner import (
    AUDIT_PROMPT,
    build_provider,
    classify_run_result,
    parse_session_log,
    run_audit,
)


def test_parse_session_log_extracts_prompt_and_verdict():
    session_log = "\n".join(
        [
            "stdout: booting",
            "PROMPT: 使用 qa-report-audit 技能审核 qa_report",
            "stderr: warning",
            "VERDICT: approve",
        ]
    )

    parsed = parse_session_log(session_log)

    assert parsed["prompt"] == "使用 qa-report-audit 技能审核 qa_report"
    assert parsed["verdict"] == "approve"


def test_parse_session_log_extracts_multiline_raw_response():
    session_log = "\n".join(
        [
            "COMMAND: codewiz-cc",
            "PROMPT: 使用 qa-report-audit 技能审核 qa_report",
            "--- STDOUT ---",
            "RAW_RESPONSE: {",
            '  "verdict": "approve",',
            '  "summary": "kept"', 
            "}",
            "VERDICT: approve",
            "SUMMARY: kept",
            "--- STDERR ---",
        ]
    )

    parsed = parse_session_log(session_log)

    assert parsed["raw_response"] == '{\n  "verdict": "approve",\n  "summary": "kept"\n}'
    assert parsed["verdict"] == "approve"
    assert parsed["summary"] == "kept"


def test_classify_run_result_covers_expected_terminal_states():
    assert classify_run_result(idle_timed_out=True) == "idle_timeout"
    assert classify_run_result(total_timed_out=True) == "total_timeout"
    assert classify_run_result(cancelled=True) == "cancelled"
    assert classify_run_result(process_error="missing command") == "process_failure"
    assert classify_run_result(exit_code=0) == "completed"
    assert classify_run_result(exit_code=7) == "process_failure"


def test_build_provider_returns_cli_provider_for_cli_settings(tmp_path: Path):
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="cli",
    )

    provider = build_provider(settings)

    assert isinstance(provider, CliAuditProvider)


def test_queue_manager_defaults_to_serial_execution():
    manager = QueueManager()

    assert manager.max_workers == 1
    assert manager.describe() == {
        "max_workers": 1,
        "pending_count": 0,
        "active_count": 0,
        "submitted_count": 0,
    }


def test_queue_manager_accepts_configured_worker_count():
    manager = QueueManager(max_workers=3)

    assert manager.max_workers == 3
    assert manager.describe()["max_workers"] == 3


def test_run_audit_executes_configured_command_and_writes_summary(tmp_path: Path):
    task_root = tmp_path / "task-a"
    task_root.mkdir()
    (task_root / "qa_report.md").write_text("# qa report\n", encoding="utf-8")

    fake_runner = Path(__file__).parent / "fixtures" / "fake_codewiz_cc.py"
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_command=[sys.executable, str(fake_runner)],
        total_timeout_seconds=5,
    )

    result = run_audit(task_root=task_root, settings=settings)

    assert result["status"] == "completed"
    assert result["exit_code"] == 0
    assert result["provider"] == "cli"
    assert result["model"] is None
    assert result["prompt"] == AUDIT_PROMPT
    assert result["verdict"] == "approve"
    assert result["summary"] == "completed: approve"

    log_path = Path(result["log_path"])
    assert log_path.is_file()
    log_text = log_path.read_text(encoding="utf-8")
    command_line = next(
        line for line in log_text.splitlines() if line.startswith("COMMAND:")
    )
    assert command_line == f"COMMAND: {sys.executable} {fake_runner}"
    assert str(task_root) not in command_line
    assert AUDIT_PROMPT not in command_line
    assert f"CWD: {task_root}" in log_text
    assert "ARGV: []" in log_text
    assert f"ENV_TASK_ROOT: {task_root}" in log_text
    assert f"STDIN_PROMPT: {AUDIT_PROMPT}" in log_text
    assert f"ENV_PROMPT: {AUDIT_PROMPT}" in log_text
    assert "PROMPT_SOURCE: stdin" in log_text
    assert "PROMPT: 使用 qa-report-audit 技能审核 qa_report" in log_text
    assert "VERDICT: approve" in log_text


def test_run_audit_marks_non_zero_exit_as_process_failure(
    tmp_path: Path, monkeypatch
):
    task_root = tmp_path / "task-b"
    task_root.mkdir()
    (task_root / "qa_report.md").write_text("# qa report\n", encoding="utf-8")
    fake_runner = Path(__file__).parent / "fixtures" / "fake_codewiz_cc.py"
    monkeypatch.setenv("BATCH_QA_AUDIT_FAKE_EXIT_CODE", "7")

    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_command=[sys.executable, str(fake_runner)],
        total_timeout_seconds=5,
    )

    result = run_audit(task_root=task_root, settings=settings)

    assert result["status"] == "process_failure"
    assert result["exit_code"] == 7
    assert result["provider"] == "cli"
    assert result["model"] is None
    assert result["prompt"] == AUDIT_PROMPT
    assert result["verdict"] is None
    assert result["summary"] == "process_failure"

    log_text = Path(result["log_path"]).read_text(encoding="utf-8")
    assert f"CWD: {task_root}" in log_text
    assert "ARGV: []" in log_text
    assert f"STDIN_PROMPT: {AUDIT_PROMPT}" in log_text
    assert "VERDICT: approve" in log_text


def test_run_audit_persists_multiline_raw_response(
    tmp_path: Path, monkeypatch
):
    task_root = tmp_path / "task-c"
    task_root.mkdir()
    (task_root / "qa_report.md").write_text("# qa report\n", encoding="utf-8")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="deepseek",
    )

    class FakeProvider:
        def run(self, *, task_root: Path, task_name: str, settings: Settings):
            return AuditProviderResult(
                provider="deepseek",
                model="deepseek-test",
                exit_code=0,
                stdout_text="\n".join(
                    [
                        "PROMPT: 使用 qa-report-audit 技能审核 qa_report",
                        "RAW_RESPONSE: {",
                        '  "verdict": "approve",',
                        '  "summary": "kept"',
                        "}",
                        "VERDICT: approve",
                        "SUMMARY: kept",
                    ]
                )
                + "\n",
                stderr_text="",
            )

    monkeypatch.setattr("app.services.runner.build_provider", lambda settings: FakeProvider())

    result = run_audit(task_root=task_root, settings=settings)

    assert (
        Path(result["raw_response_path"]).read_text(encoding="utf-8")
        == '{\n  "verdict": "approve",\n  "summary": "kept"\n}'
    )


def test_run_audit_emits_chinese_progress_logs(
    tmp_path: Path, monkeypatch, caplog
):
    task_root = tmp_path / "task-d"
    task_root.mkdir()
    (task_root / "qa_report.md").write_text("# qa report\n", encoding="utf-8")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="deepseek",
    )

    class FakeProvider:
        def run(self, *, task_root: Path, task_name: str, settings: Settings):
            return AuditProviderResult(
                provider="deepseek",
                model="deepseek-test",
                exit_code=0,
                stdout_text="\n".join(
                    [
                        "PROMPT: 使用 qa-report-audit 技能审核 qa_report",
                        'RAW_RESPONSE: {"verdict":"approve","summary":"ok"}',
                        "VERDICT: approve",
                        "SUMMARY: ok",
                    ]
                )
                + "\n",
                stderr_text="",
            )

    monkeypatch.setattr("app.services.runner.build_provider", lambda settings: FakeProvider())

    with caplog.at_level(logging.INFO, logger="batch_qa_audit"):
        result = run_audit(task_root=task_root, settings=settings)

    assert result["status"] == "completed"
    assert "开始执行审查" in caplog.text
    assert "审查执行完成" in caplog.text
