"""Audio specialist: not implemented this session.

The audio agent (Whisper-style transcription of a declarant's voice note) was tagged
BONUS from the start and deferred (see PLAN.md "Deferred", docs/limits.md) because no
synthetic audio claim data exists in the repo yet. `.wav`/`.mp3` attachments are still a
recognized `source_type` (CLAUDE.md's Stack section lists audio as optional input, and
`schemas.SourceType` already includes "audio"), so a claim that includes one must not
crash the graph (CLAUDE.md rule: the graph always runs to the end) and must not be
silently absorbed by another agent either (rule 3: invalid/unsupported input stays
observable, never silently fixed). This module exists so the orchestrator can dispatch
audio attachments here -- an honest, explicit "not implemented" -- instead of funneling
them into `image.run`, which would report a misleading "raster image analysis" detail for
a file that was never an image.
"""

from __future__ import annotations

from pathlib import Path

from ..schemas import AgentResult, ErrorState

AGENT_NAME = "audio"


def run(path: Path) -> AgentResult:
    return AgentResult(
        agent=AGENT_NAME,
        error=ErrorState.EXTRACTION_FAILED,
        detail=f"audio agent not implemented this session (BONUS, deferred): {path.name}",
    )
