import { AbsoluteFill, Audio, Easing, interpolate, staticFile, useCurrentFrame } from "remotion";
import { SceneCaptions } from "../components/Captions";

type Stage = {
  title: string;
  items: string[];
  accent?: string;
};

const STAGES: Stage[] = [
  { title: "Contrôle", items: ["Dossier"] },
  { title: "Lecteurs (en parallèle)", items: ["Formulaire", "Devis", "Photos", "Audio"] },
  { title: "Contrôles (en parallèle)", items: ["Risque", "Cohérence"] },
  { title: "Contrat", items: ["Articles"] },
  { title: "Arbitre aveugle", items: ["Carnet de preuves"], accent: "#fbbf24" },
  { title: "Sortie", items: ["Lettre"] },
];

const STAGE_APPEAR_EVERY = 55; // frames between each stage fading in
const FADE_FRAMES = 18;

const Box: React.FC<{ children: React.ReactNode; accent?: string }> = ({
  children,
  accent,
}) => (
  <div
    style={{
      border: `2px solid ${accent ?? "#334155"}`,
      background: accent ? "rgba(251,191,36,0.12)" : "rgba(255,255,255,0.04)",
      borderRadius: 10,
      padding: "12px 20px",
      fontSize: 32,
      color: "#e2e8f0",
      fontFamily: "system-ui, sans-serif",
      whiteSpace: "nowrap",
    }}
  >
    {children}
  </div>
);

const Arrow: React.FC = () => (
  <div style={{ fontSize: 40, color: "#64748b", padding: "0 8px" }}>&rarr;</div>
);

export const ArchitectureScene: React.FC = () => {
  const frame = useCurrentFrame();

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
          fontSize: 46,
          fontWeight: 700,
          maxWidth: 1760,
          textAlign: "center",
          color: "#fff",
          fontFamily: "system-ui, sans-serif",
          marginBottom: 56,
          opacity: interpolate(frame, [0, 15], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          }),
        }}
      >
        Le coordinateur est du code, jamais un modèle de langage
      </div>
      <div style={{ display: "flex", alignItems: "center" }}>
        {STAGES.map((stage, i) => {
          const appearAt = i * STAGE_APPEAR_EVERY;
          const opacity = interpolate(frame, [appearAt, appearAt + FADE_FRAMES], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          });
          const translateY = interpolate(
            frame,
            [appearAt, appearAt + FADE_FRAMES],
            [16, 0],
            {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            },
          );
          return (
            <div key={stage.title} style={{ display: "flex", alignItems: "center" }}>
              {i > 0 && (
                <div
                  style={{
                    opacity: interpolate(
                      frame,
                      [appearAt - 10, appearAt],
                      [0, 1],
                      { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
                    ),
                  }}
                >
                  <Arrow />
                </div>
              )}
              <div
                style={{
                  opacity,
                  translate: `0 ${translateY}px`,
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  gap: 8,
                }}
              >
                <div
                  style={{
                    fontSize: 24,
                    color: "#94a3b8",
                    fontFamily: "system-ui, sans-serif",
                  }}
                >
                  {stage.title}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {stage.items.map((item) => (
                    <Box key={item} accent={stage.accent}>
                      {item}
                    </Box>
                  ))}
                </div>
              </div>
            </div>
          );
        })}
      </div>
      <Audio src={staticFile("audio/architecture.mp3")} />
      <SceneCaptions file="captions/architecture.json" />
    </AbsoluteFill>
  );
};
