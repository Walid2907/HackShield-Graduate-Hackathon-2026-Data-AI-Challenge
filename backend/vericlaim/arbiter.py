"""The blind arbiter: decide(store: EvidenceStore) -> Decision.

Reads ONLY the EvidenceStore — no raw files, no paths, no policy object loaded from disk.
Every fact this module uses (incident type, coverage, deductible, declared/estimate
amounts, fraud score, consistency status) is already sitting in Evidence.attributes or in
the store's own `fraud`/`consistency` fields, put there by the specialists, fraud.py,
consistency.py and contract/retriever.py *before* this module ever runs. This module's own
imports are checked by backend/tests/test_arbiter.py to contain no file/IO module.

Deterministic, no LLM — the coordinator (orchestrator) decides which steps run; this
function just applies fixed rules. "Regenerate on citation_invalid" (CLAUDE.md rule 2)
would matter for a probabilistic arbiter; this one is a pure function of its input, so a
citation mismatch here means the orchestrator failed to embed a clause it should have —
that's a bug, not something retrying the same deterministic call would fix. It fails
closed (human_review, error_states=[citation_invalid]) immediately instead.
"""

from __future__ import annotations

from .contract.citations import citation_supports_value, invalid_citations
from .contract.retriever import ContractSignals, is_collision_covered, select_clauses
from .fraud import REVIEW_THRESHOLD
from .schemas import Decision, ErrorState, EvidenceStore

LOW_CONFIDENCE_THRESHOLD = 0.6


def _form_fact(store: EvidenceStore, evidence_id: str, attribute: str):
    evidence = store.get(evidence_id)
    return evidence.attributes.get(attribute) if evidence else None


def _damage_image_evidence_ids(store: EvidenceStore) -> list[str]:
    """Image evidence showing actual damage (severity not "none"/missing) — cited
    alongside the form/document facts so a "covered" or "fraud_review" decision doesn't
    rest on text evidence alone when a damage photo exists (CLAUDE.md wants multimodal
    evidence actually combined, not just each modality producing evidence in isolation)."""
    return [
        e.evidence_id
        for e in store.evidences
        if e.source_type == "image" and e.attributes.get("severity") not in (None, "none")
    ]


def _confidence(cited_evidence_ids: list[str], store: EvidenceStore) -> float:
    # A citation that doesn't resolve (store.get returns None) is a bug the citation
    # validator below will catch and route to human_review -- confidence just needs to
    # not crash computing it, not pretend the missing evidence is present.
    cited_evidences = [store.get(cid) for cid in cited_evidence_ids if cid.startswith("ev-")]
    confidences = [e.confidence for e in cited_evidences if e is not None]
    base = min(confidences) if confidences else 0.5
    if store.consistency.status == "inconsistent":
        base -= 0.3
    elif store.consistency.status == "ambiguous":
        base -= 0.15
    return round(max(0.0, min(1.0, base)), 2)


