import { Composition, Folder } from "remotion";
import { DemoVideo, SCENE_DURATIONS, TOTAL_DURATION } from "./DemoVideo";
import { TitleScene } from "./scenes/TitleScene";
import { ArchitectureScene } from "./scenes/ArchitectureScene";
import { RecordingScene } from "./scenes/RecordingScene";
import { ResultsScene } from "./scenes/ResultsScene";

const WIDTH = 1920;
const HEIGHT = 1080;
const FPS = 30;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Folder name="DemoVideo-Scenes">
        <Composition
          id="Title"
          component={TitleScene}
          width={WIDTH}
          height={HEIGHT}
          fps={FPS}
          durationInFrames={SCENE_DURATIONS.title}
        />
        <Composition
          id="Architecture"
          component={ArchitectureScene}
          width={WIDTH}
          height={HEIGHT}
          fps={FPS}
          durationInFrames={SCENE_DURATIONS.architecture}
        />
        <Composition
          id="Normal"
          component={RecordingScene}
          defaultProps={{ scene: "normal" }}
          width={WIDTH}
          height={HEIGHT}
          fps={FPS}
          durationInFrames={SCENE_DURATIONS.normal}
        />
        <Composition
          id="Suspicious"
          component={RecordingScene}
          defaultProps={{ scene: "suspicious" }}
          width={WIDTH}
          height={HEIGHT}
          fps={FPS}
          durationInFrames={SCENE_DURATIONS.suspicious}
        />
        <Composition
          id="Degraded"
          component={RecordingScene}
          defaultProps={{ scene: "degraded" }}
          width={WIDTH}
          height={HEIGHT}
          fps={FPS}
          durationInFrames={SCENE_DURATIONS.degraded}
        />
        <Composition
          id="Dashboard"
          component={RecordingScene}
          defaultProps={{ scene: "dashboard" }}
          width={WIDTH}
          height={HEIGHT}
          fps={FPS}
          durationInFrames={SCENE_DURATIONS.dashboard}
        />
        <Composition
          id="Results"
          component={ResultsScene}
          width={WIDTH}
          height={HEIGHT}
          fps={FPS}
          durationInFrames={SCENE_DURATIONS.results}
        />
      </Folder>
      <Composition
        id="DemoVideo"
        component={DemoVideo}
        width={WIDTH}
        height={HEIGHT}
        fps={FPS}
        durationInFrames={TOTAL_DURATION}
      />
    </>
  );
};
