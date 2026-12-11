import json

import pytest

from vericlaim.contract.chunker import load_clauses
from vericlaim.contract.citations import citation_supports_value, invalid_citations
from vericlaim.contract.retriever import (
    ContractSignals,
    build_contract_evidence,
    is_collision_covered,
    select_clauses,
)
from vericlaim.ingest import REPO_ROOT
from vericlaim.schemas import ConsistencyInfo, Evidence, EvidenceStore, FraudInfo

EXPECTED_RESULTS = json.loads(
    (REPO_ROOT / "data" / "synthetic-dataset" / "expected-results.json").read_text(
        encoding="utf-8"
    )
)
EXPECTED_BY_CASE = {r["claim_id"]: r for r in EXPECTED_RESULTS}

# incident_type/coverage come straight from claims.json+policies.json. evidence_complete
# is directly observable there too: CLM-SYN-002's attachments list has no repair estimate.
# contradiction_detected is M7's job (cross-checking repair-estimate.txt's shared 1850 EUR
# / 2026-11-18 against each claim's own declared amount/date) — supplied directly here so
# M5 is tested as a pure function of its inputs, independent of M7's existence.
#
# CLM-SYN-004's contradiction_detected is a genuine don't-care for this test: it's declared
# False only because select_clauses() short-circuits on is_collision_covered()==False
# before ever looking at contradiction_detected for a mechanical_failure claim — not because
# SYN-004 is actually free of the same amount/date mismatch against the shared estimate.
_CASE_SIGNALS = {
    "CLM-SYN-001": ContractSignals(
        incident_type="collision",
        coverage=["collision_damage", "theft", "glass"],
        evidence_complete=True,
        contradiction_detected=False,
    ),
    "CLM-SYN-002": ContractSignals(
        incident_type="collision",
        coverage=["collision_damage", "theft", "glass"],
        evidence_complete=False,  # repair estimate attachment is missing
        contradiction_detected=False,
    ),
    "CLM-SYN-003": ContractSignals(
        incident_type="collision",
        coverage=["collision_damage"],
        evidence_complete=True,
        contradiction_detected=True,
    ),
    "CLM-SYN-004": ContractSignals(
        incident_type="mechanical_failure",
        coverage=["third_party_liability"],
        evidence_complete=True,
        contradiction_detected=False,  # don't-care, see module docstring above
    ),
}


def _empty_store(evidences=()) -> EvidenceStore:
    return EvidenceStore(
        claim_id="CLM-X",
        domain="auto",
        evidences=list(evidences),
        fraud=FraudInfo(score=0.0, signals=[]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )


def test_load_clauses_parses_all_five():
    clauses = load_clauses()
    assert set(clauses) == {"C-01", "C-02", "C-03", "C-04", "C-05"}
    assert "Missing evidence does not prove fraud" in clauses["C-03"].text
    assert "deductible" in clauses["C-05"].text.lower()


@pytest.mark.parametrize("claim_id", list(_CASE_SIGNALS))
def test_select_clauses_matches_expected_results_for_each_case(claim_id):
    selected = select_clauses(_CASE_SIGNALS[claim_id])
    required = EXPECTED_BY_CASE[claim_id]["required_citations"]
    assert set(selected) == set(required), f"{claim_id}: {selected} != {required}"


@pytest.mark.parametrize("claim_id", list(_CASE_SIGNALS))
def test_selected_clauses_round_trip_as_valid_citations_once_embedded(claim_id):
    """The full M5 pipeline: select -> embed as contract evidence -> validate as citations,
    exactly as the (not-yet-built) orchestrator/arbiter will use it, with no separate
    file-loaded clauses dict reaching the validator."""
    clauses = load_clauses()
    selected = select_clauses(_CASE_SIGNALS[claim_id])
    contract_evidences = build_contract_evidence(selected, clauses)
    store = _empty_store(contract_evidences)

    assert invalid_citations(selected, store) == []
    assert {e.attributes["clause_id"] for e in contract_evidences} == set(selected)


def test_invalid_citations_rejects_an_invented_clause_id():
    clauses = load_clauses()
    store = _empty_store(build_contract_evidence(["C-01"], clauses))
    assert invalid_citations(["C-01", "C-99"], store) == ["C-99"]


def test_invalid_citations_rejects_an_invented_evidence_id():
    evidence = Evidence(
        evidence_id="ev-form-incident-date", source_type="form", claim="x", confidence=1.0
    )
    store = _empty_store([evidence])
    invalid = invalid_citations(["ev-form-incident-date", "ev-does-not-exist"], store)
    assert invalid == ["ev-does-not-exist"]


def test_invalid_citations_rejects_a_clause_not_embedded_in_the_store():
    # C-02 is a real clause, but this store never embedded it as contract evidence — the
    # validator must not reach for the contract file to "helpfully" accept it anyway.
    clauses = load_clauses()
    store = _empty_store(build_contract_evidence(["C-01"], clauses))
    assert invalid_citations(["C-02"], store) == ["C-02"]


def test_citation_supports_value_checks_the_actual_attribute():
    store = _empty_store(
        [
            Evidence(
                evidence_id="ev-pdf-estimate-amount",
                source_type="pdf",
                claim="x",
                confidence=0.99,
                attributes={"amount_eur": 1850},
            )
        ]
    )
    assert citation_supports_value("ev-pdf-estimate-amount", store, "amount_eur", 1850)
    assert not citation_supports_value("ev-pdf-estimate-amount", store, "amount_eur", 9999)
    assert not citation_supports_value("ev-does-not-exist", store, "amount_eur", 1850)


def test_is_collision_covered_recognizes_both_coverage_vocabularies():
    # The synthetic dataset's English slug and the demo folder's French label mean the
    # same thing; both must be recognized by this one comparison site (see
    # docs/decisions.md, M4, for where this used to diverge across modules).
    assert is_collision_covered("collision", ["collision_damage"])
    assert is_collision_covered("collision", ["dommages collision"])
    assert is_collision_covered("collision", ["DOMMAGES COLLISION", "theft"])
    assert not is_collision_covered("collision", ["theft"])
    assert not is_collision_covered("mechanical_failure", ["collision_damage"])
