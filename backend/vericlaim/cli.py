"""`make run CLAIM=<id>` -> `python -m vericlaim.cli <id>`. Runs one claim end to end,
writes runs/<claim_id>/trace.json, and prints the Decision as JSON.

Loads `.env` here (not in `orchestrator.py`/agents/`llm_client.py` themselves) so a real
`make run` can reach GEMINI_API_KEY *if* an optional role is also explicitly opted into
(`VERICLAIM_ARBITER`/`VERICLAIM_VISION`/`VERICLAIM_LETTER=llm`, see
`llm_client.role_enabled`) -- a key sitting in `.env` alone changes nothing, so a plain
`make run` stays bit-for-bit what it always was. `make test`/`make eval` -- which never
import this module -- stay fully offline regardless of what's in `.env` either way
(CLAUDE.md rule 7)."""

from __future__ import annotations

import json
import sys

from .orchestrator import run_claim, write_letter, write_trace


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return  # python-dotenv is the optional "llm" extra; absent is fine, stays offline
    from .ingest import REPO_ROOT

    load_dotenv(REPO_ROOT / ".env")


def main(argv: list[str] | None = None) -> int:
    _load_env()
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
