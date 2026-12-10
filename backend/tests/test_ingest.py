import json

import pytest

from vericlaim.ingest import (
    IngestionError,
    load_sample_claim,
    load_synthetic_claim,
    load_synthetic_claims,
)
from vericlaim.schemas import ErrorState


def test_load_sample_claim():
    claim = load_sample_claim()
    assert claim.claim_id == "CLM-DEMO-001"
    assert claim.domain == "auto"
    assert claim.incident_date == "2026-11-17"
    assert len(claim.attachments) == 4
    assert {a.source_type for a in claim.attachments} == {"image", "pdf"}
    assert claim.policy is not None
    assert claim.policy.deductible_eur == 300


def test_all_four_synthetic_claims_load():
    claims = load_synthetic_claims()
    assert set(claims) == {"CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"}
    for claim in claims.values():
        assert claim.domain == "auto"
        assert claim.policy is not None


def test_synthetic_claim_policy_is_resolved_from_policies_json():
    claim = load_synthetic_claim("CLM-SYN-004")
    assert claim.policy.policy_id == "POL-SYN-AUTO-004"
    assert claim.policy.coverage == ["third_party_liability"]
    assert claim.policy.deductible_eur == 0


def test_synthetic_claim_attachments_resolve_across_directories():
    # claims.json references "../sample-claim/..." — must resolve to real files, not just
    # exist as strings.
    claim = load_synthetic_claim("CLM-SYN-001")
    assert len(claim.attachments) == 2
    for attachment in claim.attachments:
        assert attachment.path.exists()


def test_missing_attachment_raises_invalid_input_naming_the_file(tmp_path):
    folder = tmp_path / "broken-claim"
    folder.mkdir()
    (folder / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-BROKEN-001",
                "domain": "auto",
                "incident": {"date": "2026-11-17", "description": "x"},
                "attachments": [{"type": "pdf", "path": "repair-estimate.txt"}],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(IngestionError) as exc_info:
        load_sample_claim(folder)

    assert exc_info.value.error == ErrorState.INVALID_INPUT
    assert "repair-estimate.txt" in exc_info.value.detail


def test_unsupported_file_type_raises_invalid_input(tmp_path):
    folder = tmp_path / "weird-claim"
    folder.mkdir()
    (folder / "data.xyz").write_text("whatever", encoding="utf-8")
    (folder / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-WEIRD-001",
                "domain": "auto",
                "incident": {"date": "2026-11-17", "description": "x"},
                "attachments": [{"type": "unknown", "path": "data.xyz"}],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(IngestionError) as exc_info:
        load_sample_claim(folder)

    assert exc_info.value.error == ErrorState.INVALID_INPUT


def test_malformed_claims_json_raises_invalid_input_not_a_crash(tmp_path):
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir()
    (dataset_dir / "claims.json").write_text("{not valid json", encoding="utf-8")
    (dataset_dir / "policies.json").write_text("[]", encoding="utf-8")

    with pytest.raises(IngestionError) as exc_info:
        load_synthetic_claims(dataset_dir)

    assert exc_info.value.error == ErrorState.INVALID_INPUT


def test_missing_claims_json_raises_invalid_input_not_a_crash(tmp_path):
    dataset_dir = tmp_path / "empty-dataset"
    dataset_dir.mkdir()

    with pytest.raises(IngestionError) as exc_info:
        load_synthetic_claims(dataset_dir)

    assert exc_info.value.error == ErrorState.INVALID_INPUT


def test_dangling_policy_id_raises_invalid_input(tmp_path):
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir()
    (dataset_dir / "policies.json").write_text("[]", encoding="utf-8")
    (dataset_dir / "claims.json").write_text(
        json.dumps(
            [
                {
                    "claim_id": "CLM-ORPHAN-001",
                    "policy_id": "POL-DOES-NOT-EXIST",
                    "incident": {"date": "2026-11-17", "type": "collision"},
                    "attachments": [],
                }
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(IngestionError) as exc_info:
        load_synthetic_claims(dataset_dir)

    assert exc_info.value.error == ErrorState.INVALID_INPUT
    assert "POL-DOES-NOT-EXIST" in exc_info.value.detail


def test_claim_missing_required_field_raises_invalid_input(tmp_path):
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir()
    (dataset_dir / "policies.json").write_text("[]", encoding="utf-8")
    (dataset_dir / "claims.json").write_text(
        json.dumps([{"incident": {"date": "2026-11-17"}, "attachments": []}]),
        encoding="utf-8",
    )

    with pytest.raises(IngestionError) as exc_info:
        load_synthetic_claims(dataset_dir)

    assert exc_info.value.error == ErrorState.INVALID_INPUT
    assert "claim_id" in exc_info.value.detail


def test_unsupported_domain_raises_invalid_input(tmp_path):
    folder = tmp_path / "wrong-domain-claim"
    folder.mkdir()
    (folder / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-HOME-001",
                "domain": "habitation",
                "incident": {"date": "2026-11-17", "description": "x"},
                "attachments": [],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(IngestionError) as exc_info:
        load_sample_claim(folder)

    assert exc_info.value.error == ErrorState.INVALID_INPUT
