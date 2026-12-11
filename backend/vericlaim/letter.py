"""Draft settlement letter (English). `draft_letter` is the original deterministic
template, built from the Decision only -- no LLM, no file IO (CLAUDE.md: deterministic over
LLM wherever a rule is enough). `draft_letter_enhanced` is what the orchestrator actually
calls: an optional rewrite by a local model (role "letter", CLAUDE.md's Stack section) when
VERICLAIM_LETTER=llm is set and a local Ollama server is running, self-checked against the
same rules below and discarded in favor of the deterministic template if it fails any of
them or the call errors for any reason -- so the orchestrator's letter step is never worse
than, only possibly better than, `draft_letter` alone, and is bit-for-bit identical to it
by default.

CLAUDE.md rule 5: a fraud score is never presented as proof. The fraud paragraph always
says "risk signals" and "not proof of fraud", never "fraud detected" -- `letter_passes_rules`
enforces this on an LLM letter the same way the deterministic template already guarantees
it by construction.
"""

from __future__ import annotations

import json

from . import llm_client
from .schemas import Decision

GREETING = "Dear policyholder,"
SIGNOFF = "Please do not hesitate to contact us with any questions.\n\nThe VeriClaim Mutual team"


def _format_amount(amount: float) -> str:
    # eligible_amount_eur is a float (document parsing can yield one, e.g. 1850.0) but a
    # settlement letter should never show a stray ".0" to a policyholder.
    return f"{amount:g}"


def _decision_paragraph(decision: Decision) -> str:
    if decision.decision == "covered":
        paragraph = (
            f"After reviewing your claim ({decision.claim_id}), we confirm that it is "
            f"covered. The eligible amount is "
            f"{_format_amount(decision.eligible_amount_eur)} EUR, after the applicable "
            f"deductible."
        )
        if decision.needs_human_review:
            # covered + needs_human_review happens when the arbiter flags an ambiguous
            # consistency result or low confidence -- the amount above is provisional
            # until a human confirms it, not a final promise.
            paragraph += (
                " This cover is provisional: the claim has been sent to a claims handler "
                "for confirmation before any payment."
            )
        return paragraph
    if decision.decision == "not_covered":
        return (
            f"After reviewing your claim ({decision.claim_id}), we are unable to cover it "
            f"under your policy."
        )
    if decision.route == "fraud_review":
        return (
            f"Your claim ({decision.claim_id}) needs additional checks before any coverage "
            f"decision. It has been sent to an expert for review. This check is not an "
            f"accusation and does not prejudge the final decision."
        )
    return (
        f"Your claim ({decision.claim_id}) is under review. One or more documents are "
        f"missing to decide on coverage; it has been sent to a claims handler for review."
    )


def _clause_paragraph(decision: Decision) -> str | None:
    clause_ids = [c for c in decision.citations if not c.startswith("ev-")]
    if not clause_ids:
        return None
    return "Policy references: " + ", ".join(clause_ids) + "."


def _fraud_paragraph(decision: Decision) -> str | None:
    if not decision.fraud_signals:
        return None
    return (
        "Risk signals were found during the automated review of this claim (they are not "
        "proof of fraud): " + "; ".join(decision.fraud_signals) + "."
    )


def draft_letter(decision: Decision) -> str:
    paragraphs = [GREETING, _decision_paragraph(decision)]
    for paragraph in (_clause_paragraph(decision), _fraud_paragraph(decision)):
        if paragraph:
            paragraphs.append(paragraph)
    paragraphs.append(decision.explanation)
    paragraphs.append(SIGNOFF)
    return "\n\n".join(paragraphs)


_FRAUD_PROOF_PHRASES = (
    "fraud detected",
    "fraud confirmed",
    "proven fraud",
    "fraude detectee",
    "fraude confirmee",
)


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
            "is covered",
            "it is covered",
            "unable to cover",
            "under review",
            "claims handler",
            "expert",
        )
    )
    mentions_amount = (
        decision.eligible_amount_eur is None or f"{decision.eligible_amount_eur:g}" in text
    )
    mentions_clauses = all(cid.lower() in lowered for cid in clause_ids)
    no_accusation = not any(phrase in lowered for phrase in _FRAUD_PROOF_PHRASES)
    return mentions_decision and mentions_amount and mentions_clauses and no_accusation


_LETTER_LLM_PROMPT = (
    "Write a short settlement letter in plain, professional English for a policyholder, "
    "using ONLY the fields of this Decision JSON -- do not invent any fact that is not in "
    "it. State the decision, the eligible amount if there is one, and cite every clause id "
    "listed in \"citations\" (those that do not start with \"ev-\"). If fraud signals "
    "are present, present them as signals to be checked, never as proof, and never write "
    "\"fraud detected\" or any equivalent. End with a polite closing. Reply with the "
    "letter text only, no comment."
)


def draft_letter_enhanced(decision: Decision) -> str:
    """What the orchestrator actually calls. Tries a local-model rewrite (role "letter")
    only when explicitly opted into via VERICLAIM_LETTER=llm (a running Ollama server
    alone must never silently change what `make run` produces); falls back to the
    deterministic `draft_letter` on any failure (not enabled, local server unavailable, or
    a letter that fails `letter_passes_rules`) -- so this is bit-for-bit
    `draft_letter(decision)` by default, preserving every deterministic test and demo
    output."""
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
