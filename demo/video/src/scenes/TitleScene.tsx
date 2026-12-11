import { AbsoluteFill, Audio, Easing, interpolate, staticFile, useCurrentFrame } from "remotion";
import { SceneCaptions } from "../components/Captions";

export const TitleScene: React.FC = () => {
  const frame = useCurrentFrame();

  const titleOpacity = interpolate(frame, [0, 20], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const titleScale = interpolate(frame, [0, 20], [0.9, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const subtitleOpacity = interpolate(frame, [15, 35], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0f172a",
        justifyContent: "center",
        alignItems: "center",
        flexDirection: "column",
      }}
    >
      <div
        style={{
          opacity: titleOpacity,
          scale: titleScale,
          fontSize: 140,
          fontWeight: 800,
          color: "#fff",
          fontFamily: "system-ui, sans-serif",
          letterSpacing: -2,
        }}
      >
        VeriClaim
      </div>
      <div
        style={{
          opacity: subtitleOpacity,
          marginTop: 24,
          fontSize: 46,
          color: "#93c5fd",
          fontFamily: "system-ui, sans-serif",
          textAlign: "center",
          maxWidth: 1200,
        }}
      >
        Tri des sinistres auto : un arbitre aveugle aux fichiers, des preuves vérifiées
      </div>
      <Audio src={staticFile("audio/title.mp3")} />
      <SceneCaptions file="captions/title.json" />
    </AbsoluteFill>
  );
};
