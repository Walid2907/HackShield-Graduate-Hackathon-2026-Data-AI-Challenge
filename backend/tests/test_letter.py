import pytest

from vericlaim.letter import draft_letter, draft_letter_enhanced, letter_passes_rules
from vericlaim.schemas import Decision


def _decision(**overrides) -> Decision:
    defaults = dict(
        claim_id="CLM-SYN-001",
        decision="covered",
        route="automatic",
        fraud_score=0.0,
        fraud_signals=[],
        eligible_amount_eur=1550,
        citations=["ev-form-incident-date", "ev-pdf-estimate-amount", "C-01", "C-05"],
        confidence=0.9,
        needs_human_review=False,
        explanation="Collision covered.",
    )
    defaults.update(overrides)
    return Decision(**defaults)


def test_covered_letter_mentions_the_eligible_amount_and_clauses():
    letter = draft_letter(_decision())
    assert "1550" in letter
    assert "C-01" in letter
    assert "C-05" in letter
    assert letter.startswith("Dear policyholder,")
    assert "VeriClaim Mutual" in letter


def test_not_covered_letter_does_not_mention_an_amount():
    decision = _decision(
        decision="not_covered",
        route="automatic",
        eligible_amount_eur=None,
        citations=["C-02", "ev-form-incident-type"],
        explanation="Refus automatique (clause C-02).",
    )
    letter = draft_letter(decision)
    assert "prise en charge" not in letter or "ne sommes pas en mesure" in letter
    assert "1550" not in letter


def test_covered_amount_is_formatted_without_a_stray_decimal_point():
    letter = draft_letter(_decision(eligible_amount_eur=1550.0))
    assert "1550 EUR" in letter
    assert "1550.0" not in letter


def test_covered_but_needs_human_review_hedges_the_confirmation():
    # arbiter.py can produce decision="covered" with needs_human_review=True (ambiguous
    # consistency or low confidence) -- the letter must not unconditionally promise the
    # amount as final just because decision == "covered".
    decision = _decision(
        decision="covered",
        route="human_review",
        needs_human_review=True,
        confidence=0.4,
        explanation="Confiance sous le seuil ; transmis pour revue humaine.",
    )
    letter = draft_letter(decision)
    assert "provisional" in letter.lower() or "claims handler" in letter.lower()
    assert "we confirm" not in letter or "provisional" in letter.lower()


def test_fraud_review_letter_never_says_fraud_detected():
    decision = _decision(
        decision="undetermined",
        route="fraud_review",
        eligible_amount_eur=None,
        fraud_score=1.0,
        fraud_signals=[
            "The quote is dated before the incident.",
            "Claimed amount does not match the quote.",
        ],
        citations=["C-01", "C-04"],
        confidence=0.6,
        needs_human_review=True,
        explanation="Signaux de risque releves (clause C-04).",
    )
    letter = draft_letter(decision)
    assert "fraude detectee" not in letter.lower()
    assert "fraude confirmee" not in letter.lower()
    assert "fraud detected" not in letter.lower()
    assert "not proof of fraud" in letter
    assert "signaux de risque" in letter.lower()
    assert "The quote is dated before the incident." in letter


def test_human_review_letter_mentions_missing_evidence_not_fraud():
    decision = _decision(
        decision="undetermined",
        route="human_review",
        eligible_amount_eur=None,
        citations=["C-03", "ev-form-incident-type"],
        confidence=1.0,
        needs_human_review=True,
        explanation="Piece manquante ; transmis pour revue humaine.",
    )
    letter = draft_letter(decision)
    assert "human review" in letter.lower() or "claims handler" in letter.lower()
    assert "fraud" not in letter.lower()


def test_no_fraud_signals_means_no_fraud_paragraph_at_all():
    letter = draft_letter(_decision())
    assert "signaux de risque" not in letter.lower()


def test_enhanced_letter_matches_the_deterministic_one_without_opt_in(monkeypatch):
    """CLAUDE.md rule 7: no VERICLAIM_LETTER=llm opt-in -> bit-for-bit draft_letter, not a
    degraded or different output."""
    monkeypatch.delenv("VERICLAIM_LETTER", raising=False)
    decision = _decision()
    assert draft_letter_enhanced(decision) == draft_letter(decision)


def test_enhanced_letter_falls_back_when_the_llm_call_fails(monkeypatch):
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("VERICLAIM_LETTER", "llm")

    def exploding_complete(role, messages, **kwargs):
        raise llm_client_module.LLMUnavailable("simulated failure for this test")

    monkeypatch.setattr(llm_client_module, "complete", exploding_complete)

    decision = _decision()
    assert draft_letter_enhanced(decision) == draft_letter(decision)


def test_enhanced_letter_falls_back_when_the_llm_output_fails_the_rules(monkeypatch):
    """An LLM letter that would say "fraude detectee" must never reach the policyholder --
    discarded in favor of the deterministic template, not patched or trimmed."""
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("VERICLAIM_LETTER", "llm")
    monkeypatch.setattr(
        llm_client_module,
        "complete",
        lambda role, messages, **kwargs: "We confirm that fraud detected in your claim is proven.",
    )

    decision = _decision()
    assert draft_letter_enhanced(decision) == draft_letter(decision)


def test_enhanced_letter_uses_the_llm_output_when_it_passes_the_rules(monkeypatch):
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("VERICLAIM_LETTER", "llm")
    acceptable_letter = (
        "Dear policyholder,\n\nYour claim is covered for an amount of "
        "1550 EUR (clause C-01, clause C-05).\n\nKind regards."
    )
    monkeypatch.setattr(
        llm_client_module, "complete", lambda role, messages, **kwargs: acceptable_letter
    )

    decision = _decision()
    assert draft_letter_enhanced(decision) == acceptable_letter


def test_letter_passes_rules_rejects_fraud_proof_wording():
    decision = _decision()
    assert not letter_passes_rules("Fraud detected and confirmed.", decision)


def test_letter_passes_rules_requires_every_cited_clause_id_to_appear():
    decision = _decision()  # citations include C-01 and C-05
    assert not letter_passes_rules(
        "Votre dossier est pris en charge pour un montant de 1550 EUR (clause C-01).",
        decision,
    )


@pytest.mark.llm
def test_enhanced_letter_live_call_passes_its_own_rules(monkeypatch):
    """Live call: needs a local Ollama server with the "letter" model pulled. The
    local-model letter must satisfy letter_passes_rules on its own merits, not because it
    happens to equal the fallback."""
    monkeypatch.setenv("VERICLAIM_LETTER", "llm")
    decision = _decision(
        fraud_signals=["The quote is dated before the declared incident."],
    )
    letter = draft_letter_enhanced(decision)
    assert letter_passes_rules(letter, decision)
    assert "fraude detectee" not in letter.lower()
