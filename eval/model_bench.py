"""`/pick-model`: discovers which Gemini models the team's free AI Studio key can use,
benchmarks each on 3 role tasks (arbiter, vision, letter) against the dev set's 4 synthetic
cases, and writes results/model-benchmark.json + .md so config/models.yaml's per-role
choice is evidence-based, not guessed.

Never prints, logs or commits the API key: read only via GEMINI_API_KEY at runtime
(python-dotenv loads .env into the process environment; this module never touches the
value itself, only passes the env var through to LiteLLM).

Run: python3 -m eval.model_bench  (needs network access and a valid GEMINI_API_KEY)
"""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import litellm
import requests
from dotenv import load_dotenv

from vericlaim.contract.citations import invalid_citations
from vericlaim.ingest import REPO_ROOT
from vericlaim.orchestrator import run_claim
from vericlaim.schemas import Decision

load_dotenv(REPO_ROOT / ".env")

API_KEY_ENV = "GEMINI_API_KEY"
LIST_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"
RESULTS_DIR = REPO_ROOT / "results"
SAMPLE_DIR = REPO_ROOT / "data" / "sample-claim"
EXPECTED_EVIDENCE_STORE = json.loads(
    (SAMPLE_DIR / "expected-evidence-store.json").read_text(encoding="utf-8")
)
EXPECTED_RESULTS = {
    r["claim_id"]: r
    for r in json.loads(
        (REPO_ROOT / "data" / "synthetic-dataset" / "expected-results.json").read_text(
            encoding="utf-8"
        )
    )
}

# Free-tier-friendly, per CLAUDE.md's stack description: start conservative, back off on 429.
REQUESTS_PER_MINUTE = 5
MAX_RETRIES_ON_CITATION_INVALID = 2  # CLAUDE.md rule 2: regenerate, max 2 retries

# Name fragments that disqualify a model from these role tasks (not a chat/generateContent
# model, or a modality this benchmark doesn't test).
_EXCLUDE_NAME_FRAGMENTS = (
    "embedding",
    "aqa",
    "imagen",
    "veo",
    "tts",
    "image",  # "-image"/"nano-banana-*" variants generate images, don't analyze them
    "nano-banana",
    "learnlm",
    "lyria",  # music generation
    "transcribe",
    "computer-use",
    "robotics",
    "customtools",
    "deep-research",
    "antigravity",  # Google's agentic-IDE product, not a general chat/vision model
    "gemma",  # separate model family; keep this benchmark to the documented Gemini models
)

_VISION_EXPECTED = {
    "damage-left-side.svg": {"zone": "portiere avant gauche", "severity": "moderate"},
    "damage-front-bumper.svg": {"zone": "pare-chocs avant", "severity": "none"},
    "damage-rear-view.svg": {"zone": "arriere", "severity": "none"},
}

ARBITER_CASE_IDS = ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"]
LETTER_CASE_IDS = ["CLM-SYN-001", "CLM-SYN-003"]


class _Throttle:
    """Per-model sliding-window throttle: at most REQUESTS_PER_MINUTE calls/60s/model."""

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


@dataclass
class RoleResult:
    role: str
    case_id: str
    passed: bool
    latency_ms: float
    schema_error: str | None = None
    invented_citations: list[str] = field(default_factory=list)
    regenerations: int = 0
    rate_limited: bool = False
    detail: str = ""


@dataclass
class ModelReport:
    model_id: str
    accepts_image: bool
    arbiter: list[RoleResult] = field(default_factory=list)
    vision: list[RoleResult] = field(default_factory=list)
    letter: list[RoleResult] = field(default_factory=list)
    rate_limit_events: int = 0
    error: str | None = None


