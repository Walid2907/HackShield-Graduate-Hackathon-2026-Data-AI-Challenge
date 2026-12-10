import json

from vericlaim.agents import document, form, image
from vericlaim.ingest import DATA_ROOT, load_sample_claim
from vericlaim.schemas import ErrorState

SAMPLE_DIR = DATA_ROOT / "sample-claim"
EXPECTED = json.loads((SAMPLE_DIR / "expected-evidence-store.json").read_text(encoding="utf-8"))
EXPECTED_BY_ID = {e["evidence_id"]: e for e in EXPECTED["evidences"]}


def _run_all_specialists():
    claim = load_sample_claim()
    results = [form.run(claim)]
    for attachment in claim.attachments:
        if attachment.source_type == "pdf":
            results.append(document.run(attachment.path))
        elif attachment.source_type == "image":
            results.append(image.run(attachment.path))
    evidences = [e for r in results for e in r.evidences]
    return {e.evidence_id: e for e in evidences}


def test_sample_claim_reproduces_expected_image_evidences():
    produced = _run_all_specialists()
    image_evidence_ids = (
        "ev-image-left-side-damage",
        "ev-image-front-bumper-clear",
        "ev-image-rear-view-clear",
    )
    for evidence_id in image_evidence_ids:
        assert evidence_id in produced, f"missing {evidence_id}"
        expected_attrs = EXPECTED_BY_ID[evidence_id]["attributes"]
        assert produced[evidence_id].attributes["zone"] == expected_attrs["zone"]
        assert produced[evidence_id].attributes["severity"] == expected_attrs["severity"]


def test_sample_claim_reproduces_expected_form_and_pdf_evidences():
    produced = _run_all_specialists()

    assert produced["ev-form-incident-date"].attributes["incident_date"] == "2026-11-17"
    assert EXPECTED_BY_ID["ev-form-incident-date"]["attributes"]["incident_date"] == "2026-11-17"

    assert produced["ev-pdf-estimate-amount"].attributes["amount_eur"] == 1850
    assert EXPECTED_BY_ID["ev-pdf-estimate-amount"]["attributes"]["amount_eur"] == 1850


def test_form_agent_produces_no_error_for_a_complete_claim():
    claim = load_sample_claim()
    result = form.run(claim)
    assert result.error is None
    assert len(result.evidences) >= 4


def test_document_agent_handles_empty_file(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("", encoding="utf-8")
    result = document.run(path)
    assert result.error == ErrorState.LOW_QUALITY


def test_document_agent_handles_unparseable_file(tmp_path):
    path = tmp_path / "garbage.txt"
    path.write_text("not a key value document at all\njust prose.\n", encoding="utf-8")
    result = document.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED


def test_image_agent_rejects_raster_this_session(tmp_path):
    path = tmp_path / "damage.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe0fake jpeg bytes")
    result = image.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED


def test_image_agent_handles_blank_svg(tmp_path):
    path = tmp_path / "blank.svg"
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
    result = image.run(path)
    assert result.error == ErrorState.LOW_QUALITY


def test_image_agent_handles_malformed_svg(tmp_path):
    path = tmp_path / "broken.svg"
    path.write_text("<svg><title>oops", encoding="utf-8")
    result = image.run(path)
    assert result.error == ErrorState.LOW_QUALITY


def test_document_agent_handles_non_utf8_file_without_crashing(tmp_path):
    path = tmp_path / "latin1.txt"
    path.write_bytes("Montant total TTC: 100 EUR - caf\xe9".encode("latin-1"))
    result = document.run(path)
    assert result.error == ErrorState.LOW_QUALITY


def test_document_agent_parses_space_separated_thousands():
    from vericlaim.agents.document import _parse_amount

    assert _parse_amount("1 850,50 EUR") == 1850.50


def test_document_agent_flags_missing_critical_amount_field(tmp_path):
    path = tmp_path / "no-amount.txt"
    path.write_text("Reference: DEV-002\nDate du devis: 2026-11-18\n", encoding="utf-8")
    result = document.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED
    # the non-critical fields that *did* parse are still returned, not thrown away
    assert any(e.evidence_id == "ev-pdf-estimate-reference" for e in result.evidences)


def test_image_agent_handles_non_utf8_svg_without_crashing(tmp_path):
    path = tmp_path / "latin1.svg"
    path.write_bytes("<svg><title>caf\xe9</title></svg>".encode("latin-1"))
    result = image.run(path)
    assert result.error == ErrorState.LOW_QUALITY


def test_image_agent_does_not_false_positive_on_unrelated_warm_color(tmp_path):
    path = tmp_path / "arriere-orange.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        "<title>Vue arriere</title>"
        '<rect fill="#f08030"/>'
        "</svg>",
        encoding="utf-8",
    )
    result = image.run(path)
    assert result.evidences[0].attributes["severity"] == "none"


def test_image_agent_handles_unknown_zone(tmp_path):
    path = tmp_path / "unknown-zone.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        "<title>Some other view</title>"
        "<desc>A part of the car not in our keyword list.</desc>"
        "</svg>",
        encoding="utf-8",
    )
    result = image.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED
