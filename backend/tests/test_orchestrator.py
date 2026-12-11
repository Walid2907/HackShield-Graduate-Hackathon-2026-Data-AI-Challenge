import json

import pytest

from vericlaim.ingest import REPO_ROOT, Attachment
from vericlaim.orchestrator import run_claim, write_trace
from vericlaim.schemas import Decision, ErrorState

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
    assert outcome.letter_text.startswith("Dear policyholder,")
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


def test_perturbation_removed_attachment_routes_to_human_review(monkeypatch):
    """M10 perturbation 1/3: CLM-SYN-001 is normally covered/automatic. Strip its repair
    estimate attachment (not by crashing the agent, but by actually removing it from the
    claim's attachment list, as a real missing-document submission would look) and the
    outcome must match the shape of CLM-SYN-002 (missing evidence -> C-03 -> human_review),
    never a fraud signal (CLAUDE.md rule 5 / clause C-03: missing evidence is not fraud)."""
    import vericlaim.orchestrator as orchestrator_module

    real_load = orchestrator_module.load_synthetic_claim

    def load_without_estimate(claim_id, dataset_dir=None):
        claim = real_load(claim_id, dataset_dir)
        claim.attachments = [a for a in claim.attachments if a.source_type != "pdf"]
        return claim

    monkeypatch.setattr(orchestrator_module, "load_synthetic_claim", load_without_estimate)

    outcome = run_claim("CLM-SYN-001")

    assert outcome.decision.decision == "undetermined"
    assert outcome.decision.route == "human_review"
    assert "C-03" in outcome.decision.citations
    assert outcome.decision.needs_human_review is True
    assert outcome.decision.fraud_score == 0.0
    assert outcome.decision.fraud_signals == []
    assert outcome.decision.error_states == []


def test_perturbation_shifted_incident_date_adds_a_fraud_signal_and_flips_route(monkeypatch):
    """M10 perturbation 2/3: shift CLM-SYN-001's incident date to after its repair estimate
    (normally the estimate is dated after the incident, which is the ordinary turnaround).
    This both fires fraud.py's estimate-before-incident signal and makes consistency.py
    flag the same date pair -> coverage itself doesn't flip (the fraud score alone stays
    under REVIEW_THRESHOLD), but the ambiguous consistency routes it to human_review instead
    of automatic -- a risk signal changing the route without ever being treated as proof."""
    import vericlaim.orchestrator as orchestrator_module

    real_load = orchestrator_module.load_synthetic_claim

    def load_with_shifted_date(claim_id, dataset_dir=None):
        claim = real_load(claim_id, dataset_dir)
        claim.incident_date = "2026-11-25"
        return claim

    monkeypatch.setattr(orchestrator_module, "load_synthetic_claim", load_with_shifted_date)

    outcome = run_claim("CLM-SYN-001")

    assert outcome.decision.decision == "covered"
    assert outcome.decision.route == "human_review"
    assert outcome.decision.needs_human_review is True
    assert outcome.decision.fraud_score == pytest.approx(0.4)
    assert any("before" in s for s in outcome.decision.fraud_signals)
    assert outcome.store.consistency.status == "ambiguous"
    assert outcome.decision.error_states == []


def test_perturbation_invented_citation_is_rejected_end_to_end(monkeypatch):
    """M10 perturbation 3/3: force the arbiter to cite a clause id ("C-99") that the
    orchestrator's clause-lookup step never embedded as evidence -- simulating an invented
    citation reaching the arbiter. Run through the real graph (run_claim), not a hand-built
    store, to prove the citation validator fails closed end-to-end (CLAUDE.md rule 2):
    rejected explicitly, routed to human_review, never silently fixed."""
    import vericlaim.arbiter as arbiter_module

    real_select_clauses = arbiter_module.select_clauses

    def inventing_select_clauses(signals):
        return [*real_select_clauses(signals), "C-99"]

    monkeypatch.setattr(arbiter_module, "select_clauses", inventing_select_clauses)

    outcome = run_claim("CLM-SYN-001")

    assert outcome.decision.error_states == [ErrorState.CITATION_INVALID]
    assert outcome.decision.route == "human_review"
    assert outcome.decision.needs_human_review is True
    assert outcome.decision.citations == []


