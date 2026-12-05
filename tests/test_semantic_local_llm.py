"""Локальная OpenAI-совместимая LLM: Ollama / LM Studio без облака."""
from __future__ import annotations

import json

import pytest

from vertcut import app_settings, semantic


def _segment(text: str, start: float, step: float = 0.4) -> dict:
    words = []
    for i, token in enumerate(text.split()):
        words.append({
            "word": token,
            "start": round(start + i * step, 3),
            "end": round(start + (i + 1) * step, 3),
        })
    return {
        "start": words[0]["start"],
        "end": words[-1]["end"],
        "text": text,
        "words": words,
    }


@pytest.fixture
def segments() -> list:
    return [
        _segment("Привет, сегодня поговорим о деньгах.", 0.0),
        _segment("Я потерял всё за один день.", 6.0),
        _segment("Это была самая большая ошибка в моей жизни.", 10.0),
        _segment("Но именно она научила меня главному.", 15.0),
        _segment("Хочешь узнать, что я понял?", 19.0),
        _segment("Подписывайтесь на канал и ставьте лайк.", 23.0),
    ]


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(app_settings, "FILE", tmp_path / "app_settings.json")
    for name in ("FRAMESHOT_LOCAL_LLM_API_KEY", "VERTCUT_LOCAL_LLM_API_KEY",
                 "FRAMESHOT_PROXY", "VERTCUT_PROXY",
                 "HTTPS_PROXY", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)
    semantic._MODELS_CACHE.clear()
    yield
    semantic._MODELS_CACHE.clear()


def _reply(clips: list) -> dict:
    return {"choices": [{"message": {"content": json.dumps({"clips": clips})}}],
            "usage": {}}


def test_local_provider_budget_and_picker():
    spec = semantic.PROVIDERS["local_llm"]
    assert spec["budget_chars"] == 28_000
    assert "local_llm" in semantic.PICKERS
    assert semantic.PICKERS[0] == "local"
    assert semantic.PICKERS[-1] == "gemini"
    assert "local" in semantic.PICKERS


@pytest.mark.parametrize("raw, expected", [
    ("127.0.0.1:11434", "http://127.0.0.1:11434/v1"),
    ("http://127.0.0.1:11434", "http://127.0.0.1:11434/v1"),
    ("http://127.0.0.1:11434/v1/", "http://127.0.0.1:11434/v1"),
    ("https://llm.local/openai/", "https://llm.local/openai"),
])
def test_normalize_base_url(raw, expected):
    assert semantic.normalize_base_url(raw) == expected


def test_normalize_base_url_rejects_unknown_scheme():
    with pytest.raises(semantic.LLMError):
        semantic.normalize_base_url("ftp://127.0.0.1:11434")


def test_post_json_local_http_without_key(monkeypatch):
    seen = {}

    class FakeSock:
        def settimeout(self, value):
            seen["read_timeout"] = value

    class FakeResponse:
        status = 200

        def read(self):
            return b'{"ok": true}'

    class FakeConnection:
        instances = []

        def __init__(self, host, port=None, timeout=None):
            self.host = host
            self.port = port
            self.timeout = timeout
            self.sock = None
            FakeConnection.instances.append(self)

        def connect(self):
            self.sock = FakeSock()

        def request(self, method, path, body=None, headers=None):
            seen["method"] = method
            seen["path"] = path
            seen["headers"] = headers or {}
            seen["body"] = json.loads(body.decode("utf-8"))

        def getresponse(self):
            return FakeResponse()

        def close(self):
            seen["closed"] = True

    monkeypatch.setattr(semantic.http.client, "HTTPConnection", FakeConnection)
    result = semantic._post_json_local(
        "http://127.0.0.1:11434/v1/chat/completions",
        {"model": "qwen", "messages": []},
    )
    assert result == {"ok": True}
    conn = FakeConnection.instances[0]
    assert conn.timeout == semantic.LOCAL_CONNECT_TIMEOUT == 5.0
    assert seen["read_timeout"] == semantic.LOCAL_READ_TIMEOUT == 120.0
    assert seen["method"] == "POST"
    assert seen["path"] == "/v1/chat/completions"
    assert "Authorization" not in seen["headers"]
    assert seen["body"]["model"] == "qwen"


