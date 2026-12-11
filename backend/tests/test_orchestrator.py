import json

import pytest

from vericlaim.ingest import REPO_ROOT
from vericlaim.orchestrator import run_claim, write_trace
from vericlaim.schemas import ErrorState

EXPECTED_RESULTS = {
    r["claim_id"]: r
    for r in json.loads(
        (REPO_ROOT / "data" / "synthetic-dataset" / "expected-results.json").read_text(
            encoding="utf-8"
        )
    )
}


@pytest.mark.parametrize("claim_id", list(EXPECTED_RESULTS))
def test_run_claim_matches_expected_results_end_to_end(claim_id):
    outcome = run_claim(claim_id)
    expected = EXPECTED_RESULTS[claim_id]

    assert outcome.decision.decision == expected["coverage_decision"]
    assert outcome.decision.route == expected["route"]
    assert set(expected["required_citations"]) <= set(outcome.decision.citations)
    assert outcome.decision.error_states == []
    assert outcome.letter_text.startswith("Madame, Monsieur,")
    assert all(step.status == "ok" for step in outcome.trace)


def test_run_claim_on_the_sample_claim_is_covered():
    outcome = run_claim("sample")
    assert outcome.decision.decision == "covered"
    assert outcome.decision.route == "automatic"
    assert outcome.decision.eligible_amount_eur == 1550.0
    assert outcome.store.consistency.status == "consistent"
    assert "1550 EUR" in outcome.letter_text


def test_sample_claim_coverage_evidence_stays_in_its_original_french_label():
    # The French label ("dommages collision") must be recognized for coverage matching
    # without leaking the English slug into human-readable evidence text.
    outcome = run_claim("sample")
    coverage_evidence = outcome.store.get("ev-form-policy-coverage")
    assert coverage_evidence.attributes["coverage"] == ["dommages collision"]
    assert "dommages collision" in coverage_evidence.claim
    assert "collision_damage" not in coverage_evidence.claim


def test_high_fraud_score_alone_reaches_fraud_review_end_to_end_without_citation_invalid(
    monkeypatch,
):
    # Regression for a real bug the reviewer subagent caught: orchestrator.py's
    # clause_lookup step and arbiter.py's decide() each independently computed
    # "contradiction_detected", and diverged for a fraud-score-only case (consistency
    # stays "consistent", only the fraud score crosses REVIEW_THRESHOLD) -- the arbiter
    # tried to cite C-04 that clause_lookup never embedded, and correctly but uselessly
    # rejected its own citation. Both now share fraud.is_high_risk().
    import vericlaim.orchestrator as orchestrator_module
    from vericlaim.schemas import FraudInfo

    def fake_assess(facts):
        return FraudInfo(score=0.9, signals=["forced high fraud score for this test"])

    monkeypatch.setattr(orchestrator_module.fraud_module, "assess", fake_assess)

    outcome = run_claim("CLM-SYN-001")

    assert outcome.decision.route == "fraud_review"
    assert outcome.decision.error_states == []
    assert "C-04" in outcome.decision.citations


def test_unknown_claim_id_yields_a_routed_decision_not_a_crash():
    outcome = run_claim("CLM-DOES-NOT-EXIST")
    assert outcome.decision.route == "human_review"
    assert outcome.decision.error_states == [ErrorState.INVALID_INPUT]
    assert outcome.trace[0].name == "validate"
    assert outcome.trace[0].status == "error"
    assert outcome.letter_text  # the graph still produces a letter, not a crash


def test_killing_the_document_agent_still_yields_a_decision_routed_to_human_review(
    monkeypatch,
):
    """The literal M4 'Done when': force one agent to fail; the graph must still complete
    with needs_human_review, and the trace must name the failed step. CLM-SYN-001 is
    normally covered/automatic -- document evidence is load-bearing for evidence_complete,
    so killing it must flip the outcome to human_review via C-03, not just degrade silently."""
    import vericlaim.agents.document as document_module

    def exploding_run(path):
        raise RuntimeError("simulated document agent crash")

    monkeypatch.setattr(document_module, "run", exploding_run)

    outcome = run_claim("CLM-SYN-001")

    assert outcome.decision.route == "human_review"
    assert outcome.decision.needs_human_review is True
    assert outcome.decision.error_states == []  # a routed decision, not a rejected one

    failed_steps = [t for t in outcome.trace if t.status == "error"]
    assert any("repair-estimate.txt" in t.name for t in failed_steps)
    assert all("simulated document agent crash" in t.detail for t in failed_steps)


def test_killing_the_fraud_step_does_not_crash_the_graph(monkeypatch):
    import vericlaim.orchestrator as orchestrator_module

    def exploding_assess(facts):
        raise RuntimeError("simulated fraud crash")

    monkeypatch.setattr(orchestrator_module.fraud_module, "assess", exploding_assess)

    outcome = run_claim("CLM-SYN-001")

    assert outcome.decision is not None
    assert any(t.name == "fraud" and t.status == "error" for t in outcome.trace)
    # fraud failing falls back to score=0.0 -- it must not silently become "high risk",
    # but it also must not crash the run.
    assert outcome.decision.fraud_score == 0.0


def test_write_trace_writes_a_named_json_file_per_step(tmp_path):
    outcome = run_claim("CLM-SYN-003")
    trace_path = write_trace(outcome, runs_dir=tmp_path)

    assert trace_path.exists()
    data = json.loads(trace_path.read_text(encoding="utf-8"))
    names = {entry["name"] for entry in data}
    assert "arbiter" in names
    assert "consistency" in names
    for entry in data:
        assert "status" in entry
        assert "latency_ms" in entry
