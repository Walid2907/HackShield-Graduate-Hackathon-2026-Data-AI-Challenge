"""Tests for the optional LLM arbiter (backend/vericlaim/arbiter_llm.py). Its blindness
contract is the same claim-data provenance guarantee as the deterministic arbiter's own
test (test_arbiter.py): it must never read a raw claim file (SVG/PDF/policy JSON) to learn
a fact that isn't already an attribute on some Evidence in the EvidenceStore it was given.
`llm_client.complete()` itself does touch disk (config/models.yaml, the on-disk response
cache) -- that's model-selection/cost plumbing, not claim-data leakage, so it is not what
the "no file/IO module" AST check below is about; it checks arbiter_llm.py's own import
statements don't directly reach for a low-level file/IO module, exactly like
test_arbiter.py's check on arbiter.py itself.
"""

import ast
import inspect

import pytest

from vericlaim.arbiter_llm import decide_with_llm
from vericlaim.schemas import ConsistencyInfo, ErrorState, Evidence, EvidenceStore, FraudInfo

_BANNED_MODULES = {"pathlib", "os", "io", "shutil", "glob", "tempfile", "chunker", "ingest"}


def _store(**overrides) -> EvidenceStore:
    defaults = dict(
        claim_id="CLM-SYN-001",
        domain="auto",
        evidences=[
            Evidence(
                evidence_id="ev-form-incident-type",
                source_type="form",
                claim="x",
                confidence=1.0,
                attributes={"incident_type": "collision"},
            ),
            Evidence(
                evidence_id="ev-pdf-estimate-amount",
                source_type="pdf",
                claim="x",
                confidence=0.99,
                attributes={"amount_eur": 1000},
            ),
            Evidence(
                evidence_id="ev-clause-c-01",
                source_type="contract",
                claim="Collision damage (C-01): ...",
                confidence=1.0,
                attributes={"clause_id": "C-01"},
            ),
        ],
        fraud=FraudInfo(score=0.0, signals=[]),
        consistency=ConsistencyInfo(status="consistent", issues=[]),
    )
    defaults.update(overrides)
    return EvidenceStore(**defaults)


def test_arbiter_llm_module_imports_no_file_or_io_module():
    import vericlaim.arbiter_llm as arbiter_llm_module

    source = inspect.getsource(arbiter_llm_module)
    tree = ast.parse(source)

    imported_modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_modules.update(alias.name.split("."))
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.update(node.module.split("."))

    banned = imported_modules & _BANNED_MODULES
    assert not banned, f"arbiter_llm.py imports file/IO module(s): {banned}"
    assert "open(" not in source


def test_decide_with_llm_raises_llm_unavailable_without_a_key(monkeypatch):
    """Without GEMINI_API_KEY, orchestrator._decide must be able to catch exactly this
    and fall back to the deterministic arbiter -- never a crash, never a hang."""
    import vericlaim.llm_client as llm_client_module

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(llm_client_module.LLMUnavailable):
        decide_with_llm(_store())


def test_decide_with_llm_regenerates_once_then_rejects_a_persistently_invented_citation(
    monkeypatch,
):
    """CLAUDE.md rule 2: regenerate on citation_invalid, max 2 retries, then
    needs_human_review with state citation_invalid -- never silently accepted."""
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-this-test-only")
    calls = {"n": 0}

    def always_invents_a_citation(role, messages, **kwargs):
        calls["n"] += 1
        return (
            '{"decision": "covered", "route": "automatic", '
            '"citations": ["C-99"], "eligible_amount_eur": 1000, '
            '"confidence": 0.9, "explanation": "test"}'
        )

    monkeypatch.setattr(llm_client_module, "complete", always_invents_a_citation)

    decision = decide_with_llm(_store())

    assert decision.error_states == [ErrorState.CITATION_INVALID]
    assert decision.route == "human_review"
    assert decision.needs_human_review is True
    assert decision.citations == []
    assert calls["n"] == 3  # the original attempt + 2 regenerations (CLAUDE.md rule 2)


def test_decide_with_llm_recovers_after_one_bad_json_response(monkeypatch):
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-this-test-only")
    responses = iter(
        [
            "not json at all",
            '{"decision": "covered", "route": "automatic", '
            '"citations": ["C-01", "ev-pdf-estimate-amount"], '
            '"eligible_amount_eur": 1000, "confidence": 0.9, '
            '"explanation": "Collision couverte."}',
        ]
    )
    monkeypatch.setattr(
        llm_client_module, "complete", lambda role, messages, **kwargs: next(responses)
    )

    decision = decide_with_llm(_store())

    assert decision.error_states == []
    assert decision.decision == "covered"
    assert decision.route == "automatic"
    assert set(decision.citations) == {"C-01", "ev-pdf-estimate-amount"}
    assert decision.fraud_score == 0.0  # passed through from the store, not asked of the LLM


def test_decide_with_llm_rejects_an_invalid_enum_value(monkeypatch):
    import vericlaim.llm_client as llm_client_module

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-this-test-only")
    monkeypatch.setattr(
        llm_client_module,
        "complete",
        lambda role, messages, **kwargs: (
            '{"decision": "maybe", "route": "automatic", "citations": [], '
            '"eligible_amount_eur": null, "confidence": 0.5, "explanation": "x"}'
        ),
    )

    decision = decide_with_llm(_store())

    assert decision.error_states == [ErrorState.CITATION_INVALID]
    assert decision.needs_human_review is True


@pytest.mark.llm
def test_decide_with_llm_live_call_matches_the_deterministic_decision_on_syn_001():
    """Live call: needs GEMINI_API_KEY, network, and config/models.yaml (or
    LLM_MODEL_ARBITER) to have a model for the "arbiter" role. The LLM arbiter won't
    reproduce the deterministic one's exact wording, but on this clean-cut case it should
    reach the same decision/route and cite only ids that genuinely exist."""
    from vericlaim.arbiter import decide
    from vericlaim.contract.citations import invalid_citations
    from vericlaim.orchestrator import run_claim

    store = run_claim("CLM-SYN-001").store
    expected = decide(store)

    decision = decide_with_llm(store)

    assert decision.error_states == []
    assert decision.decision == expected.decision
    assert decision.route == expected.route
    assert invalid_citations(decision.citations, store) == []
