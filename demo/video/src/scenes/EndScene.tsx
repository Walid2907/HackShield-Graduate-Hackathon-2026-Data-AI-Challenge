import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

export const EndScene: React.FC = () => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 20], [0, 1], clamp);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#f5f7fb",
        justifyContent: "center",
        alignItems: "center",
        flexDirection: "column",
        fontFamily: "system-ui, sans-serif",
        color: "#15233f",
        opacity,
      }}
    >
      <div style={{ fontSize: 96, fontWeight: 800 }}>Try it yourself</div>
      <div style={{ marginTop: 36, fontSize: 48, color: "#4a5874" }}>
        Run <b style={{ color: "#15233f" }}>make api</b> and{" "}
        <b style={{ color: "#15233f" }}>make web</b>, then open localhost:3000
      </div>
      <div style={{ marginTop: 28, fontSize: 36, color: "#4a5874" }}>
        Everything runs on one computer, with fictional data only.
      </div>
    </AbsoluteFill>
  );
};