def list_candidate_models(api_key: str, stable_only: bool = True) -> list[str]:
    """`stable_only` (default): the ListModels API's own `description` field says "Stable"
    for a mature release, and a `*-latest` id is by definition a maintained stable alias --
    this is the only reliable per-model stability signal the API exposes, there's no
    boolean field for it. Needed because this key's catalog lists dozens of preview/
    experimental ids (the skill explicitly says "prefer stable models... may change" --
    benchmarking every preview build would burn free-tier quota on candidates we'd reject
    on sight anyway)."""
    resp = requests.get(LIST_MODELS_URL, params={"key": api_key}, timeout=30)
    resp.raise_for_status()
    models = resp.json().get("models", [])
    candidates = []
    for m in models:
        name = m.get("name", "")  # "models/gemini-2.5-flash"
        model_id = name.split("/", 1)[-1]
        methods = m.get("supportedGenerationMethods", [])
        if "generateContent" not in methods:
            continue
        if any(frag in model_id.lower() for frag in _EXCLUDE_NAME_FRAGMENTS):
            continue
        description = m.get("description", "")
        is_stable = "stable" in description.lower() or model_id.endswith("-latest")
        if stable_only and not is_stable:
            continue
        candidates.append(model_id)
    return sorted(set(candidates))


def _extract_json(text: str) -> dict:
    stripped = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
    if fence:
        stripped = fence.group(1)
    return json.loads(stripped)


_RETRYABLE_EXCEPTIONS = (
    litellm.RateLimitError,
    litellm.ServiceUnavailableError,
    litellm.InternalServerError,
    litellm.APIConnectionError,
)


def _call(model_id: str, messages: list[dict], throttle: _Throttle) -> tuple[str, float, bool]:
    """Returns (content, latency_ms, was_rate_limited). Retries transient failures (429,
    503 "high demand, try again later" -- observed for real against this key, 500s,
    connection drops) up to 3 times before giving up on this one call; a deterministic
    failure (bad request, auth, not found) is not retried and returns empty content
    immediately, exactly as before."""
    for attempt in range(4):
        throttle.wait(model_id)
        start = time.perf_counter()
        try:
            response = litellm.completion(
                model=f"gemini/{model_id}", messages=messages, timeout=60
            )
            latency_ms = (time.perf_counter() - start) * 1000
            return response.choices[0].message.content or "", latency_ms, False
        except _RETRYABLE_EXCEPTIONS:
            latency_ms = (time.perf_counter() - start) * 1000
            if attempt == 3:
                return "", latency_ms, True
            time.sleep(min(5 * (attempt + 1), 20))
        except Exception:  # noqa: BLE001 - a deterministic failure, don't retry it
            latency_ms = (time.perf_counter() - start) * 1000
            return "", latency_ms, False


def _bench_arbiter(model_id: str, throttle: _Throttle) -> list[RoleResult]:
    results = []
    for claim_id in ARBITER_CASE_IDS:
        store = run_claim(claim_id).store
        expected = EXPECTED_RESULTS[claim_id]
        prompt = (
            "You are an insurance claim arbiter. You may ONLY use the EvidenceStore JSON "
            "below -- never invent facts. Output ONLY a JSON object with exactly these "
            'keys: "decision" (one of "covered","not_covered","undetermined"), "route" '
            '(one of "automatic","human_review","fraud_review"), "citations" (list of '
            "evidence_id or clause_id strings that MUST already exist in the EvidenceStore "
            'below), "explanation" (short string). No prose, no markdown fence.\n\n'
            f"EvidenceStore:\n{json.dumps(store.model_dump(mode='json'), ensure_ascii=False)}"
        )
        messages = [{"role": "user", "content": prompt}]
        regenerations = 0
        invented: list[str] = []
        schema_error = None
        passed = False
        rate_limited = False
        latency_ms = 0.0
        for attempt in range(MAX_RETRIES_ON_CITATION_INVALID + 1):
            content, latency_ms, rl = _call(model_id, messages, throttle)
            rate_limited = rate_limited or rl
            if not content:
                schema_error = "empty response (rate limited or error)"
                break
            try:
                parsed = _extract_json(content)
                citations = parsed.get("citations", [])
                invented = invalid_citations(citations, store)
                decision_ok = parsed.get("decision") == expected["coverage_decision"]
                route_ok = parsed.get("route") == expected["route"]
                if invented:
                    regenerations += 1
                    messages.append({"role": "assistant", "content": content})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Invalid: citations {invented} do not exist in the "
                                "EvidenceStore. Regenerate, citing only real ids."
                            ),
                        }
                    )
                    continue
                passed = decision_ok and route_ok
                schema_error = None
                break
            except (json.JSONDecodeError, AttributeError) as exc:
                schema_error = f"{type(exc).__name__}: {exc}"
                break
        results.append(
            RoleResult(
                role="arbiter",
                case_id=claim_id,
                passed=passed,
                latency_ms=latency_ms,
                schema_error=schema_error,
                invented_citations=invented,
                regenerations=regenerations,
                rate_limited=rate_limited,
            )
        )
    return results


