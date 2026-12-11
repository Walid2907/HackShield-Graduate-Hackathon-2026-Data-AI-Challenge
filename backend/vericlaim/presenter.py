"""Turns a pipeline run into the JSON the review portal displays. Shared by the static
export (eval/export_frontend_data.py) and the local API (api.py), so the site shows the
same thing whether a claim was exported at build time or submitted live.

Presentation only: it reads a finished ClaimOutcome and the claim as submitted, and never
changes a decision."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .contract.retriever import clause_evidence_id
from .fraud import REVIEW_THRESHOLD
from .ingest import (
    IngestionError,
    RawClaim,
    inbox_claim_folder,
    load_claim_folder,
    load_sample_claim,
    load_synthetic_claim,
)
from .orchestrator import ClaimOutcome
from .schemas import Decision, EvidenceStore

# (claim_id, attachment path) -> URL the browser can load the file from.
FileUrl = Callable[[str, Path], str]

_TEXT_SUFFIXES = {".txt", ".md"}


def fraud_risk_level(decision: Decision) -> str:
    """low/unknown/high, matching CLAUDE.md's table column -- derived from fields already
    on Decision, not a new schema field. "unknown" is the C-03 (missing evidence) case:
    fraud can't be meaningfully assessed without the repair estimate (CLAUDE.md rule 5)."""
    if "C-03" in decision.citations:
        return "unknown"
    return "high" if decision.fraud_score >= REVIEW_THRESHOLD else "low"


def load_submitted_claim(claim_ref: str) -> RawClaim | None:
    """The claim as submitted, resolved the same way the orchestrator resolves it; None if
    it cannot be loaded (the run itself then carries the invalid_input state)."""
    try:
        if claim_ref in ("sample", "CLM-DEMO-001"):
            return load_sample_claim()
        folder = inbox_claim_folder(claim_ref)
        if folder is not None:
            return load_claim_folder(folder, expected_id=claim_ref)
        return load_synthetic_claim(claim_ref)
    except IngestionError:
        return None


def _citation(citation_id: str, store: EvidenceStore) -> dict:
    evidence_id = citation_id if citation_id.startswith("ev-") else clause_evidence_id(citation_id)
    evidence = store.get(evidence_id)
    return {
        "id": citation_id,
        "kind": "evidence" if citation_id.startswith("ev-") else "clause",
        "text": evidence.claim if evidence is not None else "(introuvable dans l'EvidenceStore)",
    }


def claim_input(raw: RawClaim, file_url: FileUrl) -> dict:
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
            {
                "name": a.path.name,
                "kind": a.source_type,
                "url": file_url(raw.claim_id, a.path),
                "text": (
                    a.path.read_text(encoding="utf-8", errors="replace")
                    if a.path.suffix.lower() in _TEXT_SUFFIXES
                    else None
                ),
            }
            for a in raw.attachments
        ],
    }


def case_view(outcome: ClaimOutcome, raw: RawClaim | None, file_url: FileUrl) -> dict:
    decision = outcome.decision
    return {
        "claimId": outcome.claim_id,
        "input": claim_input(raw, file_url) if raw is not None else None,
        "decision": decision.decision,
        "route": decision.route,
        "fraudScore": decision.fraud_score,
        "fraudRisk": fraud_risk_level(decision),
        "fraudSignals": decision.fraud_signals,
        "eligibleAmountEur": decision.eligible_amount_eur,
        "confidence": decision.confidence,
        "needsHumanReview": decision.needs_human_review,
        "explanation": decision.explanation,
        "errorStates": [e.value for e in decision.error_states],
        "citations": [_citation(cid, outcome.store) for cid in decision.citations],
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
