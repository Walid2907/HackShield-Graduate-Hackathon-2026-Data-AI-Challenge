"""Exports the real pipeline's output as static JSON for the Next.js frontend
(`frontend/src/data/`): the same data `eval/portal.py` renders as static HTML, in
machine-readable form, so the two never silently diverge on what a case "really" contains.

Reads `results/metrics.json` from disk (written by `make eval`), same as `eval/portal.py`
-- not recomputed here, so running the frontend's build doesn't also churn
metrics.json/report.md's latency numbers on every build (see docs/decisions.md, M13).

Run before building/serving the frontend (wired as `predev`/`prebuild` in
frontend/package.json, so `npm run dev`/`npm run build` always see fresh case data -- never
hand-edited, never stale).
"""

from __future__ import annotations

import json
from pathlib import Path

from vericlaim.contract.retriever import clause_evidence_id
from vericlaim.ingest import REPO_ROOT
from vericlaim.orchestrator import ClaimOutcome, run_claim
from vericlaim.schemas import Decision, EvidenceStore

from .portal import _load_metrics

FRONTEND_DATA_DIR = REPO_ROOT / "frontend" / "src" / "data"
CASE_IDS = ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"]


def _citation_text(citation_id: str, store: EvidenceStore) -> str:
    evidence_id = citation_id if citation_id.startswith("ev-") else clause_evidence_id(citation_id)
    evidence = store.get(evidence_id)
    return evidence.claim if evidence is not None else "(introuvable dans l'EvidenceStore)"


def _serialize_citation(citation_id: str, store: EvidenceStore) -> dict:
    return {
        "id": citation_id,
        "kind": "evidence" if citation_id.startswith("ev-") else "clause",
        "text": _citation_text(citation_id, store),
    }


def _serialize_case(outcome: ClaimOutcome) -> dict:
    decision: Decision = outcome.decision
    return {
        "claimId": outcome.claim_id,
        "decision": decision.decision,
        "route": decision.route,
        "fraudScore": decision.fraud_score,
        "fraudSignals": decision.fraud_signals,
        "eligibleAmountEur": decision.eligible_amount_eur,
        "confidence": decision.confidence,
        "needsHumanReview": decision.needs_human_review,
        "explanation": decision.explanation,
        "errorStates": [e.value for e in decision.error_states],
        "citations": [_serialize_citation(cid, outcome.store) for cid in decision.citations],
        "trace": [
            {
                "name": step.name,
                "status": step.status,
                "latencyMs": step.latency_ms,
                "detail": step.detail,
            }
            for step in outcome.trace
        ],
        "letter": outcome.letter_text,
        "evidences": [
            {
                "id": e.evidence_id,
                "sourceType": e.source_type,
                "sourceRef": e.source_ref,
                "claim": e.claim,
                "confidence": e.confidence,
            }
            for e in outcome.store.evidences
        ],
    }


def main(output_dir: Path | None = None) -> Path:
    output_dir = output_dir or FRONTEND_DATA_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    metrics = _load_metrics()
    cases = [_serialize_case(run_claim(claim_id)) for claim_id in CASE_IDS]

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "cases.json").write_text(
        json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return output_dir


if __name__ == "__main__":
    path = main()
    print(f"wrote {path / 'metrics.json'} and {path / 'cases.json'}")
