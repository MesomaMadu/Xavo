import { Easing, interpolate, useCurrentFrame } from "remotion";
import { COLORS, EASE_OUT, FONTS, SceneChrome, XavoEmblem } from "../theme";

const PROOF_PILLS = [
  { metric: "26 / 26", label: "Pytest Unit & Live TCP Tests" },
  { metric: "0 Errors", label: "Strict Mypy & Ruff Security Lint" },
  { metric: "v11.3", label: "Native Bittensor SDK & btauth/1" },
  { metric: "Ready", label: "Docker, Linux CI & Bitstarter" },
];

export function Scene06Closing() {
  const frame = useCurrentFrame();

  const logoScale = interpolate(frame, [0, 34], [0.78, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.spring({ damping: 180 }),
  });

  const titleOpacity = interpolate(frame, [10, 32], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE_OUT,
  });

  return (
    <SceneChrome sceneIndex={6} totalScenes={6} label="PRODUCTION READY" dark>
      {/* Subtle acid-yellow studio halo */}
      <div
        style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          width: 980,
          height: 540,
          translate: "-50% -50%",
          background:
            "radial-gradient(ellipse at center, rgba(239,248,83,0.16) 0%, rgba(18,184,134,0.06) 45%, transparent 72%)",
          pointerEvents: "none",
        }}
      />

      <div
        style={{
          position: "absolute",
          inset: "120px 80px 72px 80px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "space-between",
          textAlign: "center",
        }}
      >
        {/* Top verified engineering metrics row */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
            gap: 18,
            width: "100%",
          }}
        >
          {PROOF_PILLS.map((pill, idx) => {
            const s = 18 + idx * 14;
            return (
              <div
                key={pill.label}
                style={{
                  background: COLORS.obsidianCard,
                  border: `1.5px solid ${COLORS.obsidianBorder}`,
                  borderRadius: 20,
                  padding: "20px 18px",
                  opacity: interpolate(frame, [s, s + 20], [0, 1], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                  }),
                  translate: `0px ${interpolate(frame, [s, s + 20], [18, 0], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                    easing: EASE_OUT,
                  })}px`,
                }}
              >
                <div
                  style={{
                    fontFamily: FONTS.mono,
                    fontSize: 30,
                    fontWeight: 800,
                    color: COLORS.acid,
                  }}
                >
                  {pill.metric}
                </div>
                <div style={{ fontSize: 15, color: "#c4c4cc", marginTop: 6, fontWeight: 600 }}>
                  {pill.label}
                </div>
              </div>
            );
          })}
        </div>

        {/* Center brand finale */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 20,
            opacity: titleOpacity,
          }}
        >
          <div style={{ scale: `${logoScale}` }}>
            <XavoEmblem size={108} />
          </div>
          <div
            style={{
              fontSize: 84,
              fontWeight: 800,
              letterSpacing: "-0.04em",
              lineHeight: 1,
              color: "#ffffff",
            }}
          >
            Xavo
          </div>
          <div
            style={{
              fontSize: 28,
              color: "#b8b8c2",
              fontWeight: 500,
              maxWidth: 820,
            }}
          >
            Continuous security for tool using AI agents on Bittensor.
          </div>
        </div>

        {/* Footer links */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 24,
            fontFamily: FONTS.mono,
            fontSize: 18,
            color: "#d4d4d8",
            opacity: interpolate(frame, [60, 88], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            }),
          }}
        >
          <span
            style={{
              background: COLORS.acid,
              color: COLORS.acidInk,
              padding: "10px 22px",
              borderRadius: 999,
              fontWeight: 800,
            }}
          >
            xavo.vercel.app
          </span>
          <span
            style={{
              background: COLORS.obsidianCard,
              border: `1px solid ${COLORS.obsidianBorder}`,
              padding: "10px 22px",
              borderRadius: 999,
              fontWeight: 600,
            }}
          >
            github.com/MesomaMadu/Xavo
          </span>
          <span style={{ color: "#8e8e98", fontSize: 15 }}>
            2026 Bittensor Global Hackathon | Track 1
          </span>
        </div>
      </div>
    </SceneChrome>
  );
}
