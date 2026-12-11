"""Records the demo video's guided tour against the real Next.js static export
(frontend/out/, built by `make web-build`): a visible cursor that glides between elements
(CSS-transitioned, real page.mouse.move underneath), a click ripple, real clicks, and a
dim + outline + callout bubble describing each element. No narration: the callouts are the
description, and demo/video/ adds background music.

The "submit" scene really submits the example claim: an in-process copy of the local API
(vericlaim.api) answers on 127.0.0.1:8000 with a throwaway inbox, so the recording never
writes into data/inbox/. Stop `make api` before recording (the port must be free).

Writes one 1920x1080 video per scene to demo/video/public/recordings/<scene>.webm and
demo/video/public/data/steps.json (every highlight's box and scene-relative timing, used to
pan/zoom) plus demo/video/public/data/scenes.json (each scene's length).

Run: python3 demo/record.py  (needs `pip install playwright` + `playwright install chromium`,
and `make web-build` first).
"""

from __future__ import annotations

import http.server
import json
import socketserver
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

OUT_DIR = REPO_ROOT / "frontend" / "out"
PUBLIC_DIR = REPO_ROOT / "demo" / "video" / "public"
RECORDINGS_DIR = PUBLIC_DIR / "recordings"
STEPS_PATH = PUBLIC_DIR / "data" / "steps.json"
SCENES_PATH = PUBLIC_DIR / "data" / "scenes.json"

PORT = 4321
API_PORT = 8000
BASE_URL = f"http://localhost:{PORT}"
VIEWPORT = {"width": 1920, "height": 1080}

_SETUP_JS = """() => {
  if (document.getElementById('demo-cursor')) return;
  const style = document.createElement('style');
  style.textContent = `
    #demo-cursor {
      position: fixed; top: 0; left: 0; width: 24px; height: 24px;
      border-radius: 50%; background: rgba(37,99,235,0.92);
      box-shadow: 0 2px 10px rgba(0,0,0,0.45), 0 0 0 5px rgba(37,99,235,0.22);
      pointer-events: none; z-index: 999999;
      transition: transform 550ms cubic-bezier(.22,1,.36,1);
      transform: translate(-9999px, -9999px);
    }
    .demo-ripple {
      position: fixed; width: 16px; height: 16px; margin: -8px 0 0 -8px;
      border-radius: 50%; background: rgba(37,99,235,0.55);
      pointer-events: none; z-index: 999998;
      animation: demo-ripple-anim 650ms ease-out forwards;
    }
    @keyframes demo-ripple-anim { to { transform: scale(7); opacity: 0; } }
    .demo-dim {
      position: fixed; background: rgba(15,23,42,0.74);
      pointer-events: none; z-index: 999990; opacity: 0;
      transition: opacity 350ms ease;
    }
    .demo-outline {
      position: fixed; border: 3px solid #fbbf24; border-radius: 10px;
      box-shadow: 0 0 0 5px rgba(251,191,36,0.28);
      pointer-events: none; z-index: 999991; opacity: 0;
      transition: opacity 350ms ease;
    }
    .demo-callout {
      position: fixed; max-width: 420px; background: #0f172a; color: #fff;
      padding: 14px 18px; border-radius: 12px; font-family: system-ui, sans-serif;
      font-size: 22px; line-height: 1.4; z-index: 999992; opacity: 0;
      box-shadow: 0 10px 28px rgba(0,0,0,0.4); transition: opacity 350ms ease;
    }
  `;
  document.head.appendChild(style);
  const cursor = document.createElement('div');
  cursor.id = 'demo-cursor';
  document.body.appendChild(cursor);
}"""

_MOVE_CURSOR_JS = """(args) => {
  const c = document.getElementById('demo-cursor');
  if (c) c.style.transform = `translate(${args.x - 12}px, ${args.y - 12}px)`;
}"""

_RIPPLE_JS = """(args) => {
  const r = document.createElement('div');
  r.className = 'demo-ripple';
  r.style.left = args.x + 'px';
  r.style.top = args.y + 'px';
  document.body.appendChild(r);
  setTimeout(() => r.remove(), 700);
}"""

