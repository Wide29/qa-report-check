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


class DeepSeekAuditProvider:
    provider_name = "deepseek"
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
        self.model_name = settings.deepseek_model or None
        payload = {
            "model": settings.deepseek_model,
            "messages": [
                {
                    "role": "system",
                    "content": "Return JSON with verdict and summary.",
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
        }
        headers = {
            "Authorization": f"Bearer {settings.deepseek_api_key}",
            "Content-Type": "application/json",
        }

        try:
            response_json = post_json_with_retry(
                client_factory=httpx.Client,
                url=f"{settings.deepseek_base_url.rstrip('/')}/chat/completions",
                headers=headers,
                payload=payload,
                timeout_seconds=settings.runner_timeout_seconds,
                max_retries=settings.model_max_retries,
            )
            raw_text = response_json["choices"][0]["message"]["content"]
            structured = parse_structured_response(raw_text)
        except (KeyError, IndexError, TypeError, ValueError):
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
