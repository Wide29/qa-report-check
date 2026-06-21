# Model Provider Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `.env`-driven OpenAI, Claude, and DeepSeek audit runners while preserving the existing CLI fallback and enforcing full-trajectory QA audit evidence handling.

**Architecture:** Keep `POST /api/audits/start` as the public entrypoint, but split execution into configuration loading, evidence collection, provider dispatch, structured result parsing, and persistence. Reuse the existing FastAPI and SQLite stack, add a provider abstraction under `backend/app/services/providers/`, and expose a lightweight provider-config endpoint for the React workbench.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy, SQLite, httpx, pytest, React, TypeScript, Vite

---

## File Structure

- Modify: `backend/app/config.py`
  Add `.env` loading, provider settings, retry/timeout settings, and helper validation.
- Modify: `backend/pyproject.toml`
  Add runtime dependency for `.env` loading if needed and keep backend service startup/test dependencies aligned.
- Modify: `backend/app/models.py`
  Extend `AuditRun` with provider/model/verdict/score/summary/raw-response fields.
- Modify: `backend/app/schemas.py`
  Add provider config response schema and extend audit start / run schemas.
- Modify: `backend/app/routers/audits.py`
  Add provider-config read endpoint and update start flow to pass provider overrides into the runner and persist richer results.
- Create: `backend/app/services/evidence.py`
  Read `qa_report.md`, `refine_test.md`, and every `refine_traj/*.jsonl`; build a manifest and trajectory summaries.
- Create: `backend/app/services/providers/base.py`
  Shared request/response dataclasses and provider interface.
- Create: `backend/app/services/providers/cli.py`
  Move current subprocess behavior behind the provider interface.
- Create: `backend/app/services/providers/openai.py`
  OpenAI HTTP adapter.
- Create: `backend/app/services/providers/claude.py`
  Claude HTTP adapter.
- Create: `backend/app/services/providers/deepseek.py`
  DeepSeek HTTP adapter.
- Create: `backend/app/services/providers/common.py`
  Shared retry, HTTP, and structured-response parsing helpers.
- Modify: `backend/app/services/runner.py`
  Become the orchestration layer for evidence collection, provider dispatch, logging, and persistence-ready results.
- Create: `backend/tests/test_config.py`
  Focused tests for `.env`-backed provider settings and validation.
- Create: `backend/tests/test_evidence.py`
  Tests for full trajectory enumeration and evidence manifest generation.
- Create: `backend/tests/test_provider_http.py`
  Provider adapter tests using mocked HTTP responses.
- Modify: `backend/tests/test_runner.py`
  Refactor existing CLI runner tests and add provider orchestration coverage.
- Modify: `backend/tests/test_end_to_end.py`
  Extend end-to-end coverage to assert stored provider metadata and provider-config API behavior.
- Create: `.env.example`
  Document expected root-level environment variables without secrets.
- Modify: `README.md`
  Add `.env` setup and provider selection instructions.
- Modify: `backend/README.md`
  Document provider config, fallback behavior, and provider-config endpoint.
- Modify: `frontend/src/api.ts`
  Add provider-config fetch and audit-start request helper.
- Modify: `frontend/src/types.ts`
  Add provider config and audit start payload/result types.
- Modify: `frontend/src/components/ControlBar.tsx`
  Show provider readiness and allow selecting the runner provider for a batch.
- Modify: `frontend/src/components/ControlBar.test.tsx`
  Cover provider readiness display and provider selection UI.
- Modify: `frontend/src/App.tsx`
  Fetch provider config, store selected provider, and pass it into audit-start interactions.
- Modify: `frontend/src/App.test.tsx`
  Assert provider panel shell rendering.
- Modify: `frontend/src/App.integration.test.tsx`
  Verify provider config fetch and provider selection round-trip.

## Workspace Note

The copied workspace at `/Users/zhaozhenyu/Downloads/batch-qa-audit-workspace` is not a git repository right now. Where tasks mention a commit message, treat it as the intended checkpoint label; perform the actual `git commit` only after moving the project into a repository.

