import json

from eval.export_frontend_data import CASE_IDS
from eval.export_frontend_data import main as export_main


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
    assert all((files_dir / name).exists() for name in names)

    syn002 = next(c for c in cases if c["claimId"] == "CLM-SYN-002")
    assert [a["kind"] for a in syn002["input"]["attachments"]] == ["image"]
