import {
  AbsoluteFill,
  Audio,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Video } from "@remotion/media";
import { SceneCaptions } from "../components/Captions";
import steps from "../../public/data/steps.json";

type StepHighlight = {
  scene: string;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
  startMs: number;
  endMs: number;
};

const RECORDING_WIDTH = 1920;
const RECORDING_HEIGHT = 1080;
const TRANSITION_FRAMES = 15;
const MAX_ZOOM = 1.55;
const PADDING = 1.55;

function buildZoomKeyframes(highlights: StepHighlight[], fps: number) {
  // interpolate() needs >= 2 points; a scene with zero logged highlights still needs a
  // valid (flat) keyframe set.
  const frames: number[] = [0, 1];
  const scales: number[] = [1, 1];
  const txs: number[] = [0, 0];
  const tys: number[] = [0, 0];
  let cursor = 1;

  const pushFrame = (frame: number, scale: number, tx: number, ty: number) => {
    const safeFrame = Math.max(cursor + 1, frame);
    frames.push(safeFrame);
    scales.push(scale);
    txs.push(tx);
    tys.push(ty);
    cursor = safeFrame;
  };

  for (const h of highlights) {
    const cx = h.x + h.width / 2;
    const cy = h.y + h.height / 2;
    const rawScale = Math.min(
      MAX_ZOOM,
      RECORDING_WIDTH / (h.width * PADDING),
      RECORDING_HEIGHT / (h.height * PADDING),
    );
    const scale = Math.max(1, rawScale);
    const tx = RECORDING_WIDTH / 2 - cx * scale;
    const ty = RECORDING_HEIGHT / 2 - cy * scale;

    const startFrame = Math.round((h.startMs / 1000) * fps);
    const endFrame = Math.round((h.endMs / 1000) * fps);

    pushFrame(startFrame - TRANSITION_FRAMES, 1, 0, 0);
    pushFrame(startFrame, scale, tx, ty);
    pushFrame(endFrame, scale, tx, ty);
    pushFrame(endFrame + TRANSITION_FRAMES, 1, 0, 0);
  }

  return { frames, scales, txs, tys };
}

export const RecordingScene: React.FC<{ scene: string }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const highlights = (steps as StepHighlight[]).filter((s) => s.scene === scene);
  const { frames, scales, txs, tys } = buildZoomKeyframes(highlights, fps);

  const interp = (values: number[]) =>
    interpolate(frame, frames, values, {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });

  const scale = interp(scales);
  const tx = interp(txs);
  const ty = interp(tys);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0f172a", overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          transform: `translate(${tx}px, ${ty}px) scale(${scale})`,
          transformOrigin: "0 0",
        }}
      >
        <Video src={staticFile(`recordings/${scene}.webm`)} />
      </AbsoluteFill>
      <Audio src={staticFile(`audio/${scene}.mp3`)} />
      <SceneCaptions file={`captions/${scene}.json`} />
    </AbsoluteFill>
  );
};
