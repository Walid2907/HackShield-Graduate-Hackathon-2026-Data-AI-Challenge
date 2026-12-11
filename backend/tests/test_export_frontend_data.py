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
