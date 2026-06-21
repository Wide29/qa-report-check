import os
import shlex
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


DEFAULT_SOURCE_ROOTS = [
    Path("/Users/zhaojiaxiang/exam_item"),
    Path("/Users/zhaojiaxiang/Documents/traj"),
]
DEFAULT_APP_DATA_ROOT = Path(__file__).resolve().parents[2] / "app_data"
SOURCE_ROOTS_ENV_VAR = "BATCH_QA_AUDIT_SOURCE_ROOTS"
TRAJECTORY_ROOTS_ENV_VAR = "BATCH_QA_AUDIT_TRAJECTORY_ROOTS"
FAILING_INDEX_ROOTS_ENV_VAR = "BATCH_QA_AUDIT_FAILING_INDEX_ROOTS"
RUNNER_COMMAND_ENV_VAR = "BATCH_QA_AUDIT_RUNNER_COMMAND"
QUEUE_MAX_WORKERS_ENV_VAR = "BATCH_QA_AUDIT_QUEUE_MAX_WORKERS"
RUNNER_PROVIDER_ENV_VAR = "BATCH_QA_AUDIT_RUNNER_PROVIDER"
RUNNER_TIMEOUT_SECONDS_ENV_VAR = "BATCH_QA_AUDIT_RUNNER_TIMEOUT_SECONDS"
MODEL_MAX_RETRIES_ENV_VAR = "BATCH_QA_AUDIT_MODEL_MAX_RETRIES"
OPENAI_API_KEY_ENV_VAR = "OPENAI_API_KEY"
OPENAI_MODEL_ENV_VAR = "OPENAI_MODEL"
OPENAI_BASE_URL_ENV_VAR = "OPENAI_BASE_URL"
ANTHROPIC_API_KEY_ENV_VAR = "ANTHROPIC_API_KEY"
ANTHROPIC_MODEL_ENV_VAR = "ANTHROPIC_MODEL"
ANTHROPIC_BASE_URL_ENV_VAR = "ANTHROPIC_BASE_URL"
DEEPSEEK_API_KEY_ENV_VAR = "DEEPSEEK_API_KEY"
DEEPSEEK_MODEL_ENV_VAR = "DEEPSEEK_MODEL"
DEEPSEEK_BASE_URL_ENV_VAR = "DEEPSEEK_BASE_URL"
DEFAULT_RUNNER_COMMAND = ["codewiz-cc"]
DEFAULT_AUDIT_PROMPT = "使用 qa-report-audit 技能审核 qa_report"
RunnerProvider = Literal["cli", "openai", "claude", "deepseek"]


def _load_dotenv_file() -> None:
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.exists():
        return

    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None

    if load_dotenv is not None:
        load_dotenv(env_path, override=False)
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"").strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv_file()


def _source_root_defaults(env_var_name: str) -> list[Path]:
    override_value = os.getenv(env_var_name) or os.getenv(SOURCE_ROOTS_ENV_VAR)
    if not override_value:
        return list(DEFAULT_SOURCE_ROOTS)

    return [Path(raw_path) for raw_path in override_value.split(os.pathsep) if raw_path]


def _runner_command_default() -> list[str]:
    override_value = os.getenv(RUNNER_COMMAND_ENV_VAR)
    if not override_value:
        return list(DEFAULT_RUNNER_COMMAND)

    parsed = shlex.split(override_value)
    return parsed or list(DEFAULT_RUNNER_COMMAND)


def _queue_max_workers_default() -> int:
    raw_value = os.getenv(QUEUE_MAX_WORKERS_ENV_VAR)
    if not raw_value:
        return 1

    try:
        return max(1, int(raw_value))
    except ValueError:
        return 1


def _runner_provider_default() -> RunnerProvider:
    raw_value = os.getenv(RUNNER_PROVIDER_ENV_VAR, "cli")
    return raw_value if raw_value in {"cli", "openai", "claude", "deepseek"} else "cli"


