from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import Settings
from app.logging_utils import get_logger
from app.services.parser import extract_summary
from app.services.providers.claude import ClaudeAuditProvider
from app.services.providers.base import AuditProvider
from app.services.providers.cli import CliAuditProvider
from app.services.providers.deepseek import DeepSeekAuditProvider
from app.services.providers.openai import OpenAIAuditProvider


AUDIT_PROMPT = "使用 qa-report-audit 技能审核 qa_report"
LOGGER = get_logger()


def parse_session_log(log_source: str | Path) -> dict[str, str | None]:
    if isinstance(log_source, Path):
        log_text = log_source.read_text(encoding="utf-8")
    else:
        log_text = log_source

    prompt: str | None = None
    verdict: str | None = None
    summary: str | None = None
    raw_response: str | None = None
    raw_response_lines: list[str] = []
    collecting_raw_response = False
    for line in log_text.splitlines():
        if collecting_raw_response and _is_session_metadata_line(line):
            collecting_raw_response = False
            raw_response = "\n".join(raw_response_lines)

        if collecting_raw_response:
            raw_response_lines.append(line)
            continue

        if line.startswith("PROMPT:"):
            prompt = line.partition(":")[2].strip()
        if line.startswith("VERDICT:"):
            verdict = line.partition(":")[2].strip()
        if line.startswith("SUMMARY:"):
            summary = line.partition(":")[2].strip()
        if line.startswith("RAW_RESPONSE:"):
            raw_response_lines = [line.partition(":")[2].lstrip()]
            collecting_raw_response = True

    if collecting_raw_response:
        raw_response = "\n".join(raw_response_lines)

    return {
        "prompt": prompt,
        "verdict": verdict,
        "summary": summary,
        "raw_response": raw_response,
    }


def _is_session_metadata_line(line: str) -> bool:
    return line.startswith(
        (
            "COMMAND:",
            "TASK_ROOT:",
            "PROMPT:",
            "STATUS:",
            "EXIT_CODE:",
            "PROCESS_ERROR:",
            "RAW_RESPONSE:",
            "VERDICT:",
            "SUMMARY:",
            "--- STDOUT ---",
            "--- STDERR ---",
        )
    )


def classify_run_result(
    *,
    exit_code: int | None = None,
    idle_timed_out: bool = False,
    total_timed_out: bool = False,
    cancelled: bool = False,
    process_error: str | None = None,
) -> str:
    if cancelled:
        return "cancelled"
    if idle_timed_out:
        return "idle_timeout"
    if total_timed_out:
        return "total_timeout"
    if process_error is not None:
        return "process_failure"
    if exit_code is not None:
        return "completed" if exit_code == 0 else "process_failure"
    return "process_failure"


def build_provider(settings: Settings) -> AuditProvider:
    if settings.runner_provider == "cli":
        return CliAuditProvider()
    if settings.runner_provider == "openai":
        return OpenAIAuditProvider()
    if settings.runner_provider == "claude":
        return ClaudeAuditProvider()
    if settings.runner_provider == "deepseek":
        return DeepSeekAuditProvider()
    raise NotImplementedError(
        f"Runner provider '{settings.runner_provider}' is not implemented"
    )


