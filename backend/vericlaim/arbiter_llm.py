"""Optional LLM-based arbiter (role "arbiter", CLAUDE.md's Stack section) -- the design
the project's own fiche de projet describes ("Arbitre: Modele de langage a sortie
structuree et citations imposees"). NOT the default: `orchestrator.py` calls the
deterministic `arbiter.decide()` unless `VERICLAIM_ARBITER=llm` is set AND a model is
actually configured, and even then falls back to `arbiter.decide()` on any failure here
(CLAUDE.md rule 7: the system must run with no model at all; rule 4: the coordinator -- which
step runs -- stays code, never an LLM's own choice).

Same blindness contract as the deterministic arbiter: `decide_with_llm`'s only parameter
is an `EvidenceStore`, this module imports no file/IO helper, and it is checked by the
same "imports no file/IO module" test as `arbiter.py` (see test_arbiter_llm.py). The
citation validator is the exact same `contract.citations` functions the deterministic
arbiter already uses -- never a second, LLM-trusting copy -- with the regenerate-on-
citation_invalid, max-2-retries rule CLAUDE.md rule 2 describes (the deterministic
arbiter, being a pure function, never needed that retry loop; this is the path it was
written for).
"""

from __future__ import annotations

import json

from . import llm_client
from .contract.citations import invalid_citations
from .schemas import Decision, ErrorState, EvidenceStore

MAX_REGENERATIONS = 2

_VALID_DECISIONS = {"covered", "not_covered", "undetermined"}
_VALID_ROUTES = {"automatic", "human_review", "fraud_review"}

_PROMPT_TEMPLATE = (
    "You are an insurance claim arbiter. You may ONLY use the facts in the EvidenceStore "
    "JSON below -- never invent a fact that is not already an attribute of one of its "
    "evidences, and never read any file. Every citation you give MUST be an evidence_id "
    "or clause_id that already exists in this EvidenceStore.\n\n"
    'Reply with ONLY a JSON object, no prose, no markdown fence, with exactly these keys: '
    '"decision" (one of "covered", "not_covered", "undetermined"), '
    '"route" (one of "automatic", "human_review", "fraud_review"), '
    '"citations" (a list of evidence_id/clause_id strings that already exist below), '
    '"eligible_amount_eur" (a number, or null if not determinable), '
    '"confidence" (a number from 0 to 1), '
    '"explanation" (a short French sentence for the policyholder, never presenting the '
    "fraud score as proof, never saying \"fraude detectee\").\n\n"
    "fraud: {fraud}\nconsistency: {consistency}\n\n"
    "EvidenceStore:\n{store_json}"
)


def _build_prompt(store: EvidenceStore) -> str:
    return _PROMPT_TEMPLATE.format(
        fraud=json.dumps(store.fraud.model_dump(mode="json"), ensure_ascii=False),
        consistency=json.dumps(store.consistency.model_dump(mode="json"), ensure_ascii=False),
        store_json=json.dumps(store.model_dump(mode="json"), ensure_ascii=False),
    )


def _extract_json(text: str) -> dict:
    import re

    stripped = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
    return json.loads(fence.group(1) if fence else stripped)


def _citation_invalid_decision(store: EvidenceStore, detail: str) -> Decision:
    """Fails closed exactly like the deterministic arbiter's own citation-invalid branch
    (arbiter.py): rejected explicitly, observable, never silently patched."""
    return Decision(
        claim_id=store.claim_id,
        decision="undetermined",
        route="human_review",
        fraud_score=store.fraud.score,
        fraud_signals=store.fraud.signals,
        eligible_amount_eur=None,
        citations=[],
        confidence=0.0,
        needs_human_review=True,
        explanation=detail,
        error_states=[ErrorState.CITATION_INVALID],
    )


def decide_with_llm(store: EvidenceStore) -> Decision:
    """Raises llm_client.LLMUnavailable if no local model is configured/reachable or every
    call fails -- callers (orchestrator.py) must catch this and fall back to
    arbiter.decide()."""
    prompt = _build_prompt(store)
    messages = [{"role": "user", "content": prompt}]

    last_invalid: list[str] = []
    for attempt in range(MAX_REGENERATIONS + 1):
        content = llm_client.complete("arbiter", messages)
        try:
            parsed = _extract_json(content)
        except (json.JSONDecodeError, AttributeError):
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {"role": "user", "content": "That was not valid JSON. Reply with only JSON."}
            )
            continue

        decision = str(parsed.get("decision", "")).strip()
        route = str(parsed.get("route", "")).strip()
        citations = parsed.get("citations", [])
        if (
            decision not in _VALID_DECISIONS
            or route not in _VALID_ROUTES
            or not isinstance(citations, list)
        ):
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Invalid: \"decision\"/\"route\" must be one of the listed enum "
                        'values and "citations" must be a list. Regenerate.'
                    ),
                }
            )
            continue

        last_invalid = invalid_citations(citations, store)
        if last_invalid:
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Invalid: citations {last_invalid} do not exist in the "
                        "EvidenceStore. Regenerate, citing only ids that already exist."
                    ),
                }
            )
            continue

        eligible_amount = parsed.get("eligible_amount_eur")
        try:
            confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.5))))
        except (TypeError, ValueError):
            confidence = 0.5

        return Decision(
            claim_id=store.claim_id,
            decision=decision,
            route=route,
            fraud_score=store.fraud.score,
            fraud_signals=store.fraud.signals,
            eligible_amount_eur=eligible_amount,
            citations=citations,
            confidence=confidence,
            needs_human_review=route != "automatic",
            explanation=str(parsed.get("explanation", "")).strip() or "Decision de l'arbitre.",
        )

    return _citation_invalid_decision(
        store,
        f"Identifiants cites ({', '.join(last_invalid) or 'format invalide'}) rejetes "
        f"apres {MAX_REGENERATIONS} tentatives de regeneration. Dossier transmis pour "
        "revue humaine.",
    )
