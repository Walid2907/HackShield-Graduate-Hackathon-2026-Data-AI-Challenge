"""The 3 perturbations named in PLAN.md M10/M11, as runnable, labeled cases the eval bench
can score: removed attachment, shifted incident date, invented citation. Each is a thin
wrapper that temporarily swaps one module-level function (restored in `finally`, no pytest
fixture available here) and runs CLM-SYN-001 through the real `run_claim` graph -- the same
mechanism backend/tests/test_orchestrator.py's own perturbation tests use via monkeypatch,
applied manually so this module has no pytest dependency.

These are variations of one of the 4 labeled dev-set cases, not a separate held-out set
(PLAN.md M11, docs/limits.md) -- the eval report says so explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from vericlaim import arbiter as arbiter_module
from vericlaim import orchestrator as orchestrator_module
from vericlaim.orchestrator import ClaimOutcome, run_claim


@dataclass(frozen=True)
class Perturbation:
    name: str
    claim_id: str
    expected_decision: str
    expected_route: str
    run: Callable[[], ClaimOutcome]
    expected_citation: str | None = None
    expected_error_state: str | None = None


def _removed_attachment_outcome() -> ClaimOutcome:
    """Strip CLM-SYN-001's repair-estimate attachment -- must reach CLM-SYN-002's shape
    (missing evidence -> C-03 -> human_review), never a fraud signal (CLAUDE.md rule 5)."""
    real_load = orchestrator_module.load_synthetic_claim

    def load_without_estimate(claim_id, dataset_dir=None):
        claim = real_load(claim_id, dataset_dir)
        claim.attachments = [a for a in claim.attachments if a.source_type != "pdf"]
        return claim

    orchestrator_module.load_synthetic_claim = load_without_estimate
    try:
        return run_claim("CLM-SYN-001")
    finally:
        orchestrator_module.load_synthetic_claim = real_load


def _shifted_date_outcome() -> ClaimOutcome:
    """Move CLM-SYN-001's incident date after its repair estimate's date (normally the
    estimate follows the incident). Fires fraud.py's estimate-before-incident signal and
    consistency.py's own date check independently; the coverage decision doesn't flip, but
    the resulting ambiguous consistency routes it to human_review instead of automatic."""
    real_load = orchestrator_module.load_synthetic_claim

    def load_with_shifted_date(claim_id, dataset_dir=None):
        claim = real_load(claim_id, dataset_dir)
        claim.incident_date = "2026-11-25"
        return claim

    orchestrator_module.load_synthetic_claim = load_with_shifted_date
    try:
        return run_claim("CLM-SYN-001")
    finally:
        orchestrator_module.load_synthetic_claim = real_load


def _invented_citation_outcome() -> ClaimOutcome:
    """Force the arbiter to cite a clause ("C-99") the orchestrator's clause-lookup step
    never embedded as evidence, through the real run_claim graph -- proves the citation
    validator fails closed end-to-end (CLAUDE.md rules 2 and 3), not just at the arbiter
    unit level."""
    real_select_clauses = arbiter_module.select_clauses

    def inventing_select_clauses(signals):
        return [*real_select_clauses(signals), "C-99"]

    arbiter_module.select_clauses = inventing_select_clauses
    try:
        return run_claim("CLM-SYN-001")
    finally:
        arbiter_module.select_clauses = real_select_clauses


PERTURBATIONS: list[Perturbation] = [
    Perturbation(
        name="removed_attachment",
        claim_id="CLM-SYN-001",
        expected_decision="undetermined",
        expected_route="human_review",
        expected_citation="C-03",
        run=_removed_attachment_outcome,
    ),
    Perturbation(
        name="shifted_date",
        claim_id="CLM-SYN-001",
        expected_decision="covered",
        expected_route="human_review",
        run=_shifted_date_outcome,
    ),
    Perturbation(
        name="invented_citation",
        claim_id="CLM-SYN-001",
        expected_decision="undetermined",
        expected_route="human_review",
        expected_error_state="citation_invalid",
        run=_invented_citation_outcome,
    ),
]
