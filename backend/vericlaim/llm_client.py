"""Single shared client for every optional LLM-enhanced role (arbiter, vision, letter --
CLAUDE.md's Stack section). Local models only: calls go to an Ollama server on this
machine (loopback), never to a cloud API, and need no API key. The project sheet asks for
exactly this ("Un fournisseur de modele de langage : model local"), and it keeps claim
data on the machine.

CLAUDE.md rule 7: the system must run with no model at all, so every call here is an
enhancement a caller falls back from, never a hard requirement. Arbiter and letter are
opt-in (`VERICLAIM_<ROLE>=llm`); vision is on by default (team decision, M22: every
picture, SVG included, goes to the local vision model first) and switched off with
`VERICLAIM_VISION=rules`. A default-on role is only attempted once `server_reachable()`
says a local server answers, so with no server it costs nothing and changes nothing.
This module must stay importable, and `complete()` must raise `LLMUnavailable` cleanly
(never hang, never crash), when Ollama isn't running, the model isn't pulled, or
`pyyaml` isn't installed.

Responsibilities:
  - per-role model (+ fallback) from `config/models.yaml`, chosen by `/pick-model` from a
    benchmark of the locally installed models -- never hardcode a model id anywhere else;
    `LLM_MODEL_<ROLE>` env var overrides it for local experimentation.
  - refuse any server URL that is not loopback, so a misconfiguration can never send
    claim data off the machine.
  - deterministic sampling (temperature 0, fixed seed) and an on-disk response cache under
    `runs/.llm_cache/` (keyed by model + prompt hash, `runs/` is gitignored) so reruns are
    reproducible and don't pay the CPU inference cost twice.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from .ingest import REPO_ROOT

CONFIG_PATH = REPO_ROOT / "config" / "models.yaml"
CACHE_DIR = REPO_ROOT / "runs" / ".llm_cache"

SERVER_URL_ENV = "VERICLAIM_OLLAMA_URL"
DEFAULT_SERVER_URL = "http://127.0.0.1:11434"
TIMEOUT_ENV = "VERICLAIM_LLM_TIMEOUT"
DEFAULT_TIMEOUT_S = 300.0
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
SEED = 0


class LLMUnavailable(Exception):
    """Local server unreachable, non-loopback URL, no model configured for this role, or
    every configured model failed. Callers must catch this and use their deterministic
    fallback path -- never let it propagate as a crash (CLAUDE.md: a failing step becomes
    an observable error state, not a crash)."""


# Roles that use their local model unless switched off (VERICLAIM_<ROLE>=rules). Every
# other role stays opt-in (VERICLAIM_<ROLE>=llm).
DEFAULT_ON_ROLES = frozenset({"vision"})
_OFF_VALUES = {"rules", "off", "0", "false", "no"}


def role_enabled(role: str) -> bool:
    """Whether a role should try its local model. `VERICLAIM_<ROLE>=llm` turns any role
    on, `=rules` (or off/0/false/no) turns it off; unset, only DEFAULT_ON_ROLES are on.
    Callers must still fall back when the model is unavailable or its answer is unusable."""
    value = os.environ.get(f"VERICLAIM_{role.upper()}", "").strip().lower()
    if value == "llm":
        return True
    if value in _OFF_VALUES:
        return False
    return role in DEFAULT_ON_ROLES


_REACHABLE_TTL_S = 30.0
_REACHABLE_TIMEOUT_S = 2.0
_reachable: dict[str, tuple[float, bool]] = {}
_reachable_lock = threading.Lock()


def server_reachable() -> bool:
    """Quick (2 s) check that a local server answers, remembered for 30 s, so a default-on
    role adds no real cost when no server is running. Never raises."""
    try:
        url = server_url()
    except LLMUnavailable:
        return False
    now = time.monotonic()
    with _reachable_lock:
        cached = _reachable.get(url)
        if cached is not None and now - cached[0] < _REACHABLE_TTL_S:
            return cached[1]
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=_REACHABLE_TIMEOUT_S) as resp:
            ok = resp.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        ok = False
    with _reachable_lock:
        _reachable[url] = (now, ok)
    return ok


def server_url() -> str:
    """Base URL of the local Ollama server. Raises LLMUnavailable for anything that is not
    http(s) on a loopback host."""
    url = os.environ.get(SERVER_URL_ENV, DEFAULT_SERVER_URL).rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in _LOOPBACK_HOSTS:
        raise LLMUnavailable(
            f"{SERVER_URL_ENV}={url!r} is not a local (loopback) server; "
            "only local models are allowed"
        )
    return url


def _timeout_s() -> float:
    try:
        return float(os.environ.get(TIMEOUT_ENV, DEFAULT_TIMEOUT_S))
    except ValueError:
        return DEFAULT_TIMEOUT_S


_model_config_cache: dict | None = None


def _load_model_config() -> dict:
    global _model_config_cache
    if _model_config_cache is None:
        if not CONFIG_PATH.exists():
            _model_config_cache = {}
        else:
            try:
                import yaml
            except ImportError as exc:
                raise LLMUnavailable(
                    'pyyaml is not installed (pip install -e ".[llm]")'
                ) from exc
            _model_config_cache = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    return _model_config_cache


def model_ids_for_role(role: str) -> list[str]:
    """[primary, fallback] local model ids for a role. `LLM_MODEL_<ROLE>` env var, if set,
    overrides config/models.yaml entirely."""
    override = os.environ.get(f"LLM_MODEL_{role.upper()}")
    if override:
        return [override]
    cfg = _load_model_config().get(role, {})
    ids = [cfg.get("model")] if cfg.get("model") else []
    if cfg.get("fallback"):
        ids.append(cfg["fallback"])
    return [m for m in ids if m]


def _cache_key(model_id: str, messages: list[dict]) -> str:
    digest = hashlib.sha256()
    digest.update(f"ollama:{model_id}:seed={SEED}".encode("utf-8"))
    digest.update(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return digest.hexdigest()


def _http_json(method: str, path: str, payload: dict | None = None) -> dict:
    """One request to the local server. Raises LLMUnavailable on any transport, HTTP or
    JSON error, so callers only ever have one exception type to handle."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        server_url() + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=_timeout_s()) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:200]
        raise LLMUnavailable(f"local server returned HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise LLMUnavailable(f"local server unreachable at {server_url()}: {exc}") from exc


def chat(model_id: str, messages: list[dict]) -> str:
    """One uncached completion from one local model. `messages` use the OpenAI chat shape
    (including `image_url` data URIs for vision), which Ollama's /v1 endpoint accepts."""
    response = _http_json(
        "POST",
        "/v1/chat/completions",
        {
            "model": model_id,
            "messages": messages,
            "temperature": 0,
            "seed": SEED,
            "stream": False,
        },
    )
    try:
        return response["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailable(f"unexpected response shape from {model_id}: {exc}") from exc


def installed_models() -> list[str]:
    """Model ids pulled into the local Ollama server (`ollama list`)."""
    return sorted(m["name"] for m in _http_json("GET", "/api/tags").get("models", []))


def complete(role: str, messages: list[dict], *, use_cache: bool = True) -> str:
    """Returns the text content from the first local model (primary, then fallback) that
    succeeds for this role. Raises LLMUnavailable otherwise."""
    model_ids = model_ids_for_role(role)
    if not model_ids:
        raise LLMUnavailable(f"no model configured for role {role!r} (config/models.yaml)")
    server_url()

    last_error: Exception | None = None
    for model_id in model_ids:
        cache_path = CACHE_DIR / f"{_cache_key(model_id, messages)}.json"
        if use_cache and cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))["content"]
        try:
            content = chat(model_id, messages)
        except LLMUnavailable as exc:
            last_error = exc
            continue
        if use_cache:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps({"content": content}, ensure_ascii=False), encoding="utf-8"
            )
        return content
    raise LLMUnavailable(f"every local model failed for role {role!r}: {last_error}")
