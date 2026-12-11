"""`eval/` lives at the repo root, outside the installed `vericlaim` package (pyproject.toml
only packages `backend/`), so tests that import it (test_eval.py) need the repo root on
sys.path. One place to do this, so individual test files don't repeat the bootstrap."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
