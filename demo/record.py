"""Records the 4 demo scenes from docs/demo-script.md against the real Next.js static
export (frontend/out/, built by `make web-build`), "Google product demo" style: a visible
cursor that moves smoothly (CSS-transitioned, real page.mouse.move underneath), a click
ripple, and per-component dim+outline+French-callout highlights, each paused 2-3s.

Writes one 1920x1080 video per scene to demo/recordings/<scene>.webm and one combined
demo/steps.json: every highlighted element's bounding box and (scene-relative) timestamp,
which demo/video/ (Remotion) uses to pan/zoom to the right spot while its narration plays.

Run: python3 demo/record.py  (needs `pip install playwright` + `playwright install chromium`,
and `make web-build` to have produced frontend/out/ already).
"""

from __future__ import annotations

import http.server
import json
import socketserver
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "frontend" / "out"
RECORDINGS_DIR = REPO_ROOT / "demo" / "video" / "public" / "recordings"
STEPS_PATH = REPO_ROOT / "demo" / "video" / "public" / "data" / "steps.json"

PORT = 4321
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
  // Above the element when there is room: the video's subtitles sit at the bottom of the
  // frame, so a callout below the element would end up hidden behind them.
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
class Highlight:
    selector: str
    label: str
    pause_ms: int = 2600


@dataclass
class Scene:
    name: str
    path: str
    highlights: list[Highlight]


SCENES = [
    Scene(
        name="normal",
        path="/claims/CLM-SYN-001.html",
        highlights=[
            Highlight(
                "[data-demo=route-badge]",
                "Pris en charge, traité automatiquement.",
            ),
            Highlight(
                "[data-demo=decision-summary]",
                "Montant : devis de 1 850 € moins 300 € de franchise.",
            ),
            Highlight(
                "[data-demo=citations]",
                "Chaque raison renvoie à une preuve réelle.",
                pause_ms=3000,
            ),
        ],
    ),
    Scene(
        name="suspicious",
        path="/claims/CLM-SYN-003.html",
        highlights=[
            Highlight(
                "[data-demo=route-badge]",
                "Transmis à un expert, sans accusation.",
            ),
            Highlight(
                "[data-demo=fraud-signals]",
                "Trois signaux de risque, nommés et expliqués.",
                pause_ms=3000,
            ),
            Highlight(
                "[data-demo=citations]",
                "L'article C-04 justifie l'examen.",
            ),
        ],
    ),
    Scene(
        name="degraded",
        path="/claims/CLM-SYN-002.html",
        highlights=[
            Highlight(
                "[data-demo=route-badge]",
                "Devis manquant : un gestionnaire décide.",
            ),
            Highlight(
                "[data-demo=decision-summary]",
                "Une pièce manquante n'est pas un signe de fraude.",
                pause_ms=3000,
            ),
        ],
    ),
    Scene(
        name="dashboard",
        path="/confiance.html",
        highlights=[
            Highlight(
                "[data-demo=stat-tiles]",
                "4 dossiers sur 4 conformes (jeu de développement).",
                pause_ms=3000,
            ),
            Highlight(
                "[data-demo=confusion-matrix]",
                "Le niveau de risque, dossier par dossier.",
            ),
            Highlight(
                "[data-demo=perturbations]",
                "3 pièges sur 3 déjoués.",
                pause_ms=3000,
            ),
        ],
    ),
]


def _start_static_server() -> socketserver.TCPServer:
    handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=str(OUT_DIR), **kw
    )
    httpd = socketserver.TCPServer(("localhost", PORT), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd


def _run_scene(page: Page, scene: Scene, steps_log: list[dict]) -> None:
    page.goto(BASE_URL + scene.path, wait_until="networkidle")
    page.evaluate(_SETUP_JS)
    page.wait_for_timeout(400)
    scene_start = time.monotonic()

    for highlight in scene.highlights:
        locator = page.locator(highlight.selector).first
        locator.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        box = locator.bounding_box()
        if box is None:
            continue
        x, y, w, h = box["x"], box["y"], box["width"], box["height"]
        cx, cy = x + w / 2, min(y + 40, y + h / 2)

        page.evaluate(_MOVE_CURSOR_JS, {"x": cx, "y": cy})
        page.mouse.move(cx, cy, steps=20)
        page.wait_for_timeout(550)
        page.evaluate(_RIPPLE_JS, {"x": cx, "y": cy})
        page.wait_for_timeout(250)

        start_ms = (time.monotonic() - scene_start) * 1000
        page.evaluate(_HIGHLIGHT_JS, {"x": x, "y": y, "w": w, "h": h, "label": highlight.label})
        page.wait_for_timeout(highlight.pause_ms)
        end_ms = (time.monotonic() - scene_start) * 1000

        steps_log.append(
            {
                "scene": scene.name,
                "label": highlight.label,
                "x": round(x),
                "y": round(y),
                "width": round(w),
                "height": round(h),
                "startMs": round(start_ms),
                "endMs": round(end_ms),
            }
        )

        page.evaluate(_CLEAR_JS)
        page.wait_for_timeout(300)


def main() -> None:
    if not OUT_DIR.exists():
        raise SystemExit(f"{OUT_DIR} does not exist -- run `make web-build` first.")

    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    httpd = _start_static_server()
    steps_log: list[dict] = []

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
                _run_scene(page, scene, steps_log)
                video_path_obj = page.video
                page.close()
                context.close()
                if video_path_obj is not None:
                    recorded_path = Path(video_path_obj.path())
                    final_path = RECORDINGS_DIR / f"{scene.name}.webm"
                    recorded_path.replace(final_path)
                    print(f"wrote {final_path}")
            browser.close()
    finally:
        httpd.shutdown()

    STEPS_PATH.write_text(json.dumps(steps_log, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {STEPS_PATH} ({len(steps_log)} highlights)")


if __name__ == "__main__":
    main()
