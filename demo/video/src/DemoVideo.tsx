import { Series } from "remotion";
import { TitleScene } from "./scenes/TitleScene";
import { ArchitectureScene } from "./scenes/ArchitectureScene";
import { RecordingScene } from "./scenes/RecordingScene";
import { ResultsScene } from "./scenes/ResultsScene";

// Frame counts (fps=30) sized from the real recordings/narration durations measured via
// ffprobe after demo/record.py and demo/generate_narration.py ran -- not guessed:
// max(recording, narration) + 0.5 s for recorded scenes, narration + 1 s for the others.
export const SCENE_DURATIONS = {
  title: 349, // narration 10.6s
  architecture: 486, // narration 15.2s
  normal: 470, // video 15.2s / narration 14.8s
  suspicious: 469, // video 15.1s / narration 14.6s
  degraded: 347, // video 10.8s / narration 11.0s
  dashboard: 481, // video 15.5s / narration 13.7s
  results: 300, // 10s (narration 8.6s)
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
