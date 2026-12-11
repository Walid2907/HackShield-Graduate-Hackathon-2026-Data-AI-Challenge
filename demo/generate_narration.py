"""Generates French narration audio (edge-tts, fr-FR) for each scene of the demo video,
plus word-level captions in the @remotion/captions `Caption` shape (text/startMs/endMs),
built from edge-tts's own WordBoundary events -- never estimated from word count, so
captions are genuinely in sync with the spoken audio.

Writes demo/video/public/audio/<scene>.mp3 and demo/video/public/captions/<scene>.json,
where the Remotion project reads them. The scripts are synthetic demo text only.

Run: python3 demo/generate_narration.py  (needs `pip install edge-tts` and network access:
edge-tts sends the script text below to Microsoft's online voice service).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import edge_tts

DEMO_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = DEMO_DIR / "video" / "public"
AUDIO_DIR = PUBLIC_DIR / "audio"
CAPTIONS_DIR = PUBLIC_DIR / "captions"

VOICE = "fr-FR-YvetteNeural"

# Matches docs/demo-script.md's spoken content, in the order the video plays. "title" and
# "results" have no matching Playwright recording (demo/record.py) -- their Remotion
# scenes are static/animated, not a screen capture.
SCRIPTS: dict[str, str] = {
    "title": (
        "VeriClaim. Un système de tri des sinistres automobiles qui lit chaque pièce, "
        "décide sans jamais voir les fichiers bruts, et justifie chaque phrase par une "
        "preuve vérifiée."
    ),
    "architecture": (
        "Les pièces du dossier sont lues en parallèle par des agents spécialisés. Leurs "
        "notes forment un carnet de preuves. L'arbitre ne lit que ce carnet, jamais les "
        "fichiers. Une référence inventée est rejetée, et le dossier part chez un humain."
    ),
    "normal": (
        "Premier dossier : un accrochage en se garant. La prise en charge est confirmée "
        "automatiquement. Le montant vient du devis, moins la franchise. Chaque raison "
        "renvoie à une preuve réelle, jamais à un texte inventé."
    ),
    "suspicious": (
        "Deuxième dossier : des dates qui ne collent pas. Il part chez un expert, sans "
        "aucune accusation. Trois signaux de risque sont nommés et expliqués. L'article "
        "C-04 du contrat justifie cet examen."
    ),
    "degraded": (
        "Troisième dossier : le devis manque. Le système ne devine pas, il confie le "
        "dossier à un gestionnaire. Une pièce manquante n'est jamais un signe de fraude."
    ),
    "dashboard": (
        "Peut-on s'y fier ? Les quatre dossiers du sujet sont traités comme attendu, sans "
        "aucune référence inventée. Le niveau de risque est juste pour chacun. Et les "
        "trois pièges tendus au système sont tous déjoués."
    ),
    "results": (
        "Ces résultats portent sur les quatre dossiers de développement, pas sur un jeu "
        "de test séparé : une limite assumée, et écrite noir sur blanc."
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
