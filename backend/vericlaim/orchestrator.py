"""The coordinator is code, not an LLM (CLAUDE.md rule 4): a fixed, static graph —
validate -> specialists (parallel) -> fraud ∥ consistency (parallel) -> clause lookup ->
blind arbiter -> letter. No step is chosen dynamically; every step always runs.

Every step that can plausibly fail on real input (validate, each specialist, fraud,
consistency, clause lookup, arbiter, letter) is wrapped in `_run_traced`, so an exception
there is caught, timed, and recorded rather than crashing the graph; the few plain
`EvidenceStore(...)`/`FraudFacts(...)` constructions in between are not wrapped, because
they only assemble already-validated values coming out of a wrapped step -- there is
nothing in them that can currently raise. Not "every line is caught", but every actual
failure point is.

Deviation from ARCHITECTURE.md's diagram, documented rather than silently dropped
(docs/decisions.md, M4): the diagram shows "contract reasoner" running in parallel with
"fraud aggregator", both before "consistency auditor". Here, clause selection
(contract/retriever.select_clauses) needs to know whether a contradiction was *detected*
to decide whether C-04 applies -- that's consistency's own output -- so clause lookup runs
after consistency, not parallel with fraud. Fraud and consistency themselves don't depend
on each other and do run in parallel.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import arbiter_llm, llm_client
from . import consistency as consistency_module
from . import fraud as fraud_module
from . import letter as letter_module
from .agents import audio, document, form, image
from .arbiter import decide
from .contract.chunker import load_clauses
from .contract.retriever import ContractSignals, build_contract_evidence, select_clauses
from .ingest import (
    Attachment,
    RawClaim,
    inbox_claim_folder,
    load_claim_folder,
    load_sample_claim,
    load_synthetic_claim,
)
from .schemas import (
    ConsistencyInfo,
    Decision,
    ErrorState,
    Evidence,
    EvidenceStore,
    FraudInfo,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = REPO_ROOT / "runs"
LETTERS_DIR = REPO_ROOT / "results" / "letters"

_GENERIC_LETTER_FALLBACK = (
    "Madame, Monsieur,\n\nUne erreur est survenue lors de la generation de ce courrier ; "
    "votre dossier reste transmis pour revue humaine.\n\nL'equipe VeriClaim Mutual"
)


@dataclass
class StepTrace:
    name: str
    status: str  # "ok" | "error"
    latency_ms: float
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "latency_ms": round(self.latency_ms, 3),
            "detail": self.detail,
        }


@dataclass
class ClaimOutcome:
    claim_id: str
    store: EvidenceStore
    decision: Decision
    letter_text: str
    trace: list[StepTrace] = field(default_factory=list)


def _run_traced(name: str, fn, *args, **kwargs):
    """Run a sync step, never letting an exception escape -- the graph always completes.
    Returns (result_or_None, StepTrace). Caller decides the fallback for a None result."""
    start = time.perf_counter()
    try:
        result = fn(*args, **kwargs)
        latency_ms = (time.perf_counter() - start) * 1000
        return result, StepTrace(name=name, status="ok", latency_ms=latency_ms)
    except Exception as exc:  # noqa: BLE001 - intentional: no step may crash the graph
        latency_ms = (time.perf_counter() - start) * 1000
        detail = f"{type(exc).__name__}: {exc}"
        return None, StepTrace(name=name, status="error", latency_ms=latency_ms, detail=detail)


async def _run_specialists(
    claim: RawClaim,
) -> tuple[list[Evidence], list[StepTrace], list[ErrorState]]:
    async def run_form():
        return await asyncio.to_thread(_run_traced, "form", form.run, claim)

    _AGENT_BY_SOURCE_TYPE = {"pdf": document.run, "audio": audio.run}

    async def run_attachment(attachment: Attachment):
        agent_fn = _AGENT_BY_SOURCE_TYPE.get(attachment.source_type, image.run)
        name = f"{attachment.source_type}:{attachment.path.name}"
        return await asyncio.to_thread(_run_traced, name, agent_fn, attachment.path)

    results = await asyncio.gather(
        run_form(), *(run_attachment(a) for a in claim.attachments)
    )

    evidences: list[Evidence] = []
    traces: list[StepTrace] = []
    agent_errors: list[ErrorState] = []
    for result, step_trace in results:
        if result is not None and getattr(result, "evidences", None):
            evidences.extend(result.evidences)
        if result is not None and result.error is not None:
            # The agent itself reported a problem by returning AgentResult(error=...)
            # rather than raising -- _run_traced saw a normal return and marked this step
            # "ok". Rewrite the trace to "error" so a degraded/failed specialist is never
            # silently indistinguishable from a clean one (CLAUDE.md rule 3: invalid
            # outputs stay observable, never silently fixed).
            step_trace = StepTrace(
                name=step_trace.name,
                status="error",
                latency_ms=step_trace.latency_ms,
                detail=f"{result.error.value}: {result.detail}",
            )
            agent_errors.append(result.error)
        elif result is not None and getattr(result, "detail", None):
            # A clean step can still have something worth seeing, e.g. the vision model's
            # answer was rejected and the picture was read by the rules instead (rule 3).
            step_trace = StepTrace(
                name=step_trace.name,
                status=step_trace.status,
                latency_ms=step_trace.latency_ms,
                detail=result.detail,
            )
        traces.append(step_trace)
    return evidences, traces, agent_errors


def _build_fraud_facts(claim: RawClaim, evidences: list[Evidence]) -> fraud_module.FraudFacts:
    by_id = {e.evidence_id: e for e in evidences}
    estimate = by_id.get("ev-pdf-estimate-amount")
    estimate_date_ev = by_id.get("ev-pdf-estimate-date")
    return fraud_module.FraudFacts(
        incident_type=claim.incident_type,
        incident_date=claim.incident_date,
        incident_description=claim.incident_description,
        coverage=claim.policy.coverage if claim.policy else [],
        declared_amount_eur=claim.estimated_amount_eur,
        estimate_amount_eur=estimate.attributes.get("amount_eur") if estimate else None,
        estimate_date=estimate_date_ev.attributes.get("date") if estimate_date_ev else None,
        policy_effective_from=claim.policy.effective_from if claim.policy else None,
    )


async def _run_fraud_and_consistency(
    claim: RawClaim, evidences: list[Evidence]
) -> tuple[FraudInfo, ConsistencyInfo, list[StepTrace]]:
    facts = _build_fraud_facts(claim, evidences)
    # audit() needs a store; fraud/consistency are independent of each other, so the
    # placeholder store handed to audit() carries empty fraud/consistency fields -- it
    # only reads `.evidences` from it, never fraud's own output.
    placeholder_store = EvidenceStore(
        claim_id=claim.claim_id,
        domain=claim.domain,
        evidences=evidences,
        fraud=FraudInfo(score=0.0, signals=[]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )

    fraud_result, consistency_result = await asyncio.gather(
        asyncio.to_thread(_run_traced, "fraud", fraud_module.assess, facts),
        asyncio.to_thread(_run_traced, "consistency", consistency_module.audit, placeholder_store),
    )
    fraud_info, fraud_trace = fraud_result
    consistency_info, consistency_trace = consistency_result

    if fraud_info is None:
        fraud_info = FraudInfo(score=0.0, signals=[])
    if consistency_info is None:
        # Fail toward caution, not toward "consistent", if the auditor itself errors.
        consistency_info = ConsistencyInfo(
            status="ambiguous", issues=["consistency check failed to run"]
        )

    return fraud_info, consistency_info, [fraud_trace, consistency_trace]


def _run_clause_lookup(
    claim: RawClaim,
    evidences: list[Evidence],
    fraud_info: FraudInfo,
    consistency_info: ConsistencyInfo,
) -> tuple[list[Evidence], StepTrace]:
    estimate_present = any(e.evidence_id == "ev-pdf-estimate-amount" for e in evidences)
    signals = ContractSignals(
        incident_type=claim.incident_type,
        coverage=claim.policy.coverage if claim.policy else [],
        evidence_complete=estimate_present,
        # Shared with arbiter.py's decide() via fraud.is_high_risk() -- both must agree,
        # or the arbiter can cite C-04 that this step never embedded as contract evidence.
        contradiction_detected=fraud_module.is_high_risk(fraud_info.score, consistency_info.status),
    )

    def build() -> list[Evidence]:
        clauses = load_clauses()
        selected = select_clauses(signals)
        return build_contract_evidence(selected, clauses)

    result, step_trace = _run_traced("clause_lookup", build)
    # A failure here isn't masked: the arbiter's own citation validator will reject any
    # clause id it cites that never got embedded, and route to human_review/
    # citation_invalid on its own -- see arbiter.py and docs/decisions.md, M8.
    return result or [], step_trace


def _load_claim(claim_ref: str) -> tuple[RawClaim | None, StepTrace]:
    def load() -> RawClaim:
        if claim_ref == "sample" or claim_ref == "CLM-DEMO-001":
            return load_sample_claim()
        folder = inbox_claim_folder(claim_ref)
        if folder is not None:
            return load_claim_folder(folder, expected_id=claim_ref)
        return load_synthetic_claim(claim_ref)

    return _run_traced("validate", load)


def _with_extra_error_states(decision: Decision, extra: list[ErrorState]) -> Decision:
    """Merges specialist-agent-reported errors (M4's fix for the agent-returned-error-
    without-raising gap) into the Decision's own error_states, so a degraded specialist
    stays visible on the final output a human reviewer actually sees -- not just in
    trace.json. Order-preserving, deduplicated; never drops an error the arbiter already
    set (e.g. citation_invalid)."""
    if not extra:
        return decision
    merged = [*decision.error_states]
    for state in extra:
        if state not in merged:
            merged.append(state)
    return decision.model_copy(update={"error_states": merged})


def _decide(store: EvidenceStore) -> Decision:
    """The coordinator decides, in code, which arbiter runs (CLAUDE.md rule 4: that choice
    is never an LLM's own judgment) -- the deterministic `decide()` always, unless
    `VERICLAIM_ARBITER=llm` is explicitly set (`llm_client.role_enabled`), and even then
    falls back to `decide()` when the local model is unavailable (Ollama not running,
    model not pulled). CLAUDE.md rule 7: `make test`/`make run`/`make eval` never need a
    model, and a running local server alone is deliberately not enough to change this."""
    if llm_client.role_enabled("arbiter"):
        try:
            return arbiter_llm.decide_with_llm(store)
        except llm_client.LLMUnavailable:
            pass
    return decide(store)


def _fallback_decision(claim_id: str, error: ErrorState, detail: str) -> Decision:
    return Decision(
        claim_id=claim_id,
        decision="undetermined",
        route="human_review",
        fraud_score=0.0,
        fraud_signals=[],
        eligible_amount_eur=None,
        citations=[],
        confidence=0.0,
        needs_human_review=True,
        explanation=detail,
        error_states=[error],
    )


async def run_claim_async(claim_ref: str) -> ClaimOutcome:
    trace: list[StepTrace] = []

    claim, validate_trace = _load_claim(claim_ref)
    trace.append(validate_trace)

    if claim is None:
        claim_id = claim_ref
        decision = _fallback_decision(
            claim_id,
            ErrorState.INVALID_INPUT,
            f"Dossier invalide ou introuvable ({validate_trace.detail}). "
            f"Transmis pour revue humaine.",
        )
        empty_store = EvidenceStore(
            claim_id=claim_id,
            domain="auto",
            evidences=[],
            fraud=FraudInfo(score=0.0, signals=[]),
            consistency=ConsistencyInfo(status="consistent", issues=[]),
        )
        letter_text, letter_trace = _run_traced(
            "letter", letter_module.draft_letter_enhanced, decision
        )
        trace.append(letter_trace)
        return ClaimOutcome(
            claim_id=claim_id,
            store=empty_store,
            decision=decision,
            letter_text=letter_text or _GENERIC_LETTER_FALLBACK,
            trace=trace,
        )

    evidences, specialist_traces, agent_error_states = await _run_specialists(claim)
    trace.extend(specialist_traces)

    fraud_info, consistency_info, fc_traces = await _run_fraud_and_consistency(claim, evidences)
    trace.extend(fc_traces)

    clause_evidences, clause_trace = _run_clause_lookup(
        claim, evidences, fraud_info, consistency_info
    )
    trace.append(clause_trace)
    evidences = evidences + clause_evidences

    store = EvidenceStore(
        claim_id=claim.claim_id,
        domain=claim.domain,
        evidences=evidences,
        fraud=fraud_info,
        consistency=consistency_info,
    )

    decision_result, arbiter_trace = _run_traced("arbiter", _decide, store)
    trace.append(arbiter_trace)
    decision = decision_result or _fallback_decision(
        claim.claim_id,
        ErrorState.EXTRACTION_FAILED,
        f"Erreur interne lors de l'arbitrage ({arbiter_trace.detail}). "
        f"Transmis pour revue humaine.",
    )

    decision = _with_extra_error_states(decision, agent_error_states)

    letter_text, letter_trace = _run_traced("letter", letter_module.draft_letter_enhanced, decision)
    trace.append(letter_trace)
    letter_text = letter_text or _GENERIC_LETTER_FALLBACK

    return ClaimOutcome(
        claim_id=claim.claim_id,
        store=store,
        decision=decision,
        letter_text=letter_text,
        trace=trace,
    )


def run_claim(claim_ref: str) -> ClaimOutcome:
    return asyncio.run(run_claim_async(claim_ref))


def write_trace(outcome: ClaimOutcome, runs_dir: Path | None = None) -> Path:
    runs_dir = runs_dir or RUNS_DIR
    claim_dir = runs_dir / outcome.claim_id
    claim_dir.mkdir(parents=True, exist_ok=True)
    trace_path = claim_dir / "trace.json"
    trace_path.write_text(
        json.dumps([t.to_dict() for t in outcome.trace], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return trace_path


def write_letter(outcome: ClaimOutcome, letters_dir: Path | None = None) -> Path:
    letters_dir = letters_dir or LETTERS_DIR
    letters_dir.mkdir(parents=True, exist_ok=True)
    letter_path = letters_dir / f"{outcome.claim_id}.txt"
    letter_path.write_text(outcome.letter_text, encoding="utf-8")
    return letter_path