def _runner_timeout_default() -> int:
    raw_value = os.getenv(RUNNER_TIMEOUT_SECONDS_ENV_VAR)
    if not raw_value:
        return 1800

    try:
        return max(1, int(raw_value))
    except ValueError:
        return 1800


def _model_max_retries_default() -> int:
    raw_value = os.getenv(MODEL_MAX_RETRIES_ENV_VAR)
    if not raw_value:
        return 3

    try:
        return max(0, int(raw_value))
    except ValueError:
        return 3


class Settings(BaseModel):
    app_data_root: Path = Field(default=DEFAULT_APP_DATA_ROOT)
    trajectory_roots: list[Path] = Field(
        default_factory=lambda: _source_root_defaults(TRAJECTORY_ROOTS_ENV_VAR)
    )
    failing_index_roots: list[Path] = Field(
        default_factory=lambda: _source_root_defaults(FAILING_INDEX_ROOTS_ENV_VAR)
    )
    runner_provider: RunnerProvider = Field(default_factory=_runner_provider_default)
    runner_timeout_seconds: int = Field(default_factory=_runner_timeout_default)
    model_max_retries: int = Field(default_factory=_model_max_retries_default)
    openai_api_key: str = Field(default_factory=lambda: os.getenv(OPENAI_API_KEY_ENV_VAR, ""))
    openai_model: str = Field(default_factory=lambda: os.getenv(OPENAI_MODEL_ENV_VAR, ""))
    openai_base_url: str = Field(
        default_factory=lambda: os.getenv(OPENAI_BASE_URL_ENV_VAR, "https://api.openai.com/v1")
    )
    anthropic_api_key: str = Field(
        default_factory=lambda: os.getenv(ANTHROPIC_API_KEY_ENV_VAR, "")
    )
    anthropic_model: str = Field(
        default_factory=lambda: os.getenv(ANTHROPIC_MODEL_ENV_VAR, "")
    )
    anthropic_base_url: str = Field(
        default_factory=lambda: os.getenv(ANTHROPIC_BASE_URL_ENV_VAR, "https://api.anthropic.com")
    )
    deepseek_api_key: str = Field(
        default_factory=lambda: os.getenv(DEEPSEEK_API_KEY_ENV_VAR, "")
    )
    deepseek_model: str = Field(default_factory=lambda: os.getenv(DEEPSEEK_MODEL_ENV_VAR, ""))
    deepseek_base_url: str = Field(
        default_factory=lambda: os.getenv(DEEPSEEK_BASE_URL_ENV_VAR, "https://api.deepseek.com")
    )
    startup_timeout_seconds: int = 30
    idle_timeout_seconds: int = 300
    total_timeout_seconds: int = 1800
    runner_command: list[str] = Field(default_factory=_runner_command_default)
    audit_prompt: str = DEFAULT_AUDIT_PROMPT
    audit_queue_max_workers: int = Field(default_factory=_queue_max_workers_default)

    def provider_config_status(self, provider: RunnerProvider) -> dict[str, object]:
        provider_fields = {
            "cli": [],
            "openai": [
                (OPENAI_API_KEY_ENV_VAR, self.openai_api_key),
                (OPENAI_MODEL_ENV_VAR, self.openai_model),
            ],
            "claude": [
                (ANTHROPIC_API_KEY_ENV_VAR, self.anthropic_api_key),
                (ANTHROPIC_MODEL_ENV_VAR, self.anthropic_model),
            ],
            "deepseek": [
                (DEEPSEEK_API_KEY_ENV_VAR, self.deepseek_api_key),
                (DEEPSEEK_MODEL_ENV_VAR, self.deepseek_model),
            ],
        }[provider]
        missing = [env_var_name for env_var_name, value in provider_fields if not value]
        return {"configured": not missing, "missing": missing}

    @property
    def state_dir(self) -> Path:
        return self.app_data_root / "state"

    @property
    def database_path(self) -> Path:
        return self.state_dir / "app.db"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
