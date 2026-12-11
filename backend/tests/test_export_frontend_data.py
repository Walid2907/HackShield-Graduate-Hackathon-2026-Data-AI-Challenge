import json

import pytest
from eval.export_frontend_data import CASE_IDS
from eval.export_frontend_data import main as export_main

from vericlaim import ingest


@pytest.fixture(autouse=True)
def empty_inbox(tmp_path, monkeypatch):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    monkeypatch.setattr(ingest, "INBOX_DIR", inbox)
    return inbox


def test_export_writes_metrics_and_cases_matching_the_real_pipeline(tmp_path):
    output_dir = export_main(output_dir=tmp_path)

    metrics_path = output_dir / "metrics.json"
    cases_path = output_dir / "cases.json"
    assert metrics_path.exists()
    assert cases_path.exists()

    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    assert [c["claimId"] for c in cases] == CASE_IDS

    syn001 = next(c for c in cases if c["claimId"] == "CLM-SYN-001")
    assert syn001["decision"] == "covered"
    assert syn001["route"] == "automatic"
    assert syn001["eligibleAmountEur"] == 1550.0

    clause_citation = next(c for c in syn001["citations"] if c["id"] == "C-01")
    assert clause_citation["kind"] == "clause"
    assert "Collision damage is covered" in clause_citation["text"]

    evidence_citation = next(
        c for c in syn001["citations"] if c["id"] == "ev-form-incident-date"
    )
    assert evidence_citation["kind"] == "evidence"
    assert evidence_citation["text"] == next(
        e["claim"] for e in syn001["evidences"] if e["id"] == "ev-form-incident-date"
    )


def test_export_includes_what_the_policyholder_sent_and_copies_the_files(tmp_path):
    files_dir = tmp_path / "pieces"
    output_dir = export_main(output_dir=tmp_path / "data", files_dir=files_dir)
    cases = json.loads((output_dir / "cases.json").read_text(encoding="utf-8"))

    syn001 = next(c for c in cases if c["claimId"] == "CLM-SYN-001")
    sent = syn001["input"]
    assert sent["declaredAmountEur"] == 1850
    assert sent["deductibleEur"] == 300
    names = [a["name"] for a in sent["attachments"]]
    assert names == ["damage-left-side.svg", "repair-estimate.txt"]
    quote = next(a for a in sent["attachments"] if a["name"] == "repair-estimate.txt")
    assert "1850 EUR" in quote["text"]
    assert all((files_dir / "CLM-SYN-001" / name).exists() for name in names)
    assert quote["url"] == "/pieces/CLM-SYN-001/repair-estimate.txt"
    assert syn001["fraudRisk"] == "low"

    syn002 = next(c for c in cases if c["claimId"] == "CLM-SYN-002")
    assert [a["kind"] for a in syn002["input"]["attachments"]] == ["image"]


def test_a_claim_dropped_in_the_inbox_is_exported_to_its_own_file(tmp_path, empty_inbox):
    sample = ingest.DATA_ROOT / "sample-claim"
    folder = empty_inbox / "CLM-NEW-001"
    folder.mkdir()
    (folder / "damage-front-bumper.svg").write_bytes(
        (sample / "damage-front-bumper.svg").read_bytes()
    )
    (folder / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-NEW-001",
                "policy_id": "POL-SYN-AUTO-002",
                "incident": {"date": "2026-11-20", "type": "collision", "description": "x"},
                "estimated_amount_eur": 4200,
                "attachments": [{"path": "damage-front-bumper.svg"}],
            }
        ),
        encoding="utf-8",
    )

    output_dir = export_main(output_dir=tmp_path / "data", files_dir=tmp_path / "pieces")
    cases = json.loads((output_dir / "cases.json").read_text(encoding="utf-8"))
    inbox_cases = json.loads((output_dir / "inbox-cases.json").read_text(encoding="utf-8"))

    assert [c["claimId"] for c in cases] == CASE_IDS
    assert [c["claimId"] for c in inbox_cases] == ["CLM-NEW-001"]
    new = inbox_cases[0]
    assert new["decision"] == "undetermined"
    assert new["route"] == "human_review"
    assert new["fraudRisk"] == "unknown"
