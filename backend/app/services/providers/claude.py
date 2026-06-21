from __future__ import annotations

from pathlib import Path

import httpx

from app.config import Settings
from app.services.providers.base import AuditProviderResult
from app.services.providers.common import (
    build_process_error_result,
    build_success_result,
    collect_prompt_context,
    parse_structured_response,
    post_json_with_retry,
)


class ClaudeAuditProvider:
    provider_name = "claude"
    model_name = None

    def run(
        self,
        *,
        task_root: Path,
        task_name: str,
        settings: Settings,
    ) -> AuditProviderResult:
        prompt = collect_prompt_context(
            task_name=task_name,
            task_root=task_root,
            settings=settings,
        )
        self.model_name = settings.anthropic_model or None
        payload = {
            "model": settings.anthropic_model,
            "max_tokens": 400,
            "system": "Return JSON with verdict and summary.",
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
        }
        headers = {
            "x-api-key": settings.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        try:
            response_json = post_json_with_retry(
                client_factory=httpx.Client,
                url=f"{settings.anthropic_base_url.rstrip('/')}/v1/messages",
                headers=headers,
                payload=payload,
                timeout_seconds=settings.runner_timeout_seconds,
                max_retries=settings.model_max_retries,
            )
            content = response_json["content"]
            raw_text = next(
                block["text"]
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            )
            structured = parse_structured_response(raw_text)
        except (KeyError, IndexError, StopIteration, TypeError, ValueError):
            return build_process_error_result(
                provider=self.provider_name,
                model=self.model_name,
                message="Malformed structured response",
            )
        except RuntimeError as exc:
            return build_process_error_result(
                provider=self.provider_name,
                model=self.model_name,
                message=str(exc),
            )

        return build_success_result(
            provider=self.provider_name,
            model=self.model_name,
            prompt=settings.audit_prompt,
            raw_text=raw_text,
            structured=structured,
        )
