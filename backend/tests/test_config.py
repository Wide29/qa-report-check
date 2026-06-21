from app.config import Settings


def test_settings_reads_selected_provider_fields_from_env(monkeypatch):
    monkeypatch.setenv("BATCH_QA_AUDIT_RUNNER_PROVIDER", "openai")
    monkeypatch.setenv("BATCH_QA_AUDIT_RUNNER_TIMEOUT_SECONDS", "90")
    monkeypatch.setenv("BATCH_QA_AUDIT_MODEL_MAX_RETRIES", "7")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4.1-mini")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid/v1")

    settings = Settings()

    assert settings.runner_provider == "openai"
    assert settings.runner_timeout_seconds == 90
    assert settings.model_max_retries == 7
    assert settings.openai_api_key == "sk-test"
    assert settings.openai_model == "gpt-4.1-mini"
    assert settings.openai_base_url == "https://example.invalid/v1"


def test_provider_config_status_reports_missing_selected_provider_credentials(monkeypatch):
    monkeypatch.setenv("BATCH_QA_AUDIT_RUNNER_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    settings = Settings()

    assert settings.provider_config_status("claude") == {
        "configured": False,
        "missing": ["ANTHROPIC_API_KEY"],
    }
