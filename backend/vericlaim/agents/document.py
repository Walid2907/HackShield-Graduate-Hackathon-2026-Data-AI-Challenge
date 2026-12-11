"""Document specialist: parses the repair-estimate text file ("key: value" lines).

This session only handles the repo's .txt stand-in for a scanned PDF (see DATASETS.md —
the team may swap it for a real PDF later; pypdf extraction is deferred, see PLAN.md).
"""

from __future__ import annotations

import re
from pathlib import Path

from ..schemas import AgentResult, ErrorState, Evidence

AGENT_NAME = "document"

# A number token: digits, optionally grouped with spaces/thin-spaces (thousands) and a
# single trailing ","/"." decimal part — ends on a digit so it never grabs a trailing
# separator. "1850", "1 850", "1850,50" all match; "1.850.000" (two separators) doesn't,
# which is fine here, we only need to survive the one real format in this dataset.
_AMOUNT_RE = re.compile(r"\d[\d  ]*(?:[.,]\d+)?")

# amount_eur is the one field downstream fraud/arbiter logic can't do without; everything
# else in _FIELD_SPECS is "nice to have" and a parse failure there just gets noted, not
# escalated (see `run()`).
_CRITICAL_FIELDS = {"Montant total TTC"}


def _parse_amount(value: str) -> float:
    match = _AMOUNT_RE.search(value)
    if not match:
        raise ValueError(f"no number found in: {value!r}")
    normalized = match.group(0).replace(" ", "").replace(" ", "").replace(",", ".")
    return float(normalized)


_FIELD_SPECS = {
    "Montant total TTC": ("ev-pdf-estimate-amount", "amount_eur", 0.99, _parse_amount),
    "Date du devis": ("ev-pdf-estimate-date", "date", 0.95, str.strip),
    "Reference": ("ev-pdf-estimate-reference", "reference", 0.95, str.strip),
    "Zone": ("ev-pdf-estimate-zone", "zone", 0.9, str.strip),
}


# The quote is a French document; its field names stay the parsing keys and the
# source_ref anchors, and the note shows them in English.
_FIELD_LABEL_EN = {
    "Montant total TTC": "Total amount incl. VAT",
    "Date du devis": "Quote date",
    "Reference": "Reference",
    "Zone": "Repaired area",
}


def _parse_lines(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def run(path: Path) -> AgentResult:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return AgentResult(
            agent=AGENT_NAME, error=ErrorState.LOW_QUALITY, detail=f"cannot read {path}: {exc}"
        )

    if not text.strip():
        return AgentResult(
            agent=AGENT_NAME, error=ErrorState.LOW_QUALITY, detail=f"empty document: {path}"
        )

    fields = _parse_lines(text)
    evidences: list[Evidence] = []
    unparsed: list[str] = []

    for key, (evidence_id, attr_name, confidence, parse) in _FIELD_SPECS.items():
        raw_value = fields.get(key)
        if raw_value is None:
            continue
        try:
            parsed_value = parse(raw_value)
        except ValueError:
            unparsed.append(key)
            continue
        evidences.append(
            Evidence(
                evidence_id=evidence_id,
                source_type="pdf",
                source_ref=f"{path.name}#{key}",
                claim=f"{_FIELD_LABEL_EN.get(key, key)}: {raw_value}",
                confidence=confidence,
                attributes={attr_name: parsed_value},
            )
        )

    if not evidences:
        return AgentResult(
            agent=AGENT_NAME,
            error=ErrorState.EXTRACTION_FAILED,
            detail=f"no known field recognized in {path.name}",
        )

    missing_critical = [k for k in _CRITICAL_FIELDS if k not in fields]
    failed_critical = [k for k in unparsed if k in _CRITICAL_FIELDS]
    if missing_critical or failed_critical:
        return AgentResult(
            agent=AGENT_NAME,
            evidences=evidences,
            error=ErrorState.EXTRACTION_FAILED,
            detail=f"critical field unusable: {', '.join(missing_critical + failed_critical)}",
        )

    detail = f"could not parse: {', '.join(unparsed)}" if unparsed else None
    return AgentResult(agent=AGENT_NAME, evidences=evidences, detail=detail)
