"""Load a claim (either the sample-claim folder shape or the synthetic-dataset shape),
resolve its attachments, and reject invalid input explicitly.

This module only reads/validates structure. It is deliberately not the orchestrator: it
raises IngestionError, the orchestrator (M4) turns that into a routed Decision.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .schemas import ErrorState

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = REPO_ROOT / "data"

# The EvidenceStore contract's `domain` field has exactly one enum value ("auto"). There is
# nothing to classify: every claim in this dataset is auto, so "classification" is this
# one-line assertion, not a zero-shot model call (see docs/decisions.md, M2).
SUPPORTED_DOMAINS = {"auto"}

_EXTENSION_TO_SOURCE_TYPE = {
    ".svg": "image",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".txt": "pdf",  # the repo's repair-estimate.txt stands in for a scanned PDF (see DATASETS.md)
    ".pdf": "pdf",
    ".wav": "audio",
    ".mp3": "audio",
}


class IngestionError(Exception):
    """Raised when a claim cannot be loaded. Carries the exact ErrorState to route on."""

    def __init__(self, error: ErrorState, detail: str) -> None:
        self.error = error
        self.detail = detail
        super().__init__(detail)


@dataclass
class Attachment:
    source_type: str
    path: Path


@dataclass
class Policy:
    policy_id: str
    coverage: list[str]
    deductible_eur: float
    effective_from: str | None = None
    effective_to: str | None = None
    product: str | None = None


@dataclass
class RawClaim:
    claim_id: str
    domain: str
    incident_date: str
    incident_type: str
    incident_description: str
    estimated_amount_eur: float | None
    attachments: list[Attachment] = field(default_factory=list)
    policy: Policy | None = None


def _read_json(path: Path) -> dict | list:
    if not path.exists():
        raise IngestionError(ErrorState.INVALID_INPUT, f"missing file: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise IngestionError(ErrorState.INVALID_INPUT, f"malformed JSON in {path}: {exc}") from exc


def _require(data: dict, key: str, context: str) -> object:
    if key not in data:
        raise IngestionError(
            ErrorState.INVALID_INPUT, f"missing required field: {key} ({context})"
        )
    return data[key]


def classify_domain(raw_domain: str | None) -> str:
    """The dataset only ever contains "auto" claims; this is a validation, not a model call."""
    domain = raw_domain or "auto"
    if domain not in SUPPORTED_DOMAINS:
        raise IngestionError(ErrorState.INVALID_INPUT, f"unsupported domain: {domain}")
    return domain


def _attachment_source_type(path: Path) -> str:
    source_type = _EXTENSION_TO_SOURCE_TYPE.get(path.suffix.lower())
    if source_type is None:
        raise IngestionError(ErrorState.INVALID_INPUT, f"unsupported file type: {path.name}")
    return source_type


def _resolve_attachment(base_dir: Path, raw_path: str) -> Attachment:
    path = (base_dir / raw_path).resolve()
    if not path.exists():
        raise IngestionError(ErrorState.INVALID_INPUT, f"missing attachment: {raw_path}")
    return Attachment(source_type=_attachment_source_type(path), path=path)


def load_sample_claim(folder: Path | None = None) -> RawClaim:
    """Load the single-folder form used by data/sample-claim/ (claim.json + inline policy)."""
    folder = folder or (DATA_ROOT / "sample-claim")
    raw = _read_json(folder / "claim.json")

    claim_id = _require(raw, "claim_id", str(folder))
    domain = classify_domain(raw.get("domain"))
    incident = _require(raw, "incident", claim_id)

    policy_data = raw.get("policy")
    policy = None
    if policy_data:
        policy_id = _require(policy_data, "policy_id", claim_id)
        # Kept as the policy's own original label (French, in this folder's convention) --
        # form.py displays it verbatim in human-readable evidence text; normalizing it
        # against the synthetic dataset's English slug happens at the comparison site
        # (contract/retriever.is_collision_covered), not here, so this stays display text.
        coverage = [policy_data["coverage"]] if "coverage" in policy_data else []
        policy = Policy(
            policy_id=policy_id,
            coverage=coverage,
            deductible_eur=policy_data.get("deductible_eur", 0),
        )

    attachments = [
        _resolve_attachment(folder, att["path"]) for att in raw.get("attachments", [])
    ]

    return RawClaim(
        claim_id=claim_id,
        domain=domain,
        incident_date=_require(incident, "date", claim_id),
        incident_type=incident.get("type", "collision"),
        incident_description=incident.get("description", ""),
        estimated_amount_eur=incident.get("estimated_amount_eur"),
        attachments=attachments,
        policy=policy,
    )


def _load_policies(dataset_dir: Path) -> dict[str, Policy]:
    raw_policies = _read_json(dataset_dir / "policies.json")
    return {
        p["policy_id"]: Policy(
            policy_id=p["policy_id"],
            coverage=p.get("coverage", []),
            deductible_eur=p.get("deductible_eur", 0),
            effective_from=p.get("effective_from"),
            effective_to=p.get("effective_to"),
            product=p.get("product"),
        )
        for p in raw_policies
    }


def load_synthetic_claims(dataset_dir: Path | None = None) -> dict[str, RawClaim]:
    """Load every claim in data/synthetic-dataset/ (claims.json + policies.json)."""
    dataset_dir = dataset_dir or (DATA_ROOT / "synthetic-dataset")
    raw_claims = _read_json(dataset_dir / "claims.json")
    policies = _load_policies(dataset_dir)

    claims: dict[str, RawClaim] = {}
    for raw in raw_claims:
        claim_id = _require(raw, "claim_id", str(dataset_dir))
        domain = classify_domain(raw.get("domain"))
        incident = _require(raw, "incident", claim_id)

        policy_id = _require(raw, "policy_id", claim_id)
        policy = policies.get(policy_id)
        if policy is None:
            raise IngestionError(
                ErrorState.INVALID_INPUT, f"unknown policy_id: {policy_id} ({claim_id})"
            )

        attachments = [
            _resolve_attachment(dataset_dir, raw_path) for raw_path in raw.get("attachments", [])
        ]

        claims[claim_id] = RawClaim(
            claim_id=claim_id,
            domain=domain,
            incident_date=_require(incident, "date", claim_id),
            incident_type=incident.get("type", "collision"),
            incident_description=incident.get("description", ""),
            estimated_amount_eur=raw.get("estimated_amount_eur"),
            attachments=attachments,
            policy=policy,
        )
    return claims


def load_synthetic_claim(claim_id: str, dataset_dir: Path | None = None) -> RawClaim:
    claims = load_synthetic_claims(dataset_dir)
    if claim_id not in claims:
        raise IngestionError(ErrorState.INVALID_INPUT, f"unknown claim_id: {claim_id}")
    return claims[claim_id]
