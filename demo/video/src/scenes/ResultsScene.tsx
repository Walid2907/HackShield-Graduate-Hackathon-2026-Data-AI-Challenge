import { AbsoluteFill, Audio, Easing, interpolate, staticFile, useCurrentFrame } from "remotion";
import { SceneCaptions } from "../components/Captions";
import metrics from "../data/metrics.json";

const STATS: { label: string; value: string }[] = [
  { label: "Décisions exactes", value: `${Math.round(metrics.decision_accuracy * 100)} %` },
  { label: "Orientations exactes", value: `${Math.round(metrics.route_accuracy * 100)} %` },
  {
    label: "Niveaux de risque exacts",
    value: `${Math.round(metrics.fraud_confusion_accuracy * 100)} %`,
  },
  {
    label: "Références inventées",
    value: `${Math.round(metrics.invalid_citation_rate * 100)} %`,
  },
];

export const ResultsScene: React.FC = () => {
  const frame = useCurrentFrame();

  const headerOpacity = interpolate(frame, [0, 15], [0, 1], {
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
          opacity: headerOpacity,
          fontSize: 64,
          fontWeight: 700,
          color: "#fff",
          fontFamily: "system-ui, sans-serif",
          marginBottom: 12,
        }}
      >
        Résultats sur le jeu de développement
      </div>
      <div
        style={{
          opacity: headerOpacity,
          fontSize: 34,
          color: "#93c5fd",
          fontFamily: "system-ui, sans-serif",
          marginBottom: 48,
          maxWidth: 1100,
          textAlign: "center",
        }}
      >
        4 dossiers étiquetés, utilisés pendant tout le développement : pas un jeu de test séparé
      </div>
      <div style={{ display: "flex", gap: 32 }}>
        {STATS.map((stat, i) => {
          const appearAt = 20 + i * 12;
          const opacity = interpolate(frame, [appearAt, appearAt + 15], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          });
          const scale = interpolate(frame, [appearAt, appearAt + 15], [0.85, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          });
          return (
            <div
              key={stat.label}
              style={{
                opacity,
                scale,
                border: "2px solid #334155",
                borderRadius: 16,
                padding: "28px 32px",
                minWidth: 300,
                textAlign: "center",
                background: "rgba(255,255,255,0.04)",
              }}
            >
              <div
                style={{
                  fontSize: 72,
                  fontWeight: 800,
                  color: "#fbbf24",
                  fontFamily: "system-ui, sans-serif",
                }}
              >
                {stat.value}
              </div>
              <div
                style={{
                  fontSize: 28,
                  color: "#cbd5e1",
                  fontFamily: "system-ui, sans-serif",
                  marginTop: 8,
                }}
              >
                {stat.label}
              </div>
            </div>
          );
        })}
      </div>
      <Audio src={staticFile("audio/results.mp3")} />
      <SceneCaptions file="captions/results.json" />
    </AbsoluteFill>
  );
};
