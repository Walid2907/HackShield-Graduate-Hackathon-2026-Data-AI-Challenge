"""Image specialist. Every picture -- SVG drawings included -- goes to the local vision
model first (role "vision", on by default since M22; switch off with
VERICLAIM_VISION=rules). SVGs are rendered to PNG for it (`render_svg_png`).

The model's answer is only accepted inside a closed vocabulary (zone from _ZONE_KEYWORDS,
severity none/moderate). When the model is off, no local server answers, the SVG cannot be
rendered, or the answer falls outside the vocabulary, the picture falls back to:
  - SVG: the deterministic reading below, with the reason recorded in the trace;
  - JPG/PNG: extraction_failed (there is no rule-based reader for real photos).
CLAUDE.md rule 7 holds either way: the system still runs with no model at all.

The deterministic SVG reading: the repo's synthetic SVGs have no real per-element ids, so
zone detection works off a small, closed keyword list matched against the title+desc+
visible text of the image, tuned to the 3 SVGs in data/sample-claim/ (a known limitation,
docs/decisions.md). Severity is "moderate" when a reddish damage-overlay path is present
and the text doesn't say "aucun dommage"; otherwise "none".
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


_SVG_RENDER_WIDTH = 1024


def render_svg_png(path: Path) -> bytes | None:
    """Rasterise an SVG for the vision model with headless Chromium (Playwright). The SVG
    is loaded as an <img> data URI, never as a document: an uploaded SVG cannot run script
    or fetch anything. Returns None (never raises) when Playwright/Chromium is missing or
    rendering fails, so the caller falls back to the rule-based reading."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    try:
        data_uri = "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode()
        html = (
            "<html><body style='margin:0;background:#fff'>"
            f"<img id='pic' src='{data_uri}' style='display:block;width:{_SVG_RENDER_WIDTH}px'>"
            "</body></html>"
        )
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": _SVG_RENDER_WIDTH, "height": 800})
                page.set_content(html, wait_until="load")
                return page.locator("#pic").screenshot(type="png")
            finally:
                browser.close()
    except Exception:  # noqa: BLE001 -- any rendering failure means "use the rules"
        return None


def _run_vision_llm(
    path: Path, image_bytes: bytes, mime: str
) -> tuple[AgentResult | None, str]:
    """One call to the local vision model. Returns (result, "") when its answer is usable,
    or (None, reason) when it is not -- server unavailable, invalid JSON, or a zone or
    severity outside the closed vocabulary. Never raises."""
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
                                "url": f"data:{mime};base64,"
                                + base64.b64encode(image_bytes).decode("ascii")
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
    except llm_client.LLMUnavailable as exc:
        return None, f"vision model unavailable ({exc})"
    except (json.JSONDecodeError, AttributeError, OSError):
        return None, "vision model answer is not valid JSON"
    if zone not in _ZONE_KEYWORDS:
        return None, f"vision model zone {zone!r} is outside the known zones"
    if severity not in _VLM_SEVERITY_VOCABULARY:
        return None, f"vision model severity {severity!r} is outside none/moderate"

    if severity == "none":
        claim = (
            f"L'image ne montre pas de dommage notable sur la zone : {zone} "
            "(lu par le modele de vision local)."
        )
    else:
        claim = (
            f"L'image montre un dommage ({severity}) sur la zone : {zone} "
            "(lu par le modele de vision local)."
        )
    evidence = Evidence(
        evidence_id=_evidence_id(path, severity),
        source_type="image",
        source_ref=f"{path.name}#{zone.replace(' ', '-')}",
        claim=claim,
        # A model read is inherently less certain than the deterministic keyword/color
        # match tuned to these exact demo SVGs -- deliberately lower than
        # _CONFIDENCE_BY_ZONE.
        confidence=0.7,
        attributes={"zone": zone, "severity": severity, "reader": "vision-model"},
    )
    return AgentResult(agent=AGENT_NAME, evidences=[evidence]), ""


def _model_ready() -> str:
    """Empty if the vision model should be tried now, else why not (for the trace)."""
    if not llm_client.role_enabled("vision"):
        return "vision model switched off (VERICLAIM_VISION=rules)"
    if not llm_client.server_reachable():
        return "no local model server answering"
    return ""


def _with_note(result: AgentResult, note: str) -> AgentResult:
    if not note:
        return result
    detail = f"{note}; {result.detail}" if result.detail else note
    return result.model_copy(update={"detail": detail})


def run(path: Path) -> AgentResult:
    suffix = path.suffix.lower()
    not_ready = _model_ready()

    if suffix != ".svg":
        if suffix in _RASTER_SUFFIXES and not not_ready:
            mime = "image/png" if suffix == ".png" else "image/jpeg"
            try:
                image_bytes = path.read_bytes()
            except OSError as exc:
                return AgentResult(
                    agent=AGENT_NAME,
                    error=ErrorState.LOW_QUALITY,
                    detail=f"unreadable image {path.name}: {exc}",
                )
            llm_result, reason = _run_vision_llm(path, image_bytes, mime)
            if llm_result is not None:
                return llm_result
            not_ready = reason
        return AgentResult(
            agent=AGENT_NAME,
            error=ErrorState.EXTRACTION_FAILED,
            detail=(
                f"photo {path.name} not read: {not_ready or 'unsupported image type'}; "
                "no rule-based reader for real photos"
            ),
        )

    if not_ready:
        return _with_note(_read_svg_by_rules(path), f"read by rules: {not_ready}")
    png = render_svg_png(path)
    if png is None:
        return _with_note(
            _read_svg_by_rules(path), "read by rules: SVG could not be rendered for the model"
        )
    llm_result, reason = _run_vision_llm(path, png, "image/png")
    if llm_result is not None:
        return llm_result
    return _with_note(_read_svg_by_rules(path), f"read by rules: {reason}")


def _read_svg_by_rules(path: Path) -> AgentResult:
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
