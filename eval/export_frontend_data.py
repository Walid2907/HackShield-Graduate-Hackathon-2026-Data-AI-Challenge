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
import shutil
from pathlib import Path

from vericlaim.contract.retriever import clause_evidence_id
from vericlaim.ingest import REPO_ROOT, RawClaim, load_synthetic_claim
from vericlaim.orchestrator import ClaimOutcome, run_claim
from vericlaim.schemas import Decision, EvidenceStore

from .portal import _load_metrics

FRONTEND_DATA_DIR = REPO_ROOT / "frontend" / "src" / "data"
# The synthetic attachments (SVG drawings, text quote) are copied here so the portal can
# show judges exactly what each policyholder sent. Synthetic files only -- never VehiDE/CarDD.
FRONTEND_FILES_DIR = REPO_ROOT / "frontend" / "public" / "pieces"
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


def _serialize_attachment(path: Path, source_type: str, files_dir: Path | None) -> dict:
    if files_dir is not None:
        files_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, files_dir / path.name)
    is_text = path.suffix.lower() in {".txt", ".md"}
    return {
        "name": path.name,
        "kind": source_type,
        "url": f"/pieces/{path.name}",
        "text": path.read_text(encoding="utf-8") if is_text else None,
    }


def _serialize_input(raw: RawClaim, files_dir: Path | None) -> dict:
    """What the policyholder submitted, before any processing (shown as-is in the portal)."""
    policy = raw.policy
    return {
        "policyId": policy.policy_id if policy else None,
        "coverage": policy.coverage if policy else [],
        "deductibleEur": policy.deductible_eur if policy else None,
        "incidentDate": raw.incident_date,
        "incidentType": raw.incident_type,
        "description": raw.incident_description,
        "declaredAmountEur": raw.estimated_amount_eur,
        "attachments": [
            _serialize_attachment(a.path, a.source_type, files_dir) for a in raw.attachments
        ],
    }


def _serialize_case(
    outcome: ClaimOutcome, raw: RawClaim | None = None, files_dir: Path | None = None
) -> dict:
    decision: Decision = outcome.decision
    return {
        "input": _serialize_input(raw, files_dir) if raw is not None else None,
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


def main(output_dir: Path | None = None, files_dir: Path | None = None) -> Path:
    output_dir = output_dir or FRONTEND_DATA_DIR
    files_dir = files_dir or (FRONTEND_FILES_DIR if output_dir == FRONTEND_DATA_DIR else None)
    output_dir.mkdir(parents=True, exist_ok=True)

    metrics = _load_metrics()
    cases = [
        _serialize_case(run_claim(claim_id), load_synthetic_claim(claim_id), files_dir)
        for claim_id in CASE_IDS
    ]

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
