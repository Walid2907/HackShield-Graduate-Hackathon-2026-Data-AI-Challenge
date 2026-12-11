"""Image specialist: SVG demo images, deterministic always; raster images (.jpg/.png) via
an optional VLM enhancement layer (role "vision", CLAUDE.md's Stack section) when
GEMINI_API_KEY is configured, falling back to extraction_failed when it isn't or the call
fails for any reason -- CLAUDE.md rule 7: the deterministic path never requires a key.

The repo's synthetic SVGs have no real per-element ids (CLAUDE.md's "title/desc/element
ids" description is aspirational for this dataset), so zone detection works off a small,
closed keyword list matched against the title+desc+visible text of the image. This is
tuned to the 3 SVGs in data/sample-claim/ — documented as a known limitation in
docs/decisions.md, not hidden. Severity is "moderate" when a reddish damage-overlay path
is present and the text doesn't say "aucun dommage"; otherwise "none".
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from .. import llm_client
from ..schemas import AgentResult, ErrorState, Evidence

AGENT_NAME = "image"

_RASTER_SUFFIXES = {".jpg", ".jpeg", ".png"}

# The vision VLM must only ever return a severity from this closed set -- same discipline
# as the deterministic SVG path's _ZONE_KEYWORDS below, so arbiter/fraud/consistency never
# have to recognize a value the rest of the system doesn't already know about.
_VLM_SEVERITY_VOCABULARY = {"none", "moderate"}

_SVG_NS = "{http://www.w3.org/2000/svg}"

# The exact damage-overlay colors used by this repo's demo SVGs (see
# data/sample-claim/damage-left-side.svg). A literal match, not a "reddish" heuristic:
# deliberately narrow so it can't false-positive on an unrelated warm color, at the cost of
# needing a new entry if a future SVG uses a different overlay color.
_RED_FILL_RE = re.compile(r"^#(?:dc4b4b|a82222)$", re.IGNORECASE)

# Checked in order (most specific first); the first substring found in the image's own
# title/desc/text wins. Add an entry here for each new zone the demo introduces.
_ZONE_KEYWORDS = [
    "portiere avant gauche",
    "pare-chocs avant",
    "arriere",
]

# Per-zone extraction confidence, matching the kind of view each zone implies (a close-up
# damage shot reads more confidently than a clear/no-damage wide shot). Falls back to a
# conservative default for any zone added later without a tuned value.
_DEFAULT_CONFIDENCE = 0.85
_CONFIDENCE_BY_ZONE = {
    "portiere avant gauche": 0.9,
    "pare-chocs avant": 0.86,
    "arriere": 0.88,
}


def _combined_text(root: ET.Element) -> str:
    parts: list[str] = []
    for tag in ("title", "desc", "text"):
        for el in root.iter(f"{_SVG_NS}{tag}"):
            if el.text:
                parts.append(el.text)
    return " ".join(parts).lower()


def _has_red_overlay(root: ET.Element) -> bool:
    for el in root.iter():
        fill = el.attrib.get("fill", "")
        stroke = el.attrib.get("stroke", "")
        if _RED_FILL_RE.search(fill) or _RED_FILL_RE.search(stroke):
            return True
    return False


def _detect_zone(text: str) -> str | None:
    for zone in _ZONE_KEYWORDS:
        if zone in text:
            return zone
    return None


def _detect_severity(text: str, has_red_overlay: bool) -> str:
    if "aucun dommage" in text:
        return "none"
    return "moderate" if has_red_overlay else "none"


def _evidence_id(path: Path, severity: str) -> str:
    stem = path.stem
    if stem.startswith("damage-"):
        stem = stem[len("damage-") :]
    suffix = "damage" if severity != "none" else "clear"
    return f"ev-image-{stem}-{suffix}"


def _vlm_prompt() -> str:
    zones = ", ".join(_ZONE_KEYWORDS)
    return (
        "This is a car-damage photo from an insurance claim. Reply with ONLY a JSON "
        'object, no prose, no markdown fence: {"zone": "<damage zone, in French, one of: '
        f'{zones}>", "severity": "<none or moderate>"}}. If the zone genuinely is not '
        'one of those listed, use "zone": "inconnue".'
    )


def _run_vision_llm(path: Path) -> AgentResult | None:
    """Optional VLM path (role "vision") for a raster image -- only attempted when
    VERICLAIM_VISION=llm is explicitly set (not just a key being present, see
    llm_client.role_enabled). Returns None (never raises) on any failure -- not enabled,
    network error, invalid JSON, or a zone/severity outside the closed vocabulary -- so
    `run()` can fall back to `extraction_failed` exactly as it already did before this
    enhancement existed."""
    if not llm_client.role_enabled("vision"):
        return None
    try:
        content = llm_client.complete(
            "vision",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _vlm_prompt()},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/{path.suffix.lstrip('.')};base64,"
                                + base64.b64encode(path.read_bytes()).decode("ascii")
                            },
                        },
                    ],
                }
            ],
        )
        stripped = content.strip()
        fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
        parsed = json.loads(fence.group(1) if fence else stripped)
        zone = str(parsed.get("zone", "")).strip().lower()
        severity = str(parsed.get("severity", "")).strip().lower()
        if zone not in _ZONE_KEYWORDS or severity not in _VLM_SEVERITY_VOCABULARY:
            return None
    except (llm_client.LLMUnavailable, json.JSONDecodeError, AttributeError, OSError):
        return None

    if severity == "none":
        claim = (
            f"L'image ne montre pas de dommage notable sur la zone : {zone} "
            "(analyse VLM, role vision)."
        )
    else:
        claim = (
            f"L'image montre un dommage ({severity}) sur la zone : {zone} "
            "(analyse VLM, role vision)."
        )
    evidence = Evidence(
        evidence_id=_evidence_id(path, severity),
        source_type="image",
        source_ref=f"{path.name}#{zone.replace(' ', '-')}",
        claim=claim,
        # A VLM read is inherently less certain than the deterministic keyword/color match
        # tuned to these exact demo SVGs -- deliberately lower than _CONFIDENCE_BY_ZONE.
        confidence=0.7,
        attributes={"zone": zone, "severity": severity},
    )
    return AgentResult(agent=AGENT_NAME, evidences=[evidence])


def run(path: Path) -> AgentResult:
    if path.suffix.lower() != ".svg":
        if path.suffix.lower() in _RASTER_SUFFIXES:
            llm_result = _run_vision_llm(path)
            if llm_result is not None:
                return llm_result
        return AgentResult(
            agent=AGENT_NAME,
            error=ErrorState.EXTRACTION_FAILED,
            detail=f"raster image analysis not implemented this session: {path.name}",
        )

    try:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
    except (ET.ParseError, OSError, UnicodeDecodeError) as exc:
        return AgentResult(
            agent=AGENT_NAME,
            error=ErrorState.LOW_QUALITY,
            detail=f"unreadable SVG {path.name}: {exc}",
        )

    text = _combined_text(root)
    if not text.strip():
        return AgentResult(
            agent=AGENT_NAME,
            error=ErrorState.LOW_QUALITY,
            detail=f"blank SVG (no title/desc/text): {path.name}",
        )

    zone = _detect_zone(text)
    if zone is None:
        return AgentResult(
            agent=AGENT_NAME,
            error=ErrorState.EXTRACTION_FAILED,
            detail=f"no known zone keyword found in {path.name}",
        )

    severity = _detect_severity(text, _has_red_overlay(root))
    if severity == "none":
        claim = f"L'image ne montre pas de dommage notable sur la zone : {zone}."
    else:
        claim = f"L'image montre un dommage ({severity}) sur la zone : {zone}."

    evidence = Evidence(
        evidence_id=_evidence_id(path, severity),
        source_type="image",
        source_ref=f"{path.name}#{zone.replace(' ', '-')}",
        claim=claim,
        confidence=_CONFIDENCE_BY_ZONE.get(zone, _DEFAULT_CONFIDENCE),
        attributes={"zone": zone, "severity": severity},
    )
    return AgentResult(agent=AGENT_NAME, evidences=[evidence])
