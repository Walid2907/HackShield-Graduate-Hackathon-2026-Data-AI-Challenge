"""New claims dropped as a folder into data/inbox/ go through the same pipeline as the
4 synthetic cases -- no code change, no registration step."""

import json

import pytest

from vericlaim import ingest
from vericlaim.ingest import (
    IngestionError,
    inbox_claim_folder,
    list_inbox_claim_ids,
    load_claim_folder,
)
from vericlaim.orchestrator import run_claim
from vericlaim.schemas import ErrorState

SAMPLE = ingest.DATA_ROOT / "sample-claim"


def _write_claim(folder, claim_id, **overrides):
    folder.mkdir(parents=True)
    for name in ("damage-left-side.svg", "repair-estimate.txt"):
        (folder / name).write_bytes((SAMPLE / name).read_bytes())
    claim = {
        "claim_id": claim_id,
        "policy_id": "POL-SYN-AUTO-001",
        "incident": {
            "date": "2026-11-17",
            "type": "collision",
            "description": "Lateral impact while parking.",
        },
        "estimated_amount_eur": 1850,
        "attachments": [{"path": "damage-left-side.svg"}, {"path": "repair-estimate.txt"}],
    }
    claim.update(overrides)
    (folder / "claim.json").write_text(json.dumps(claim), encoding="utf-8")
    return folder


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "INBOX_DIR", tmp_path)
    return tmp_path


def test_a_claim_folder_in_the_inbox_runs_end_to_end(inbox):
    _write_claim(inbox / "CLM-NEW-001", "CLM-NEW-001")

    assert list_inbox_claim_ids() == ["CLM-NEW-001"]
    outcome = run_claim("CLM-NEW-001")

    assert outcome.claim_id == "CLM-NEW-001"
    assert outcome.decision.decision == "covered"
    assert outcome.decision.route == "automatic"
    assert outcome.decision.eligible_amount_eur == 1550
    assert {"C-01", "C-05"} <= set(outcome.decision.citations)


def test_policy_reference_is_resolved_from_the_synthetic_policies(inbox):
    claim = load_claim_folder(_write_claim(inbox / "CLM-NEW-002", "CLM-NEW-002"))
    assert claim.policy is not None
    assert claim.policy.deductible_eur == 300
    assert claim.policy.coverage == ["collision_damage", "theft", "glass"]


def test_unknown_policy_is_rejected_explicitly(inbox):
    _write_claim(inbox / "CLM-NEW-003", "CLM-NEW-003", policy_id="POL-NOPE")
    outcome = run_claim("CLM-NEW-003")
    assert ErrorState.INVALID_INPUT in outcome.decision.error_states
    assert outcome.decision.route == "human_review"


def test_folder_name_must_match_the_claim_id(inbox):
    folder = _write_claim(inbox / "CLM-NEW-004", "CLM-OTHER")
    with pytest.raises(IngestionError):
        load_claim_folder(folder, expected_id="CLM-NEW-004")


@pytest.mark.parametrize("ref", ["../sample-claim", "a/b", "", ".hidden"])
def test_unsafe_claim_refs_never_resolve_to_a_folder(inbox, ref):
    assert inbox_claim_folder(ref) is None