def decide(store: EvidenceStore) -> Decision:
    incident_type = _form_fact(store, "ev-form-incident-type", "incident_type") or ""
    coverage = _form_fact(store, "ev-form-policy-coverage", "coverage") or []
    deductible = _form_fact(store, "ev-form-policy-deductible", "deductible_eur")
    estimate_amount = _form_fact(store, "ev-pdf-estimate-amount", "amount_eur")

    evidence_complete = estimate_amount is not None
    # Either source of risk routes to fraud_review: a detected cross-evidence
    # contradiction, or a fraud score at/above the review threshold even without one
    # (e.g. vague-timing wording or a recently-started policy, which fraud.py scores but
    # consistency.py has no corresponding cross-check for). C-04's own text ("a fraud
    # signal is not, by itself, proof of fraud") covers this broader reading already.
    contradiction_detected = (
        store.consistency.status == "inconsistent" or store.fraud.score >= REVIEW_THRESHOLD
    )
    signals = ContractSignals(
        incident_type=incident_type,
        coverage=coverage,
        evidence_complete=evidence_complete,
        contradiction_detected=contradiction_detected,
    )
    clause_citations = select_clauses(signals)
    damage_images = _damage_image_evidence_ids(store)

    if not evidence_complete:
        citations = [*clause_citations, "ev-form-incident-type"]
        decision = Decision(
            claim_id=store.claim_id,
            decision="undetermined",
            route="human_review",
            fraud_score=store.fraud.score,
            fraud_signals=store.fraud.signals,
            eligible_amount_eur=None,
            citations=citations,
            confidence=_confidence(citations, store),
            needs_human_review=True,
            explanation=(
                "Une piece essentielle (devis de reparation) est manquante pour statuer "
                "sur la couverture. L'absence de piece ne constitue pas, par elle-meme, "
                "un signal de fraude (clause C-03). Dossier transmis pour revue humaine."
            ),
        )
    elif not is_collision_covered(incident_type, coverage):
        citations = [*clause_citations, "ev-form-incident-type", "ev-form-policy-coverage"]
        decision = Decision(
            claim_id=store.claim_id,
            decision="not_covered",
            route="automatic",
            fraud_score=store.fraud.score,
            fraud_signals=store.fraud.signals,
            eligible_amount_eur=None,
            citations=citations,
            confidence=_confidence(citations, store),
            needs_human_review=False,
            explanation=(
                f"Le sinistre declare ({incident_type}) n'entre pas dans le champ des "
                f"garanties couvertes par le contrat (clause C-02). Refus automatique."
            ),
        )
    elif contradiction_detected:
        citations = [
            *clause_citations,
            "ev-form-incident-date",
            "ev-pdf-estimate-date",
            "ev-form-declared-amount",
            "ev-pdf-estimate-amount",
            *damage_images,
        ]
        decision = Decision(
            claim_id=store.claim_id,
            decision="undetermined",
            route="fraud_review",
            fraud_score=store.fraud.score,
            fraud_signals=store.fraud.signals,
            eligible_amount_eur=None,
            citations=citations,
            confidence=_confidence(citations, store),
            needs_human_review=True,
            explanation=(
                "Des signaux de risque significatifs ont ete releves sur ce dossier "
                "(contradictions entre pieces et/ou score de fraude eleve, clause C-04). "
                "Ces signaux ne constituent pas une preuve de fraude ; le dossier est "
                "transmis a un gestionnaire pour revue."
            ),
        )
    else:
        eligible_amount = estimate_amount
        if deductible is not None:
            eligible_amount = max(estimate_amount - deductible, 0)
        # deductible is None only if ingest.py's policy parsing changes to stop
        # defaulting deductible_eur to 0 for a policy that omits it, or a claim with no
        # policy ever reaches this branch -- today every covered claim has one.
        citations = [
            *clause_citations,
            "ev-form-incident-date",
            "ev-pdf-estimate-amount",
            *damage_images,
        ]
        route = "automatic"
        confidence = _confidence(citations, store)
        needs_human_review = False
        explanation = (
            f"Collision couverte (clause C-01). Montant eligible : devis de "
            f"{estimate_amount} EUR moins franchise de {deductible} EUR = "
            f"{eligible_amount} EUR (clause C-05)."
        )
        if store.consistency.status == "ambiguous":
            route = "human_review"
            needs_human_review = True
            explanation += (
                " Un element du dossier reste a clarifier avant confirmation finale ; "
                "transmis pour revue humaine."
            )
        if confidence < LOW_CONFIDENCE_THRESHOLD:
            route = "human_review"
            needs_human_review = True
            explanation += (
                f" Confiance ({confidence}) sous le seuil de {LOW_CONFIDENCE_THRESHOLD} ; "
                f"transmis pour revue humaine."
            )

        decision = Decision(
            claim_id=store.claim_id,
            decision="covered",
            route=route,
            fraud_score=store.fraud.score,
            fraud_signals=store.fraud.signals,
            eligible_amount_eur=eligible_amount,
            citations=citations,
            confidence=confidence,
            needs_human_review=needs_human_review,
            explanation=explanation,
        )

    invalid = invalid_citations(decision.citations, store)
    # Level 2 (CLAUDE.md rule 2 in full): when the decision pins a specific number to a
    # specific citation, confirm the cited evidence's own attributes actually carry it --
    # not just that the id exists (level 1, above). This can't actually diverge today
    # (eligible_amount is read from this exact attribute a few lines up), so it's drift
    # protection for if that ever changes, not a currently-reachable failure mode — see
    # test_arbiter_fails_closed_when_the_cited_amount_evidence_stops_supporting_it, which
    # proves the wiring is live by monkeypatching rather than by a naturally divergent store.
    if decision.eligible_amount_eur is not None and not citation_supports_value(
        "ev-pdf-estimate-amount", store, "amount_eur", estimate_amount
    ):
        invalid.append("ev-pdf-estimate-amount (does not support the cited amount_eur)")

    if invalid:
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
            explanation=(
                f"Des identifiants cites ({', '.join(invalid)}) n'existent pas dans "
                f"l'EvidenceStore. Sortie rejetee explicitement ; dossier transmis pour "
                f"revue humaine."
            ),
            error_states=[ErrorState.CITATION_INVALID],
        )
    return decision