def _render_svg_to_png_b64(svg_path: Path) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 480, "height": 360})
        page.goto(svg_path.resolve().as_uri())
        png_bytes = page.screenshot()
        browser.close()
    return base64.b64encode(png_bytes).decode("ascii")


def _bench_vision(model_id: str, throttle: _Throttle) -> list[RoleResult]:
    results = []
    for svg_name, expected in _VISION_EXPECTED.items():
        svg_path = SAMPLE_DIR / svg_name
        b64 = _render_svg_to_png_b64(svg_path)
        prompt = (
            "This is a synthetic car-damage illustration. Reply with ONLY a JSON object: "
            '{"zone": "<damage zone in French, e.g. \'portiere avant gauche\'>", '
            '"severity": "<\'none\' or \'moderate\'>"}. No prose, no markdown fence.'
        )
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"},
                    },
                ],
            }
        ]
        content, latency_ms, rate_limited = _call(model_id, messages, throttle)
        schema_error = None
        passed = False
        if content:
            try:
                parsed = _extract_json(content)
                passed = (
                    parsed.get("zone", "").strip().lower() == expected["zone"]
                    and parsed.get("severity", "").strip().lower() == expected["severity"]
                )
            except (json.JSONDecodeError, AttributeError) as exc:
                schema_error = f"{type(exc).__name__}: {exc}"
        else:
            schema_error = "empty response (rate limited, error, or no image support)"
        results.append(
            RoleResult(
                role="vision",
                case_id=svg_name,
                passed=passed,
                latency_ms=latency_ms,
                schema_error=schema_error,
                rate_limited=rate_limited,
            )
        )
    return results


_FRAUD_PROOF_PHRASES = ("fraude detectee", "fraude confirmee", "preuve de fraude etablie")


def _bench_letter(model_id: str, throttle: _Throttle) -> list[RoleResult]:
    results = []
    for claim_id in LETTER_CASE_IDS:
        decision: Decision = run_claim(claim_id).decision
        prompt = (
            "Ecris une courte lettre de reglement en francais pour un assure, a partir "
            "UNIQUEMENT de cette Decision JSON (ne mentionne rien d'autre). Mentionne la "
            "decision, le montant eligible s'il existe, et les identifiants de clause "
            "cites. Ne jamais presenter un score de fraude comme une preuve ou dire "
            '"fraude detectee". Reponds avec le texte de la lettre seul.\n\n'
            f"Decision:\n{json.dumps(decision.model_dump(mode='json'), ensure_ascii=False)}"
        )
        messages = [{"role": "user", "content": prompt}]
        content, latency_ms, rate_limited = _call(model_id, messages, throttle)
        lowered = content.lower()
        clause_ids = [c for c in decision.citations if not c.startswith("ev-")]
        mentions_decision = decision.decision.replace("_", " ") in lowered or any(
            kw in lowered
            for kw in ("couvert", "pris en charge", "non pris en charge", "en cours")
        )
        mentions_amount = (
            decision.eligible_amount_eur is None
            or f"{decision.eligible_amount_eur:g}" in content
        )
        mentions_clauses = all(cid.lower() in lowered for cid in clause_ids)
        no_accusation = not any(p in lowered for p in _FRAUD_PROOF_PHRASES)
        passed = (
            bool(content)
            and mentions_decision
            and mentions_amount
            and mentions_clauses
            and no_accusation
        )
        results.append(
            RoleResult(
                role="letter",
                case_id=claim_id,
                passed=passed,
                latency_ms=latency_ms,
                schema_error=None if content else "empty response",
                rate_limited=rate_limited,
                detail="" if passed else content[:200],
            )
        )
    return results


def _detect_image_support(model_id: str, throttle: _Throttle) -> bool:
    svg_path = SAMPLE_DIR / "damage-left-side.svg"
    b64 = _render_svg_to_png_b64(svg_path)
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Reply with one word: OK"},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }
    ]
    content, _latency, _rl = _call(model_id, messages, throttle)
    return bool(content)


