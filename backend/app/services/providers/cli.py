from __future__ import annotations

import os
import subprocess
from pathlib import Path

from app.config import Settings
from app.services.providers.base import AuditProviderResult


class CliAuditProvider:
    provider_name = "cli"
    model_name = None

    def run(
        self,
        *,
        task_root: Path,
        task_name: str,
        settings: Settings,
    ) -> AuditProviderResult:
        del task_name

        command = list(settings.runner_command)
        env = os.environ.copy()
        env["BATCH_QA_AUDIT_TASK_ROOT"] = str(task_root)
        env["BATCH_QA_AUDIT_PROMPT"] = settings.audit_prompt
        prompt_input = self._build_prompt_input(settings.audit_prompt)

        stdout_text = ""
        stderr_text = ""
        exit_code: int | None = None
        process_error: str | None = None
        total_timed_out = False
        cancelled = False

        try:
            process = subprocess.Popen(
                command,
                cwd=task_root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                env=env,
            )
            try:
                stdout_text, stderr_text = process.communicate(
                    input=prompt_input,
                    timeout=settings.total_timeout_seconds,
                )
                exit_code = process.returncode
            except subprocess.TimeoutExpired:
                total_timed_out = True
                process.kill()
                stdout_text, stderr_text = process.communicate()
                exit_code = process.returncode
        except FileNotFoundError as exc:
            process_error = str(exc)
        except KeyboardInterrupt:
            cancelled = True

        return AuditProviderResult(
            provider=self.provider_name,
            model=self.model_name,
            exit_code=exit_code,
            stdout_text=stdout_text,
            stderr_text=stderr_text,
            process_error=process_error,
            total_timed_out=total_timed_out,
            cancelled=cancelled,
        )

    @staticmethod
    def _build_prompt_input(prompt: str) -> str:
        return prompt if prompt.endswith("\n") else f"{prompt}\n"
