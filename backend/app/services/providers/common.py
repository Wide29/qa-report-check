from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.logging_utils import get_logger
from app.services.evidence import AuditEvidence, collect_audit_evidence
from app.services.providers.base import AuditProviderResult


RETRYABLE_STATUS_CODES = {408, 429}
LOGGER = get_logger()


def collect_prompt_context(*, task_name: str, task_root: Path, settings: Settings) -> str:
    evidence = collect_audit_evidence(task_name=task_name, task_root=task_root)
    return _render_prompt(evidence=evidence, prompt=settings.audit_prompt)


def post_json_with_retry(
    *,
    client_factory: Callable[..., httpx.Client],
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: int,
    max_retries: int,
) -> dict[str, Any]:
    attempts = 0
    with client_factory(timeout=timeout_seconds) as client:
        while True:
            try:
                response = client.post(url, headers=headers, json=payload)
            except httpx.TimeoutException as exc:
                if attempts < max_retries:
                    attempts += 1
                    LOGGER.warning(
                        "请求超时，准备重试，第 %s/%s 次：%s",
                        attempts,
                        max_retries,
                        url,
                    )
                    continue
                raise RuntimeError("HTTP request timed out") from exc
            except httpx.TransportError as exc:
                if attempts < max_retries:
                    attempts += 1
                    LOGGER.warning(
                        "请求出现传输异常，准备重试，第 %s/%s 次：%s；原因：%s",
                        attempts,
                        max_retries,
                        url,
                        exc,
                    )
                    continue
                raise RuntimeError(f"HTTP transport error: {exc}") from exc

            if _should_retry_status(response.status_code) and attempts < max_retries:
                attempts += 1
                LOGGER.warning(
                    "请求返回可重试状态码 %s，准备重试，第 %s/%s 次：%s",
                    response.status_code,
                    attempts,
                    max_retries,
                    url,
                )
                continue

            if response.status_code >= 400:
                raise RuntimeError(_http_error_message(response))

            return response.json()


def parse_structured_response(text: Any) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("Malformed structured response")

    for candidate in _iter_structured_response_candidates(text):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue

        if isinstance(parsed, dict):
            normalized = _normalize_structured_response(parsed)
            if normalized.get("verdict"):
                return normalized

    LOGGER.warning(
        "模型返回的结构化内容解析失败，原始内容预览：%s",
        text.strip().replace("\n", "\\n")[:240],
    )
    raise ValueError("Malformed structured response")


def build_success_result(
    *,
    provider: str,
    model: str | None,
    prompt: str,
    raw_text: str,
    structured: dict[str, Any],
) -> AuditProviderResult:
    lines = [
        f"PROMPT: {prompt}",
        f"RAW_RESPONSE: {raw_text}",
        f"VERDICT: {structured['verdict']}",
    ]
    summary = structured.get("summary")
    if summary:
        lines.append(f"SUMMARY: {summary}")
    return AuditProviderResult(
        provider=provider,
        model=model,
        exit_code=0,
        stdout_text="\n".join(lines) + "\n",
        stderr_text="",
    )


def build_process_error_result(
    *,
    provider: str,
    model: str | None,
    message: str,
) -> AuditProviderResult:
    return AuditProviderResult(
        provider=provider,
        model=model,
        exit_code=None,
        stdout_text="",
        stderr_text="",
        process_error=message,
    )


def _render_prompt(*, evidence: AuditEvidence, prompt: str) -> str:
    trajectory_text = "\n".join(
        f"FILE: {item.file_name}\n{item.content}" for item in evidence.trajectories
    )
    refine_tests = "\n".join(evidence.refine_tests)
    return (
        f"{prompt}\n\n"
        f"Task: {evidence.task_name}\n"
        f"QA Report:\n{evidence.qa_report}\n\n"
        f"Refine Tests:\n{refine_tests}\n\n"
        f"Trajectories:\n{trajectory_text}\n"
    )


def _http_error_message(response: httpx.Response) -> str:
    detail = ""
    try:
        payload = response.json()
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            detail = str(error.get("message") or "")
        elif error is not None:
            detail = str(error)
    if not detail:
        detail = response.text.strip()

    return f"HTTP {response.status_code}: {detail}".rstrip(": ").strip()


def _should_retry_status(status_code: int) -> bool:
    return status_code in RETRYABLE_STATUS_CODES or 500 <= status_code < 600


def _iter_structured_response_candidates(text: str) -> list[str]:
    normalized = text.strip()
    candidates: list[str] = []

    if normalized:
        candidates.append(normalized)

    if normalized.startswith("```"):
        lines = normalized.splitlines()
        if len(lines) >= 3:
            candidates.append("\n".join(lines[1:-1]).strip())

    for match in re.finditer(r"```(?:json)?\s*(.*?)```", normalized, re.IGNORECASE | re.DOTALL):
        candidate = match.group(1).strip()
        if candidate:
            candidates.append(candidate)

    candidates.extend(_extract_balanced_json_objects(normalized))
    return _unique_preserving_order(candidates)


def _extract_balanced_json_objects(text: str) -> list[str]:
    matches: list[str] = []
    start_index: int | None = None
    depth = 0
    in_string = False
    escaped = False

    for index, char in enumerate(text):
        if start_index is None:
            if char == "{":
                start_index = index
                depth = 1
                in_string = False
                escaped = False
            continue

        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                matches.append(text[start_index : index + 1].strip())
                start_index = None

    return matches


def _unique_preserving_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _normalize_structured_response(parsed: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(parsed)
    if not normalized.get("verdict") and normalized.get("qa_report_verdict"):
        normalized["verdict"] = normalized["qa_report_verdict"]
    return normalized