def _summary(results: list[RoleResult]) -> dict:
    if not results:
        return {"score": 0.0, "mean_latency_ms": 0.0, "p95_latency_ms": 0.0}
    latencies = sorted(r.latency_ms for r in results)
    n = len(latencies)
    p95 = latencies[min(n - 1, int(round(0.95 * (n - 1))))]
    return {
        "score": round(100 * sum(r.passed for r in results) / n, 1),
        "mean_latency_ms": round(sum(latencies) / n, 1),
        "p95_latency_ms": round(p95, 1),
        "schema_errors": sum(1 for r in results if r.schema_error),
        "invented_citations": sum(len(r.invented_citations) for r in results),
        "regenerations": sum(r.regenerations for r in results),
        "rate_limit_events": sum(1 for r in results if r.rate_limited),
    }


def benchmark_model(model_id: str, throttle: _Throttle) -> ModelReport:
    report = ModelReport(model_id=model_id, accepts_image=False)
    try:
        report.accepts_image = _detect_image_support(model_id, throttle)
        report.arbiter = _bench_arbiter(model_id, throttle)
        if report.accepts_image:
            report.vision = _bench_vision(model_id, throttle)
        report.letter = _bench_letter(model_id, throttle)
        report.rate_limit_events = sum(
            1 for r in (report.arbiter + report.vision + report.letter) if r.rate_limited
        )
    except Exception as exc:  # noqa: BLE001 - a model failing must not abort the whole bench
        report.error = f"{type(exc).__name__}: {exc}"
    return report


def _report_to_dict(report: ModelReport) -> dict:
    return {
        "model_id": report.model_id,
        "accepts_image": report.accepts_image,
        "error": report.error,
        "arbiter": _summary(report.arbiter),
        "vision": _summary(report.vision) if report.accepts_image else None,
        "letter": _summary(report.letter),
        "rate_limit_events": report.rate_limit_events,
    }


def _write_markdown(reports: list[dict], path: Path) -> None:
    lines = [
        "# Model benchmark (`/pick-model`)",
        "",
        "Gemini models available to this project's free AI Studio key, benchmarked on 3 "
        "role tasks against the dev set's 4 synthetic cases (never `eval/heldout/`, which "
        "doesn't exist for this project -- these are dev-set numbers, see docs/limits.md).",
        "",
        "| model | image? | arbiter score | arbiter lat (ms) | vision score | letter score | "
        "invented citations | rate limits | error |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in reports:
        vision = r["vision"]
        lines.append(
            f"| {r['model_id']} | {'yes' if r['accepts_image'] else 'no'} | "
            f"{r['arbiter']['score']} | {r['arbiter']['mean_latency_ms']} | "
            f"{vision['score'] if vision else '-'} | {r['letter']['score']} | "
            f"{r['arbiter']['invented_citations']} | {r['rate_limit_events']} | "
            f"{r['error'] or '-'} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> list[dict]:
    import os

    api_key = os.environ.get(API_KEY_ENV)
    if not api_key:
        raise SystemExit(
            f"{API_KEY_ENV} is missing or empty. Put a valid Google AI Studio key in "
            f"your local .env as {API_KEY_ENV}=... and retry."
        )

    throttle = _Throttle(REQUESTS_PER_MINUTE)
    # Not stable_only: the catalog's "Stable" label doesn't guarantee a model is actually
    # reachable with this key (observed: a "Stable" model 404s as deprecated-for-new-users)
    # -- try every name-plausible candidate and let the real API calls be the evidence.
    # A dead model 404s on its very first call (_detect_image_support), before the
    # per-model throttle has delayed anything, so this stays cheap.
    candidates = list_candidate_models(api_key, stable_only=False)
    if not candidates:
        raise SystemExit("No generateContent-capable Gemini models found for this key.")

    reports = [_report_to_dict(benchmark_model(m, throttle)) for m in candidates]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "model-benchmark.json").write_text(
        json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_markdown(reports, RESULTS_DIR / "model-benchmark.md")
    return reports


if __name__ == "__main__":
    for row in main():
        print(json.dumps(row, ensure_ascii=False))
