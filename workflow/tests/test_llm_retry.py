"""Tests for the native /api/chat client in llm.py."""

import json
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import llm


class _Response:
    def __init__(self, status_code=200, content=None):
        self.status_code = status_code
        self._content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        if self._content is not None:
            return self._content
        return {"message": {"content": json.dumps({"ok": True})}}


def _messages():
    return [{"role": "user", "content": "hi"}]


def test_chat_json_payload_and_parse(monkeypatch):
    payloads = []

    def fake_post(url, json=None, headers=None, timeout=None):
        payloads.append(json)
        return _Response()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    result = llm.chat_json(
        "http://node:11434",
        "ollama",
        "qwen3.8",
        _messages(),
        model_params={"temperature": 0},
    )
    assert result == {"ok": True}
    payload = payloads[0]
    assert payload["think"] is False
    assert payload["format"] == "json"
    assert payload["stream"] is False
    assert payload["options"]["num_predict"] == 1024
    assert payload["options"]["temperature"] == 0
    assert payloads[0]["model"] == "qwen3.8"


def test_chat_json_custom_max_tokens(monkeypatch):
    payloads = []

    def fake_post(url, json=None, headers=None, timeout=None):
        payloads.append(json)
        return _Response()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    llm.chat_json("http://x", "k", "m", _messages(), max_tokens=2048)
    assert payloads[0]["options"]["num_predict"] == 2048


def test_chat_json_think_opt_in(monkeypatch):
    payloads = []

    def fake_post(url, json=None, headers=None, timeout=None):
        payloads.append(json)
        return _Response()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    llm.chat_json(
        "http://x",
        "k",
        "m",
        _messages(),
        model_params={"temperature": 0, "think": True},
    )
    payload = payloads[0]
    assert payload["think"] is True
    assert "think" not in payload["options"]
    assert payload["options"]["temperature"] == 0


def test_chat_json_retries_transient_timeouts(monkeypatch):
    calls = {"n": 0}

    def fake_post(url, json=None, headers=None, timeout=None):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise requests.exceptions.Timeout()
        return _Response()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    result = llm.chat_json("http://x", "k", "m", _messages())
    assert result == {"ok": True}
    assert calls["n"] == 3


def test_chat_json_gives_up_after_retries(monkeypatch):
    calls = {"n": 0}

    def fake_post(url, json=None, headers=None, timeout=None):
        calls["n"] += 1
        raise requests.exceptions.Timeout()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    with pytest.raises(requests.exceptions.Timeout):
        llm.chat_json("http://x", "k", "m", _messages())
    assert calls["n"] == 3


def test_chat_json_retries_on_5xx(monkeypatch):
    calls = {"n": 0}

    def fake_post(url, json=None, headers=None, timeout=None):
        calls["n"] += 1
        if calls["n"] <= 2:
            return _Response(status_code=503)
        return _Response()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    result = llm.chat_json("http://x", "k", "m", _messages())
    assert result == {"ok": True}
    assert calls["n"] == 3


def test_chat_json_fails_on_persistent_5xx(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        llm.requests, "post", lambda *a, **k: _Response(status_code=503)
    )
    with pytest.raises(requests.HTTPError):
        llm.chat_json("http://x", "k", "m", _messages())


def test_chat_json_retry_count_is_configurable(monkeypatch):
    calls = {"n": 0}

    def fake_post(url, json=None, headers=None, timeout=None):
        calls["n"] += 1
        raise requests.exceptions.Timeout()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    with pytest.raises(requests.exceptions.Timeout):
        llm.chat_json("http://x", "k", "m", _messages(), retries=1)
    assert calls["n"] == 1


def test_chat_json_raises_on_ollama_error_body(monkeypatch):
    monkeypatch.setattr(
        llm.requests,
        "post",
        lambda *a, **k: _Response(content={"error": "model not found"}),
    )
    with pytest.raises(RuntimeError, match="model not found"):
        llm.chat_json("http://x", "k", "m", _messages())


def test_chat_json_escalates_on_truncation(monkeypatch):
    payloads = []

    def fake_post(url, json=None, headers=None, timeout=None):
        # Snapshot the option: the caller reuses the payload dict across attempts.
        payloads.append({"num_predict": json["options"]["num_predict"]})
        if len(payloads) == 1:
            return _Response(
                content={
                    "message": {"content": '{"terms": ["PECO:1'},
                    "done_reason": "length",
                }
            )
        return _Response()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    result = llm.chat_json("http://x", "k", "m", _messages(), max_tokens=256)
    assert result == {"ok": True}
    assert payloads[0]["num_predict"] == 256
    assert payloads[1]["num_predict"] == 512


