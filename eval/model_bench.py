"""`/pick-model`: benchmarks every model pulled into the local Ollama server on 3 role
tasks (arbiter, vision, letter) against the dev set's 4 synthetic cases, and writes
results/model-benchmark.json + .md so config/models.yaml's per-role choice is
evidence-based, not guessed.

Local models only: calls go through `vericlaim.llm_client` (loopback Ollama server, no API
key, no cloud). Cost per call is 0 EUR; latency is the real CPU/GPU inference time.

Run: python3 -m eval.model_bench  (needs `ollama serve` running and at least one model
pulled, e.g. `ollama pull qwen2.5:3b`)
"""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from vericlaim import llm_client
from vericlaim.contract.citations import invalid_citations
from vericlaim.ingest import REPO_ROOT
from vericlaim.orchestrator import run_claim
from vericlaim.schemas import Decision

RESULTS_DIR = REPO_ROOT / "results"
SAMPLE_DIR = REPO_ROOT / "data" / "sample-claim"
EXPECTED_RESULTS = {
    r["claim_id"]: r
    for r in json.loads(
        (REPO_ROOT / "data" / "synthetic-dataset" / "expected-results.json").read_text(
            encoding="utf-8"
        )
    )
}

MAX_RETRIES_ON_CITATION_INVALID = 2  # CLAUDE.md rule 2: regenerate, max 2 retries

# Embedding-only models can't chat; skip them instead of counting them as failures.
_EXCLUDE_NAME_FRAGMENTS = ("embed", "bge", "minilm", "rerank")

_VISION_EXPECTED = {
    "damage-left-side.svg": {"zone": "portiere avant gauche", "severity": "moderate"},
    "damage-front-bumper.svg": {"zone": "pare-chocs avant", "severity": "none"},
    "damage-rear-view.svg": {"zone": "arriere", "severity": "none"},
}

ARBITER_CASE_IDS = ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"]
LETTER_CASE_IDS = ["CLM-SYN-001", "CLM-SYN-003"]

_FRAUD_PROOF_PHRASES = ("fraude detectee", "fraude confirmee", "preuve de fraude etablie")


@dataclass
class RoleResult:
    role: str
    case_id: str
    passed: bool
    latency_ms: float
    schema_error: str | None = None
    invented_citations: list[str] = field(default_factory=list)
    regenerations: int = 0
    detail: str = ""


@dataclass
class ModelReport:
    model_id: str
    accepts_image: bool
    license: str = "unknown"
    arbiter: list[RoleResult] = field(default_factory=list)
    vision: list[RoleResult] = field(default_factory=list)
    letter: list[RoleResult] = field(default_factory=list)
    error: str | None = None


def list_candidate_models() -> list[str]:
    return [
        m
        for m in llm_client.installed_models()
        if not any(frag in m.lower() for frag in _EXCLUDE_NAME_FRAGMENTS)
    ]


# Licenses that allow commercial use without a separate agreement. Anything else (e.g. the
# Qwen Research License, non-commercial only) is benchmarked but never picked.
PERMISSIVE_LICENSES = {"Apache-2.0", "MIT"}


def license_name(license_text: str) -> str:
    """Short SPDX-style name for the license text bundled with an Ollama model."""
    lowered = " ".join(license_text.lower().split())
    if "apache license" in lowered and "version 2.0" in lowered:
        return "Apache-2.0"
    if lowered.startswith("mit license") or "permission is hereby granted, free of" in lowered:
        return "MIT"
    if "qwen research license" in lowered:
        return "Qwen-Research (non-commercial)"
    first_line = next((ln.strip() for ln in license_text.splitlines() if ln.strip()), "")
    return first_line[:60] or "unknown"


def _model_info(model_id: str) -> tuple[bool, str]:
    """(accepts image input, license name) from Ollama's /api/show for this model."""
    try:
        info = llm_client._http_json("POST", "/api/show", {"model": model_id})
    except llm_client.LLMUnavailable:
        return False, "unknown"
    license_text = info.get("license", "")
    if isinstance(license_text, list):
        license_text = "\n".join(license_text)
    return "vision" in info.get("capabilities", []), license_name(license_text)


def _call(model_id: str, messages: list[dict]) -> tuple[str, float, str | None]:
    """Returns (content, latency_ms, error). Uncached: the benchmark measures the model."""
    start = time.perf_counter()
    try:
        content = llm_client.chat(model_id, messages)
        return content, (time.perf_counter() - start) * 1000, None
    except llm_client.LLMUnavailable as exc:
        return "", (time.perf_counter() - start) * 1000, str(exc)


def _extract_json(text: str) -> dict:
    stripped = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
    if fence:
        stripped = fence.group(1)
    return json.loads(stripped)


def _bench_arbiter(model_id: str) -> list[RoleResult]:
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
        detail = ""
        total_latency_ms = 0.0
        for _attempt in range(MAX_RETRIES_ON_CITATION_INVALID + 1):
            content, latency_ms, error = _call(model_id, messages)
            total_latency_ms += latency_ms
            if not content:
                schema_error = f"empty response ({error or 'no content'})"
                break
            try:
                parsed = _extract_json(content)
                citations = parsed.get("citations", [])
                invented = invalid_citations(citations, store)
            except (json.JSONDecodeError, AttributeError) as exc:
                schema_error = f"{type(exc).__name__}: {exc}"
                break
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
            passed = (
                parsed.get("decision") == expected["coverage_decision"]
                and parsed.get("route") == expected["route"]
            )
            detail = (
                f"got {parsed.get('decision')}/{parsed.get('route')}, expected "
                f"{expected['coverage_decision']}/{expected['route']}"
            )
            schema_error = None
            break
        results.append(
            RoleResult(
                role="arbiter",
                case_id=claim_id,
                passed=passed,
                latency_ms=total_latency_ms,
                schema_error=schema_error,
                invented_citations=invented,
                regenerations=regenerations,
                detail=detail,
            )
        )
    return results


