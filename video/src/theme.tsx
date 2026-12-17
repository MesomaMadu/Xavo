import type { ReactNode } from "react";
import { loadFont as loadJetBrainsMono } from "@remotion/google-fonts/JetBrainsMono";
import { loadFont as loadPlusJakarta } from "@remotion/google-fonts/PlusJakartaSans";
import { Easing, Img, interpolate, useCurrentFrame } from "remotion";

const jakarta = loadPlusJakarta("normal", {
  weights: ["400", "500", "600", "700", "800"],
  subsets: ["latin"],
});

const jetbrains = loadJetBrainsMono("normal", {
  weights: ["400", "500", "600", "700"],
  subsets: ["latin"],
});

export const FONTS = {
  sans: jakarta.fontFamily,
  mono: jetbrains.fontFamily,
};

export const COLORS = {
  obsidian: "#0d0e10",
  obsidianCard: "#16181c",
  obsidianBorder: "rgba(255,255,255,0.11)",
  alabaster: "#f2f1ec",
  surface: "#ffffff",
  surfaceMuted: "#f7f6f2",
  border: "#e3e0d6",
  ink: "#111111",
  inkMuted: "#6c6a63",
  acid: "#eff853",
  acidInk: "#12130e",
  mint: "#12b886",
  mintSoft: "#dcf5ec",
  terra: "#e05638",
  terraSoft: "#fbe3dc",
  cobalt: "#2f7cf6",
  cobaltSoft: "#e6f0fe",
};

export const EASE_OUT = Easing.bezier(0.22, 1, 0.36, 1);

export function XavoEmblem({ size = 56 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ display: "block", flexShrink: 0 }}
    >
      <rect x="2" y="2" width="60" height="60" rx="16" fill="#111111" />
      <rect
        x="3"
        y="3"
        width="58"
        height="58"
        rx="15"
        stroke="#FFFFFF"
        strokeOpacity="0.18"
        strokeWidth="1.5"
      />
      <path d="M44.5 16H36.8L19.5 48H27.2L44.5 16Z" fill="#FFFFFF" />
      <path d="M19.5 16H27.6L44.5 48H36.4L19.5 16Z" fill="#EFF853" />
      <path d="M32 27.2L36.2 32L32 36.8L27.8 32L32 27.2Z" fill="#111111" />
      <circle cx="32" cy="32" r="2.2" fill="#EFF853" />
    </svg>
  );
}

export function BrowserFrame({
  src,
  urlLabel,
  width,
  height,
  zoomFrom = 1.0,
  zoomTo = 1.045,
  panYFrom = 0,
  panYTo = -14,
  durationInFrames,
}: {
  src: string;
  urlLabel: string;
  width: number;
  height: number;
  zoomFrom?: number;
  zoomTo?: number;
  panYFrom?: number;
  panYTo?: number;
  durationInFrames: number;
}) {
  const frame = useCurrentFrame();
  const scaleVal = interpolate(frame, [0, durationInFrames], [zoomFrom, zoomTo], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE_OUT,
  });
  const translateY = interpolate(frame, [0, durationInFrames], [panYFrom, panYTo], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE_OUT,
  });

  return (
    <div
      style={{
        width,
        height,
        borderRadius: 22,
        background: COLORS.surface,
        border: `1.5px solid ${COLORS.border}`,
        boxShadow: "0 32px 80px rgba(17,17,17,0.16), 0 4px 16px rgba(17,17,17,0.06)",
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div
        style={{
          height: 40,
          background: COLORS.surfaceMuted,
          borderBottom: `1px solid ${COLORS.border}`,
          padding: "0 16px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexShrink: 0,
        }}
      >
        <div style={{ display: "flex", gap: 7 }}>
          <span style={{ width: 10, height: 10, borderRadius: 999, background: "#e5e2d8" }} />
          <span style={{ width: 10, height: 10, borderRadius: 999, background: "#e5e2d8" }} />
          <span style={{ width: 10, height: 10, borderRadius: 999, background: "#e5e2d8" }} />
        </div>
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 13,
            color: COLORS.inkMuted,
            background: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: 999,
            padding: "3px 16px",
          }}
        >
          {urlLabel}
        </div>
        <div style={{ width: 44 }} />
      </div>
      <div style={{ flex: 1, overflow: "hidden", position: "relative", background: COLORS.alabaster }}>
        <Img
          src={src}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: "top center",
            scale: `${scaleVal}`,
            translate: `0px ${translateY}px`,
          }}
        />
      </div>
    </div>
  );
}

export function SceneChrome({
  sceneIndex,
  totalScenes,
  label,
  dark = false,
  children,
}: {
  sceneIndex: number;
  totalScenes: number;
  label: string;
  dark?: boolean;
  children: ReactNode;
}) {
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        fontFamily: FONTS.sans,
        background: dark ? COLORS.obsidian : COLORS.alabaster,
        color: dark ? "#ffffff" : COLORS.ink,
        overflow: "hidden",
      }}
    >
      {/* Subtle architectural dot pattern */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: dark
            ? "radial-gradient(rgba(255,255,255,0.06) 1px, transparent 1px)"
            : "radial-gradient(rgba(17,17,17,0.055) 1px, transparent 1px)",
          backgroundSize: "34px 34px",
          pointerEvents: "none",
        }}
      />

      {/* Top scene tag */}
      <div
        style={{
          position: "absolute",
          top: 34,
          left: 56,
          right: 56,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          zIndex: 10,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <XavoEmblem size={34} />
          <span
            style={{
              fontWeight: 800,
              fontSize: 21,
              letterSpacing: "-0.03em",
            }}
          >
            Xavo
          </span>
          <span
            style={{
              marginLeft: 8,
              fontFamily: FONTS.mono,
              fontSize: 13,
              fontWeight: 600,
              padding: "5px 12px",
              borderRadius: 999,
              background: dark ? "rgba(255,255,255,0.08)" : COLORS.surface,
              border: `1px solid ${dark ? COLORS.obsidianBorder : COLORS.border}`,
              color: dark ? "#d4d4d8" : COLORS.inkMuted,
            }}
          >
            0{sceneIndex} / 0{totalScenes}  {label}
          </span>
        </div>

        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 13,
            fontWeight: 600,
            padding: "6px 14px",
            borderRadius: 999,
            background: dark ? "rgba(239,248,83,0.14)" : COLORS.acid,
            color: dark ? COLORS.acid : COLORS.acidInk,
            border: dark ? "1px solid rgba(239,248,83,0.35)" : "1px solid rgba(17,17,17,0.1)",
          }}
        >
          Bittensor v11 Subnet
        </div>
      </div>

      {children}
    </div>
  );
}
