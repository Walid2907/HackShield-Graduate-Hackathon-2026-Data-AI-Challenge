import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from "remotion";

const ease = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

export const TitleScene: React.FC = () => {
  const frame = useCurrentFrame();
  const titleOpacity = interpolate(frame, [0, 24], [0, 1], {
    ...ease,
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const titleScale = interpolate(frame, [0, 24], [0.92, 1], {
    ...ease,
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const subtitleOpacity = interpolate(frame, [18, 42], [0, 1], ease);
  const fadeOut = interpolate(frame, [96, 120], [1, 0], ease);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#f5f7fb",
        justifyContent: "center",
        alignItems: "center",
        flexDirection: "column",
        opacity: fadeOut,
      }}
    >
      <div
        style={{
          opacity: titleOpacity,
          scale: titleScale,
          fontSize: 150,
          fontWeight: 800,
          color: "#15233f",
          fontFamily: "system-ui, sans-serif",
          letterSpacing: -3,
        }}
      >
        VeriClaim
      </div>
      <div
        style={{
          opacity: subtitleOpacity,
          marginTop: 20,
          fontSize: 52,
          color: "#4a5874",
          fontFamily: "system-ui, sans-serif",
          textAlign: "center",
          maxWidth: 1500,
        }}
      >
        A guided tour: car insurance claims, decided with proof
      </div>
    </AbsoluteFill>
  );
};
