"""Cross-modal consistency auditor: do the form, document and policy evidences already in
the EvidenceStore agree with each other? Reads the store only — no raw files, same
EvidenceStore-only discipline the blind arbiter (M8) will need.

Date/amount checks are gated on `is_collision_covered()`, exactly like fraud.py's — for the
same reason: the dataset reuses one repair-estimate.txt across several claims, and a claim
excluded from coverage on an unrelated clause (e.g. mechanical_failure, C-02) never actually
relies on that estimate, so a stale/mismatched estimate there isn't an inconsistency, it's
irrelevant. See docs/decisions.md, M6 and M7.
"""

from __future__ import annotations

from .contract.retriever import is_collision_covered
from .fraud import AMOUNT_MISMATCH_RELATIVE_THRESHOLD
from .schemas import ConsistencyInfo, EvidenceStore

# >= this many issues is "inconsistent" (route to fraud_review); exactly one is merely
# "ambiguous" (worth a human look, not yet a fraud-review-grade pattern).
INCONSISTENT_ISSUE_COUNT = 2


def _check_type_vs_coverage(store: EvidenceStore) -> str | None:
    type_ev = store.get("ev-form-incident-type")
    coverage_ev = store.get("ev-form-policy-coverage")
    if type_ev is None or coverage_ev is None:
        return None

    incident_type = type_ev.attributes.get("incident_type") or ""
    coverage = coverage_ev.attributes.get("coverage", [])
    # Reuses is_collision_covered() rather than matching "collision_damage" directly, so
    # this check and the arbiter's coverage decision can't silently diverge on which
    # coverage labels count (e.g. the demo folder's French "dommages collision" vs. the
    # synthetic dataset's English "collision_damage") -- a real false positive this
    # module had until the alias handling was centralized in contract/retriever.py.
    if incident_type == "collision" and not is_collision_covered(incident_type, coverage):
        return (
            f"{type_ev.evidence_id} declares a collision, but {coverage_ev.evidence_id} "
            f"does not list recognized collision coverage."
        )
    return None


def _check_dates(store: EvidenceStore) -> str | None:
    incident_ev = store.get("ev-form-incident-date")
    estimate_ev = store.get("ev-pdf-estimate-date")
    if incident_ev is None or estimate_ev is None:
        return None

    incident_date = incident_ev.attributes.get("incident_date")
    estimate_date = estimate_ev.attributes.get("date")
    if estimate_date is None or incident_date is None or estimate_date >= incident_date:
        return None
    return (
        f"{estimate_ev.evidence_id} ({estimate_date}) is dated before "
        f"{incident_ev.evidence_id} ({incident_date})."
    )


def _check_amounts(store: EvidenceStore) -> str | None:
    declared_ev = store.get("ev-form-declared-amount")
    estimate_ev = store.get("ev-pdf-estimate-amount")
    if declared_ev is None or estimate_ev is None:
        return None

    declared = declared_ev.attributes.get("amount_eur")
    estimate = estimate_ev.attributes.get("amount_eur")
    if declared is None or estimate is None or estimate == 0:
        return None
    if abs(declared - estimate) / estimate <= AMOUNT_MISMATCH_RELATIVE_THRESHOLD:
        return None
    return (
        f"{declared_ev.evidence_id} ({declared} EUR) does not match "
        f"{estimate_ev.evidence_id} ({estimate} EUR)."
    )


def audit(store: EvidenceStore) -> ConsistencyInfo:
    issues: list[str] = []

    type_issue = _check_type_vs_coverage(store)
    if type_issue:
        issues.append(type_issue)

    type_ev = store.get("ev-form-incident-type")
    coverage_ev = store.get("ev-form-policy-coverage")
    incident_type = type_ev.attributes.get("incident_type") if type_ev else ""
    coverage = coverage_ev.attributes.get("coverage", []) if coverage_ev else []

    if is_collision_covered(incident_type, coverage):
        for check in (_check_dates, _check_amounts):
            issue = check(store)
            if issue:
                issues.append(issue)

    if len(issues) >= INCONSISTENT_ISSUE_COUNT:
        status = "inconsistent"
    elif len(issues) == 1:
        status = "ambiguous"
    else:
        status = "consistent"

    return ConsistencyInfo(status=status, issues=issues)
