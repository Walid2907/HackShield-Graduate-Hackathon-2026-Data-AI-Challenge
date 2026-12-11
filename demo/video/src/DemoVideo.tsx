import { Audio, Series, interpolate, staticFile, useVideoConfig } from "remotion";
import scenes from "../public/data/scenes.json";
import { EndScene } from "./scenes/EndScene";
import { RecordingScene } from "./scenes/RecordingScene";
import { TitleScene } from "./scenes/TitleScene";

export const FPS = 30;
export const TITLE_FRAMES = 4 * FPS;
export const END_FRAMES = 5 * FPS;

// Each recorded scene lasts exactly as long as its recording (demo/record.py writes the
// lengths to public/data/scenes.json), so nothing here needs updating by hand.
export const RECORDED_SCENES = (scenes as { name: string; durationMs: number }[]).map((s) => ({
  name: s.name,
  frames: Math.ceil((s.durationMs / 1000) * FPS),
}));

export const TOTAL_DURATION =
  TITLE_FRAMES + END_FRAMES + RECORDED_SCENES.reduce((sum, s) => sum + s.frames, 0);

const MUSIC_VOLUME = 0.55;

export const DemoVideo: React.FC = () => {
  const { durationInFrames } = useVideoConfig();
  return (
    <>
      <Series>
        <Series.Sequence durationInFrames={TITLE_FRAMES} name="Title">
          <TitleScene />
        </Series.Sequence>
        {RECORDED_SCENES.map((s) => (
          <Series.Sequence key={s.name} durationInFrames={s.frames} name={s.name}>
            <RecordingScene scene={s.name} />
          </Series.Sequence>
        ))}
        <Series.Sequence durationInFrames={END_FRAMES} name="End">
          <EndScene />
        </Series.Sequence>
      </Series>
      {/* Background music only: no narration. Fades in over 1.5 s and out over 3 s. */}
      <Audio
        src={staticFile("music.m4a")}
        volume={(f) =>
          interpolate(
            f,
            [0, 45, durationInFrames - 90, durationInFrames],
            [0, MUSIC_VOLUME, MUSIC_VOLUME, 0],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
          )
        }
      />
    </>
  );
};
