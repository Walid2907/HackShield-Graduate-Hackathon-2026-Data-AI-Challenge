"""`eval/` lives at the repo root, outside the installed `vericlaim` package (pyproject.toml
only packages `backend/`), so tests that import it (test_eval.py) need the repo root on
sys.path. One place to do this, so individual test files don't repeat the bootstrap.

Also loads `.env` (if python-dotenv is installed -- the optional "llm" extra) so
`make test-llm` sees GEMINI_API_KEY without every @pytest.mark.llm test having to load it
itself. Harmless for the deterministic suite: CLAUDE.md rule 7's guarantee comes from
`llm_client.role_enabled()` requiring an explicit `VERICLAIM_<ROLE>=llm` opt-in, not from
the key being absent from the process environment -- a deterministic test that needs "no
key" behavior still gets it via `monkeypatch.delenv("GEMINI_API_KEY", raising=False)`."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
except ImportError:
    pass
