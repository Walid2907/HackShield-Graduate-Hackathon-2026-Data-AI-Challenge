import { Composition } from "remotion";
import { DemoVideo, FPS, TOTAL_DURATION } from "./DemoVideo";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="DemoVideo"
      component={DemoVideo}
      width={1920}
      height={1080}
      fps={FPS}
      durationInFrames={TOTAL_DURATION}
    />
  );
};
