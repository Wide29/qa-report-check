from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx

from app.config import Settings
from app.services.providers.claude import ClaudeAuditProvider
from app.services.providers.deepseek import DeepSeekAuditProvider
from app.services.providers.openai import OpenAIAuditProvider
from app.services.runner import build_provider


def test_openai_provider_retries_once_on_429_then_succeeds(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-openai")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        model_max_retries=1,
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )
    responses = [
        httpx.Response(
            429,
            json={"error": {"message": "rate limited"}},
            request=httpx.Request("POST", "https://example.invalid/v1/chat/completions"),
        ),
        httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"verdict": "approve", "summary": "looks good"})
                        }
                    }
                ]
            },
            request=httpx.Request("POST", "https://example.invalid/v1/chat/completions"),
        ),
    ]
    seen_requests: list[dict[str, object]] = []

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            seen_requests.append({"url": url, "headers": headers, "json": json})
            return responses.pop(0)

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    result = OpenAIAuditProvider().run(
        task_root=task_root,
        task_name="task-openai",
        settings=settings,
    )

    assert len(seen_requests) == 2
    assert result.provider == "openai"
    assert result.model == "gpt-4.1-mini"
    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: approve" in result.stdout_text
    assert "SUMMARY: looks good" in result.stdout_text


def test_openai_provider_retries_once_on_5xx_then_succeeds(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-openai-5xx")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        model_max_retries=1,
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )
    responses = [
        httpx.Response(
            501,
            json={"error": {"message": "not implemented"}},
            request=httpx.Request("POST", "https://example.invalid/v1/chat/completions"),
        ),
        httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"verdict": "approve", "summary": "server recovered"}
                            )
                        }
                    }
                ]
            },
            request=httpx.Request("POST", "https://example.invalid/v1/chat/completions"),
        ),
    ]
    seen_requests: list[dict[str, object]] = []

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            seen_requests.append({"url": url, "headers": headers, "json": json})
            return responses.pop(0)

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    result = OpenAIAuditProvider().run(
        task_root=task_root,
        task_name="task-openai-5xx",
        settings=settings,
    )

    assert len(seen_requests) == 2
    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: approve" in result.stdout_text
    assert "SUMMARY: server recovered" in result.stdout_text


def test_openai_provider_retries_once_on_timeout_then_succeeds(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-openai-timeout")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        model_max_retries=1,
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )
    seen_requests: list[dict[str, object]] = []
    json_module = json

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.attempts = 0

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            seen_requests.append({"url": url, "headers": headers, "json": json})
            self.attempts += 1
            if self.attempts == 1:
                raise httpx.ReadTimeout("timed out")
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json_module.dumps(
                                    {"verdict": "approve", "summary": "retry worked"}
                                )
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    result = OpenAIAuditProvider().run(
        task_root=task_root,
        task_name="task-openai-timeout",
        settings=settings,
    )

    assert len(seen_requests) == 2
    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: approve" in result.stdout_text
    assert "SUMMARY: retry worked" in result.stdout_text