### Task 1: Add `.env`-driven provider configuration

**Files:**
- Create: `backend/tests/test_config.py`
- Modify: `backend/app/config.py`
- Modify: `backend/pyproject.toml`
- Create: `.env.example`

- [ ] **Step 1: Write the failing configuration tests**

```python
from pathlib import Path

from app.config import Settings, get_settings


def test_settings_reads_selected_provider_fields(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("BATCH_QA_AUDIT_RUNNER_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4.1-mini")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

    settings = Settings(app_data_root=tmp_path / "app_data")

    assert settings.runner_provider == "openai"
    assert settings.openai_api_key == "sk-test"
    assert settings.openai_model == "gpt-4.1-mini"
    assert settings.openai_base_url == "https://api.openai.com/v1"


def test_settings_reports_missing_provider_credentials(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("BATCH_QA_AUDIT_RUNNER_PROVIDER", "claude")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")

    settings = Settings(app_data_root=tmp_path / "app_data")

    assert settings.provider_config_status("claude") == {
        "configured": False,
        "missing": ["ANTHROPIC_API_KEY"],
    }
```

- [ ] **Step 2: Run the config test to verify it fails**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_config.py -q`

Expected: FAIL with missing `runner_provider` / provider fields or missing `provider_config_status`.

- [ ] **Step 3: Write the minimal configuration implementation**

```python
from typing import Literal

RunnerProvider = Literal["cli", "openai", "claude", "deepseek"]


class Settings(BaseModel):
    runner_provider: RunnerProvider = Field(default_factory=_runner_provider_default)
    runner_timeout_seconds: int = Field(default_factory=_runner_timeout_default)
    model_max_retries: int = Field(default_factory=_model_max_retries_default)
    openai_api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = Field(default_factory=lambda: os.getenv("OPENAI_MODEL", ""))
    openai_base_url: str = Field(default_factory=lambda: os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    anthropic_api_key: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    anthropic_model: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_MODEL", ""))
    anthropic_base_url: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com"))
    deepseek_api_key: str = Field(default_factory=lambda: os.getenv("DEEPSEEK_API_KEY", ""))
    deepseek_model: str = Field(default_factory=lambda: os.getenv("DEEPSEEK_MODEL", ""))
    deepseek_base_url: str = Field(default_factory=lambda: os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))

    def provider_config_status(self, provider: RunnerProvider) -> dict[str, object]:
        required = {
            "cli": [],
            "openai": ["OPENAI_API_KEY", "OPENAI_MODEL"],
            "claude": ["ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"],
            "deepseek": ["DEEPSEEK_API_KEY", "DEEPSEEK_MODEL"],
        }[provider]
        missing = [name for name in required if not getattr(self, _env_attr_name(name))]
        return {"configured": len(missing) == 0, "missing": missing}
```

Also add root `.env.example`:

```env
BATCH_QA_AUDIT_RUNNER_PROVIDER=cli
BATCH_QA_AUDIT_RUNNER_TIMEOUT_SECONDS=1800
BATCH_QA_AUDIT_MODEL_MAX_RETRIES=3
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_BASE_URL=https://api.openai.com/v1
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=
ANTHROPIC_BASE_URL=https://api.anthropic.com
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

- [ ] **Step 4: Run the config test to verify it passes**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_config.py -q`

Expected: PASS.

- [ ] **Step 5: Record checkpoint**

Checkpoint label: `feat: add provider-aware backend settings`

### Task 2: Expose provider configuration status through the API

**Files:**
- Modify: `backend/app/schemas.py`
- Modify: `backend/app/routers/audits.py`
- Modify: `backend/tests/test_health.py`
- Modify: `backend/tests/test_end_to_end.py`

- [ ] **Step 1: Write the failing API tests**

```python
def test_provider_config_endpoint_returns_masked_status(configured_client):
    client, _settings = configured_client

    response = client.get("/api/audits/provider-config")

    assert response.status_code == 200
    payload = response.json()
    assert payload["currentProvider"] == "cli"
    assert payload["providers"]["cli"]["configured"] is True
    assert "apiKey" not in str(payload)
