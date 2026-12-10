import json
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError
from vericlaim.schemas import (
    AgentResult,
    Decision,
    ErrorState,
    Evidence,
    EvidenceStore,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "contracts" / "evidence-store.schema.json"
SAMPLE_PATH = REPO_ROOT / "data" / "sample-claim" / "expected-evidence-store.json"


def _load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def test_sample_evidence_store_validates_with_pydantic():
    data = _load_json(SAMPLE_PATH)
    store = EvidenceStore.model_validate(data)
    assert store.claim_id == "CLM-DEMO-001"
    assert store.domain == "auto"
    assert len(store.evidences) == 6


def test_sample_evidence_store_validates_with_jsonschema():
    schema = _load_json(SCHEMA_PATH)
    data = _load_json(SAMPLE_PATH)
    jsonschema.validate(instance=data, schema=schema)

    # Round-trip: a model built from the sample must still satisfy the schema.
    store = EvidenceStore.model_validate(data)
    jsonschema.validate(instance=store.model_dump(mode="json"), schema=schema)


def test_bad_evidence_id_is_rejected():
    with pytest.raises(ValidationError):
        Evidence(
            evidence_id="not-a-valid-id",
            source_type="form",
            claim="x",
            confidence=0.5,
        )


def test_evidence_confidence_must_be_in_unit_range():
    with pytest.raises(ValidationError):
        Evidence(
            evidence_id="ev-form-x",
            source_type="form",
            claim="x",
            confidence=1.5,
        )


def test_error_state_enum_has_exactly_the_five_architecture_states():
    assert {e.value for e in ErrorState} == {
        "invalid_input",
        "low_quality",
        "extraction_failed",
        "citation_invalid",
        "needs_human_review",
    }


def test_agent_result_defaults_to_no_error():
    result = AgentResult(agent="form", evidences=[])
    assert result.error is None
    assert result.evidences == []


def test_agent_result_can_carry_an_error_state():
    result = AgentResult(
        agent="image", evidences=[], error=ErrorState.LOW_QUALITY, detail="blank image"
    )
    assert result.error == ErrorState.LOW_QUALITY


def test_decision_matches_results_expectations_shape():
    decision = Decision(
        claim_id="CLM-SYN-001",
        decision="covered",
        route="automatic",
        fraud_score=0.12,
        fraud_signals=[],
        eligible_amount_eur=1550,
        citations=["ev-form-incident-date", "ev-pdf-estimate-amount", "C-01", "C-05"],
        confidence=0.91,
        needs_human_review=False,
        explanation=(
            "Collision couverte. Le montant eligible est le devis de 1850 EUR "
            "moins la franchise de 300 EUR."
        ),
    )
    assert decision.eligible_amount_eur == 1550
    assert decision.error_states == []