_HIGHLIGHT_JS = """(args) => {
  const { x, y, w, h, label } = args;
  const vw = window.innerWidth, vh = window.innerHeight;
  const mk = (cls) => {
    const d = document.createElement('div');
    d.className = cls;
    document.body.appendChild(d);
    requestAnimationFrame(() => { d.style.opacity = '1'; });
    return d;
  };
  const top = mk('demo-dim');
  top.style.cssText += `left:0;top:0;width:${vw}px;height:${Math.max(0, y)}px;`;
  const bottomH = Math.max(0, vh - (y + h));
  const bottom = mk('demo-dim');
  bottom.style.cssText += `left:0;top:${y + h}px;width:${vw}px;height:${bottomH}px;`;
  const left = mk('demo-dim');
  left.style.cssText += `left:0;top:${y}px;width:${Math.max(0, x)}px;height:${h}px;`;
  const rightW = Math.max(0, vw - (x + w));
  const right = mk('demo-dim');
  right.style.cssText += `left:${x + w}px;top:${y}px;width:${rightW}px;height:${h}px;`;
  const outline = mk('demo-outline');
  outline.style.cssText += `left:${x - 4}px;top:${y - 4}px;width:${w + 8}px;height:${h + 8}px;`;
  const callout = mk('demo-callout');
  callout.textContent = label;
  const calloutLeft = Math.max(16, Math.min(x, vw - 440));
  // Above the element when there is room, so the callout never covers what it describes.
  const ch = callout.offsetHeight || 70;
  const above = y - ch - 18;
  const calloutTop = above >= 16 ? above : Math.min(vh - ch - 16, y + h + 20);
  callout.style.left = calloutLeft + 'px';
  callout.style.top = calloutTop + 'px';
  window.__demoLayer = [top, bottom, left, right, outline, callout];
}"""

_CLEAR_JS = """() => {
  (window.__demoLayer || []).forEach((el) => {
    el.style.opacity = '0';
    setTimeout(() => el.remove(), 360);
  });
  window.__demoLayer = [];
}"""


@dataclass
class Step:
    kind: str  # "show": point at an element with a callout; "click": point, then click it
    selector: str
    label: str = ""
    pause_ms: int = 2800
    wait_for: str | None = None  # after a click: a selector that must appear
    settle_ms: int = 900  # after a click: time to let the page react


@dataclass
class Scene:
    name: str
    path: str
    steps: list[Step]


SCENES = [
    Scene(
        name="home",
        path="/index.html",
        steps=[
            Step(
                "show",
                "h1#title",
                "A car insurance claim comes in. VeriClaim reviews it and explains why.",
            ),
            Step(
                "show",
                'section[aria-labelledby="claims"] ul',
                "Four fictional claims, each with its outcome stamp.",
                3200,
            ),
            Step(
                "show",
                'section[aria-labelledby="new-claims"] a[href="/submit"]',
                "You can also submit your own claim.",
                2400,
            ),
        ],
    ),
    Scene(
        name="claim",
        path="/claims/CLM-SYN-003.html",
        steps=[
            Step(
                "show", "[data-demo=route-badge]", "Claim 3 goes to an expert, with no accusation."
            ),
            Step(
                "show",
                "[data-demo=fraud-signals]",
                "Three risk signals, each named and explained.",
                3000,
            ),
            Step(
                "click",
                'a:has-text("See the proof") >> nth=3',
                "Every reason links to its proof.",
                2200,
                settle_ms=1400,
            ),
            Step(
                "show",
                "#ev-pdf-estimate-date",
                "The cited note, highlighted where it was read.",
                2600,
            ),
            Step(
                "show",
                'section[aria-labelledby="step-4"] p.font-letter',
                "A draft letter for the policyholder.",
                2600,
            ),
        ],
    ),
    Scene(
        name="submit",
        path="/submit.html",
        steps=[
            Step(
                "click",
                'button:has-text("Fill with an example")',
                "One click fills in a complete example claim.",
                2200,
                settle_ms=1500,
            ),
            Step(
                "show",
                'fieldset:has(h2:has-text("The declaration"))',
                "Policy, date, incident type, amount and description.",
                2600,
            ),
            Step(
                "show",
                'fieldset:has(h2:has-text("Attachments"))',
                "A damage photo and the garage quote.",
                2400,
            ),
            Step(
                "click",
                'button:has-text("Analyse the claim")',
                "Send it: the same chain as the demo claims runs at once.",
                2200,
                wait_for="[data-demo=route-badge]",
                settle_ms=1500,
            ),
            Step("show", "[data-demo=route-badge]", "Covered, handled automatically.", 2600),
            Step(
                "show",
                "[data-demo=decision-summary]",
                "1,550 euros: the quote minus the deductible.",
                2800,
            ),
        ],
    ),
    Scene(
        name="pipeline",
        path="/how-it-works.html",
        steps=[
            Step("show", "ol > li:nth-child(1)", "Three ways in, one processing chain.", 2600),
            Step(
                "show",
                "ol > li:nth-child(3)",
                "Each document is read by its own specialist, in parallel.",
                2800,
            ),
            Step(
                "show",
                "ol > li:nth-child(4)",
                "The boundary: the decision only ever sees these notes.",
                2800,
            ),
            Step(
                "show",
                "ol > li:nth-child(8)",
                "An unknown reference gets the decision rejected.",
                2600,
            ),
        ],
    ),
    Scene(
        name="trust",
        path="/trust.html",
        steps=[
            Step(
                "show", "[data-demo=stat-tiles]", "4 of 4 claims handled exactly as expected.", 3000
            ),
            Step("show", "[data-demo=perturbations]", "3 of 3 traps caught.", 2800),
            Step(
                "show",
                'section[aria-labelledby="limits"]',
                "And what is not proven yet, said plainly.",
                2800,
            ),
        ],
    ),
]