def test_corrupted_image_attachment_is_not_silently_dropped(monkeypatch, tmp_path):
    """Regression for a real bug: image.run() correctly returns AgentResult(error=
    LOW_QUALITY) for an unreadable SVG, but _run_specialists only marked a step "error"
    when the agent *raised* -- a normal return with no evidence was recorded as "ok" and
    the claim resolved exactly as if the photo had never been attached. CLAUDE.md rule 3:
    invalid outputs must stay observable, never silently fixed. The decision itself is
    allowed to stay "covered" (the image is supplementary evidence, not load-bearing for
    coverage/amount), but the degraded step must be visible in both the trace and the
    Decision's own error_states -- not indistinguishable from a clean run."""
    bad_svg = tmp_path / "corrupted.svg"
    bad_svg.write_text("<svg><unclosed", encoding="utf-8")

    import vericlaim.orchestrator as orchestrator_module

    real_load = orchestrator_module.load_synthetic_claim

    def load_with_corrupted_image(claim_id, dataset_dir=None):
        claim = real_load(claim_id, dataset_dir)
        claim.attachments = [a for a in claim.attachments if a.source_type != "image"] + [
            Attachment(source_type="image", path=bad_svg)
        ]
        return claim

    monkeypatch.setattr(orchestrator_module, "load_synthetic_claim", load_with_corrupted_image)

    outcome = run_claim("CLM-SYN-001")

    assert outcome.decision.decision == "covered"
    assert outcome.decision.route == "automatic"
    assert outcome.decision.error_states == [ErrorState.LOW_QUALITY]

    image_steps = [t for t in outcome.trace if t.name.startswith("image:")]
    assert len(image_steps) == 1
    assert image_steps[0].status == "error"
    assert "corrupted.svg" in image_steps[0].detail


def test_audio_attachment_is_routed_to_its_own_agent_not_image(monkeypatch, tmp_path):
    """Audio is a recognized source_type (CLAUDE.md's Stack section lists it as optional
    input; schemas.SourceType includes "audio") but the audio agent is BONUS/deferred
    (PLAN.md, docs/limits.md) -- no audio data exists yet. A .wav attachment must still
    not crash the graph, and must degrade with an honest "audio agent not implemented"
    detail rather than being silently funneled into image.run's raster-image path, which
    would report a misleading "raster image analysis not implemented" for a file that was
    never an image (CLAUDE.md rule 3: stay observable, never silently papered over)."""
    fake_audio = tmp_path / "declaration.wav"
    fake_audio.write_bytes(b"not a real wav file")

    import vericlaim.orchestrator as orchestrator_module

    real_load = orchestrator_module.load_synthetic_claim

    def load_with_audio_attachment(claim_id, dataset_dir=None):
        claim = real_load(claim_id, dataset_dir)
        claim.attachments = [*claim.attachments, Attachment(source_type="audio", path=fake_audio)]
        return claim

    monkeypatch.setattr(orchestrator_module, "load_synthetic_claim", load_with_audio_attachment)

    outcome = run_claim("CLM-SYN-001")

    assert ErrorState.EXTRACTION_FAILED in outcome.decision.error_states

    audio_steps = [t for t in outcome.trace if t.name.startswith("audio:")]
    assert len(audio_steps) == 1
    assert audio_steps[0].status == "error"
    assert "audio agent not implemented" in audio_steps[0].detail
    assert "raster image" not in audio_steps[0].detail


def test_example_decision_file_matches_a_live_run_of_syn_001():
    """results/example-decision.json (the RESULTS_EXPECTATIONS.md deliverable) must not be
    a hand-typed file that silently drifts from the real pipeline: it has to validate as a
    Decision and match what run_claim("CLM-SYN-001") actually produces today."""
    path = REPO_ROOT / "results" / "example-decision.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    decision = Decision.model_validate(data)

    live = run_claim("CLM-SYN-001").decision
    assert decision == live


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
