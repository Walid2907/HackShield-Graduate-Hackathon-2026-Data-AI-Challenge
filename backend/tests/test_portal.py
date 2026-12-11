from eval import portal


def test_portal_main_writes_html_with_all_four_cases_and_resolved_citations(tmp_path):
    output_path = tmp_path / "portal.html"
    result_path = portal.main(output_path=output_path)

    assert result_path == output_path
    content = output_path.read_text(encoding="utf-8")

    for claim_id in portal.CASE_IDS:
        assert claim_id in content

    # Citations must be resolved to their real clause/evidence text, not just a bare id --
    # the dashboard's whole point is a reviewer never has to go look the id up elsewhere.
    assert "<code>C-01</code>" in content
    assert "Collision damage is covered when the incident occurs" in content

    # Dashboard section carries the dev-set-only disclosure and the real metrics, not just
    # a bare "it works" page.
    assert "Dev set uniquement" in content
    assert "Tableau de bord" in content


def test_citation_text_resolves_both_evidence_and_clause_ids():
    from vericlaim.orchestrator import run_claim

    outcome = run_claim("CLM-SYN-001")
    store = outcome.store

    clause_text = portal._citation_text("C-01", store)
    assert "Collision damage is covered" in clause_text

    evidence_text = portal._citation_text("ev-form-incident-date", store)
    assert evidence_text == store.get("ev-form-incident-date").claim


def test_citation_text_reports_missing_evidence_instead_of_crashing():
    from vericlaim.schemas import ConsistencyInfo, EvidenceStore, FraudInfo

    empty_store = EvidenceStore(
        claim_id="CLM-X",
        domain="auto",
        evidences=[],
        fraud=FraudInfo(score=0.0, signals=[]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )
    assert "introuvable" in portal._citation_text("ev-does-not-exist", empty_store)


def test_degraded_agent_step_is_visibly_flagged_not_silently_absent(monkeypatch, tmp_path):
    """Reuses the LOW_QUALITY bugfix's scenario: a corrupted image attachment must render
    with its trace row visibly flagged (CSS class + text), never indistinguishable from a
    clean "ok" row -- the whole point of a review portal is a human can see this."""
    import vericlaim.orchestrator as orchestrator_module
    from vericlaim.ingest import Attachment
    from vericlaim.orchestrator import run_claim

    bad_svg = tmp_path / "corrupted.svg"
    bad_svg.write_text("<svg><unclosed", encoding="utf-8")

    real_load = orchestrator_module.load_synthetic_claim

    def load_with_corrupted_image(claim_id, dataset_dir=None):
        claim = real_load(claim_id, dataset_dir)
        claim.attachments = [a for a in claim.attachments if a.source_type != "image"] + [
            Attachment(source_type="image", path=bad_svg)
        ]
        return claim

    monkeypatch.setattr(orchestrator_module, "load_synthetic_claim", load_with_corrupted_image)
    outcome = run_claim("CLM-SYN-001")

    card = portal._render_case_card(outcome)

    assert "trace-error" in card
    assert "badge-error" in card
    assert "low_quality" in card