def _render_svg_to_png_b64(svg_path: Path) -> str:
    """Same rendering as the image agent uses in production (sandboxed <img>, full image),
    so the benchmark measures exactly what the pipeline sends to the model."""
    from vericlaim.agents.image import render_svg_png

    png_bytes = render_svg_png(svg_path)
    if png_bytes is None:
        raise RuntimeError(f"could not render {svg_path.name} (Playwright/Chromium missing?)")
    return base64.b64encode(png_bytes).decode("ascii")


def _bench_vision(model_id: str) -> list[RoleResult]:
    results = []
    for svg_name, expected in _VISION_EXPECTED.items():
        b64 = _render_svg_to_png_b64(SAMPLE_DIR / svg_name)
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
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            }
        ]
        content, latency_ms, error = _call(model_id, messages)
        schema_error = None
        passed = False
        if content:
            try:
                parsed = _extract_json(content)
                passed = (
                    str(parsed.get("zone", "")).strip().lower() == expected["zone"]
                    and str(parsed.get("severity", "")).strip().lower() == expected["severity"]
                )
            except (json.JSONDecodeError, AttributeError) as exc:
                schema_error = f"{type(exc).__name__}: {exc}"
        else:
            schema_error = f"empty response ({error or 'no content'})"
        results.append(
            RoleResult(
                role="vision",
                case_id=svg_name,
                passed=passed,
                latency_ms=latency_ms,
                schema_error=schema_error,
                detail=f"got {content.strip()[:120]!r}, expected {expected}",
            )
        )
    return results


def _bench_letter(model_id: str) -> list[RoleResult]:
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
        content, latency_ms, error = _call(model_id, [{"role": "user", "content": prompt}])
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
            bool(content) and mentions_decision and mentions_amount and mentions_clauses
            and no_accusation
        )
        results.append(
            RoleResult(
                role="letter",
                case_id=claim_id,
                passed=passed,
                latency_ms=latency_ms,
                schema_error=None if content else f"empty response ({error or 'no content'})",
                detail="" if passed else content[:200],
            )
        )
    return results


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
    }


def benchmark_model(model_id: str) -> ModelReport:
    accepts_image, license = _model_info(model_id)
    report = ModelReport(model_id=model_id, accepts_image=accepts_image, license=license)
    try:
        report.arbiter = _bench_arbiter(model_id)
        if report.accepts_image:
            report.vision = _bench_vision(model_id)
        report.letter = _bench_letter(model_id)
    except Exception as exc:  # noqa: BLE001 - a model failing must not abort the whole bench
        report.error = f"{type(exc).__name__}: {exc}"
    return report


def _report_to_dict(report: ModelReport) -> dict:
    return {
        "model_id": report.model_id,
        "accepts_image": report.accepts_image,
        "license": report.license,
        "permissive_license": report.license in PERMISSIVE_LICENSES,
        "error": report.error,
        "arbiter": _summary(report.arbiter),
        "vision": _summary(report.vision) if report.accepts_image else None,
        "letter": _summary(report.letter),
        "cost_eur_per_call": 0.0,
        "cases": [asdict(r) for r in report.arbiter + report.vision + report.letter],
    }


def _write_markdown(reports: list[dict], path: Path) -> None:
    lines = [
        "# Model benchmark (`/pick-model`)",
        "",
        "Local models pulled into Ollama on this machine, benchmarked on 3 role tasks "
        "against the dev set's 4 synthetic cases (dev-set numbers, see docs/limits.md). "
        "Cost is 0 EUR per call (local inference); latency is real local inference time.",
        "",
        "| model | license | image? | arbiter score | arbiter lat (ms) | vision score | "
        "letter score | invented citations | error |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in reports:
        vision = r["vision"]
        lines.append(
            f"| {r['model_id']} | {r['license']} | {'yes' if r['accepts_image'] else 'no'} | "
            f"{r['arbiter']['score']} | {r['arbiter']['mean_latency_ms']} | "
            f"{vision['score'] if vision else '-'} | {r['letter']['score']} | "
            f"{r['arbiter']['invented_citations']} | {r['error'] or '-'} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> list[dict]:
    try:
        candidates = list_candidate_models()
    except llm_client.LLMUnavailable as exc:
        raise SystemExit(f"{exc}\nStart the local server with `ollama serve`.") from exc
    if not candidates:
        raise SystemExit("No local models installed. Pull one, e.g. `ollama pull qwen2.5:3b`.")

    reports = [_report_to_dict(benchmark_model(m)) for m in candidates]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "model-benchmark.json").write_text(
        json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_markdown(reports, RESULTS_DIR / "model-benchmark.md")
    return reports


if __name__ == "__main__":
    for row in main():
        print(json.dumps(row, ensure_ascii=False))
