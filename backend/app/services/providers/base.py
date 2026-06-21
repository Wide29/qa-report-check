from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.config import Settings


@dataclass(frozen=True)
class AuditProviderResult:
    provider: str
    model: str | None
    exit_code: int | None
    stdout_text: str
    stderr_text: str
    process_error: str | None = None
    idle_timed_out: bool = False
    total_timed_out: bool = False
    cancelled: bool = False


class AuditProvider(Protocol):
    provider_name: str
    model_name: str | None

    def run(
        self,
        *,
        task_root: Path,
        task_name: str,
        settings: Settings,
    ) -> AuditProviderResult: ...