def test_post_json_local_https_with_key(monkeypatch):
    seen = {}

    class FakeSock:
        def settimeout(self, value):
            seen["read_timeout"] = value

    class FakeResponse:
        status = 200

        def read(self):
            return b'{"ok": true}'

    class FakeConnection:
        def __init__(self, host, port=None, timeout=None):
            seen["host"] = host
            seen["port"] = port
            seen["timeout"] = timeout
            self.sock = None

        def connect(self):
            self.sock = FakeSock()

        def request(self, method, path, body=None, headers=None):
            seen["headers"] = headers or {}

        def getresponse(self):
            return FakeResponse()

        def close(self):
            pass

    monkeypatch.setattr(semantic.http.client, "HTTPSConnection", FakeConnection)
    result = semantic._post_json_local(
        "https://llm.example/v1/chat/completions",
        {"model": "qwen", "messages": []},
        key="secret",
    )
    assert result == {"ok": True}
    assert seen["host"] == "llm.example"
    assert seen["port"] is None
    assert seen["headers"]["Authorization"] == "Bearer secret"
    assert seen["timeout"] == semantic.LOCAL_CONNECT_TIMEOUT


def test_chat_local_uses_settings_without_key(monkeypatch):
    seen = {}

    monkeypatch.setattr(app_settings, "api_key", lambda provider: "")
    monkeypatch.setattr(app_settings, "model_for", lambda provider: "qwen2.5:7b")
    monkeypatch.setattr(app_settings, "local_llm_base_url",
                        lambda: "127.0.0.1:11434")
    monkeypatch.setattr(app_settings, "proxy_for", lambda provider: "")

    def fake(url, payload, key=""):
        seen["url"] = url
        seen["key"] = key
        seen["payload"] = payload
        return _reply([{"from": 1, "to": 3, "score": 0.8}])

    monkeypatch.setattr(semantic, "_post_json_local", fake)
    content, usage = semantic._chat(
        "local_llm", [{"role": "user", "content": "привет"}],
        json_mode=True, max_tokens=100,
    )
    assert seen["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert seen["key"] == ""
    assert seen["payload"]["model"] == "qwen2.5:7b"
    assert seen["payload"]["response_format"] == {"type": "json_object"}
    assert json.loads(content)["clips"][0]["score"] == 0.8
    assert usage == {}


def test_chat_local_requires_model(monkeypatch):
    monkeypatch.setattr(app_settings, "api_key", lambda provider: "")
    monkeypatch.setattr(app_settings, "model_for", lambda provider: "")
    monkeypatch.setattr(app_settings, "local_llm_base_url",
                        lambda: "127.0.0.1:11434")
    with pytest.raises(semantic.LLMError, match="модель"):
        semantic._chat("local_llm", [{"role": "user", "content": "привет"}])


def test_find_segments_local_without_key(segments, tmp_path, monkeypatch):
    monkeypatch.setattr(app_settings, "api_key", lambda provider: "")
    monkeypatch.setattr(app_settings, "model_for", lambda provider: "qwen2.5:7b")
    monkeypatch.setattr(app_settings, "local_llm_base_url",
                        lambda: "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(app_settings, "proxy_for", lambda provider: "")
    called = {}

    def fake(url, payload, key=""):
        called["url"] = url
        return _reply([{"from": 1, "to": 3, "score": 0.84, "mood": "sad"}])

    monkeypatch.setattr(semantic, "_post_json_local", fake)
    opts = {"picker": "local_llm", "count": 1, "min_dur": 5, "max_dur": 40,
            "target_dur": 20, "mood_filter": [], "min_score": 0.0}
    found = semantic.find_segments(segments, tmp_path / "video.mp4", 30.0,
                                   opts=opts, workdir=tmp_path)
    assert found and found[0]["source"] == "local_llm"
    assert called["url"].endswith("/v1/chat/completions")


def test_models_for_local_reads_openai_catalog(monkeypatch):
    seen = {}

    monkeypatch.setattr(app_settings, "api_key", lambda provider: "")
    monkeypatch.setattr(app_settings, "local_llm_base_url",
                        lambda: "http://127.0.0.1:11434/v1")

    def fake(url, payload=None, key="", **kwargs):
        seen["url"] = url
        seen["key"] = key
        return {"data": [{"id": "qwen2.5:7b", "owned_by": "ollama"}]}

    monkeypatch.setattr(semantic, "_local_request", fake)
    models = semantic.models_for("local_llm")
    assert [m["id"] for m in models] == ["qwen2.5:7b"]
    assert models[0]["name"] == "qwen2.5:7b"
    assert seen["url"] == "http://127.0.0.1:11434/v1/models"
    assert seen["key"] == ""


def test_test_local_llm_reports_models_and_errors(monkeypatch):
    monkeypatch.setattr(app_settings, "api_key", lambda provider: "")
    monkeypatch.setattr(semantic, "_local_request",
                        lambda *a, **k: {"data": [{"id": "qwen"}]})
    ok = semantic.test_local_llm("127.0.0.1:11434")
    assert ok["ok"] is True
    assert ok["base_url"] == "http://127.0.0.1:11434/v1"
    assert [m["id"] for m in ok["models"]] == ["qwen"]
    assert "1" in ok["message"]

    def boom(*args, **kwargs):
        raise semantic.LLMError("Локальный сервер не отвечает.")

    monkeypatch.setattr(semantic, "_local_request", boom)
    bad = semantic.test_local_llm("http://127.0.0.1:11434/v1")
    assert bad["ok"] is False
    assert bad["models"] == []
    assert "не отвечает" in bad["message"]


def test_check_key_local_needs_model_not_key(monkeypatch):
    monkeypatch.setattr(app_settings, "model_for", lambda provider: "qwen")
    monkeypatch.setattr(app_settings, "local_llm_base_url",
                        lambda: "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(semantic, "test_local_llm",
                        lambda base_url="", api_key="": {
                            "ok": True, "models": [{"id": "qwen"}],
                            "message": "Сервер доступен"})
    result = semantic.check_key("local_llm")
    assert result["ok"] is True
    assert result["model"] == "qwen"

    monkeypatch.setattr(app_settings, "model_for", lambda provider: "")
    result = semantic.check_key("local_llm")
    assert result["ok"] is False
    assert "модель" in result["message"].lower()


def test_extract_json_strips_think_blocks():
    payload = ("<think type=\"reasoning\">\nрассуждаю\n{не json}\n</think>\n"
               "```json\n{\"clips\": [{\"from\": 0, \"to\": 1}]}\n```")
    assert semantic._extract_json(payload) == {"clips": [{"from": 0, "to": 1}]}
    assert semantic._extract_json("<THINK>мысли</THINK>{\"ok\": true}") == {"ok": True}
    assert semantic._extract_json("<think>незакрытый{\"ok\": true}") == {"ok": True}


def test_local_llm_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(app_settings, "FILE", tmp_path / "app_settings.json")
    app_settings.save({
        "local_llm_base_url": "127.0.0.1:1234",
        "local_llm_model": "qwen2.5:7b",
        "local_llm_key": "secret-local",
    })
    assert app_settings.local_llm_base_url() == "127.0.0.1:1234"
    assert app_settings.model_for("local_llm") == "qwen2.5:7b"
    assert app_settings.api_key("local_llm") == "secret-local"
    assert app_settings.proxy_for("local_llm") == ""
    public = app_settings.public()
    assert public["local_llm_base_url"] == "127.0.0.1:1234"
    assert public["local_llm_model"] == "qwen2.5:7b"
    assert public["local_llm_key_set"] is True

    app_settings.save({"local_llm_model": ""})
    assert app_settings.model_for("local_llm") == ""
    app_settings.save({"clear_local_llm_key": True})
    assert app_settings.api_key("local_llm") == ""


def test_local_test_route(monkeypatch):
    from fastapi.testclient import TestClient

    from vertcut import main

    monkeypatch.setattr(main.semantic, "test_local_llm",
                        lambda base_url="", api_key="": {
                            "ok": True,
                            "base_url": semantic.normalize_base_url(base_url),
                            "models": [{"id": "qwen"}],
                            "message": "Сервер доступен",
                        })
    client = TestClient(main.app)
    response = client.post("/api/settings/ai/test-local",
                           json={"base_url": "127.0.0.1:11434", "api_key": ""})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["base_url"] == "http://127.0.0.1:11434/v1"
    assert data["models"] == [{"id": "qwen"}]
