import { interpolate, staticFile, useCurrentFrame } from "remotion";
import { BrowserFrame, COLORS, EASE_OUT, FONTS, SceneChrome } from "../theme";

export function Scene02Intro({ durationInFrames }: { durationInFrames: number }) {
  const frame = useCurrentFrame();

  const fade = interpolate(frame, [0, 22], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE_OUT,
  });

  const pillars = [
    {
      title: "Built natively on Bittensor v11",
      desc: "Subtensor async intents, typed metagraphs, and btauth/1 signed HTTP.",
    },
    {
      title: "Always fresh threat discovery",
      desc: "Open market of independent testers replacing static benchmarks.",
    },
    {
      title: "Verified in safe sandboxes",
      desc: "Zero real systems touched and zero subjective LLM grading.",
    },
  ];

  return (
    <SceneChrome sceneIndex={2} totalScenes={6} label="INTRODUCING XAVO">
      <div
        style={{
          position: "absolute",
          inset: "110px 56px 52px 56px",
          display: "grid",
          gridTemplateColumns: "0.78fr 1.22fr",
          gap: 44,
          alignItems: "center",
          opacity: fade,
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div
            style={{
              display: "inline-flex",
              alignSelf: "flex-start",
              padding: "7px 16px",
              borderRadius: 999,
              background: COLORS.acid,
              color: COLORS.acidInk,
              fontWeight: 800,
              fontSize: 15,
            }}
          >
            Track 1 Subnet Commodity
          </div>

          <h1
            style={{
              margin: 0,
              fontSize: 60,
              lineHeight: 1.05,
              fontWeight: 800,
              letterSpacing: "-0.035em",
              color: COLORS.ink,
              translate: `0px ${interpolate(frame, [0, 26], [24, 0], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
                easing: EASE_OUT,
              })}px`,
            }}
          >
            Meet Xavo.
          </h1>

          <p style={{ margin: 0, fontSize: 22, lineHeight: 1.48, color: COLORS.inkMuted }}>
            An open Bittensor marketplace where security testers race to expose AI agent flaws
            before attackers do.
          </p>

          <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 6 }}>
            {pillars.map((item, idx) => {
              const start = 30 + idx * 24;
              return (
                <div
                  key={item.title}
                  style={{
                    background: COLORS.surface,
                    border: `1.5px solid ${COLORS.border}`,
                    borderRadius: 18,
                    padding: "16px 20px",
                    opacity: interpolate(frame, [start, start + 20], [0, 1], {
                      extrapolateLeft: "clamp",
                      extrapolateRight: "clamp",
                    }),
                    translate: `0px ${interpolate(frame, [start, start + 20], [18, 0], {
                      extrapolateLeft: "clamp",
                      extrapolateRight: "clamp",
                      easing: EASE_OUT,
                    })}px`,
                  }}
                >
                  <div style={{ fontSize: 18, fontWeight: 800, color: COLORS.ink }}>
                    {item.title}
                  </div>
                  <div style={{ fontSize: 15, color: COLORS.inkMuted, marginTop: 4 }}>
                    {item.desc}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div
          style={{
            position: "relative",
            display: "flex",
            justifyContent: "flex-end",
            translate: `0px ${interpolate(frame, [6, 36], [30, 0], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
              easing: EASE_OUT,
            })}px`,
          }}
        >
          <BrowserFrame
            src={staticFile("screens/landing_hero.png")}
            urlLabel="xavo.vercel.app"
            width={1060}
            height={720}
            zoomFrom={1.01}
            zoomTo={1.06}
            panYFrom={0}
            panYTo={-18}
            durationInFrames={durationInFrames}
          />

          {/* Floating acid-yellow highlight callout */}
          <div
            style={{
              position: "absolute",
              bottom: -18,
              left: 28,
              background: COLORS.ink,
              color: "#ffffff",
              borderRadius: 18,
              padding: "14px 22px",
              display: "flex",
              alignItems: "center",
              gap: 18,
              boxShadow: "0 20px 50px rgba(17,17,17,0.28)",
              opacity: interpolate(frame, [70, 94], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              }),
            }}
          >
            <span
              style={{
                background: COLORS.acid,
                color: COLORS.acidInk,
                fontFamily: FONTS.mono,
                fontWeight: 800,
                fontSize: 16,
                padding: "6px 12px",
                borderRadius: 10,
              }}
            >
              30 FLAWS VERIFIED
            </span>
            <span style={{ fontSize: 16, fontWeight: 600 }}>
              Real validator epochs, deterministic tool checks
            </span>
          </div>
        </div>
      </div>
    </SceneChrome>
  );
}
