"""Single shared LiteLLM client for every optional LLM-enhanced role (arbiter, vision,
letter -- CLAUDE.md's Stack section). CLAUDE.md rule 7: the system runs deterministically
with no API key by default, so every call here is an opt-in enhancement a caller falls
back from, never a hard requirement -- this module must be importable and
`is_configured()` must return False cleanly even when `litellm`/`pyyaml` aren't installed
(they're an optional extra, `pip install -e ".[llm]"`, not part of `make install`'s base
set) and `GEMINI_API_KEY` isn't set.

Responsibilities:
  - per-role model (+ fallback) from `config/models.yaml`, chosen by `/pick-model` from a
    real benchmark -- never hardcode a model id anywhere else; `LLM_MODEL_<ROLE>` env var
    overrides it for local experimentation.
  - throttling to stay under the free tier, and exponential-backoff retry on HTTP 429.
  - an on-disk response cache under `runs/.llm_cache/` (keyed by model + prompt hash, same
    directory `runs/` already gitignores) so repeated `make test-llm`/eval runs cost no
    quota on an unchanged prompt.
"""

from __future__ import annotations

import hashlib
import json
import os
import time

from .ingest import REPO_ROOT

CONFIG_PATH = REPO_ROOT / "config" / "models.yaml"
CACHE_DIR = REPO_ROOT / "runs" / ".llm_cache"
API_KEY_ENV = "GEMINI_API_KEY"

REQUESTS_PER_MINUTE = 10
MAX_RETRIES_ON_429 = 4


class LLMUnavailable(Exception):
    """No API key configured, no model configured for this role, or every attempt (every
    configured model, every retry) failed. Callers must catch this and use their
    deterministic fallback path -- never let it propagate as a crash (CLAUDE.md: a failing
    step becomes an observable error state, not a crash)."""


def is_configured() -> bool:
    return bool(os.environ.get(API_KEY_ENV))


def role_enabled(role: str) -> bool:
    """A role is only ever attempted when BOTH a key is configured AND it was explicitly
    opted into via `VERICLAIM_<ROLE>=llm` -- just having GEMINI_API_KEY sitting in `.env`
    must never silently change behavior. Without this second check, `cli.py` loading
    `.env` (so `make run` can use the enhancement when the team wants it) would make
    *every* `make run` call -- and the committed `results/example-decision.json`/
    `results/letters/*.txt` -- implicitly network-dependent and non-reproducible the
    moment a real key exists, which is exactly what CLAUDE.md rule 7 rules out."""
    return is_configured() and os.environ.get(f"VERICLAIM_{role.upper()}") == "llm"


_model_config_cache: dict | None = None


def _load_model_config() -> dict:
    global _model_config_cache
    if _model_config_cache is None:
        if CONFIG_PATH.exists():
            import yaml

            _model_config_cache = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
        else:
            _model_config_cache = {}
    return _model_config_cache


def model_ids_for_role(role: str) -> list[str]:
    """[primary, fallback] model ids for a role. `LLM_MODEL_<ROLE>` env var, if set,
    overrides config/models.yaml entirely (for local experimentation, per the /pick-model
    skill's own spec)."""
    override = os.environ.get(f"LLM_MODEL_{role.upper()}")
    if override:
        return [override]
    cfg = _load_model_config().get(role, {})
    ids = [cfg.get("model")] if cfg.get("model") else []
    if cfg.get("fallback"):
        ids.append(cfg["fallback"])
    return [m for m in ids if m]


class _Throttle:
    """Sliding-window limiter: at most REQUESTS_PER_MINUTE calls per 60s, per model id."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._timestamps: dict[str, list[float]] = {}

    def wait(self, model_id: str) -> None:
        now = time.monotonic()
        hist = self._timestamps.setdefault(model_id, [])
        hist[:] = [t for t in hist if now - t < 60.0]
        if len(hist) >= self.per_minute:
            sleep_for = 60.0 - (now - hist[0]) + 0.1
            if sleep_for > 0:
                time.sleep(sleep_for)
            now = time.monotonic()
            hist[:] = [t for t in hist if now - t < 60.0]
        hist.append(now)


_throttle = _Throttle(REQUESTS_PER_MINUTE)


def _cache_key(model_id: str, messages: list[dict]) -> str:
    digest = hashlib.sha256()
    digest.update(model_id.encode("utf-8"))
    digest.update(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return digest.hexdigest()


def complete(
    role: str,
    messages: list[dict],
    *,
    use_cache: bool = True,
    max_retries_on_429: int = MAX_RETRIES_ON_429,
) -> str:
    """Returns the text content from the first model (primary, then fallback) that
    succeeds for this role. Raises LLMUnavailable otherwise -- never raises litellm's own
    exception types, so callers only need to catch one thing."""
    if not is_configured():
        raise LLMUnavailable(f"{API_KEY_ENV} is not set")

    model_ids = model_ids_for_role(role)
    if not model_ids:
        raise LLMUnavailable(f"no model configured for role {role!r} (config/models.yaml)")

    try:
        import litellm
    except ImportError as exc:
        raise LLMUnavailable("litellm is not installed (pip install -e \".[llm]\")") from exc

    last_error: Exception | None = None
    for model_id in model_ids:
        cache_path = CACHE_DIR / f"{_cache_key(model_id, messages)}.json"
        if use_cache and cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))["content"]

        attempt = 0
        while attempt <= max_retries_on_429:
            _throttle.wait(model_id)
            try:
                response = litellm.completion(
                    model=f"gemini/{model_id}", messages=messages, timeout=60
                )
                content = response.choices[0].message.content or ""
                if use_cache:
                    CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    cache_path.write_text(
                        json.dumps({"content": content}, ensure_ascii=False), encoding="utf-8"
                    )
                return content
            except (
                litellm.RateLimitError,
                litellm.ServiceUnavailableError,
                litellm.InternalServerError,
                litellm.APIConnectionError,
            ) as exc:
                # All transient/retryable: 429 (quota), 503 ("high demand... try again
                # later" -- observed for real against this key), 500s, and connection
                # drops. Never retried: AuthenticationError, NotFoundError,
                # BadRequestError and friends -- those are deterministic failures a retry
                # can't fix, so they fall through to the `except Exception` below and move
                # straight to the fallback model instead of wasting retries.
                last_error = exc
                attempt += 1
                time.sleep(min(2**attempt, 30))
                continue
            except Exception as exc:  # noqa: BLE001 - try the next model, don't crash
                last_error = exc
                break
        # This model exhausted its retries or raised a non-429 error -- try the fallback.
    raise LLMUnavailable(f"every model failed for role {role!r}: {last_error}")
