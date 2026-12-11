"""`eval/` lives at the repo root, outside the installed `vericlaim` package (pyproject.toml
only packages `backend/`), so tests that import it (test_eval.py) need the repo root on
sys.path. One place to do this, so individual test files don't repeat the bootstrap."""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture(autouse=True)
def _vision_by_rules_unless_a_test_says_otherwise(monkeypatch):
    """The vision model is on by default (M22). `make test` must stay reproducible on a
    machine with no model and must not depend on whether a local server happens to be
    running, so every test starts with the vision model switched off. Tests of the model
    path (and the live `-m llm` tests) set VERICLAIM_VISION=llm themselves."""
    monkeypatch.setenv("VERICLAIM_VISION", "rules")
