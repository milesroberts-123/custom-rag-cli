"""Tests for routing paper summaries to the local server or Ollama Cloud."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import summarize_paper


def _params(provider):
    return SimpleNamespace(
        provider=provider,
        model="qwen3.8",
        cloud_model="deepseek-v4.1-flash",
        server_url="http://127.0.0.1:11434",
        api_key="ollama",
        cloud_server="https://ollama.com",
        cloud_api_key="cloud-key",
    )


def test_local_provider_uses_local_endpoint():
    provider, model, server, key = summarize_paper._endpoint(_params("local"))
    assert (provider, model, server, key) == (
        "local",
        "qwen3.8",
        "http://127.0.0.1:11434",
        "ollama",
    )


def test_cloud_provider_uses_cloud_endpoint():
    provider, model, server, key = summarize_paper._endpoint(_params("cloud"))
    assert (provider, model, server, key) == (
        "cloud",
        "deepseek-v4.1-flash",
        "https://ollama.com",
        "cloud-key",
    )


def test_summarize_passes_provider_to_chat_json(monkeypatch):
    calls = []

    def fake_chat_json(server, key, model, messages, params, **kwargs):
        calls.append({"server": server, "key": key, "model": model, "kwargs": kwargs})
        return {"study_setting": "field", "study_setting_quote": "grown in a field"}

    monkeypatch.setattr(summarize_paper, "chat_json", fake_chat_json)
    result = summarize_paper._summarize(
        "https://ollama.com",
        "cloud-key",
        "deepseek-v4.1-flash",
        {"temperature": 0},
        "PRJNA1",
        "excerpt",
        provider="cloud",
    )
    assert calls[0]["server"] == "https://ollama.com"
    assert calls[0]["kwargs"]["provider"] == "cloud"
    assert result["study_setting"] == "field"


def test_summarize_retries_and_raises_when_not_json(monkeypatch):
    monkeypatch.setattr(
        summarize_paper, "chat_json", lambda *a, **k: ["not", "a", "dict"]
    )
    with pytest.raises(RuntimeError, match="could not summarize"):
        summarize_paper._summarize(
            "http://x", "k", "m", {}, "PRJNA1", "excerpt", provider="local"
        )


def test_shipped_config_routes_summaries_to_ollama_cloud():
    config = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "config" / "config.yaml").read_text()
    )
    assert config["models"]["summary_provider"] == "cloud"
    assert config["models"]["summary_cloud"] == "deepseek-v4.1-flash"
    assert config["ollama"]["cloud"]["server_url"] == "https://ollama.com"


def test_schema_accepts_cloud_provider():
    schema = yaml.safe_load(
        (
            Path(__file__).resolve().parents[1] / "schemas" / "config.schema.yaml"
        ).read_text()
    )
    prop = schema["properties"]["models"]["properties"]["summary_provider"]
    assert prop["enum"] == ["local", "cloud"]
    assert prop["default"] == "local"
    cloud = schema["properties"]["ollama"]["properties"]["cloud"]
    assert "server_url" in cloud["properties"]
