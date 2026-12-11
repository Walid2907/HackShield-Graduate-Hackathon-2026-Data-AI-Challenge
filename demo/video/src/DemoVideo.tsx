import { Series } from "remotion";
import { TitleScene } from "./scenes/TitleScene";
import { ArchitectureScene } from "./scenes/ArchitectureScene";
import { RecordingScene } from "./scenes/RecordingScene";
import { ResultsScene } from "./scenes/ResultsScene";

// Frame counts (fps=30) sized from the real recordings/narration durations measured via
// ffprobe after demo/record.py and demo/generate_narration.py ran -- not guessed.
export const SCENE_DURATIONS = {
  title: 300, // 10s
  architecture: 450, // 15s
  normal: 470, // ~15.7s (video 457f / audio 438f)
  suspicious: 465, // ~15.5s (video 455f / audio 373f)
  degraded: 350, // ~11.7s (video 326f / audio 341f)
  dashboard: 478, // ~15.9s (video 468f / audio 292f)
  results: 300, // 10s
} as const;

export const TOTAL_DURATION = Object.values(SCENE_DURATIONS).reduce((a, b) => a + b, 0);

export const DemoVideo: React.FC = () => {
  return (
    <Series>
      <Series.Sequence durationInFrames={SCENE_DURATIONS.title} name="Title">
        <TitleScene />
      </Series.Sequence>
      <Series.Sequence durationInFrames={SCENE_DURATIONS.architecture} name="Architecture">
        <ArchitectureScene />
      </Series.Sequence>
      <Series.Sequence durationInFrames={SCENE_DURATIONS.normal} name="Normal">
        <RecordingScene scene="normal" />
      </Series.Sequence>
      <Series.Sequence durationInFrames={SCENE_DURATIONS.suspicious} name="Suspicious">
        <RecordingScene scene="suspicious" />
      </Series.Sequence>
      <Series.Sequence durationInFrames={SCENE_DURATIONS.degraded} name="Degraded">
        <RecordingScene scene="degraded" />
      </Series.Sequence>
      <Series.Sequence durationInFrames={SCENE_DURATIONS.dashboard} name="Dashboard">
        <RecordingScene scene="dashboard" />
      </Series.Sequence>
      <Series.Sequence durationInFrames={SCENE_DURATIONS.results} name="Results">
        <ResultsScene />
      </Series.Sequence>
    </Series>
  );
};