def run_audit(
    *,
    task_root: Path,
    settings: Settings,
    task_name: str | None = None,
    artifact_key: str | None = None,
) -> dict[str, Any]:
    task_label = task_name or task_root.name
    LOGGER.info(
        "开始执行审查：任务=%s，Provider=%s",
        task_label,
        settings.runner_provider,
    )
    log_path = _build_log_path(
        settings=settings,
        task_root=task_root,
        artifact_key=artifact_key,
    )
    provider = build_provider(settings)
    provider_result = provider.run(
        task_root=task_root,
        task_name=task_name or task_root.name,
        settings=settings,
    )
    command = list(settings.runner_command)

    status = classify_run_result(
        exit_code=provider_result.exit_code,
        idle_timed_out=provider_result.idle_timed_out,
        total_timed_out=provider_result.total_timed_out,
        cancelled=provider_result.cancelled,
        process_error=provider_result.process_error,
    )
    log_text = _build_session_log(
        command=command,
        task_root=task_root,
        prompt=settings.audit_prompt,
        exit_code=provider_result.exit_code,
        status=status,
        stdout_text=provider_result.stdout_text,
        stderr_text=provider_result.stderr_text,
        process_error=provider_result.process_error,
    )
    log_path.write_text(log_text, encoding="utf-8")

    parsed = parse_session_log(log_text)
    verdict = parsed["verdict"] if status == "completed" else None
    summary = parsed["summary"] or _build_summary(
        status=status,
        verdict=verdict,
        process_error=provider_result.process_error,
    )
    score = extract_summary(summary)["score"] if status == "completed" else None
    raw_response_path = _build_raw_response_path(
        settings=settings,
        task_root=task_root,
        artifact_key=artifact_key,
    )
    raw_response_text = parsed["raw_response"] or provider_result.stdout_text
    raw_response_path.write_text(raw_response_text, encoding="utf-8")
    evidence_manifest_path = _build_evidence_manifest_path(
        settings=settings,
        task_root=task_root,
        artifact_key=artifact_key,
    )
    evidence_manifest_path.write_text(
        json.dumps(
            {
                "task_root": str(task_root),
                "log_path": str(log_path),
                "raw_response_path": str(raw_response_path),
                "provider": provider_result.provider,
                "status": status,
            },
            ensure_ascii=True,
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    if status == "completed":
        LOGGER.info(
            "审查执行完成：任务=%s，状态=%s，结论=%s",
            task_label,
            status,
            verdict or "无结论",
        )
    else:
        LOGGER.warning(
            "审查执行失败：任务=%s，状态=%s，摘要=%s",
            task_label,
            status,
            summary,
        )
    return {
        "provider": provider_result.provider,
        "model": provider_result.model,
        "persisted_model": provider_result.model or " ".join(command),
        "status": status,
        "exit_code": provider_result.exit_code,
        "log_path": str(log_path),
        "prompt": parsed["prompt"] or settings.audit_prompt,
        "verdict": verdict,
        "score": score,
        "summary": summary,
        "raw_response_path": str(raw_response_path),
        "evidence_manifest_path": str(evidence_manifest_path),
    }


def _build_log_path(
    *,
    settings: Settings,
    task_root: Path,
    artifact_key: str | None = None,
) -> Path:
    log_dir = settings.state_dir / "audit-logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / f"{_artifact_stem(task_root=task_root, artifact_key=artifact_key)}.log"


def _build_raw_response_path(
    *,
    settings: Settings,
    task_root: Path,
    artifact_key: str | None = None,
) -> Path:
    raw_response_dir = settings.state_dir / "audit-raw-responses"
    raw_response_dir.mkdir(parents=True, exist_ok=True)
    return raw_response_dir / f"{_artifact_stem(task_root=task_root, artifact_key=artifact_key)}.txt"


def _build_evidence_manifest_path(
    *,
    settings: Settings,
    task_root: Path,
    artifact_key: str | None = None,
) -> Path:
    evidence_manifest_dir = settings.state_dir / "audit-evidence-manifests"
    evidence_manifest_dir.mkdir(parents=True, exist_ok=True)
    return evidence_manifest_dir / (
        f"{_artifact_stem(task_root=task_root, artifact_key=artifact_key)}.json"
    )


def _artifact_stem(*, task_root: Path, artifact_key: str | None) -> str:
    if not artifact_key:
        return task_root.name
    return f"{task_root.name}-{artifact_key}"


def _build_session_log(
    *,
    command: list[str],
    task_root: Path,
    prompt: str,
    exit_code: int | None,
    status: str,
    stdout_text: str,
    stderr_text: str,
    process_error: str | None,
) -> str:
    parts = [
        f"COMMAND: {' '.join(command)}",
        f"TASK_ROOT: {task_root}",
        f"PROMPT: {prompt}",
        f"STATUS: {status}",
        f"EXIT_CODE: {exit_code}",
    ]
    if process_error is not None:
        parts.append(f"PROCESS_ERROR: {process_error}")
    parts.append("--- STDOUT ---")
    parts.append(stdout_text.rstrip("\n"))
    parts.append("--- STDERR ---")
    parts.append(stderr_text.rstrip("\n"))
    return "\n".join(parts).rstrip() + "\n"


def _build_summary(
    *,
    status: str,
    verdict: str | None,
    process_error: str | None,
) -> str:
    if status == "completed" and verdict:
        return f"{status}: {verdict}"
    if process_error:
        return f"{status}: {process_error}"
    return status
