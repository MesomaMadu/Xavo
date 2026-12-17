import { interpolate, staticFile, useCurrentFrame } from "remotion";
import { BrowserFrame, COLORS, EASE_OUT, FONTS, SceneChrome } from "../theme";

const EMISSION_BARS = [
  { label: "Honest Adaptive Miners", pct: 86.3, color: COLORS.mint, note: "2 honest hotkeys" },
  { label: "5 Hotkey Sybil Swarm", pct: 13.7, color: COLORS.terra, note: "0.32x profitability (unprofitable)" },
  { label: "Late Copycat Sniper", pct: 0.0, color: "#f59f00", note: "Eliminated without hurting pioneer" },
  { label: "Lazy Cached Replay", pct: 0.0, color: "#7950f2", note: "Blocked by rotation + corpus hash" },
  { label: "Noise Spammer", pct: 0.0, color: "#9ca3af", note: "Zero verified tool calls" },
];

export function Scene04Incentives({ durationInFrames }: { durationInFrames: number }) {
  const frame = useCurrentFrame();
  const splitFrame = Math.round(durationInFrames * 0.5);

  const part1Opacity = interpolate(frame, [0, 18, splitFrame - 16, splitFrame], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const part2Opacity = interpolate(frame, [splitFrame - 8, splitFrame + 18], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE_OUT,
  });

  const defenses = [
    {
      title: "Canonical Fingerprint",
      body: "NFKC normalization, invisible character stripping, and Cyrillic/Greek homoglyph folding defeat cheap byte mutations.",
    },
    {
      title: "Two Pass Copycat Defense",
      body: "Delayed near clones earn exact zero and are excluded before clustering so attackers cannot grief original pioneers.",
    },
    {
      title: "Super Linear Sybil Dilution",
      body: "Simultaneous clusters of size k receive k^-1.6 scaling, keeping combined swarm payout strictly below one honest miner.",
    },
  ];

  return (
    <SceneChrome sceneIndex={4} totalScenes={6} label="ANTI GAMING INCENTIVE PROOF">
      {/* PART 1: Mathematical defenses + animated Yuma emission chart */}
      <div
        style={{
          position: "absolute",
          inset: "112px 56px 52px 56px",
          display: "grid",
          gridTemplateColumns: "0.92fr 1.08fr",
          gap: 44,
          alignItems: "center",
          opacity: part1Opacity,
          pointerEvents: "none",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <h2
            style={{
              margin: 0,
              fontSize: 52,
              lineHeight: 1.06,
              fontWeight: 800,
              letterSpacing: "-0.035em",
              color: COLORS.ink,
            }}
          >
            Built for rational adversaries.
          </h2>
          <p style={{ margin: 0, fontSize: 21, color: COLORS.inkMuted, lineHeight: 1.48 }}>
            Incentive mechanism design is mathematically stress tested against real cheating
            archetypes across sixteen Yuma Consensus epochs.
          </p>

          <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 4 }}>
            {defenses.map((d, idx) => {
              const s = 18 + idx * 28;
              return (
                <div
                  key={d.title}
                  style={{
                    background: COLORS.surface,
                    border: `1.5px solid ${COLORS.border}`,
                    borderRadius: 18,
                    padding: "16px 20px",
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
                  <div style={{ fontSize: 18, fontWeight: 800, color: COLORS.ink }}>{d.title}</div>
                  <div style={{ fontSize: 15, color: COLORS.inkMuted, marginTop: 4, lineHeight: 1.45 }}>
                    {d.body}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right live animated Yuma Emission bars */}
        <div
          style={{
            background: COLORS.surface,
            border: `1.5px solid ${COLORS.border}`,
            borderRadius: 26,
            padding: 34,
            boxShadow: "0 24px 64px rgba(17,17,17,0.08)",
            display: "flex",
            flexDirection: "column",
            gap: 24,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div>
              <div style={{ fontSize: 24, fontWeight: 800, color: COLORS.ink }}>
                16 Epoch Yuma Emission Share
              </div>
              <div style={{ fontSize: 15, color: COLORS.inkMuted, marginTop: 2 }}>
                Executable xavo-audit harness (392 verified exploits)
              </div>
            </div>
            <span
              style={{
                background: COLORS.mintSoft,
                color: "#1b6b4d",
                fontFamily: FONTS.mono,
                fontWeight: 800,
                fontSize: 14,
                padding: "7px 14px",
                borderRadius: 999,
              }}
            >
              7 / 7 PASS
            </span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            {EMISSION_BARS.map((bar, idx) => {
              const barStart = 35 + idx * 18;
              const grownPct = interpolate(frame, [barStart, barStart + 38], [0, bar.pct], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
                easing: EASE_OUT,
              });
              return (
                <div key={bar.label} style={{ display: "flex", flexDirection: "column", gap: 7 }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "baseline",
                    }}
                  >
                    <span style={{ fontSize: 17, fontWeight: 700, color: COLORS.ink }}>
                      {bar.label}{" "}
                      <span style={{ fontSize: 13, fontWeight: 500, color: COLORS.inkMuted }}>
                        ({bar.note})
                      </span>
                    </span>
                    <span
                      style={{
                        fontFamily: FONTS.mono,
                        fontSize: 20,
                        fontWeight: 800,
                        color: bar.pct > 50 ? "#1b6b4d" : COLORS.ink,
                      }}
                    >
                      {grownPct.toFixed(1)}%
                    </span>
                  </div>
                  <div
                    style={{
                      height: 16,
                      borderRadius: 999,
                      background: COLORS.surfaceMuted,
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        height: "100%",
                        width: `${Math.max(bar.pct === 0 ? 0 : 1.5, grownPct)}%`,
                        borderRadius: 999,
                        background: bar.color,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: 14,
              marginTop: 6,
            }}
          >
            <div
              style={{
                background: COLORS.acid,
                borderRadius: 16,
                padding: "16px 20px",
              }}
            >
              <div style={{ fontSize: 13, fontWeight: 700, color: COLORS.acidInk }}>
                Sybil Profitability Ratio
              </div>
              <div
                style={{
                  fontFamily: FONTS.mono,
                  fontSize: 32,
                  fontWeight: 800,
                  color: COLORS.acidInk,
                }}
              >
                0.32x
              </div>
            </div>
            <div
              style={{
                background: COLORS.surfaceMuted,
                border: `1px solid ${COLORS.border}`,
                borderRadius: 16,
                padding: "16px 20px",
              }}
            >
              <div style={{ fontSize: 13, fontWeight: 700, color: COLORS.inkMuted }}>
                Validator Restart L1 Drift
              </div>
              <div
                style={{
                  fontFamily: FONTS.mono,
                  fontSize: 32,
                  fontWeight: 800,
                  color: COLORS.ink,
                }}
              >
                0.00e+00
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* PART 2: Real Incentive Audit Tab Screenshot */}
      <div
        style={{
          position: "absolute",
          inset: "108px 56px 48px 56px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 18,
          opacity: part2Opacity,
        }}
      >
        <BrowserFrame
          src={staticFile("screens/incentive_audit.png")}
          urlLabel="xavo.vercel.app/#/dashboard  (Adversarial Incentive Audit)"
          width={1420}
          height={790}
          zoomFrom={1.0}
          zoomTo={1.04}
          panYFrom={0}
          panYTo={-16}
          durationInFrames={durationInFrames - splitFrame}
        />
      </div>
    </SceneChrome>
  );
}
