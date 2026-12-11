"""`make eval` -> `python -m eval.run_eval`. Runs the 4 synthetic-dataset cases plus the 3
PLAN.md perturbations through the real pipeline and writes results/metrics.json +
results/report.md.

**Dev set only.** `data/synthetic-dataset`'s 4 labeled cases are both the demo data and the
only test data this session -- the same ones used throughout development, not a separate
held-out set. No rule, threshold or prompt in this codebase was tuned against a different,
unseen dataset. That is disclosed here and in the written report, rather than presenting
these numbers as held-out generalization (PLAN.md M11, docs/limits.md).

Precision/recall/F1 for fraud are not computed: with 4 labeled cases and 3 risk buckets,
per-class precision/recall would be a near-meaningless ratio of tiny integers. A confusion
matrix (actually counted, not implied) is the honest way to show the same information at
this sample size.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from vericlaim.fraud import REVIEW_THRESHOLD
from vericlaim.ingest import REPO_ROOT
from vericlaim.orchestrator import run_claim
from vericlaim.schemas import Decision, ErrorState

from .perturb import PERTURBATIONS

RESULTS_DIR = REPO_ROOT / "results"
EXPECTED_RESULTS_PATH = REPO_ROOT / "data" / "synthetic-dataset" / "expected-results.json"


def _load_expected_results() -> list[dict]:
    return json.loads(EXPECTED_RESULTS_PATH.read_text(encoding="utf-8"))


def _fraud_bucket(decision: Decision) -> str:
    """low/unknown/high, matching CLAUDE.md's table column -- derived from fields already
    on Decision, not a new schema field. "unknown" is the C-03 (missing evidence) case:
    fraud can't be meaningfully assessed without the repair estimate (CLAUDE.md rule 5)."""
    if "C-03" in decision.citations:
        return "unknown"
    return "high" if decision.fraud_score >= REVIEW_THRESHOLD else "low"


def _case_metrics(expected_results: list[dict]) -> dict:
    rows = []
    confusion: dict[str, dict[str, int]] = {}

    for expected in expected_results:
        claim_id = expected["claim_id"]
        outcome = run_claim(claim_id)
        decision = outcome.decision

        decision_ok = decision.decision == expected["coverage_decision"]
        route_ok = decision.route == expected["route"]
        fraud_bucket = _fraud_bucket(decision)
        fraud_ok = fraud_bucket == expected["fraud_risk"]
        citations_ok = set(expected["required_citations"]) <= set(decision.citations)
        invalid_citation = ErrorState.CITATION_INVALID in decision.error_states

        confusion.setdefault(expected["fraud_risk"], {}).setdefault(fraud_bucket, 0)
        confusion[expected["fraud_risk"]][fraud_bucket] += 1

        rows.append(
            {
                "claim_id": claim_id,
                "decision": decision.decision,
                "decision_expected": expected["coverage_decision"],
                "decision_ok": decision_ok,
                "route": decision.route,
                "route_expected": expected["route"],
                "route_ok": route_ok,
                "fraud_risk": fraud_bucket,
                "fraud_risk_expected": expected["fraud_risk"],
                "fraud_risk_ok": fraud_ok,
                "citations_ok": citations_ok,
                "invalid_citation": invalid_citation,
                "latency_ms": round(sum(step.latency_ms for step in outcome.trace), 3),
            }
        )

    n = len(rows)
    return {
        "cases": rows,
        "decision_accuracy": sum(r["decision_ok"] for r in rows) / n,
        "route_accuracy": sum(r["route_ok"] for r in rows) / n,
        "fraud_confusion_accuracy": sum(r["fraud_risk_ok"] for r in rows) / n,
        "fraud_confusion_matrix": confusion,
        "invalid_citation_rate": sum(r["invalid_citation"] for r in rows) / n,
        "latency_mean_ms": round(statistics.mean(r["latency_ms"] for r in rows), 3),
    }


def _perturbation_metrics() -> list[dict]:
    results = []
    for perturbation in PERTURBATIONS:
        decision = perturbation.run().decision
        error_values = [e.value for e in decision.error_states]

        decision_ok = decision.decision == perturbation.expected_decision
        route_ok = decision.route == perturbation.expected_route
        citation_ok = (
            perturbation.expected_citation is None
            or perturbation.expected_citation in decision.citations
        )
        error_ok = (
            perturbation.expected_error_state is None
            or perturbation.expected_error_state in error_values
        )

        results.append(
            {
                "name": perturbation.name,
                "claim_id": perturbation.claim_id,
                "decision": decision.decision,
                "route": decision.route,
                "error_states": error_values,
                "passed": decision_ok and route_ok and citation_ok and error_ok,
            }
        )
    return results


