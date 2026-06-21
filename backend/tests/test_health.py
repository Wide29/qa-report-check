from importlib import import_module

from fastapi.testclient import TestClient
from app.config import Settings
from app import db as db_module


def test_provider_config_returns_masked_status(monkeypatch):
    settings = Settings(
        runner_provider="openai",
        openai_api_key="sk-test",
        openai_model="gpt-4.1-mini",
        openai_base_url="https://example.invalid/v1",
        anthropic_api_key="sk-anthropic",
        anthropic_model="claude-sonnet-4-20250514",
        deepseek_api_key="sk-deepseek",
        deepseek_model="deepseek-chat",
    )
    main_module = import_module("app.main")
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(db_module, "get_settings", lambda: settings)

    with TestClient(main_module.app) as client:
        response = client.get("/api/audits/provider-config")

    assert response.status_code == 200
    payload = response.json()
    assert payload["currentProvider"] == "openai"
    assert payload["providers"]["cli"] == {"configured": True, "missing": []}
    assert payload["providers"]["openai"] == {
        "configured": True,
        "missing": [],
        "model": "gpt-4.1-mini",
        "baseUrl": "https://example.invalid/v1",
    }
    assert payload["providers"]["claude"] == {
        "configured": True,
        "missing": [],
        "model": "claude-sonnet-4-20250514",
        "baseUrl": "https://api.anthropic.com",
    }
    assert payload["providers"]["deepseek"] == {
        "configured": True,
        "missing": [],
        "model": "deepseek-chat",
        "baseUrl": "https://api.deepseek.com",
    }
    assert "sk-test" not in response.text
    assert "sk-anthropic" not in response.text
    assert "sk-deepseek" not in response.text


def test_healthcheck_returns_ok():
    client = TestClient(import_module("app.main").app)
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
