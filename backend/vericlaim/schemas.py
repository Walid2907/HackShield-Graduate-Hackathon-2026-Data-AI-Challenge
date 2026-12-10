"""Pydantic models for the VeriClaim EvidenceStore contract and decision output.

EvidenceStore/Evidence/FraudInfo/ConsistencyInfo must stay compatible with
contracts/evidence-store.schema.json (see backend/tests/test_schemas.py for the
round-trip check against that file). Decision follows the shape documented in
RESULTS_EXPECTATIONS.md.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

EVIDENCE_ID_PATTERN = r"^ev-[a-z0-9-]+$"

SourceType = Literal["form", "image", "pdf", "audio", "contract"]
ConsistencyStatus = Literal["consistent", "ambiguous", "inconsistent"]
CoverageDecision = Literal["covered", "not_covered", "undetermined"]
Route = Literal["automatic", "human_review", "fraud_review"]


class ErrorState(str, Enum):
    """The 5 error states from ARCHITECTURE.md. Names are exact, nothing else is added."""

    INVALID_INPUT = "invalid_input"
    LOW_QUALITY = "low_quality"
    EXTRACTION_FAILED = "extraction_failed"
    CITATION_INVALID = "citation_invalid"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class Evidence(BaseModel):
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    source_type: SourceType
    source_ref: str | None = None
    claim: str
    confidence: float = Field(ge=0, le=1)
    attributes: dict = Field(default_factory=dict)


class FraudInfo(BaseModel):
    score: float = Field(ge=0, le=1)
    signals: list[str] = Field(default_factory=list)


class ConsistencyInfo(BaseModel):
    status: ConsistencyStatus
    issues: list[str] = Field(default_factory=list)


class EvidenceStore(BaseModel):
    claim_id: str
    domain: Literal["auto"]
    evidences: list[Evidence] = Field(default_factory=list)
    fraud: FraudInfo
    consistency: ConsistencyInfo

    def get(self, evidence_id: str) -> Evidence | None:
        return next((e for e in self.evidences if e.evidence_id == evidence_id), None)


class AgentResult(BaseModel):
    """What a specialist agent (form/document/image/audio) returns to the orchestrator."""

    agent: str
    evidences: list[Evidence] = Field(default_factory=list)
    error: ErrorState | None = None
    detail: str | None = None


class Decision(BaseModel):
    """Fields from the results/example-decision.json shape in RESULTS_EXPECTATIONS.md."""

    claim_id: str
    decision: CoverageDecision
    route: Route
    fraud_score: float = Field(ge=0, le=1)
    fraud_signals: list[str] = Field(default_factory=list)
    eligible_amount_eur: float | None = None
    citations: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    needs_human_review: bool
    explanation: str
    error_states: list[ErrorState] = Field(default_factory=list)
