"""Deterministic clause selection: which of the 5 clauses apply to a claim's current facts.

This is a lookup, not search — there are only 5 clauses, each already distinguishable by
the signals below, so BM25/dense retrieval would add latency and a dependency for the same
accuracy on this dataset (see docs/decisions.md, M5 and the 2-hour strategy in PLAN.md).

`is_collision_covered` and `select_clauses` are also what the blind arbiter (M8) imports
directly, so this module must never import anything that touches the filesystem at
runtime — `chunker.Clause` below is a TYPE_CHECKING-only import for exactly that reason
(it's used purely as a type hint on `build_contract_evidence`, never at runtime), so
`arbiter.py` can import this module without transitively pulling in chunker.py's file read.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..schemas import Evidence

if TYPE_CHECKING:
    from .chunker import Clause


@dataclass(frozen=True)
class ContractSignals:
    incident_type: str
    coverage: list[str]
    evidence_complete: bool
    contradiction_detected: bool


# The synthetic dataset's policies.json uses the English slug; the demo folder's inline
# policy block (data/sample-claim/claim.json) writes the same concept as a free-text
# French label. Normalized here, at the one comparison site, rather than at ingestion --
# that keeps Policy.coverage as the policy's own original label for form.py's
# human-readable evidence text (found by actually running the demo claim through the
# orchestrator and seeing "collision_damage" leak into a French sentence).
_COLLISION_DAMAGE_LABELS = {"collision_damage", "dommages collision"}


def is_collision_covered(incident_type: str, coverage: list[str]) -> bool:
    """Plain-args, not ContractSignals: fraud.py also needs this exact test (to decide
    whether a repair estimate is load-bearing for a claim) without constructing a full
    ContractSignals for fields it has no opinion on."""
    normalized = {c.strip().lower() for c in coverage}
    return incident_type == "collision" and bool(normalized & _COLLISION_DAMAGE_LABELS)


def select_clauses(signals: ContractSignals) -> list[str]:
    """Returns the clause ids (in citation order) that support a decision on this claim.

    Evidence-completeness is checked before contradictions: a claim that is both missing
    evidence and internally contradictory cites only C-03 (we can't even get to assessing
    coverage), never C-04. Human/fraud review for *that* case still happens — it just
    happens via needs_human_review from the missing evidence, not via a fraud-review route.
    """
    if not signals.evidence_complete:
        return ["C-03"]

    if not is_collision_covered(signals.incident_type, signals.coverage):
        return ["C-02"]

    if signals.contradiction_detected:
        return ["C-01", "C-04"]

    return ["C-01", "C-05"]


def clause_evidence_id(clause_id: str) -> str:
    return f"ev-clause-{clause_id.lower()}"


def build_contract_evidence(clause_ids: list[str], clauses: dict[str, Clause]) -> list[Evidence]:
    """Turns selected clause ids into real Evidence objects (source_type="contract").

    This is what lets the arbiter (M8) stay blind to raw files: the orchestrator calls
    this *before* handing the EvidenceStore to the arbiter, so clause text lives in the
    store as ordinary evidence (attributes.clause_id) — the arbiter never needs to load
    auto-policy-synthetic.md itself, and neither does the citation validator (see
    citations.py, which checks clause-id citations against store evidence, not a
    separately loaded contract file).
    """
    evidences = []
    for clause_id in clause_ids:
        clause = clauses[clause_id]
        evidences.append(
            Evidence(
                evidence_id=clause_evidence_id(clause_id),
                source_type="contract",
                source_ref=f"auto-policy-synthetic.md#{clause_id}",
                claim=f"{clause.title} ({clause_id}): {clause.text}",
                confidence=1.0,
                attributes={"clause_id": clause_id},
            )
        )
    return evidences
