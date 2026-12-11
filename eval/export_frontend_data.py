"""Exports the real pipeline's output as static JSON for the Next.js frontend
(`frontend/src/data/`): the same data `eval/portal.py` renders as static HTML, in
machine-readable form, so the two never silently diverge on what a case "really" contains.

Every claim is exported: the synthetic dataset's claims.json (the 4 dev cases) to
cases.json, and every claim folder in data/inbox/ (hand-dropped or submitted through the
local API) to inbox-cases.json. The
display shape comes from `vericlaim.presenter`, shared with the API.

Reads `results/metrics.json` from disk (written by `make eval`), same as `eval/portal.py`
-- not recomputed here, so running the frontend's build doesn't also churn
metrics.json/report.md's latency numbers on every build (see docs/decisions.md, M13).

Run before building/serving the frontend (wired as `predev`/`prebuild` in
frontend/package.json, so `npm run dev`/`npm run build` always see fresh case data -- never
hand-edited, never stale).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from vericlaim.ingest import REPO_ROOT, list_inbox_claim_ids, list_synthetic_claim_ids
from vericlaim.orchestrator import run_claim
from vericlaim.presenter import case_view, load_submitted_claim

from .portal import _load_metrics

FRONTEND_DATA_DIR = REPO_ROOT / "frontend" / "src" / "data"
# Attachments are copied here (one folder per claim) so the portal can show exactly what
# each policyholder sent. Only the synthetic dataset's files are committed; inbox claims'
# copies are git-ignored like data/inbox/ itself.
FRONTEND_FILES_DIR = REPO_ROOT / "frontend" / "public" / "pieces"
CASE_IDS = list_synthetic_claim_ids()


# Inbox claims go to their own file, git-ignored with data/inbox/: they may hold data
# that is not synthetic (whatever someone typed into the portal), so they never ride along
# in the committed cases.json. The frontend reads this file only if it exists.
INBOX_CASES_FILE = "inbox-cases.json"


def _copying_file_url(files_dir: Path | None):
    def file_url(claim_id: str, path: Path) -> str:
        if files_dir is not None:
            target = files_dir / claim_id
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target / path.name)
        return f"/pieces/{claim_id}/{path.name}"

    return file_url


def main(output_dir: Path | None = None, files_dir: Path | None = None) -> Path:
    output_dir = output_dir or FRONTEND_DATA_DIR
    files_dir = files_dir or (FRONTEND_FILES_DIR if output_dir == FRONTEND_DATA_DIR else None)
    output_dir.mkdir(parents=True, exist_ok=True)
    file_url = _copying_file_url(files_dir)

    metrics = _load_metrics()

    def views(ids: list[str]) -> list[dict]:
        return [case_view(run_claim(cid), load_submitted_claim(cid), file_url) for cid in ids]

    cases = views(list_synthetic_claim_ids())
    inbox_cases = views(list_inbox_claim_ids())

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "cases.json").write_text(
        json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / INBOX_CASES_FILE).write_text(
        json.dumps(inbox_cases, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return output_dir


if __name__ == "__main__":
    path = main()
    print(f"wrote {path / 'metrics.json'} and {path / 'cases.json'}")
