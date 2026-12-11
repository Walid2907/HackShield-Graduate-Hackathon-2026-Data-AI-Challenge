"""Explainable, rule-based fraud scoring. No model, no LLM — every point added to the
score comes from a named, documented signal (CLAUDE.md rule 5: a fraud score is a set of
risk signals, never presented as proof; missing evidence is explicitly not a signal).

Each signal is a fixed weight; the total is clipped to [0,1]. REVIEW_THRESHOLD is the line
above which the orchestrator should route to fraud_review rather than automatic/human_review
for missing-evidence reasons.

Two of the four signals (estimate-before-incident, amount-mismatch) only fire when
`contract.retriever.is_collision_covered()` is true for this claim's incident_type and
coverage — reusing that exact function rather than approximating it, so this module and the
clause-selection logic can never silently disagree about whether a repair estimate is
actually load-bearing for a given claim.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .contract.retriever import is_collision_covered
from .schemas import FraudInfo

# Weights are additive and documented individually rather than learned, so a jury (or a
# future contributor) can see exactly why a score is what it is. They don't need to sum to
# 1.0 — several signals firing together should be able to reach "high" on their own.
WEIGHT_ESTIMATE_BEFORE_INCIDENT = 0.4
WEIGHT_AMOUNT_MISMATCH = 0.3
WEIGHT_POLICY_RECENTLY_STARTED = 0.2
WEIGHT_VAGUE_TIMING = 0.3

# A repair estimate dated after the incident by less than this is normal turnaround, not a
# signal. relative amount difference beyond this fraction between the policyholder's
# declared amount and the repair estimate counts as a mismatch. A policy started this many
# days or fewer before the incident is "recently started" (classic fraud pattern: buy
# coverage right before staging a claim).
AMOUNT_MISMATCH_RELATIVE_THRESHOLD = 0.2
POLICY_RECENTLY_STARTED_DAYS = 30

REVIEW_THRESHOLD = 0.5


def is_high_risk(fraud_score: float, consistency_status: str) -> bool:
    """Single source of truth for "should this route to fraud_review": a detected
    cross-evidence contradiction, or a fraud score at/above REVIEW_THRESHOLD on its own
    (vague-timing/recently-started-policy signals that consistency.py has no cross-check
    for). Both the orchestrator (which decides whether to embed C-04 as contract evidence)
    and the arbiter (which decides whether to cite it) call this exact function — they
    independently computing the same thing was a real bug the reviewer subagent caught:
    the arbiter's OR-with-fraud-score logic lived only in arbiter.py, so a fraud-score-only
    case got C-04 cited without it ever being embedded, and the arbiter's own citation
    validator correctly but confusingly rejected its own citation."""
    return consistency_status == "inconsistent" or fraud_score >= REVIEW_THRESHOLD

# English only: the synthetic dataset's incident descriptions are in English
# (data/synthetic-dataset/claims.json); the French demo letter is generated downstream
# from the Decision, not from these keywords.
_VAGUE_TIMING_KEYWORDS = ("alleged", "overnight")


@dataclass
class _Signal:
    weight: float
    message: str


@dataclass
class FraudFacts:
    incident_type: str
    incident_date: str
    incident_description: str
    coverage: list[str] = field(default_factory=list)
    declared_amount_eur: float | None = None
    estimate_amount_eur: float | None = None
    estimate_date: str | None = None
    policy_effective_from: str | None = None


def _estimate_relied_on(facts: FraudFacts) -> bool:
    # The exact same test contract/retriever.py uses to decide coverage. Only when it's
    # true is this repair estimate actually load-bearing for a coverage/amount decision —
    # for an excluded claim, scrutinizing the estimate's date/amount would be noise, not a
    # fraud signal. Shared, not re-derived, so the two checks can't silently diverge.
    return is_collision_covered(facts.incident_type, facts.coverage)


def _estimate_before_incident(facts: FraudFacts) -> _Signal | None:
    if not _estimate_relied_on(facts):
        return None
    if not facts.estimate_date or facts.estimate_date >= facts.incident_date:
        return None
    return _Signal(
        WEIGHT_ESTIMATE_BEFORE_INCIDENT,
        f"Le devis ({facts.estimate_date}) est date avant le sinistre declare "
        f"({facts.incident_date}).",
    )


def _amount_mismatch(facts: FraudFacts) -> _Signal | None:
    if not _estimate_relied_on(facts):
        return None
    if facts.declared_amount_eur is None or facts.estimate_amount_eur is None:
        return None
    if facts.estimate_amount_eur == 0:
        return None
    diff = abs(facts.declared_amount_eur - facts.estimate_amount_eur)
    relative_diff = diff / facts.estimate_amount_eur
    if relative_diff <= AMOUNT_MISMATCH_RELATIVE_THRESHOLD:
        return None
    return _Signal(
        WEIGHT_AMOUNT_MISMATCH,
        f"Montant declare ({facts.declared_amount_eur:g} EUR) incoherent avec le devis "
        f"({facts.estimate_amount_eur:g} EUR).",
    )


def _policy_recently_started(facts: FraudFacts) -> _Signal | None:
    if not facts.policy_effective_from:
        return None
    try:
        incident = date.fromisoformat(facts.incident_date)
        effective_from = date.fromisoformat(facts.policy_effective_from)
    except ValueError:
        return None
    gap_days = (incident - effective_from).days
    if gap_days < 0 or gap_days > POLICY_RECENTLY_STARTED_DAYS:
        return None
    return _Signal(
        WEIGHT_POLICY_RECENTLY_STARTED,
        f"La police a pris effet le {facts.policy_effective_from}, "
        f"{gap_days} jour(s) avant le sinistre.",
    )


def _vague_timing(facts: FraudFacts) -> _Signal | None:
    text = facts.incident_description.lower()
    hits = [kw for kw in _VAGUE_TIMING_KEYWORDS if kw in text]
    if not hits:
        return None
    return _Signal(
        WEIGHT_VAGUE_TIMING,
        f"Description emploie un vocabulaire vague/incertain ({', '.join(hits)}) : "
        f"\"{facts.incident_description}\"",
    )


_SIGNAL_CHECKS = (
    _estimate_before_incident,
    _amount_mismatch,
    _policy_recently_started,
    _vague_timing,
)


def assess(facts: FraudFacts) -> FraudInfo:
    fired = [check(facts) for check in _SIGNAL_CHECKS]
    fired = [s for s in fired if s is not None]
    score = min(sum(s.weight for s in fired), 1.0)
    return FraudInfo(score=score, signals=[s.message for s in fired])
