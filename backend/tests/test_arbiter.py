import ast
import inspect
import json

import pytest

from vericlaim.agents import document, form, image
from vericlaim.arbiter import decide
from vericlaim.consistency import audit
from vericlaim.contract.chunker import load_clauses
from vericlaim.contract.retriever import ContractSignals, build_contract_evidence, select_clauses
from vericlaim.fraud import FraudFacts, assess
from vericlaim.ingest import REPO_ROOT, load_synthetic_claims
from vericlaim.schemas import ConsistencyInfo, ErrorState, Evidence, EvidenceStore, FraudInfo

EXPECTED_RESULTS = {
    r["claim_id"]: r
    for r in json.loads(
        (REPO_ROOT / "data" / "synthetic-dataset" / "expected-results.json").read_text(
            encoding="utf-8"
        )
    )
}

# stdlib file/IO modules, plus the two vericlaim modules that actually touch the
# filesystem (chunker.load_clauses reads the contract file; ingest.* reads claim/policy
# JSON) -- a direct `from .contract.chunker import ...` wouldn't be caught by the stdlib
# list alone, since its own top-level import name is "contract", not "chunker".
_BANNED_MODULES = {"pathlib", "os", "io", "shutil", "glob", "tempfile", "chunker", "ingest"}


def _build_store(claim_id: str) -> EvidenceStore:
    """Exactly what the orchestrator (M4) will do: run specialists, fraud, consistency,
    embed the selected clauses, then hand the complete store to decide()."""
    claims = load_synthetic_claims()
    claim = claims[claim_id]
    evidences = list(form.run(claim).evidences)
    for attachment in claim.attachments:
        agent = document.run if attachment.source_type == "pdf" else image.run
        evidences.extend(agent(attachment.path).evidences)

    document_evidences = {e.evidence_id: e for e in evidences if e.source_type == "pdf"}
    facts = FraudFacts(
        incident_type=claim.incident_type,
        incident_date=claim.incident_date,
        incident_description=claim.incident_description,
        coverage=claim.policy.coverage if claim.policy else [],
        declared_amount_eur=claim.estimated_amount_eur,
        estimate_amount_eur=(
            document_evidences["ev-pdf-estimate-amount"].attributes["amount_eur"]
            if "ev-pdf-estimate-amount" in document_evidences
            else None
        ),
        estimate_date=(
            document_evidences["ev-pdf-estimate-date"].attributes["date"]
            if "ev-pdf-estimate-date" in document_evidences
            else None
        ),
        policy_effective_from=claim.policy.effective_from if claim.policy else None,
    )
    fraud_info = assess(facts)
    consistency_info = audit(
        EvidenceStore(
            claim_id=claim_id,
            domain="auto",
            evidences=evidences,
            fraud=fraud_info,
            consistency=ConsistencyInfo(status="consistent", issues=[]),
        )
    )

    evidence_complete = "ev-pdf-estimate-amount" in document_evidences
    signals = ContractSignals(
        incident_type=claim.incident_type,
        coverage=claim.policy.coverage if claim.policy else [],
        evidence_complete=evidence_complete,
        contradiction_detected=consistency_info.status == "inconsistent",
    )
    clauses = load_clauses()
    evidences.extend(build_contract_evidence(select_clauses(signals), clauses))

    return EvidenceStore(
        claim_id=claim_id,
        domain="auto",
        evidences=evidences,
        fraud=fraud_info,
        consistency=consistency_info,
    )


@pytest.mark.parametrize("claim_id", list(EXPECTED_RESULTS))
def test_decide_matches_expected_results_for_each_case(claim_id):
    store = _build_store(claim_id)
    decision = decide(store)
    expected = EXPECTED_RESULTS[claim_id]

    assert decision.decision == expected["coverage_decision"]
    assert decision.route == expected["route"]
    assert set(expected["required_citations"]) <= set(decision.citations)
    assert decision.error_states == []


def test_syn_001_eligible_amount_is_estimate_minus_deductible():
    decision = decide(_build_store("CLM-SYN-001"))
    assert decision.eligible_amount_eur == 1550.0