def _start_static_server() -> socketserver.TCPServer:
    handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=str(OUT_DIR), **kw
    )
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("localhost", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _start_demo_api():
    """The real API code with a throwaway inbox and runs folder, so the recorded submission
    leaves nothing behind in data/inbox/ or runs/."""
    from vericlaim import api, ingest, orchestrator

    scratch = Path(tempfile.mkdtemp(prefix="vericlaim-demo-"))
    ingest.INBOX_DIR = scratch / "inbox"
    api.RUNS_DIR = orchestrator.RUNS_DIR = scratch / "runs"
    try:
        server = api.make_server(port=API_PORT)
    except OSError as exc:
        raise SystemExit(
            f"port {API_PORT} is busy ({exc}) -- stop `make api` before recording."
        ) from exc
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _point_at(page: Page, selector: str) -> tuple[dict, tuple[float, float]] | None:
    locator = page.locator(selector).first
    locator.scroll_into_view_if_needed()
    page.wait_for_timeout(350)
    box = locator.bounding_box()
    if box is None:
        return None
    cx = box["x"] + box["width"] / 2
    cy = min(box["y"] + 40, box["y"] + box["height"] / 2)
    page.evaluate(_MOVE_CURSOR_JS, {"x": cx, "y": cy})
    page.mouse.move(cx, cy, steps=20)
    page.wait_for_timeout(600)
    return box, (cx, cy)


def _run_scene(page: Page, scene: Scene, t0: float, steps_log: list[dict]) -> None:
    page.goto(BASE_URL + scene.path, wait_until="networkidle")
    page.evaluate(_SETUP_JS)
    page.wait_for_timeout(700)

    for step in scene.steps:
        pointed = _point_at(page, step.selector)
        if pointed is None:
            print(f"  ! {scene.name}: nothing found for {step.selector}")
            continue
        box, (cx, cy) = pointed
        page.evaluate(_RIPPLE_JS, {"x": cx, "y": cy})
        page.wait_for_timeout(250)

        if step.label:
            start_ms = (time.monotonic() - t0) * 1000
            page.evaluate(
                _HIGHLIGHT_JS,
                {
                    "x": box["x"],
                    "y": box["y"],
                    "w": box["width"],
                    "h": box["height"],
                    "label": step.label,
                },
            )
            page.wait_for_timeout(step.pause_ms)
            end_ms = (time.monotonic() - t0) * 1000
            steps_log.append(
                {
                    "scene": scene.name,
                    "label": step.label,
                    "x": round(box["x"]),
                    "y": round(box["y"]),
                    "width": round(box["width"]),
                    "height": round(box["height"]),
                    "startMs": round(start_ms),
                    "endMs": round(end_ms),
                }
            )
            page.evaluate(_CLEAR_JS)
            page.wait_for_timeout(400)

        if step.kind == "click":
            page.locator(step.selector).first.click()
            if step.wait_for:
                page.wait_for_selector(step.wait_for, timeout=60_000)
            page.wait_for_timeout(step.settle_ms)
            page.evaluate(_SETUP_JS)  # idempotent; re-adds the cursor after a navigation

    page.wait_for_timeout(1200)


def main() -> None:
    if not OUT_DIR.exists():
        raise SystemExit(f"{OUT_DIR} does not exist -- run `make web-build` first.")

    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    STEPS_PATH.parent.mkdir(parents=True, exist_ok=True)
    api_server = _start_demo_api()
    httpd = _start_static_server()
    steps_log: list[dict] = []
    scenes_log: list[dict] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for scene in SCENES:
                context = browser.new_context(
                    viewport=VIEWPORT,
                    record_video_dir=str(RECORDINGS_DIR),
                    record_video_size=VIEWPORT,
                )
                page = context.new_page()
                t0 = time.monotonic()  # the recording starts with the page
                _run_scene(page, scene, t0, steps_log)
                duration_ms = round((time.monotonic() - t0) * 1000)
                video = page.video
                page.close()
                context.close()
                if video is not None:
                    final_path = RECORDINGS_DIR / f"{scene.name}.webm"
                    Path(video.path()).replace(final_path)
                    scenes_log.append({"name": scene.name, "durationMs": duration_ms})
                    print(f"wrote {final_path} ({duration_ms / 1000:.1f} s)")
            browser.close()
    finally:
        httpd.shutdown()
        api_server.shutdown()

    STEPS_PATH.write_text(json.dumps(steps_log, indent=2, ensure_ascii=False), encoding="utf-8")
    SCENES_PATH.write_text(json.dumps(scenes_log, indent=2), encoding="utf-8")
    print(f"wrote {STEPS_PATH} ({len(steps_log)} highlights) and {SCENES_PATH}")


if __name__ == "__main__":
    main()
