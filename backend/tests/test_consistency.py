from vericlaim.agents import document, form
from vericlaim.consistency import audit
from vericlaim.ingest import load_synthetic_claims
from vericlaim.schemas import ConsistencyInfo, Evidence, EvidenceStore, FraudInfo


def _store_for(claim_id: str) -> EvidenceStore:
    claims = load_synthetic_claims()
    claim = claims[claim_id]
    evidences = list(form.run(claim).evidences)
    for attachment in claim.attachments:
        if attachment.source_type == "pdf":
            evidences.extend(document.run(attachment.path).evidences)
    return EvidenceStore(
        claim_id=claim_id,
        domain="auto",
        evidences=evidences,
        fraud=FraudInfo(score=0.0, signals=[]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )


def test_syn_001_is_consistent():
    info = audit(_store_for("CLM-SYN-001"))
    assert info.status == "consistent"
    assert info.issues == []


def test_syn_002_is_consistent_despite_missing_document():
    # No pdf evidence exists at all for this claim; the date/amount checks must simply
    # skip (nothing to compare), not treat the absence as an inconsistency.
    info = audit(_store_for("CLM-SYN-002"))
    assert info.status == "consistent"
    assert info.issues == []


def test_syn_003_is_inconsistent_with_issues_naming_the_conflicting_evidence_ids():
    info = audit(_store_for("CLM-SYN-003"))
    assert info.status == "inconsistent"
    assert len(info.issues) == 2
    assert any(
        "ev-pdf-estimate-date" in issue and "ev-form-incident-date" in issue
        for issue in info.issues
    )
    assert any(
        "ev-form-declared-amount" in issue and "ev-pdf-estimate-amount" in issue
        for issue in info.issues
    )


def test_syn_004_is_consistent_because_estimate_checks_dont_apply_to_excluded_types():
    # Shares the same repair-estimate.txt as SYN-003 (dated before its incident, far off
    # from its declared amount) but is mechanical_failure -> that estimate is never relied
    # on for this claim's decision, so it must not be flagged as an inconsistency.
    info = audit(_store_for("CLM-SYN-004"))
    assert info.status == "consistent"
    assert info.issues == []


def _empty_store(evidences) -> EvidenceStore:
    return EvidenceStore(
        claim_id="CLM-X",
        domain="auto",
        evidences=evidences,
        fraud=FraudInfo(score=0.0, signals=[]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )


def test_type_vs_coverage_mismatch_is_flagged_as_ambiguous():
    evidences = [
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
            attributes={"coverage": ["theft"]},  # no collision_damage
        ),
    ]
    info = audit(_empty_store(evidences))
    assert info.status == "ambiguous"
    assert len(info.issues) == 1
    assert "ev-form-incident-type" in info.issues[0]
    assert "ev-form-policy-coverage" in info.issues[0]


def test_zero_amount_estimate_is_treated_as_missing_not_as_a_mismatch():
    # A declared amount of 0 EUR is a legitimate (if unusual) value, not "missing" --
    # confirms the check uses an explicit `is None`/`== 0` guard, not a falsy check that
    # would conflate "0 EUR declared" with "no amount evidence at all".
    evidences = [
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
            evidence_id="ev-form-declared-amount",
            source_type="form",
            claim="x",
            confidence=1.0,
            attributes={"amount_eur": 500},
        ),
        Evidence(
            evidence_id="ev-pdf-estimate-amount",
            source_type="pdf",
            claim="x",
            confidence=0.99,
            attributes={"amount_eur": 0},
        ),
    ]
    info = audit(_empty_store(evidences))
    assert info.status == "consistent"
    assert info.issues == []


def test_type_vs_coverage_recognizes_the_french_coverage_label_as_covered():
    # Regression: this check used to match "collision_damage" literally, so the demo
    # folder's French coverage label ("dommages collision") was flagged as a mismatch
    # even though it's the same coverage, just under the other claim format's vocabulary.
    evidences = [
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
            attributes={"coverage": ["dommages collision"]},
        ),
    ]
    info = audit(_empty_store(evidences))
    assert info.status == "consistent"
    assert info.issues == []


def test_no_relevant_evidence_is_consistent_by_default():
    info = audit(_empty_store([]))
    assert info.status == "consistent"
    assert info.issues == []
