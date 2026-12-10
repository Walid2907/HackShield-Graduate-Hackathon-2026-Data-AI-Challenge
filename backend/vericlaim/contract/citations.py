"""The citation validator: every decision statement must cite a real evidence_id or clause
id (CLAUDE.md rule 2). Two checks, both required before a citation can be trusted:

1. existence  — the id is actually in the EvidenceStore (a clause id counts only if the
                orchestrator already embedded that clause as a source_type="contract"
                evidence via retriever.build_contract_evidence — see that function's
                docstring for why).
2. supports   — when a citation is pinned to a specific field (e.g. "this evidence_id is
                why eligible_amount_eur = 1550"), the cited evidence's own attributes
                actually carry that value, not just any value.

Deliberately EvidenceStore-only, no file I/O: this is what the blind arbiter (M8) is
allowed to call without breaking CLAUDE.md rule 1 ("the arbiter function takes an
EvidenceStore object only, its module never imports file/IO helpers").

A caller that only has a flat citation list (no field pinning) can skip straight to
`invalid_citations`; the arbiter additionally pins its eligible_amount citation through
`citation_supports_value`.
"""

from __future__ import annotations

from ..schemas import EvidenceStore


def known_clause_ids(store: EvidenceStore) -> set[str]:
    return {
        e.attributes["clause_id"]
        for e in store.evidences
        if e.source_type == "contract" and "clause_id" in e.attributes
    }


def citation_exists(citation: str, store: EvidenceStore) -> bool:
    if citation.startswith("ev-"):
        return store.get(citation) is not None
    return citation in known_clause_ids(store)


def invalid_citations(citations: list[str], store: EvidenceStore) -> list[str]:
    """Returns the subset of `citations` that don't exist. Empty means every citation is valid."""
    return [c for c in citations if not citation_exists(c, store)]


def citation_supports_value(
    evidence_id: str, store: EvidenceStore, attribute: str, value: object
) -> bool:
    """Level 2: does the cited evidence's own attributes actually carry this value?"""
    evidence = store.get(evidence_id)
    if evidence is None:
        return False
    return evidence.attributes.get(attribute) == value
