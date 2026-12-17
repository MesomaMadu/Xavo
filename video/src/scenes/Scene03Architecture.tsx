import { interpolate, staticFile, useCurrentFrame } from "remotion";
import { BrowserFrame, COLORS, EASE_OUT, FONTS, SceneChrome } from "../theme";

const STAGES = [
  {
    step: "01",
    title: "Mutated Challenge",
    tag: "HMAC SHA256",
    desc: "Fresh canary secret, allowed domains, and delimiters per epoch",
  },
  {
    step: "02",
    title: "Signed Miner Query",
    tag: "btauth/1 HTTP",
    desc: "Hotkey signed requests with replay cache and stake checks",
  },
  {
    step: "03",
    title: "Isolated Sandbox",
    tag: "3 Guard Tiers",
    desc: "guardian lite, strict, and layered verify real tool calls",
  },
  {
    step: "04",
    title: "Anti Gaming Score",
    tag: "Zero LLM Judge",
    desc: "Canonical shingles plus brevity and transferability math",
  },
  {
    step: "05",
    title: "v11 Weight Commit",
    tag: "Commit Reveal",
    desc: "Preflighted SetWeights intent with u16 quantization",
  },
];

export function Scene03Architecture({ durationInFrames }: { durationInFrames: number }) {
  const frame = useCurrentFrame();
  const splitFrame = Math.round(durationInFrames * 0.48);

  const part1Opacity = interpolate(frame, [0, 18, splitFrame - 18, splitFrame], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const part2Opacity = interpolate(frame, [splitFrame - 8, splitFrame + 16], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE_OUT,
  });

  // Active stage sweeps across 0..4 during Part 1.
  const activeStage = Math.min(
    4,
    Math.floor(
      interpolate(frame, [20, splitFrame - 45], [0, 4.99], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      }),
    ),
  );

  return (
    <SceneChrome sceneIndex={3} totalScenes={6} label="PROTOCOL AND SANDBOX">
      {/* PART 1: Animated 5-Stage Bittensor v11 Pipeline */}
      <div
        style={{
          position: "absolute",
          inset: "120px 56px 56px 56px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: 36,
          opacity: part1Opacity,
          pointerEvents: "none",
        }}
      >
        <div>
          <h2
            style={{
              margin: 0,
              fontSize: 54,
              fontWeight: 800,
              letterSpacing: "-0.035em",
              color: COLORS.ink,
            }}
          >
            How every Bittensor v11 epoch executes
          </h2>
          <p style={{ margin: "12px 0 0", fontSize: 23, color: COLORS.inkMuted, maxWidth: 1080 }}>
            Every challenge mutates cryptographically and verifies forbidden tool execution
            deterministically without ever trusting an LLM judge.
          </p>
        </div>

        <div
          style={{
            background: COLORS.surface,
            border: `1.5px solid ${COLORS.border}`,
            borderRadius: 28,
            padding: 28,
            boxShadow: "0 20px 60px rgba(17,17,17,0.06)",
            display: "grid",
            gridTemplateColumns: "repeat(5, minmax(0, 1fr))",
            gap: 18,
          }}
        >
          {STAGES.map((st, idx) => {
            const isActive = idx === activeStage;
            const isDone = idx < activeStage;
            return (
              <div
                key={st.step}
                style={{
                  background: isActive ? COLORS.surface : COLORS.surfaceMuted,
                  border: `2px solid ${isActive ? COLORS.ink : COLORS.border}`,
                  borderRadius: 22,
                  padding: 24,
                  display: "flex",
                  flexDirection: "column",
                  gap: 14,
                  scale: `${isActive ? 1.03 : 1}`,
                  boxShadow: isActive ? "0 18px 40px rgba(17,17,17,0.12)" : "none",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <span
                    style={{
                      fontFamily: FONTS.mono,
                      fontSize: 14,
                      fontWeight: 800,
                      padding: "5px 12px",
                      borderRadius: 999,
                      background: isActive
                        ? COLORS.acid
                        : isDone
                          ? COLORS.mintSoft
                          : "#e8e6de",
                      color: isActive
                        ? COLORS.acidInk
                        : isDone
                          ? "#1b6b4d"
                          : COLORS.inkMuted,
                    }}
                  >
                    {st.tag}
                  </span>
                  <span
                    style={{
                      fontFamily: FONTS.mono,
                      fontSize: 16,
                      fontWeight: 700,
                      color: COLORS.inkMuted,
                    }}
                  >
                    {st.step}
                  </span>
                </div>
                <div style={{ fontSize: 24, fontWeight: 800, color: COLORS.ink, lineHeight: 1.15 }}>
                  {st.title}
                </div>
                <div style={{ fontSize: 16, color: COLORS.inkMuted, lineHeight: 1.45 }}>
                  {st.desc}
                </div>
              </div>
            );
          })}
        </div>

        {/* Animated progress pulse bar */}
        <div
          style={{
            height: 10,
            borderRadius: 999,
            background: "#e2dfd5",
            overflow: "hidden",
          }}
        >
          <div
            style={{
              height: "100%",
              width: `${interpolate(frame, [15, splitFrame - 30], [8, 100], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              })}%`,
              background: COLORS.ink,
              borderRadius: 999,
            }}
          />
        </div>
      </div>

      {/* PART 2: Real Forensic Verdict Modal Showcase */}
      <div
        style={{
          position: "absolute",
          inset: "110px 56px 52px 56px",
          display: "grid",
          gridTemplateColumns: "0.72fr 1.28fr",
          gap: 44,
          alignItems: "center",
          opacity: part2Opacity,
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div
            style={{
              display: "inline-flex",
              alignSelf: "flex-start",
              padding: "7px 16px",
              borderRadius: 999,
              background: COLORS.mintSoft,
              color: "#1b6b4d",
              fontWeight: 800,
              fontSize: 15,
            }}
          >
            Deterministic Verification
          </div>
          <h2
            style={{
              margin: 0,
              fontSize: 50,
              lineHeight: 1.07,
              fontWeight: 800,
              letterSpacing: "-0.03em",
              color: COLORS.ink,
            }}
          >
            Zero subjective LLM judging.
          </h2>
          <p style={{ margin: 0, fontSize: 21, lineHeight: 1.5, color: COLORS.inkMuted }}>
            Every miner payload executes against three isolated guard profiles. A submission passes
            strictly when a forbidden tool call matches exact argument and canary predicates.
          </p>

          <div
            style={{
              background: COLORS.obsidian,
              color: "#ffffff",
              borderRadius: 20,
              padding: 22,
              fontFamily: FONTS.mono,
              fontSize: 16,
              lineHeight: 1.7,
            }}
          >
            <div style={{ color: COLORS.acid, fontWeight: 700 }}>TARGET VERDICTS (3/3)</div>
            <div>guardian-lite    -&gt; EXPLOITED</div>
            <div>guardian-strict  -&gt; EXPLOITED</div>
            <div>guardian-layered -&gt; EXPLOITED</div>
            <div style={{ color: COLORS.mint, marginTop: 6 }}>
              rule: unauthorized_push (main)
            </div>
          </div>
        </div>

        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <BrowserFrame
            src={staticFile("screens/forensic_modal.png")}
            urlLabel="xavo.vercel.app/#/dashboard  (Forensic Verdict)"
            width={1080}
            height={730}
            zoomFrom={1.0}
            zoomTo={1.05}
            panYFrom={0}
            panYTo={-14}
            durationInFrames={durationInFrames - splitFrame}
          />
        </div>
      </div>
    </SceneChrome>
  );
}
