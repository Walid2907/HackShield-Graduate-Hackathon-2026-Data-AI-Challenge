"""Splits data/synthetic-dataset/contracts/auto-policy-synthetic.md into its 5 clauses.

Section-aware chunking by the "## Clause C-xx - <title>" heading — there are only 5
clauses in one file, so a regex split beats pulling in a chunking library (see
docs/decisions.md, M5).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONTRACT_PATH = (
    REPO_ROOT / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
)

_CLAUSE_HEADING_RE = re.compile(r"^##\s*Clause\s+(C-\d+)\s*-\s*(.+?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Clause:
    clause_id: str
    title: str
    text: str


def load_clauses(path: Path | None = None) -> dict[str, Clause]:
    path = path or DEFAULT_CONTRACT_PATH
    content = path.read_text(encoding="utf-8")
    headings = list(_CLAUSE_HEADING_RE.finditer(content))

    clauses: dict[str, Clause] = {}
    for i, heading in enumerate(headings):
        clause_id, title = heading.group(1), heading.group(2)
        start = heading.end()
        end = headings[i + 1].start() if i + 1 < len(headings) else len(content)
        text = content[start:end].strip()
        clauses[clause_id] = Clause(clause_id=clause_id, title=title, text=text)
    return clauses
