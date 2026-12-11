import { useCallback, useEffect, useMemo, useState } from "react";
import { AbsoluteFill, staticFile, useCurrentFrame, useDelayRender, useVideoConfig } from "remotion";
import { createTikTokStyleCaptions, type Caption, type TikTokPage } from "@remotion/captions";

// Large on purpose: page breaks come from each caption's own explicit pageBreakAfter
// flag (set every 5 words by demo/generate_narration.py), not from inter-word gaps --
// fluent TTS speech has near-zero gaps, so a small gap-based threshold here would never
// fire and a single page would swallow the whole narration.
const SWITCH_CAPTIONS_EVERY_MS = 999_999;

const CaptionPage: React.FC<{ page: TikTokPage }> = ({ page }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentTimeMs = (frame / fps) * 1000;
  const absoluteTimeMs = page.startMs + currentTimeMs;

  return (
    <AbsoluteFill
      style={{ justifyContent: "flex-end", alignItems: "center", paddingBottom: 90 }}
    >
      <div
        style={{
          maxWidth: "80%",
          textAlign: "center",
          fontSize: 46,
          fontWeight: 700,
          lineHeight: 1.25,
          fontFamily: "system-ui, sans-serif",
          whiteSpace: "pre-wrap",
          // A solid backing box: the recorded portal pages are white, so text alone
          // (even with a shadow) was unreadable over them.
          backgroundColor: "rgba(15, 23, 42, 0.88)",
          padding: "14px 30px",
          borderRadius: 14,
        }}
      >
        {page.tokens.map((token, i) => {
          const isActive = token.fromMs <= absoluteTimeMs && token.toMs > absoluteTimeMs;
          return (
            <span key={`${token.fromMs}-${i}`} style={{ color: isActive ? "#fbbf24" : "#fff" }}>
              {token.text}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

/** Renders word-synced captions for `file` (e.g. "captions/normal.json", a
 * @remotion/captions Caption[] written by demo/generate_narration.py from edge-tts's own
 * WordBoundary events -- genuinely in sync with the spoken audio, not estimated). */
export const SceneCaptions: React.FC<{ file: string }> = ({ file }) => {
  const [captions, setCaptions] = useState<Caption[] | null>(null);
  const { delayRender, continueRender, cancelRender } = useDelayRender();
  const [handle] = useState(() => delayRender(`loading captions ${file}`));

  const fetchCaptions = useCallback(async () => {
    try {
      const response = await fetch(staticFile(file));
      const data = (await response.json()) as Caption[];
      setCaptions(data);
      continueRender(handle);
    } catch (e) {
      cancelRender(e as Error);
    }
  }, [cancelRender, continueRender, file, handle]);

  useEffect(() => {
    fetchCaptions();
  }, [fetchCaptions]);

  const { pages } = useMemo(() => {
    if (!captions) return { pages: [] as TikTokPage[] };
    return createTikTokStyleCaptions({
      captions,
      combineTokensWithinMilliseconds: SWITCH_CAPTIONS_EVERY_MS,
    });
  }, [captions]);

  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentMs = (frame / fps) * 1000;

  if (!captions) return null;

  const activePage = pages.find((page, index) => {
    const next = pages[index + 1];
    const end = next ? next.startMs : Infinity;
    return currentMs >= page.startMs && currentMs < end;
  });

  if (!activePage) return null;
  return <CaptionPage page={activePage} />;
};
