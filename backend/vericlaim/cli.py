"""`make run CLAIM=<id>` -> `python -m vericlaim.cli <id>`. Runs one claim end to end,
writes runs/<claim_id>/trace.json, and prints the Decision as JSON."""

from __future__ import annotations

import json
import sys

from .orchestrator import run_claim, write_letter, write_trace


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or not argv[0]:
        print("usage: make run CLAIM=<claim_id|sample>", file=sys.stderr)
        return 2

    outcome = run_claim(argv[0])
    write_trace(outcome)
    write_letter(outcome)
    print(json.dumps(outcome.decision.model_dump(mode="json"), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
