"""Generates French narration audio (edge-tts, fr-FR) for each scene of the demo video,
plus word-level captions in the @remotion/captions `Caption` shape (text/startMs/endMs),
built from edge-tts's own WordBoundary events -- never estimated from word count, so
captions are genuinely in sync with the spoken audio.

Writes demo/audio/<scene>.mp3 and demo/captions/<scene>.json for each scene in SCRIPTS.

Run: python3 demo/generate_narration.py  (needs `pip install edge-tts`, network access).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import edge_tts

REPO_ROOT = Path(__file__).resolve().parent
AUDIO_DIR = REPO_ROOT / "audio"
CAPTIONS_DIR = REPO_ROOT / "captions"

VOICE = "fr-FR-YvetteNeural"

# Matches docs/demo-script.md's spoken content, in the order the video plays. "title" and
# "results" have no matching Playwright recording (demo/record.py) -- their Remotion
# scenes are static/animated, not a screen capture.
SCRIPTS: dict[str, str] = {
    "title": (
        "VeriClaim. Un systeme multimodal de triage de sinistres automobile, avec un "
        "arbitre aveugle aux pieces brutes et des citations toujours verifiees."
    ),
    "architecture": (
        "Un dossier passe par des agents specialistes en parallele, puis un arbitre qui "
        "ne lit que les preuves structurees, jamais les fichiers bruts. Toute citation "
        "inventee est rejetee, et le dossier part en revue humaine."
    ),
    "normal": (
        "Premier cas : un dossier normal. La couverture est confirmee automatiquement. "
        "Le montant eligible est calcule a partir du devis cite. Chaque citation pointe "
        "vers une preuve reelle, jamais un texte invente."
    ),
    "suspicious": (
        "Deuxieme cas : un dossier suspect. Trois signaux de risque sont releves et "
        "expliques, mais ne constituent jamais une preuve de fraude. Le dossier est "
        "transmis a un gestionnaire pour revue."
    ),
    "degraded": (
        "Troisieme cas : un dossier degrade. Une piece essentielle manque. Le dossier "
        "part en revue humaine, mais l'absence de piece n'est jamais traitee comme un "
        "signal de fraude."
    ),
    "dashboard": (
        "Le tableau de bord d'evaluation : cent pour cent d'exactitude sur les quatre "
        "cas de developpement, aucune citation invalide, et trois perturbations "
        "verifiees automatiquement."
    ),
    "results": (
        "Ces resultats viennent du jeu de developpement, pas d'un jeu de test separe -- "
        "une limite assumee et documentee, pas cachee."
    ),
}


WORDS_PER_CAPTION_PAGE = 5


async def _generate_one(scene: str, text: str) -> None:
    communicate = edge_tts.Communicate(text, VOICE, boundary="WordBoundary")
    captions: list[dict] = []
    audio_path = AUDIO_DIR / f"{scene}.mp3"
    with audio_path.open("wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_ms = chunk["offset"] / 10_000
                duration_ms = chunk["duration"] / 10_000
                word_index = len(captions)
                captions.append(
                    {
                        "text": chunk["text"] + " ",
                        "startMs": round(start_ms),
                        "endMs": round(start_ms + duration_ms),
                        "timestampMs": None,
                        "confidence": None,
                        # Explicit, not gap-based: fluent TTS speech has near-zero gaps
                        # between words, so createTikTokStyleCaptions' own
                        # combineTokensWithinMilliseconds would merge the entire
                        # narration into a single caption page. Breaking every N words
                        # here is what the Remotion side actually honors.
                        "pageBreakAfter": (word_index + 1) % WORDS_PER_CAPTION_PAGE == 0,
                    }
                )
    (CAPTIONS_DIR / f"{scene}.json").write_text(
        json.dumps(captions, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"wrote {audio_path} ({len(captions)} words)")


async def main() -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    CAPTIONS_DIR.mkdir(parents=True, exist_ok=True)
    for scene, text in SCRIPTS.items():
        await _generate_one(scene, text)


if __name__ == "__main__":
    asyncio.run(main())
