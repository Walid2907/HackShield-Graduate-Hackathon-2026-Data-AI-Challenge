import json
from pathlib import Path

import pytest

from vericlaim.agents import audio, document, form, image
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


def test_audio_agent_reports_not_implemented_honestly(tmp_path):
    path = tmp_path / "declaration.wav"
    path.write_bytes(b"not a real wav file")
    result = audio.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED
    assert result.evidences == []
    assert "not implemented" in result.detail
    assert "declaration.wav" in result.detail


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


def test_image_agent_raster_with_vision_switched_off_falls_back(tmp_path, monkeypatch):
    """CLAUDE.md rule 7: VERICLAIM_VISION=rules -> the local model path must be a no-op,
    not an error or a hang."""
    monkeypatch.setenv("VERICLAIM_VISION", "rules")
    path = tmp_path / "damage.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe0fake jpeg bytes")
    result = image.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED


def test_image_agent_raster_falls_back_when_the_llm_call_fails(tmp_path, monkeypatch):
    """Opted in, but the local model call itself fails (server down, model not pulled) --
    must fall back to extraction_failed, never crash or hang (same discipline as every
    other agent's error path)."""
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("VERICLAIM_VISION", "llm")
    monkeypatch.setattr(llm_client_module, "server_reachable", lambda: True)

    def exploding_complete(role, messages, **kwargs):
        raise llm_client_module.LLMUnavailable("simulated failure for this test")

    monkeypatch.setattr(llm_client_module, "complete", exploding_complete)

    path = tmp_path / "damage.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe0fake jpeg bytes")
    result = image.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED


def test_image_agent_raster_rejects_a_zone_outside_the_closed_vocabulary(tmp_path, monkeypatch):
    """The VLM must only ever contribute a zone/severity the rest of the system already
    recognizes -- an invented zone name is rejected (falls back), not silently accepted."""
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("VERICLAIM_VISION", "llm")
    monkeypatch.setattr(llm_client_module, "server_reachable", lambda: True)
    bad_zone_response = '{"zone": "somewhere not in our list", "severity": "moderate"}'
    monkeypatch.setattr(
        llm_client_module, "complete", lambda role, messages, **kwargs: bad_zone_response
    )

    path = tmp_path / "damage.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe0fake jpeg bytes")
    result = image.run(path)
    assert result.error == ErrorState.EXTRACTION_FAILED


@pytest.mark.llm
def test_image_agent_raster_uses_the_real_vlm_when_configured(tmp_path, monkeypatch):
    """Live call: needs a local Ollama server with the "vision" model pulled. Renders one
    of the repo's own demo SVGs to a PNG (so the "raster image" is a real car-damage
    illustration, not noise) and checks the VLM recovers the same zone/severity the
    deterministic SVG path already knows are correct for this exact file
    (data/sample-claim/expected-evidence-store.json)."""
    monkeypatch.setenv("VERICLAIM_VISION", "llm")
    pytest.importorskip("playwright.sync_api")

    from vericlaim.ingest import DATA_ROOT

    svg_path = DATA_ROOT / "sample-claim" / "damage-left-side.svg"
    png_path = tmp_path / "damage-left-side.png"
    png_path.write_bytes(image.render_svg_png(svg_path))

    result = image.run(png_path)
    assert result.error is None, result.detail
    evidence = result.evidences[0]
    assert evidence.attributes["zone"] == "portiere avant gauche"
    assert evidence.attributes["severity"] == "moderate"


# --- M22: every picture, SVG included, goes to the local vision model first ------------

_SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample-claim"
_LEFT_SIDE_SVG = _SAMPLE_DIR / "damage-left-side.svg"


def _model_on(monkeypatch, answer):
    import vericlaim.llm_client as llm_client_module

    monkeypatch.delenv("VERICLAIM_VISION", raising=False)  # the default: model on
    monkeypatch.setattr(llm_client_module, "server_reachable", lambda: True)
    monkeypatch.setattr(image, "render_svg_png", lambda path: b"\x89PNG fake")
    calls = []

    def fake_complete(role, messages, **kwargs):
        calls.append(role)
        return answer

    monkeypatch.setattr(llm_client_module, "complete", fake_complete)
    return calls


def test_svg_goes_to_the_vision_model_by_default(monkeypatch):
    calls = _model_on(monkeypatch, '{"zone": "portiere avant gauche", "severity": "moderate"}')
    result = image.run(_LEFT_SIDE_SVG)

    assert calls == ["vision"]
    assert result.error is None
    evidence = result.evidences[0]
    assert evidence.evidence_id == "ev-image-left-side-damage"
    assert evidence.attributes["reader"] == "vision-model"
    assert evidence.confidence == 0.7
    assert "modele de vision local" in evidence.claim


def test_svg_falls_back_to_the_rules_when_the_model_answer_is_rejected(monkeypatch):
    _model_on(monkeypatch, '{"zone": "pierre avant gauche", "severity": "moderate"}')
    result = image.run(_LEFT_SIDE_SVG)

    assert result.error is None
    evidence = result.evidences[0]
    assert evidence.attributes == {"zone": "portiere avant gauche", "severity": "moderate"}
    assert "read by rules" in result.detail
    assert "pierre avant gauche" in result.detail


def test_svg_is_read_by_rules_when_no_model_server_answers(monkeypatch):
    import vericlaim.llm_client as llm_client_module

    monkeypatch.delenv("VERICLAIM_VISION", raising=False)
    monkeypatch.setattr(llm_client_module, "server_reachable", lambda: False)

    def must_not_render(path):
        raise AssertionError("no rendering without a server")

    monkeypatch.setattr(image, "render_svg_png", must_not_render)
    result = image.run(_LEFT_SIDE_SVG)
    assert result.error is None
    assert result.evidences[0].attributes["zone"] == "portiere avant gauche"
    assert "no local model server" in result.detail


def test_raster_photo_goes_to_the_vision_model_by_default(tmp_path, monkeypatch):
    _model_on(monkeypatch, '{"zone": "pare-chocs avant", "severity": "none"}')
    path = tmp_path / "damage-front-bumper.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe0fake jpeg bytes")
    result = image.run(path)
    assert result.error is None
    assert result.evidences[0].evidence_id == "ev-image-front-bumper-clear"


def test_svg_renders_to_png_without_running_its_scripts(tmp_path):
    pytest.importorskip("playwright.sync_api")
    path = tmp_path / "scripted.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100">'
        '<script>document.title = "ran"</script>'
        '<rect width="200" height="100" fill="#dc4b4b"/></svg>',
        encoding="utf-8",
    )
    png = image.render_svg_png(path)
    if png is None:
        pytest.skip("Chromium not available for Playwright")
    assert png.startswith(b"\x89PNG")


def test_pipeline_trace_records_why_a_picture_was_read_by_rules(monkeypatch):
    import vericlaim.llm_client as llm_client_module
    from vericlaim.orchestrator import run_claim

    monkeypatch.delenv("VERICLAIM_VISION", raising=False)
    monkeypatch.setattr(llm_client_module, "server_reachable", lambda: False)
    outcome = run_claim("CLM-SYN-001")

    step = next(t for t in outcome.trace if t.name.startswith("image:"))
    assert step.status == "ok"
    assert "no local model server" in step.detail
    assert outcome.decision.decision == "covered"