```

And extend end-to-end expectations:

```python
provider_response = client.get("/api/audits/provider-config")
assert provider_response.status_code == 200
assert provider_response.json()["providers"]["cli"]["configured"] is True
```

- [ ] **Step 2: Run the endpoint tests to verify they fail**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_health.py tests/test_end_to_end.py -q`

Expected: FAIL with missing route or response schema.

- [ ] **Step 3: Add the schema and route**

```python
class ProviderConfigStateSchema(ORMModel):
    configured: bool
    missing: list[str]
    model: str | None = None
    base_url: str | None = None


class ProviderConfigSchema(ORMModel):
    current_provider: str
    providers: dict[str, ProviderConfigStateSchema]
```

```python
@router.get("/provider-config", response_model=ProviderConfigSchema)
def get_provider_config(request: Request) -> ProviderConfigSchema:
    settings = request.app.state.settings
    providers = {}
    for provider_name in ("cli", "openai", "claude", "deepseek"):
        status = settings.provider_config_status(provider_name)
        providers[provider_name] = ProviderConfigStateSchema(
            configured=status["configured"],
            missing=status["missing"],
            model=settings.provider_model(provider_name),
            base_url=settings.provider_base_url(provider_name),
        )
    return ProviderConfigSchema(current_provider=settings.runner_provider, providers=providers)
```

- [ ] **Step 4: Run the endpoint tests to verify they pass**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_health.py tests/test_end_to_end.py -q`

Expected: PASS.

- [ ] **Step 5: Record checkpoint**

Checkpoint label: `feat: expose provider readiness API`

### Task 3: Build evidence collection for all trajectories

**Files:**
- Create: `backend/app/services/evidence.py`
- Create: `backend/tests/test_evidence.py`
- Modify: `backend/tests/test_end_to_end.py`

- [ ] **Step 1: Write the failing evidence tests**

```python
from pathlib import Path

from app.services.evidence import collect_audit_evidence


def test_collect_audit_evidence_reads_every_trajectory(tmp_path: Path):
    task_root = tmp_path / "task"
    (task_root / "refine_traj").mkdir(parents=True)
    (task_root / "qa_report.md").write_text("# qa report\n", encoding="utf-8")
    (task_root / "refine_test.md").write_text("tests/test_a.py::test_a\n", encoding="utf-8")
    (task_root / "refine_traj" / "a.jsonl").write_text('{"event":"a"}\n', encoding="utf-8")
    (task_root / "refine_traj" / "b.jsonl").write_text('{"event":"b"}\n', encoding="utf-8")

    evidence = collect_audit_evidence(task_name="task", task_root=task_root)

    assert evidence.task_name == "task"
    assert [item.file_name for item in evidence.trajectories] == ["a.jsonl", "b.jsonl"]
    assert evidence.refine_tests == ["tests/test_a.py::test_a"]
```

Also extend the end-to-end fixture task zip to include two trajectories and assert they are both named in the manifest.

- [ ] **Step 2: Run the evidence test to verify it fails**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_evidence.py -q`

Expected: FAIL with missing module or missing `collect_audit_evidence`.

- [ ] **Step 3: Implement the evidence module**

```python
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TrajectoryEvidence:
    file_name: str
    content: str


@dataclass(frozen=True)
class AuditEvidence:
    task_name: str
    task_root: Path
    qa_report: str
    refine_tests: list[str]
    trajectories: list[TrajectoryEvidence]


def collect_audit_evidence(*, task_name: str, task_root: Path) -> AuditEvidence:
    refine_traj_dir = task_root / "refine_traj"
    trajectories = [
        TrajectoryEvidence(file_name=path.name, content=path.read_text(encoding="utf-8"))
        for path in sorted(refine_traj_dir.glob("*.jsonl"))
    ]
    refine_tests = [
        line.strip()
        for line in (task_root / "refine_test.md").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return AuditEvidence(
        task_name=task_name,
        task_root=task_root,
        qa_report=(task_root / "qa_report.md").read_text(encoding="utf-8"),
        refine_tests=refine_tests,
        trajectories=trajectories,
    )
```

