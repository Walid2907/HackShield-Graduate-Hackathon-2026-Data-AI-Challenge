# VeriClaim demo video (Remotion)

Builds `demo/vericlaim-demo.mp4` (about 97 s, 1920x1080, French narration and captions):
title, architecture, three claims and the trust page recorded from the real portal,
results.

## Inputs (all in `public/`)

| Folder | Written by | In git |
| --- | --- | --- |
| `recordings/<scene>.webm` | `python3 demo/record.py` (needs `make web-build` first) | no, regenerable |
| `data/steps.json` | `python3 demo/record.py` (highlight boxes and timings) | yes |
| `audio/<scene>.mp3`, `captions/<scene>.json` | `python3 demo/generate_narration.py` | yes |

`src/data/metrics.json` is a copy of `results/metrics.json` for the results slide.

`generate_narration.py` uses `edge-tts`, which sends the (synthetic) narration text to
Microsoft's online voice service. Everything else runs offline.

## Rebuild the video

From the repository root:

```bash
make web-build
python3 demo/record.py
python3 demo/generate_narration.py          # only if the narration text changed
cp results/metrics.json demo/video/src/data/metrics.json
cd demo/video && npx remotion render DemoVideo ../vericlaim-demo.mp4
```

If a recording or narration changes length, update `SCENE_DURATIONS` in
`src/DemoVideo.tsx` (max of recording and narration, plus half a second).

Preview while editing: `cd demo/video && npm run dev`.
