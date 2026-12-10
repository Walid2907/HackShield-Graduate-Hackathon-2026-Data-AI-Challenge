"""French draft settlement letter, built from the Decision only — no LLM, no file IO,
template-based (CLAUDE.md: deterministic over LLM wherever a rule is enough; letters/UI
text/demo are in French, code and comments stay in English).

CLAUDE.md rule 5: a fraud score is never presented as proof. The fraud paragraph always
says "signaux de risque" ("risk signals") and "ne constitue pas une preuve" ("not proof"),
never "fraude detectee" ("fraud detected").
"""

from __future__ import annotations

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
