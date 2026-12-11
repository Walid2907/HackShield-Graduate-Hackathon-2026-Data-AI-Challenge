"""The local-model client (backend/vericlaim/llm_client.py): loopback only, no API key,
opt-in per role, fails closed with LLMUnavailable. A tiny fake Ollama server on 127.0.0.1
stands in for the real one, so these tests need no model and no network."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import vericlaim.llm_client as llm_client


class _FakeOllama(BaseHTTPRequestHandler):
    requests: list[dict] = []
    unknown_models: set[str] = set()

    def log_message(self, *args):
        pass

    def _reply(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/tags":
            self._reply(200, {"models": [{"name": "qwen2.5:3b"}, {"name": "gemma3:4b"}]})
        else:
            self._reply(404, {"error": "not found"})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).requests.append({"path": self.path, **payload})
        if payload["model"] in type(self).unknown_models:
            self._reply(404, {"error": f"model {payload['model']!r} not found"})
            return
        content = f"reply from {payload['model']}"
        self._reply(200, {"choices": [{"message": {"role": "assistant", "content": content}}]})


@pytest.fixture
def fake_server(monkeypatch, tmp_path):
    _FakeOllama.requests = []
    _FakeOllama.unknown_models = set()
    server = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("VERICLAIM_OLLAMA_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(llm_client, "CACHE_DIR", tmp_path / "cache")
    yield _FakeOllama
    server.shutdown()
    server.server_close()


def test_role_is_disabled_unless_explicitly_opted_in(monkeypatch):
    monkeypatch.delenv("VERICLAIM_ARBITER", raising=False)
    assert llm_client.role_enabled("arbiter") is False
    monkeypatch.setenv("VERICLAIM_ARBITER", "llm")
    assert llm_client.role_enabled("arbiter") is True


@pytest.mark.parametrize(
    "url",
    ["https://generativelanguage.googleapis.com", "http://10.0.0.5:11434", "ftp://127.0.0.1"],
)
def test_non_loopback_server_url_is_refused_before_any_request(monkeypatch, url):
    def no_network(*args, **kwargs):
        raise AssertionError("a request was attempted to a non-local server")

    monkeypatch.setattr(llm_client.urllib.request, "urlopen", no_network)
    monkeypatch.setenv("VERICLAIM_OLLAMA_URL", url)
    monkeypatch.setenv("LLM_MODEL_ARBITER", "qwen2.5:3b")

    with pytest.raises(llm_client.LLMUnavailable, match="loopback"):
        llm_client.complete("arbiter", [{"role": "user", "content": "x"}], use_cache=False)


def test_unreachable_local_server_raises_llm_unavailable(monkeypatch):
    monkeypatch.setenv("VERICLAIM_OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_MODEL_LETTER", "qwen2.5:3b")

    with pytest.raises(llm_client.LLMUnavailable):
        llm_client.complete("letter", [{"role": "user", "content": "x"}], use_cache=False)


def test_complete_sends_a_deterministic_request_to_the_local_model(fake_server, monkeypatch):
    monkeypatch.setenv("LLM_MODEL_ARBITER", "qwen2.5:3b")

    content = llm_client.complete("arbiter", [{"role": "user", "content": "hello"}])

    assert content == "reply from qwen2.5:3b"
    [sent] = fake_server.requests
    assert sent["path"] == "/v1/chat/completions"
    assert sent["model"] == "qwen2.5:3b"
    assert sent["temperature"] == 0
    assert sent["seed"] == llm_client.SEED
    assert sent["messages"] == [{"role": "user", "content": "hello"}]


def test_complete_falls_back_to_the_next_model_when_one_is_not_pulled(fake_server, monkeypatch):
    monkeypatch.delenv("LLM_MODEL_VISION", raising=False)
    config = {"vision": {"model": "missing:1b", "fallback": "gemma3:4b"}}
    monkeypatch.setattr(llm_client, "_model_config_cache", config)
    fake_server.unknown_models = {"missing:1b"}

    content = llm_client.complete("vision", [{"role": "user", "content": "x"}])

    assert content == "reply from gemma3:4b"
    assert [r["model"] for r in fake_server.requests] == ["missing:1b", "gemma3:4b"]


def test_complete_raises_when_every_local_model_fails(fake_server, monkeypatch):
    monkeypatch.setenv("LLM_MODEL_LETTER", "missing:1b")
    fake_server.unknown_models = {"missing:1b"}

    with pytest.raises(llm_client.LLMUnavailable, match="every local model failed"):
        llm_client.complete("letter", [{"role": "user", "content": "x"}])


def test_second_identical_call_is_served_from_the_cache(fake_server, monkeypatch):
    monkeypatch.setenv("LLM_MODEL_LETTER", "qwen2.5:3b")
    messages = [{"role": "user", "content": "same prompt"}]

    first = llm_client.complete("letter", messages)
    second = llm_client.complete("letter", messages)

    assert first == second
    assert len(fake_server.requests) == 1


def test_installed_models_lists_local_tags(fake_server):
    assert llm_client.installed_models() == ["gemma3:4b", "qwen2.5:3b"]



def test_vision_is_on_by_default_and_other_roles_stay_opt_in(monkeypatch):
    for role in ("ARBITER", "VISION", "LETTER"):
        monkeypatch.delenv(f"VERICLAIM_{role}", raising=False)
    assert llm_client.role_enabled("vision") is True
    assert llm_client.role_enabled("arbiter") is False
    assert llm_client.role_enabled("letter") is False


@pytest.mark.parametrize("value", ["rules", "off", "0", "false", "RULES"])
def test_vision_can_be_switched_off(monkeypatch, value):
    monkeypatch.setenv("VERICLAIM_VISION", value)
    assert llm_client.role_enabled("vision") is False


def test_server_reachable_is_false_fast_when_nothing_listens(monkeypatch):
    import time

    monkeypatch.setenv("VERICLAIM_OLLAMA_URL", "http://127.0.0.1:9")
    llm_client._reachable.clear()
    start = time.monotonic()
    assert llm_client.server_reachable() is False
    assert time.monotonic() - start < 3


def test_server_reachable_refuses_non_loopback_urls(monkeypatch):
    monkeypatch.setenv("VERICLAIM_OLLAMA_URL", "http://example.com:11434")
    assert llm_client.server_reachable() is False