def _write_report(metrics: dict, report_path: Path) -> None:
    lines = [
        "# VeriClaim -- mini eval bench (M11)",
        "",
        "**Dev set only.** The 4 cases below are `data/synthetic-dataset`'s only labeled "
        "cases -- the same ones used throughout development, not a separate held-out set. "
        "No rule, threshold or prompt in this codebase was tuned against a different, "
        "unseen dataset. Said plainly here rather than presenting these numbers as held-out "
        "generalization (see PLAN.md M11, docs/limits.md).",
        "",
        "## Decision & routing (4 labeled cases)",
        "",
        f"- Decision accuracy: {metrics['decision_accuracy']:.0%}",
        f"- Route accuracy: {metrics['route_accuracy']:.0%}",
        f"- Fraud-risk bucket accuracy: {metrics['fraud_confusion_accuracy']:.0%}",
        f"- Invalid-citation rate: {metrics['invalid_citation_rate']:.0%} (must be 0%)",
        f"- Mean per-claim latency: {metrics['latency_mean_ms']:.2f} ms "
        "(deterministic, offline, in-process Python -- no LLM/network call in this run)",
        "",
        "| claim_id | decision | route | fraud_risk | citations |",
        "| --- | --- | --- | --- | --- |",
    ]
    for case in metrics["cases"]:
        decision_cell = case["decision"] if case["decision_ok"] else (
            f"{case['decision']} (expected {case['decision_expected']})"
        )
        route_cell = case["route"] if case["route_ok"] else (
            f"{case['route']} (expected {case['route_expected']})"
        )
        fraud_cell = case["fraud_risk"] if case["fraud_risk_ok"] else (
            f"{case['fraud_risk']} (expected {case['fraud_risk_expected']})"
        )
        citations_cell = "ok" if case["citations_ok"] else "MISSING REQUIRED CITATION"
        lines.append(
            f"| {case['claim_id']} | {decision_cell} | {route_cell} | {fraud_cell} "
            f"| {citations_cell} |"
        )

    lines += [
        "",
        "### Fraud-risk confusion matrix (expected x predicted, 4 cases)",
        "",
        "| expected \\ predicted | low | unknown | high |",
        "| --- | --- | --- | --- |",
    ]
    for expected_bucket in ("low", "unknown", "high"):
        row = metrics["fraud_confusion_matrix"].get(expected_bucket, {})
        lines.append(
            f"| {expected_bucket} | {row.get('low', 0)} | {row.get('unknown', 0)} "
            f"| {row.get('high', 0)} |"
        )

    lines += [
        "",
        "## Perturbations (dev-set variations of CLM-SYN-001, not a separate held-out set)",
        "",
        "| perturbation | decision | route | error_states | result |",
        "| --- | --- | --- | --- | --- |",
    ]
    for p in metrics["perturbations"]:
        lines.append(
            f"| {p['name']} | {p['decision']} | {p['route']} | "
            f"{', '.join(p['error_states']) or '-'} | {'PASS' if p['passed'] else 'FAIL'} |"
        )

    lines += [
        "",
        "## Known limits (see docs/limits.md)",
        "",
        "- No separate held-out evaluation set this session -- every number above comes "
        "from the same 4 cases used during development.",
        "- Precision/recall/F1 for fraud are not computed at n=4; the confusion matrix "
        "above is the honest representation at this sample size.",
        "- Latency is measured on deterministic, offline, in-process Python with no LLM or "
        "network call -- not representative of a future LLM-enhanced pipeline's latency.",
        "",
    ]
    report_path.write_text("\n".join(lines), encoding="utf-8")


def main(metrics_path: Path | None = None, report_path: Path | None = None) -> dict:
    metrics_path = metrics_path or (RESULTS_DIR / "metrics.json")
    report_path = report_path or (RESULTS_DIR / "report.md")
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    metrics = _case_metrics(_load_expected_results())
    metrics["perturbations"] = _perturbation_metrics()

    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_report(metrics, report_path)
    return metrics


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, ensure_ascii=False))