def test_openai_provider_retries_once_on_transport_error_then_succeeds(
    tmp_path: Path, monkeypatch, caplog
):
    task_root = _make_task_root(tmp_path, "task-openai-transport-retry")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        model_max_retries=1,
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )
    seen_requests: list[dict[str, object]] = []
    json_module = json

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.attempts = 0

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            seen_requests.append({"url": url, "headers": headers, "json": json})
            self.attempts += 1
            if self.attempts == 1:
                raise httpx.RemoteProtocolError(
                    "peer closed connection without sending complete message body",
                    request=httpx.Request("POST", url),
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json_module.dumps(
                                    {"verdict": "approve", "summary": "transport recovered"}
                                )
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    with caplog.at_level(logging.INFO, logger="batch_qa_audit"):
        result = OpenAIAuditProvider().run(
            task_root=task_root,
            task_name="task-openai-transport-retry",
            settings=settings,
        )

    assert len(seen_requests) == 2
    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: approve" in result.stdout_text
    assert "SUMMARY: transport recovered" in result.stdout_text
    assert "请求出现传输异常，准备重试" in caplog.text


def test_openai_provider_returns_process_error_for_transport_failure(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-openai-connect-error")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            raise httpx.ConnectError("connection failed", request=httpx.Request("POST", url))

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    result = OpenAIAuditProvider().run(
        task_root=task_root,
        task_name="task-openai-connect-error",
        settings=settings,
    )

    assert result.exit_code is None
    assert result.process_error == "HTTP transport error: connection failed"
    assert result.stdout_text == ""


def test_claude_provider_maps_response_to_provider_result(tmp_path: Path, monkeypatch):
    task_root = _make_task_root(tmp_path, "task-claude")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="claude",
        anthropic_api_key="sk-anthropic",
        anthropic_model="claude-sonnet-test",
        anthropic_base_url="https://example.invalid",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            return httpx.Response(
                200,
                json={
                    "content": [
                        {
                            "type": "text",
                            "text": json_module.dumps(
                                {"verdict": "reject", "summary": "missing evidence"}
                            ),
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    json_module = json
    monkeypatch.setattr("app.services.providers.claude.httpx.Client", FakeClient)

    result = ClaudeAuditProvider().run(
        task_root=task_root,
        task_name="task-claude",
        settings=settings,
    )

    assert result.provider == "claude"
    assert result.model == "claude-sonnet-test"
    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: reject" in result.stdout_text
    assert "SUMMARY: missing evidence" in result.stdout_text


def test_deepseek_provider_maps_chat_response_to_provider_result(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-deepseek")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="deepseek",
        deepseek_api_key="sk-deepseek",
        deepseek_model="deepseek-chat",
        deepseek_base_url="https://example.invalid",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": "{\"verdict\":\"approve\",\"summary\":\"consistent\"}"
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.services.providers.deepseek.httpx.Client", FakeClient)

    result = DeepSeekAuditProvider().run(
        task_root=task_root,
        task_name="task-deepseek",
        settings=settings,
    )

    assert result.provider == "deepseek"
    assert result.model == "deepseek-chat"
    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: approve" in result.stdout_text
    assert "SUMMARY: consistent" in result.stdout_text


def test_http_provider_accepts_structured_response_wrapped_in_explanatory_text(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-wrapped-json")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "以下是审查结果：\n"
                                    "```json\n"
                                    '{"verdict":"approve","summary":"wrapped ok"}\n'
                                    "```\n"
                                    "请查收。"
                                )
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    result = OpenAIAuditProvider().run(
        task_root=task_root,
        task_name="task-wrapped-json",
        settings=settings,
    )

    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: approve" in result.stdout_text
    assert "SUMMARY: wrapped ok" in result.stdout_text


def test_http_provider_accepts_qa_report_verdict_alias(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-qa-report-verdict")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="deepseek",
        deepseek_api_key="sk-deepseek",
        deepseek_model="deepseek-chat",
        deepseek_base_url="https://example.invalid",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '{"qa_report_verdict":"pass","summary":"alias accepted"}'
                                )
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.services.providers.deepseek.httpx.Client", FakeClient)

    result = DeepSeekAuditProvider().run(
        task_root=task_root,
        task_name="task-qa-report-verdict",
        settings=settings,
    )

    assert result.exit_code == 0
    assert result.process_error is None
    assert "VERDICT: pass" in result.stdout_text
    assert "SUMMARY: alias accepted" in result.stdout_text


def test_http_provider_reports_malformed_structured_output(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-bad-json")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"verdict":"approve"'
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    result = OpenAIAuditProvider().run(
        task_root=task_root,
        task_name="task-bad-json",
        settings=settings,
    )

    assert result.exit_code is None
    assert result.process_error == "Malformed structured response"
    assert result.stdout_text == ""


def test_http_provider_reports_non_string_structured_output_as_malformed(
    tmp_path: Path, monkeypatch
):
    task_root = _make_task_root(tmp_path, "task-non-string")
    settings = Settings(
        app_data_root=tmp_path / "app_data",
        runner_provider="openai",
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, *, headers=None, json=None):
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": None
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.services.providers.openai.httpx.Client", FakeClient)

    result = OpenAIAuditProvider().run(
        task_root=task_root,
        task_name="task-non-string",
        settings=settings,
    )

    assert result.exit_code is None
    assert result.process_error == "Malformed structured response"
    assert result.stdout_text == ""


def test_build_provider_returns_http_provider_classes(tmp_path: Path):
    openai_settings = Settings(
        app_data_root=tmp_path / "app_data-openai",
        runner_provider="openai",
    )
    claude_settings = Settings(
        app_data_root=tmp_path / "app_data-claude",
        runner_provider="claude",
    )
    deepseek_settings = Settings(
        app_data_root=tmp_path / "app_data-deepseek",
        runner_provider="deepseek",
    )

    assert isinstance(build_provider(openai_settings), OpenAIAuditProvider)
    assert isinstance(build_provider(claude_settings), ClaudeAuditProvider)
    assert isinstance(build_provider(deepseek_settings), DeepSeekAuditProvider)


def _make_task_root(tmp_path: Path, name: str) -> Path:
    task_root = tmp_path / name
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "qa_report.md").write_text("# qa report\n", encoding="utf-8")
    (task_root / "refine_test.md").write_text("- check edge cases\n", encoding="utf-8")
    (task_root / "refine_traj" / "step-1.jsonl").write_text(
        '{"event":"start"}\n',
        encoding="utf-8",
    )
    return task_root