- [ ] **Step 4: Run the evidence test to verify it passes**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_evidence.py -q`

Expected: PASS.

- [ ] **Step 5: Record checkpoint**

Checkpoint label: `feat: collect full trajectory evidence`

### Task 4: Refactor the existing CLI flow behind a provider interface

**Files:**
- Create: `backend/app/services/providers/base.py`
- Create: `backend/app/services/providers/cli.py`
- Modify: `backend/app/services/runner.py`
- Modify: `backend/tests/test_runner.py`

- [ ] **Step 1: Write the failing runner/provider tests**

```python
from app.services.providers.base import ProviderRunResult
from app.services.runner import build_provider


def test_build_provider_returns_cli_provider_for_cli_settings(tmp_path):
    settings = Settings(app_data_root=tmp_path / "app_data", runner_provider="cli")

    provider = build_provider(settings)

    assert provider.name == "cli"


def test_run_audit_includes_provider_metadata(tmp_path: Path):
    result = run_audit(task_root=task_root, settings=settings, task_name="task-a")

    assert result["provider"] == "cli"
    assert result["model"] == "codewiz-cc"
```

- [ ] **Step 2: Run the runner test to verify it fails**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_runner.py -q`

Expected: FAIL with missing provider interface or missing provider/model fields.

- [ ] **Step 3: Move subprocess behavior into `cli.py` and keep `runner.py` orchestration-only**

```python
@dataclass(frozen=True)
class ProviderRunResult:
    provider: str
    model: str
    status: str
    summary: str
    verdict: str | None
    score: float | None
    raw_output: str
```

```python
class CliProvider:
    name = "cli"

    def run(self, *, evidence: AuditEvidence, settings: Settings) -> ProviderRunResult:
        # reuse current subprocess logic here
        return ProviderRunResult(
            provider="cli",
            model=" ".join(settings.runner_command),
            status=status,
            summary=summary,
            verdict=verdict,
            score=None,
            raw_output=log_text,
        )
```

```python
def build_provider(settings: Settings):
    if settings.runner_provider == "cli":
        return CliProvider()
    ...
```

- [ ] **Step 4: Run the runner test to verify it passes**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_runner.py -q`

Expected: PASS.

- [ ] **Step 5: Record checkpoint**

Checkpoint label: `refactor: isolate cli runner provider`

### Task 5: Implement OpenAI, Claude, and DeepSeek HTTP providers with retry

**Files:**
- Create: `backend/app/services/providers/common.py`
- Create: `backend/app/services/providers/openai.py`
- Create: `backend/app/services/providers/claude.py`
- Create: `backend/app/services/providers/deepseek.py`
- Create: `backend/tests/test_provider_http.py`
- Modify: `backend/app/services/runner.py`

- [ ] **Step 1: Write the failing provider HTTP tests**

```python
import httpx

from app.services.providers.openai import OpenAIProvider


