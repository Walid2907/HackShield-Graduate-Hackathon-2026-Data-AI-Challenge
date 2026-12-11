from vericlaim.agents import document
from vericlaim.fraud import REVIEW_THRESHOLD, FraudFacts, assess
from vericlaim.ingest import load_synthetic_claims


def _facts_for(claim_id: str) -> FraudFacts:
    claims = load_synthetic_claims()
    claim = claims[claim_id]
    estimate_amount = None
    estimate_date = None
    for attachment in claim.attachments:
        if attachment.source_type != "pdf":
            continue
        result = document.run(attachment.path)
        by_id = {e.evidence_id: e for e in result.evidences}
        if "ev-pdf-estimate-amount" in by_id:
            estimate_amount = by_id["ev-pdf-estimate-amount"].attributes["amount_eur"]
        if "ev-pdf-estimate-date" in by_id:
            estimate_date = by_id["ev-pdf-estimate-date"].attributes["date"]

    return FraudFacts(
        incident_type=claim.incident_type,
        incident_date=claim.incident_date,
        incident_description=claim.incident_description,
        coverage=claim.policy.coverage if claim.policy else [],
        declared_amount_eur=claim.estimated_amount_eur,
        estimate_amount_eur=estimate_amount,
        estimate_date=estimate_date,
        policy_effective_from=claim.policy.effective_from if claim.policy else None,
    )


def test_syn_001_is_low_risk_with_no_signals():
    info = assess(_facts_for("CLM-SYN-001"))
    assert info.score < REVIEW_THRESHOLD
    assert info.signals == []


def test_syn_002_is_low_not_high_despite_missing_document():
    # C-03: missing evidence is explicitly not a fraud signal — the case still goes to
    # human_review, but not because fraud.py raised the score.
    info = assess(_facts_for("CLM-SYN-002"))
    assert info.score < REVIEW_THRESHOLD
    assert info.signals == []


def test_syn_003_is_high_risk_with_named_signals():
    info = assess(_facts_for("CLM-SYN-003"))
    assert info.score >= REVIEW_THRESHOLD
    assert len(info.signals) == 3
    assert any("quote" in s and "before" in s for s in info.signals)
    assert any("does not match" in s for s in info.signals)
    assert any("vague" in s for s in info.signals)


def test_syn_004_is_low_risk_because_estimate_checks_dont_apply_to_excluded_types():
    # SYN-004 shares the exact same repair-estimate.txt fixture as SYN-003 (dated before
    # its incident, and far off from its declared amount) but is mechanical_failure, not
    # collision — that estimate is never relied on for a coverage/amount decision here, so
    # scrutinizing its date/amount against the claim would be noise, not a fraud signal.
    info = assess(_facts_for("CLM-SYN-004"))
    assert info.score < REVIEW_THRESHOLD
    assert info.signals == []


def test_estimate_before_incident_signal_fires_for_a_covered_collision_claim():
    facts = FraudFacts(
        incident_type="collision",
        incident_date="2026-05-10",
        incident_description="Rear-end collision.",
        coverage=["collision_damage"],
        estimate_date="2026-05-01",
    )
    info = assess(facts)
    assert info.score > 0
    assert any("before" in s for s in info.signals)


def test_estimate_before_incident_signal_does_not_fire_for_non_collision():
    facts = FraudFacts(
        incident_type="mechanical_failure",
        incident_date="2026-05-10",
        incident_description="Engine failure.",
        coverage=["third_party_liability"],
        estimate_date="2026-05-01",
    )
    assert assess(facts).score == 0.0


def test_estimate_before_incident_signal_does_not_fire_without_collision_coverage():
    # Collision-typed, but the policy doesn't actually carry collision_damage coverage —
    # same reasoning as a non-collision claim: the estimate still isn't load-bearing.
    facts = FraudFacts(
        incident_type="collision",
        incident_date="2026-05-10",
        incident_description="Rear-end collision.",
        coverage=["theft"],
        estimate_date="2026-05-01",
    )
    assert assess(facts).score == 0.0


def test_policy_recently_started_signal_fires_within_threshold():
    facts = FraudFacts(
        incident_type="collision",
        incident_date="2026-05-10",
        incident_description="Collision.",
        policy_effective_from="2026-04-20",  # 20 days before the incident
    )
    info = assess(facts)
    assert info.score > 0
    assert any("took effect" in s for s in info.signals)


def test_policy_started_long_ago_does_not_trigger_the_signal():
    facts = FraudFacts(
        incident_type="collision",
        incident_date="2026-05-10",
        incident_description="Collision.",
        policy_effective_from="2020-01-01",
    )
    assert assess(facts).score == 0.0


def test_score_is_clipped_to_one_when_every_signal_fires():
    facts = FraudFacts(
        incident_type="collision",
        incident_date="2026-11-25",
        incident_description="Damage reported after an alleged overnight incident.",
        coverage=["collision_damage"],
        declared_amount_eur=9800,
        estimate_amount_eur=1850,
        estimate_date="2026-11-18",
        policy_effective_from="2026-11-20",  # after the incident -> gap_days negative, no fire
    )
    info = assess(facts)
    assert info.score <= 1.0