def test_fraud_review_cases_are_marked_needs_human_review():
    decision = decide(_build_store("CLM-SYN-003"))
    assert decision.needs_human_review is True


def test_automatic_covered_case_does_not_need_human_review():
    decision = decide(_build_store("CLM-SYN-001"))
    assert decision.needs_human_review is False


def test_fraud_score_and_signals_pass_through_from_the_store_unmodified():
    store = _build_store("CLM-SYN-003")
    decision = decide(store)
    assert decision.fraud_score == store.fraud.score
    assert decision.fraud_signals == store.fraud.signals


def test_high_fraud_score_alone_routes_to_fraud_review_without_a_consistency_contradiction():
    # fraud.py has 2 signals (vague timing, recently-started policy) that consistency.py
    # has no corresponding cross-check for -- a claim can score >= REVIEW_THRESHOLD while
    # consistency.status stays "consistent". That must still route to fraud_review, not
    # fall through to an automatic approval.
    store = EvidenceStore(
        claim_id="CLM-HIGH-FRAUD",
        domain="auto",
        evidences=[
            Evidence(
                evidence_id="ev-form-incident-type",
                source_type="form",
                claim="x",
                confidence=1.0,
                attributes={"incident_type": "collision"},
            ),
            Evidence(
                evidence_id="ev-form-policy-coverage",
                source_type="form",
                claim="x",
                confidence=1.0,
                attributes={"coverage": ["collision_damage"]},
            ),
            Evidence(
                evidence_id="ev-form-incident-date",
                source_type="form",
                claim="x",
                confidence=1.0,
                attributes={"incident_date": "2026-05-10"},
            ),
            Evidence(
                evidence_id="ev-form-declared-amount",
                source_type="form",
                claim="x",
                confidence=1.0,
                attributes={"amount_eur": 1000},
            ),
            Evidence(
                evidence_id="ev-pdf-estimate-amount",
                source_type="pdf",
                claim="x",
                confidence=0.99,
                attributes={"amount_eur": 1000},
            ),
            Evidence(
                evidence_id="ev-pdf-estimate-date",
                source_type="pdf",
                claim="x",
                confidence=0.95,
                attributes={"date": "2026-05-09"},
            ),
            Evidence(
                evidence_id="ev-clause-c-01",
                source_type="contract",
                claim="x",
                confidence=1.0,
                attributes={"clause_id": "C-01"},
            ),
            Evidence(
                evidence_id="ev-clause-c-04",
                source_type="contract",
                claim="x",
                confidence=1.0,
                attributes={"clause_id": "C-04"},
            ),
        ],
        fraud=FraudInfo(score=0.7, signals=["vague timing", "policy recently started"]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )
    decision = decide(store)
    assert decision.route == "fraud_review"
    assert decision.needs_human_review is True
    assert decision.error_states == []
    assert decision.error_states == []


def test_arbiter_fails_closed_when_the_cited_amount_evidence_stops_supporting_it(monkeypatch):
    # Level 2 of the citation validator (CLAUDE.md rule 2 in full) is tautologically true
    # today -- decide() derives eligible_amount_eur from the exact same attribute
    # citation_supports_value re-checks, so they can never naturally disagree through the
    # real data flow. This proves the wiring is actually connected (not dead code) by
    # forcing the one input that *can* independently vary.
    import vericlaim.arbiter as arbiter_module

    store = _build_store("CLM-SYN-001")
    monkeypatch.setattr(arbiter_module, "citation_supports_value", lambda *a, **k: False)

    decision = decide(store)
    assert decision.error_states == [ErrorState.CITATION_INVALID]
    assert decision.needs_human_review is True


def test_arbiter_rejects_a_citation_that_was_never_embedded_in_the_store():
    # A store where contract evidence was never built (orchestrator bug simulation) --
    # the arbiter must fail closed rather than cite a clause id that isn't backed by
    # anything in the EvidenceStore it was actually given.
    store = EvidenceStore(
        claim_id="CLM-X",
        domain="auto",
        evidences=[
            Evidence(
                evidence_id="ev-form-incident-type",
                source_type="form",
                claim="x",
                confidence=1.0,
                attributes={"incident_type": "collision"},
            ),
            Evidence(
                evidence_id="ev-form-policy-coverage",
                source_type="form",
                claim="x",
                confidence=1.0,
                attributes={"coverage": ["collision_damage"]},
            ),
            Evidence(
                evidence_id="ev-pdf-estimate-amount",
                source_type="pdf",
                claim="x",
                confidence=0.99,
                attributes={"amount_eur": 1000},
            ),
            # No source_type="contract" evidence embedded at all -> C-01/C-05 won't exist.
        ],
        fraud=FraudInfo(score=0.0, signals=[]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )
    decision = decide(store)
    assert decision.error_states == [ErrorState.CITATION_INVALID]
    assert decision.needs_human_review is True
    assert decision.citations == []


def test_decide_runs_unchanged_once_every_raw_file_behind_the_claim_is_gone(tmp_path):
    """The literal M8 'Done when': build the store once, delete the files it came from,
    and confirm decide() -- called again on the SAME store object -- is unaffected. Also
    builds the store from a disposable tmp copy of the sample claim to make the point
    concrete rather than purely structural."""
    import shutil

    sample_dir = REPO_ROOT / "data" / "sample-claim"
    tmp_claim_dir = tmp_path / "sample-claim"
    shutil.copytree(sample_dir, tmp_claim_dir)

    from vericlaim.ingest import load_sample_claim

    claim = load_sample_claim(tmp_claim_dir)
    evidences = list(form.run(claim).evidences)
    for attachment in claim.attachments:
        agent = document.run if attachment.source_type == "pdf" else image.run
        evidences.extend(agent(attachment.path).evidences)

    document_evidences = {e.evidence_id: e for e in evidences if e.source_type == "pdf"}
    facts = FraudFacts(
        incident_type=claim.incident_type,
        incident_date=claim.incident_date,
        incident_description=claim.incident_description,
        coverage=claim.policy.coverage if claim.policy else [],
        declared_amount_eur=claim.estimated_amount_eur,
        estimate_amount_eur=document_evidences["ev-pdf-estimate-amount"].attributes["amount_eur"],
        estimate_date=document_evidences["ev-pdf-estimate-date"].attributes["date"],
        policy_effective_from=claim.policy.effective_from if claim.policy else None,
    )
    fraud_info = assess(facts)
    consistency_info = audit(
        EvidenceStore(
            claim_id=claim.claim_id,
            domain="auto",
            evidences=evidences,
            fraud=fraud_info,
            consistency=ConsistencyInfo(status="consistent", issues=[]),
        )
    )
    signals = ContractSignals(
        incident_type=claim.incident_type,
        coverage=claim.policy.coverage if claim.policy else [],
        evidence_complete=True,
        contradiction_detected=consistency_info.status == "inconsistent",
    )
    clauses = load_clauses()
    evidences.extend(build_contract_evidence(select_clauses(signals), clauses))
    store = EvidenceStore(
        claim_id=claim.claim_id,
        domain="auto",
        evidences=evidences,
        fraud=fraud_info,
        consistency=consistency_info,
    )

    decision_before = decide(store)

    shutil.rmtree(tmp_claim_dir)
    assert not tmp_claim_dir.exists()

    decision_after = decide(store)
    assert decision_after == decision_before


def test_arbiter_module_imports_no_file_or_io_module():
    """Static check on arbiter.py's own import statements -- the literal M8 'Done when'
    ask. Deliberately source-level, not a sys.modules snapshot: other test modules import
    pathlib before this test runs, which would make a runtime snapshot unreliable."""
    import vericlaim.arbiter as arbiter_module

    source = inspect.getsource(arbiter_module)
    tree = ast.parse(source)

    imported_modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_modules.update(alias.name.split("."))
        elif isinstance(node, ast.ImportFrom) and node.module:
            # every dotted segment, not just the first: `from .contract.chunker import x`
            # must flag "chunker", not just the harmless leading "contract".
            imported_modules.update(node.module.split("."))

    banned = imported_modules & _BANNED_MODULES
    assert not banned, f"arbiter.py imports file/IO module(s): {banned}"

    assert "open(" not in source