def test_openai_provider_retries_on_429(monkeypatch, tmp_path):
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(429, json={"error": {"message": "rate limit"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"verdict":"退回重做","summary":"missing row"}'}}]},
        )

    provider = OpenAIProvider(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    result = provider.run(evidence=evidence, settings=settings)

    assert calls["count"] == 2
    assert result.verdict == "退回重做"
```

Add sister tests for Claude/DeepSeek payload mapping and one test for malformed JSON fallback.

- [ ] **Step 2: Run the provider HTTP tests to verify they fail**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_provider_http.py -q`

Expected: FAIL with missing provider modules or retry helper.

- [ ] **Step 3: Implement shared HTTP helpers and provider adapters**

```python
def post_with_retry(*, client: httpx.Client, request: httpx.Request, retries: int) -> httpx.Response:
    last_response = None
    for attempt in range(retries + 1):
        response = client.send(request)
        if response.status_code not in {429, 500, 502, 503, 504}:
            return response
        last_response = response
    return last_response
```

```python
class OpenAIProvider:
    name = "openai"

    def run(self, *, evidence: AuditEvidence, settings: Settings) -> ProviderRunResult:
        payload = {
            "model": settings.openai_model,
            "messages": build_openai_messages(evidence),
            "response_format": {"type": "json_object"},
        }
        ...
```

```python
class ClaudeProvider:
    name = "claude"
    # map AuditEvidence into Anthropic messages API
```

```python
class DeepSeekProvider:
    name = "deepseek"
    # map AuditEvidence into chat completions request similar to OpenAI-compatible JSON
```

- [ ] **Step 4: Run the provider HTTP tests to verify they pass**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_provider_http.py -q`

Expected: PASS.

- [ ] **Step 5: Record checkpoint**

Checkpoint label: `feat: add http model providers`

### Task 6: Persist richer audit run metadata and wire it into the start flow

**Files:**
- Modify: `backend/app/models.py`
- Modify: `backend/app/schemas.py`
- Modify: `backend/app/routers/audits.py`
- Modify: `backend/app/services/runner.py`
- Modify: `backend/tests/test_models.py`
- Modify: `backend/tests/test_end_to_end.py`

- [ ] **Step 1: Write the failing persistence tests**

```python
def test_audit_run_persists_provider_metadata(session):
    run = AuditRun(
        audit_task_id=1,
        status="completed",
        provider="openai",
        model="gpt-4.1-mini",
        verdict="退回重做",
        score=72.5,
        summary="missing refine_test coverage",
    )
    session.add(run)
    session.commit()

    stored = session.get(AuditRun, run.id)
    assert stored.provider == "openai"
    assert stored.score == 72.5
```

Extend end-to-end assertion:

```python
stored_run = connection.execute(
    "SELECT status, provider, model, verdict FROM audit_runs WHERE id = ?",
    (run_result["runId"],),
).fetchone()
assert stored_run == ("completed", "cli", f"{sys.executable} {fake_runner}", "approve")
```

- [ ] **Step 2: Run the model/end-to-end tests to verify they fail**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_models.py tests/test_end_to_end.py -q`

Expected: FAIL with missing columns or missing persistence assignments.

- [ ] **Step 3: Extend the model and start flow**

```python
class AuditRun(Base):
    ...
    provider: Mapped[str] = mapped_column(String(32), default="cli")
    model: Mapped[str] = mapped_column(String(255), default="")
    verdict: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    score: Mapped[Optional[float]] = mapped_column(nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_response_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_manifest_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
```

```python
result = run_audit(task_root=parse_task_root_path(task_root_path), settings=settings, task_name=audit_task.task_name)
audit_run.status = result["status"]
audit_run.provider = result["provider"]
audit_run.model = result["model"]
audit_run.verdict = result["verdict"]
audit_run.score = result["score"]
audit_run.summary = result["summary"]
audit_run.raw_response_path = result["raw_response_path"]
audit_run.evidence_manifest_path = result["evidence_manifest_path"]
```

- [ ] **Step 4: Run the model/end-to-end tests to verify they pass**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest tests/test_models.py tests/test_end_to_end.py -q`

Expected: PASS.

- [ ] **Step 5: Record checkpoint**

Checkpoint label: `feat: persist provider audit metadata`

### Task 7: Add provider status and selection to the frontend workbench

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/types.ts`
- Modify: `frontend/src/components/ControlBar.tsx`
- Modify: `frontend/src/components/ControlBar.test.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/App.test.tsx`
- Modify: `frontend/src/App.integration.test.tsx`
- Modify: `README.md`
- Modify: `backend/README.md`

- [ ] **Step 1: Write the failing frontend tests**

```tsx
it("renders provider readiness and selected provider", () => {
  render(
    <ControlBar
      concurrency={1}
      isLoading={false}
      onConcurrencyChange={() => {}}
      providerConfig={{
        currentProvider: "openai",
        providers: {
          cli: { configured: true, missing: [], model: "codewiz-cc", baseUrl: null },
          openai: { configured: true, missing: [], model: "gpt-4.1-mini", baseUrl: "https://api.openai.com/v1" },
          claude: { configured: false, missing: ["ANTHROPIC_API_KEY"], model: null, baseUrl: "https://api.anthropic.com" },
          deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"], model: null, baseUrl: "https://api.deepseek.com" },
        },
      }}
      selectedProvider="openai"
      onProviderChange={() => {}}
    />,
  );

  expect(screen.getByText("当前 Provider")).toBeInTheDocument()
  expect(screen.getByRole("combobox", { name: "审查 Provider" })).toHaveValue("openai")
})
```

And in `App.integration.test.tsx`:

```tsx
if (url === "/api/audits/provider-config") {
  return {
    ok: true,
    json: async () => ({
      currentProvider: "cli",
      providers: {
        cli: { configured: true, missing: [], model: "codewiz-cc", baseUrl: null },
        openai: { configured: true, missing: [], model: "gpt-4.1-mini", baseUrl: "https://api.openai.com/v1" },
        claude: { configured: false, missing: ["ANTHROPIC_API_KEY"], model: null, baseUrl: "https://api.anthropic.com" },
        deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"], model: null, baseUrl: "https://api.deepseek.com" },
      },
    }),
  } as Response;
}
```

- [ ] **Step 2: Run the frontend tests to verify they fail**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/components/ControlBar.test.tsx src/App.test.tsx src/App.integration.test.tsx`

Expected: FAIL with missing provider props or missing provider-config fetch.

- [ ] **Step 3: Implement the UI and docs**

```ts
export type ProviderConfig = {
  currentProvider: "cli" | "openai" | "claude" | "deepseek";
  providers: Record<string, {
    configured: boolean;
    missing: string[];
    model: string | null;
    baseUrl: string | null;
  }>;
};
```

```ts
export async function fetchProviderConfig(): Promise<ProviderConfig> {
  const response = await fetch("/api/audits/provider-config");
  if (!response.ok) {
    throw new Error(`failed to fetch provider config: ${response.status}`);
  }
  return (await response.json()) as ProviderConfig;
}
```

```tsx
<label htmlFor="provider-select">
  审查 Provider
  <select id="provider-select" value={selectedProvider} onChange={(event) => onProviderChange(event.target.value)}>
    <option value="cli">cli</option>
    <option value="openai">openai</option>
    <option value="claude">claude</option>
    <option value="deepseek">deepseek</option>
  </select>
</label>
```

Update the READMEs to show:

```bash
cp .env.example .env
```

and explain that keys stay in `.env` while the UI only displays readiness.

- [ ] **Step 4: Run the frontend tests to verify they pass**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/components/ControlBar.test.tsx src/App.test.tsx src/App.integration.test.tsx`

Expected: PASS.

- [ ] **Step 5: Run final backend + frontend verification**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/backend && source .venv/bin/activate && python3 -m pytest -q`

Expected: PASS.

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand && npm run build`

Expected: all tests PASS and Vite build success.

- [ ] **Step 6: Record checkpoint**

Checkpoint label: `feat: surface provider readiness in workbench`

## Self-Review

- Spec coverage check:
  - `.env` and provider settings are covered by Task 1.
  - Provider status API is covered by Task 2.
  - Full-trajectory evidence collection is covered by Task 3.
  - CLI fallback preservation is covered by Task 4.
  - OpenAI / Claude / DeepSeek HTTP adapters and retry behavior are covered by Task 5.
  - Persistence, audit metadata, and richer run output are covered by Task 6.
  - Frontend provider display and selection plus docs are covered by Task 7.
- Placeholder scan:
  - No `TODO` / `TBD` placeholders are left in the task steps.
- Type consistency:
  - Shared provider names remain `cli | openai | claude | deepseek` across config, API, runner, and frontend.
  - `ProviderConfigSchema` / `ProviderConfig` use `currentProvider` on the wire via camelCase aliasing and `current_provider` in backend Python.
