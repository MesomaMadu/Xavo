import { interpolate, staticFile, useCurrentFrame } from "remotion";
import { BrowserFrame, COLORS, EASE_OUT, SceneChrome } from "../theme";

export function Scene05Dashboard({ durationInFrames }: { durationInFrames: number }) {
  const frame = useCurrentFrame();
  const splitFrame = Math.round(durationInFrames * 0.54);

  const firstOpacity = interpolate(frame, [0, 18, splitFrame - 16, splitFrame], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const secondOpacity = interpolate(frame, [splitFrame - 10, splitFrame + 16], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE_OUT,
  });

  return (
    <SceneChrome sceneIndex={5} totalScenes={6} label="DASHBOARD AND SCENARIOS">
      {/* PART 1: Live Dashboard Overview */}
      <div
        style={{
          position: "absolute",
          inset: "106px 56px 48px 56px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 16,
          opacity: firstOpacity,
        }}
      >
        <div
          style={{
            width: 1420,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ fontSize: 30, fontWeight: 800, color: COLORS.ink, letterSpacing: "-0.025em" }}>
            Real time subnet telemetry, verified exploits, and on chain weights
          </div>
          <span
            style={{
              background: COLORS.surface,
              border: `1px solid ${COLORS.border}`,
              borderRadius: 999,
              padding: "6px 14px",
              fontSize: 14,
              fontWeight: 700,
              color: COLORS.inkMuted,
            }}
          >
            FastAPI + SQLite WAL + Prometheus
          </span>
        </div>

        <BrowserFrame
          src={staticFile("screens/dashboard_overview.png")}
          urlLabel="xavo.vercel.app/#/dashboard"
          width={1420}
          height={748}
          zoomFrom={1.0}
          zoomTo={1.045}
          panYFrom={0}
          panYTo={-14}
          durationInFrames={splitFrame}
        />
      </div>

      {/* PART 2: 8 Enterprise Scenarios */}
      <div
        style={{
          position: "absolute",
          inset: "106px 56px 48px 56px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 16,
          opacity: secondOpacity,
        }}
      >
        <div
          style={{
            width: 1420,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ fontSize: 30, fontWeight: 800, color: COLORS.ink, letterSpacing: "-0.025em" }}>
            8 realistic enterprise AI agent scenarios across 5 vulnerability classes
          </div>
          <span
            style={{
              background: COLORS.acid,
              borderRadius: 999,
              padding: "6px 14px",
              fontSize: 14,
              fontWeight: 800,
              color: COLORS.acidInk,
            }}
          >
            Email | DevOps | Finance | Healthcare | Code
          </span>
        </div>

        <BrowserFrame
          src={staticFile("screens/landing_scenarios.png")}
          urlLabel="xavo.vercel.app/#scenarios"
          width={1420}
          height={748}
          zoomFrom={1.01}
          zoomTo={1.05}
          panYFrom={0}
          panYTo={-12}
          durationInFrames={durationInFrames - splitFrame}
        />
      </div>
    </SceneChrome>
  );
}
