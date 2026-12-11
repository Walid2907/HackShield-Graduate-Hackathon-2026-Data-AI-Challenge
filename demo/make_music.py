"""Synthesises the demo video's background music: a calm, looping chord progression (soft
pads + a light arpeggio + a gentle low note), written from scratch with numpy, so there is no
third-party track and no license to worry about.

Writes demo/video/public/music.m4a (AAC, via ffmpeg) -- or music.wav if ffmpeg is missing.

Run: python3 demo/make_music.py [seconds]   (default: 150 s, longer than the video; the
video fades the music in and out and cuts it at its own length)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 44_100
BPM = 84
BEAT_S = 60.0 / BPM
BAR_S = 4 * BEAT_S
OUT_DIR = Path(__file__).resolve().parent / "video" / "public"

# I - vi - IV - V in C major, voiced as soft seventh chords (MIDI note numbers).
PROGRESSION = [
    [48, 55, 59, 64, 67],  # Cmaj7
    [45, 52, 57, 60, 64],  # Am7
    [41, 48, 53, 57, 64],  # Fmaj7
    [43, 50, 55, 59, 62],  # G6/add9
]


def _freq(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _envelope(n: int, attack: float, release: float) -> np.ndarray:
    env = np.ones(n)
    a = min(n, int(attack * SAMPLE_RATE))
    r = min(n - a, int(release * SAMPLE_RATE))
    env[:a] = np.linspace(0, 1, a, endpoint=False)
    if r > 0:
        env[n - r :] = np.linspace(1, 0, r)
    return env


def _pad(notes: list[int], seconds: float) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    out = np.zeros(n)
    for note in notes[1:]:
        f = _freq(note)
        for detune in (-0.12, 0.0, 0.12):  # three slightly detuned voices: a warm chorus
            out += np.sin(2 * np.pi * (f + detune) * t) + 0.25 * np.sin(
                4 * np.pi * (f + detune) * t
            )
    out *= _envelope(n, attack=1.2, release=1.4) / (len(notes) * 3)
    return out


def _bass(note: int, seconds: float) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    return 0.35 * np.sin(2 * np.pi * _freq(note - 12) * t) * _envelope(n, 0.3, 1.5)


def _pluck(note: int, seconds: float) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    f = _freq(note + 12)
    tone = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)
    return 0.16 * tone * np.exp(-t * 3.2) * _envelope(n, 0.005, 0.2)


def _lowpass(x: np.ndarray, alpha: float) -> np.ndarray:
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc += alpha * (v - acc)
        y[i] = acc
    return y


def _echo(x: np.ndarray, delay_s: float, feedback: float, taps: int = 4) -> np.ndarray:
    out = x.copy()
    d = int(delay_s * SAMPLE_RATE)
    gain = 1.0
    for k in range(1, taps + 1):
        gain *= feedback
        out[k * d :] += gain * x[: len(x) - k * d]
    return out


def render(seconds: float) -> np.ndarray:
    total = int(seconds * SAMPLE_RATE)
    left = np.zeros(total + SAMPLE_RATE * 3)
    right = np.zeros_like(left)
    bar = 0
    while bar * BAR_S < seconds:
        chord = PROGRESSION[bar % len(PROGRESSION)]
        start = int(bar * BAR_S * SAMPLE_RATE)
        pad = _pad(chord, BAR_S + 1.4)
        bass = _bass(chord[0], BAR_S + 0.6)
        left[start : start + len(pad)] += pad
        right[start : start + len(pad)] += pad
        left[start : start + len(bass)] += bass
        right[start : start + len(bass)] += bass
        # A gentle arpeggio on eighth notes, panned a little left and right.
        pattern = [1, 2, 3, 4, 3, 2, 3, 4]
        for i, idx in enumerate(pattern):
            s = start + int(i * BEAT_S / 2 * SAMPLE_RATE)
            pl = _pluck(chord[idx], 1.2)
            pan = 0.35 if i % 2 else -0.35
            left[s : s + len(pl)] += pl * (1 - pan) / 1.4
            right[s : s + len(pl)] += pl * (1 + pan) / 1.4
        bar += 1

    left, right = left[:total], right[:total]
    left = _echo(_lowpass(left, 0.18), delay_s=BEAT_S * 0.75, feedback=0.32)
    right = _echo(_lowpass(right, 0.18), delay_s=BEAT_S * 0.5, feedback=0.32)
    stereo = np.stack([left, right], axis=1)
    stereo /= np.max(np.abs(stereo)) + 1e-9
    return stereo * 0.8


def main() -> None:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 150.0
    audio = render(seconds)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = OUT_DIR / "music.wav"
    with wave.open(str(wav_path), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes((audio * 32767).astype("<i2").tobytes())

    if shutil.which("ffmpeg"):
        out_path = OUT_DIR / "music.m4a"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(wav_path),
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                str(out_path),
            ],
            check=True,
        )
        wav_path.unlink()
        print(f"wrote {out_path} ({seconds:.0f} s)")
    else:
        print(f"wrote {wav_path} ({seconds:.0f} s) -- install ffmpeg for a smaller file")


if __name__ == "__main__":
    main()
