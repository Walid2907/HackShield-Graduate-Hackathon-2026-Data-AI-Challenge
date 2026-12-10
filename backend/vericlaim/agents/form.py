"""Form specialist: turns the already-parsed claim form/policy fields into Evidence.

No extraction uncertainty here — the values come straight out of structured JSON that
ingest.py already validated, so every evidence gets confidence=1.0.
"""

from __future__ import annotations

from ..ingest import RawClaim
from ..schemas import AgentResult, Evidence

AGENT_NAME = "form"


def run(claim: RawClaim) -> AgentResult:
    evidences: list[Evidence] = []

    evidences.append(
        Evidence(
            evidence_id="ev-form-incident-date",
            source_type="form",
            source_ref="claim.json#/incident/date",
            claim=f"La date du sinistre declaree est le {claim.incident_date}.",
            confidence=1.0,
            attributes={"incident_date": claim.incident_date},
        )
    )
    evidences.append(
        Evidence(
            evidence_id="ev-form-incident-type",
            source_type="form",
            source_ref="claim.json#/incident/type",
            claim=f"Le type de sinistre declare est : {claim.incident_type}.",
            confidence=1.0,
            attributes={"incident_type": claim.incident_type},
        )
    )
    if claim.incident_description:
        evidences.append(
            Evidence(
                evidence_id="ev-form-incident-description",
                source_type="form",
                source_ref="claim.json#/incident/description",
                claim=f"Description declaree : {claim.incident_description}",
                confidence=1.0,
                attributes={"description": claim.incident_description},
            )
        )
    if claim.estimated_amount_eur is not None:
        evidences.append(
            Evidence(
                evidence_id="ev-form-declared-amount",
                source_type="form",
                source_ref="claim.json#/incident/estimated_amount_eur",
                claim=f"Le montant declare par l'assure est de {claim.estimated_amount_eur} EUR.",
                confidence=1.0,
                attributes={"amount_eur": claim.estimated_amount_eur},
            )
        )
    if claim.policy is not None:
        evidences.append(
            Evidence(
                evidence_id="ev-form-policy-coverage",
                source_type="form",
                source_ref="claim.json#/policy/coverage",
                claim=f"La police couvre : {', '.join(claim.policy.coverage)}.",
                confidence=1.0,
                attributes={"coverage": claim.policy.coverage, "policy_id": claim.policy.policy_id},
            )
        )
        evidences.append(
            Evidence(
                evidence_id="ev-form-policy-deductible",
                source_type="form",
                source_ref="claim.json#/policy/deductible_eur",
                claim=f"La franchise applicable est de {claim.policy.deductible_eur} EUR.",
                confidence=1.0,
                attributes={"deductible_eur": claim.policy.deductible_eur},
            )
        )

    return AgentResult(agent=AGENT_NAME, evidences=evidences)