def test_chat_json_raises_when_still_truncated(monkeypatch):
    def fake_post(url, json=None, headers=None, timeout=None):
        return _Response(
            content={"message": {"content": '{"a": 1'}, "done_reason": "length"}
        )

    monkeypatch.setattr(llm.requests, "post", fake_post)
    with pytest.raises(llm.TruncatedResponse):
        llm.chat_json("http://x", "k", "m", _messages(), max_tokens=4096)


def test_chat_json_cloud_ignores_local_env_and_omits_format(monkeypatch):
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "payload": json, "headers": headers})
        return _Response()

    monkeypatch.setenv("OLLAMA_SERVER", "http://gpu-node:11434")
    monkeypatch.setenv("OLLAMA_API_KEY", "local-key")
    monkeypatch.setenv("OLLAMA_CLOUD_API_KEY", "cloud-key")
    monkeypatch.setattr(llm.requests, "post", fake_post)
    result = llm.chat_json(
        "https://ollama.com",
        "config-key",
        "deepseek-v4.1-flash",
        _messages(),
        provider="cloud",
    )
    assert result == {"ok": True}
    assert calls[0]["url"] == "https://ollama.com/api/chat"
    assert calls[0]["headers"]["Authorization"] == "Bearer cloud-key"
    assert "format" not in calls[0]["payload"]


def test_chat_json_cloud_uses_configured_key_when_env_absent(monkeypatch):
    monkeypatch.delenv("OLLAMA_CLOUD_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_CLOUD_SERVER", raising=False)
    monkeypatch.setenv("OLLAMA_API_KEY", "local-key")
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured["headers"] = headers
        captured["url"] = url
        return _Response()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    llm.chat_json(
        "https://ollama.com", "config-key", "m", _messages(), provider="cloud"
    )
    assert captured["headers"]["Authorization"] == "Bearer config-key"
    assert captured["url"] == "https://ollama.com/api/chat"


def test_chat_json_local_still_honours_env_override(monkeypatch):
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured["url"] = url
        return _Response()

    monkeypatch.setenv("OLLAMA_SERVER", "http://gpu-node:11434")
    monkeypatch.setattr(llm.requests, "post", fake_post)
    llm.chat_json("http://127.0.0.1:11434", "k", "qwen3.8", _messages())
    assert captured["url"] == "http://gpu-node:11434/api/chat"


def test_chat_json_cloud_parses_fenced_and_prose_json(monkeypatch):
    content = 'Here is the summary:\n```json\n{"study_setting": "field"}\n```'

    def fake_post(url, json=None, headers=None, timeout=None):
        return _Response(content={"message": {"content": content}})

    monkeypatch.setattr(llm.requests, "post", fake_post)
    result = llm.chat_json(
        "https://ollama.com", "k", "m", _messages(), provider="cloud"
    )
    assert result == {"study_setting": "field"}


def test_chat_json_cloud_parses_prose_wrapped_object(monkeypatch):
    content = 'Summary: {"study_setting": "greenhouse"} end.'

    def fake_post(url, json=None, headers=None, timeout=None):
        return _Response(content={"message": {"content": content}})

    monkeypatch.setattr(llm.requests, "post", fake_post)
    result = llm.chat_json(
        "https://ollama.com", "k", "m", _messages(), provider="cloud"
    )
    assert result == {"study_setting": "greenhouse"}


def test_chat_json_cloud_auth_error_names_env_var(monkeypatch):
    monkeypatch.setattr(
        llm.requests,
        "post",
        lambda *a, **k: _Response(
            status_code=401, content={"error": "invalid api key"}
        ),
    )
    with pytest.raises(RuntimeError, match="OLLAMA_CLOUD_API_KEY"):
        llm.chat_json("https://ollama.com", "k", "m", _messages(), provider="cloud")


def test_chat_json_rejects_unknown_provider():
    with pytest.raises(ValueError, match="unknown provider"):
        llm.chat_json("http://x", "k", "m", _messages(), provider="bogus")
