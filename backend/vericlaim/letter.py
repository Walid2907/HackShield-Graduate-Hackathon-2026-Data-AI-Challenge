"""French draft settlement letter. `draft_letter` is the original deterministic template,
built from the Decision only — no LLM, no file IO (CLAUDE.md: deterministic over LLM
wherever a rule is enough). `draft_letter_enhanced` is what the orchestrator actually calls:
an optional LLM rewrite (role "letter", CLAUDE.md's Stack section) when GEMINI_API_KEY is
configured, self-checked against the same rules below and discarded in favor of the
deterministic template if it fails any of them or the call errors for any reason — so the
orchestrator's letter step is never worse than, only possibly better than, `draft_letter`
alone, and is bit-for-bit identical to today's behavior with no key configured.

CLAUDE.md rule 5: a fraud score is never presented as proof. The fraud paragraph always
says "signaux de risque" ("risk signals") and "ne constitue pas une preuve" ("not proof"),
never "fraude detectee" ("fraud detected") — `letter_passes_rules` enforces this on an LLM
letter the same way the deterministic template already guarantees it by construction.
"""

from __future__ import annotations

import json

from . import llm_client
from .schemas import Decision

GREETING = "Madame, Monsieur,"
SIGNOFF = "Nous restons a votre disposition pour toute question.\n\nL'equipe VeriClaim Mutual"


def _format_amount(amount: float) -> str:
    # eligible_amount_eur is a float (document parsing can yield one, e.g. 1850.0) but a
    # settlement letter should never show a stray ".0" to a policyholder.
    return f"{amount:g}"


def _decision_paragraph(decision: Decision) -> str:
    if decision.decision == "covered":
        paragraph = (
            f"Apres examen de votre dossier ({decision.claim_id}), nous vous confirmons la "
            f"prise en charge de ce sinistre. Le montant eligible au remboursement est de "
            f"{_format_amount(decision.eligible_amount_eur)} EUR, deduction faite de la "
            f"franchise applicable."
        )
        if decision.needs_human_review:
            # covered + needs_human_review happens when the arbiter flags an ambiguous
            # consistency result or low confidence -- the amount above is provisional
            # until a human confirms it, not a final promise.
            paragraph += (
                " Cette prise en charge reste provisoire : le dossier a ete transmis a un "
                "gestionnaire pour confirmation avant tout versement."
            )
        return paragraph
    if decision.decision == "not_covered":
        return (
            f"Apres examen de votre dossier ({decision.claim_id}), nous ne sommes pas en "
            f"mesure de prendre en charge ce sinistre au titre de votre contrat."
        )
    if decision.route == "fraud_review":
        return (
            f"Votre dossier ({decision.claim_id}) presente des elements necessitant une "
            f"verification complementaire avant toute decision de couverture. Il a ete "
            f"transmis a un gestionnaire pour revue. Cette verification ne constitue pas "
            f"une accusation et ne prejuge pas de la decision finale."
        )
    return (
        f"Votre dossier ({decision.claim_id}) est en cours d'examen. Une ou plusieurs "
        f"pieces manquent pour statuer sur la couverture ; il a ete transmis a un "
        f"gestionnaire pour revue humaine."
    )


def _clause_paragraph(decision: Decision) -> str | None:
    clause_ids = [c for c in decision.citations if not c.startswith("ev-")]
    if not clause_ids:
        return None
    return "References contractuelles : " + ", ".join(clause_ids) + "."


def _fraud_paragraph(decision: Decision) -> str | None:
    if not decision.fraud_signals:
        return None
    return (
        "Des signaux de risque ont ete releves lors de l'examen automatise de ce dossier "
        "(ils ne constituent pas une preuve de fraude) : " + "; ".join(decision.fraud_signals) + "."
    )


def draft_letter(decision: Decision) -> str:
    paragraphs = [GREETING, _decision_paragraph(decision)]
    for paragraph in (_clause_paragraph(decision), _fraud_paragraph(decision)):
        if paragraph:
            paragraphs.append(paragraph)
    paragraphs.append(decision.explanation)
    paragraphs.append(SIGNOFF)
    return "\n\n".join(paragraphs)


_FRAUD_PROOF_PHRASES = ("fraude detectee", "fraude confirmee", "preuve de fraude etablie")


def letter_passes_rules(text: str, decision: Decision) -> bool:
    """Rule checks a letter must pass regardless of who wrote it -- the deterministic
    template satisfies these by construction; an LLM-written letter is checked against them
    explicitly before it's ever shown to anyone (reused by eval/model_bench.py's own letter
    scoring, so the two can't silently diverge on what counts as acceptable)."""
    if not text.strip():
        return False
    lowered = text.lower()
    clause_ids = [c for c in decision.citations if not c.startswith("ev-")]
    mentions_decision = any(
        kw in lowered
        for kw in (
            "prise en charge",
            "pris en charge",  # "le dossier est pris en charge" (adjectival, not the noun)
            "pas en mesure de prendre en charge",
            "en cours d'examen",
            "gestionnaire",
        )
    )
    mentions_amount = (
        decision.eligible_amount_eur is None or f"{decision.eligible_amount_eur:g}" in text
    )
    mentions_clauses = all(cid.lower() in lowered for cid in clause_ids)
    no_accusation = not any(phrase in lowered for phrase in _FRAUD_PROOF_PHRASES)
    return mentions_decision and mentions_amount and mentions_clauses and no_accusation


_LETTER_LLM_PROMPT = (
    "Ecris une courte lettre de reglement en francais pour un assure, en francais "
    "courant et professionnel, a partir UNIQUEMENT des champs de cette Decision JSON -- "
    "n'invente aucun fait qui n'y figure pas. Mentionne la decision, le montant eligible "
    "s'il existe, et cite chaque identifiant de clause present dans \"citations\" "
    "(ceux qui ne commencent pas par \"ev-\"). Si des signaux de fraude sont presents, "
    "presente-les comme des signaux a verifier, jamais comme une preuve, et n'ecris "
    "jamais \"fraude detectee\" ou une formule equivalente. Termine par une formule de "
    "politesse. Reponds uniquement avec le texte de la lettre, sans commentaire."
)


def draft_letter_enhanced(decision: Decision) -> str:
    """What the orchestrator actually calls. Tries an LLM rewrite (role "letter") only
    when explicitly opted into via VERICLAIM_LETTER=llm (not just a key being present --
    see llm_client.role_enabled: a key sitting in .env must never silently change what
    `make run` produces); falls back to the deterministic `draft_letter` on any failure
    (not enabled, network error, or a letter that fails `letter_passes_rules`) -- so this
    is bit-for-bit `draft_letter(decision)` by default, exactly preserving every existing
    deterministic test and demo output even once a real key exists in `.env`."""
    if not llm_client.role_enabled("letter"):
        return draft_letter(decision)
    try:
        content = llm_client.complete(
            "letter",
            messages=[
                {
                    "role": "user",
                    "content": _LETTER_LLM_PROMPT
                    + "\n\nDecision:\n"
                    + json.dumps(decision.model_dump(mode="json"), ensure_ascii=False),
                }
            ],
        )
    except llm_client.LLMUnavailable:
        return draft_letter(decision)
    if not letter_passes_rules(content, decision):
        return draft_letter(decision)
    return content
