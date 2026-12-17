import { Audio } from "@remotion/media";
import { AbsoluteFill, Series, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

import { Scene01Problem } from "./scenes/Scene01Problem";
import { Scene02Intro } from "./scenes/Scene02Intro";
import { Scene03Architecture } from "./scenes/Scene03Architecture";
import { Scene04Incentives } from "./scenes/Scene04Incentives";
import { Scene05Dashboard } from "./scenes/Scene05Dashboard";
import { Scene06Closing } from "./scenes/Scene06Closing";
import { COLORS } from "./theme";
import manifest from "./voiceoverManifest.json";

export const TOTAL_DURATION_FRAMES = manifest.reduce(
  (sum, item) => sum + item.durationInFrames,
  0,
);

function ProgressRail() {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const pct = interpolate(frame, [0, durationInFrames], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: 0,
        height: 5,
        background: "rgba(17,17,17,0.16)",
        zIndex: 50,
      }}
    >
      <div
        style={{
          height: "100%",
          width: `${pct}%`,
          background: COLORS.acid,
        }}
      />
    </div>
  );
}

export function XavoPitchComposition() {
  return (
    <AbsoluteFill style={{ background: COLORS.obsidian }}>
      <Series>
        {manifest.map((scene) => (
          <Series.Sequence key={scene.id} durationInFrames={scene.durationInFrames}>
            <AbsoluteFill>
              {scene.id === "scene_01_problem" && <Scene01Problem />}
              {scene.id === "scene_02_xavo_intro" && (
                <Scene02Intro durationInFrames={scene.durationInFrames} />
              )}
              {scene.id === "scene_03_architecture" && (
                <Scene03Architecture durationInFrames={scene.durationInFrames} />
              )}
              {scene.id === "scene_04_incentives" && (
                <Scene04Incentives durationInFrames={scene.durationInFrames} />
              )}
              {scene.id === "scene_05_dashboard" && (
                <Scene05Dashboard durationInFrames={scene.durationInFrames} />
              )}
              {scene.id === "scene_06_closing" && <Scene06Closing />}
              <Audio src={staticFile(scene.audioFile)} />
            </AbsoluteFill>
          </Series.Sequence>
        ))}
      </Series>
      <ProgressRail />
    </AbsoluteFill>
  );
}
