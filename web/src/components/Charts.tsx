import { useState } from "react";

export interface BarDatum {
  label: string;
  primary: number;
  secondary: number;
  primaryLabel: string;
  secondaryLabel: string;
}

interface GroupedBarChartProps {
  data: BarDatum[];
  primaryName: string;
  secondaryName: string;
  primaryColor?: string;
  secondaryColor?: string;
  valueFormatter?: (value: number) => string;
}

export function GroupedBarChart({
  data,
  primaryName,
  secondaryName,
  primaryColor = "#2f7cf6",
  secondaryColor = "#12b886",
  valueFormatter = (v) => String(v),
}: GroupedBarChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (data.length === 0) {
    return (
      <div className="empty-state">
        <div className="cell-primary">No epoch data yet</div>
        <div className="cell-secondary">Run validator epochs or trigger an audit to populate charts.</div>
      </div>
    );
  }

  const maxVal = Math.max(
    1,
    ...data.flatMap((d) => [d.primary, d.secondary]),
  );
  const chartHeight = 204;
  const chartWidth = Math.max(460, data.length * 64);
  const padLeft = 54;
  const padRight = 16;
  const padTop = 16;
  const padBottom = 30;
  const plotW = chartWidth - padLeft - padRight;
  const plotH = chartHeight - padTop - padBottom;
  const groupW = plotW / data.length;
  const barW = Math.min(18, Math.max(8, groupW * 0.28));

  const ticks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div className="chart-wrap">
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 16,
          fontSize: 12,
          color: "var(--ink-muted)",
          marginBottom: 8,
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: 3,
              background: primaryColor,
              display: "inline-block",
            }}
          />
          {primaryName}
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: 3,
              background: secondaryColor,
              display: "inline-block",
            }}
          />
          {secondaryName}
        </span>
      </div>

      <svg
        viewBox={`0 0 ${chartWidth} ${chartHeight}`}
        style={{ width: "100%", height: "auto", display: "block" }}
        role="img"
        aria-label={`${primaryName} and ${secondaryName} bar chart`}
      >
        {ticks.map((t) => {
          const y = padTop + plotH * (1 - t);
          return (
            <g key={t}>
              <line
                x1={padLeft}
                x2={chartWidth - padRight}
                y1={y}
                y2={y}
                stroke="#eceae2"
                strokeDasharray={t === 0 ? undefined : "3 3"}
              />
              <text
                x={padLeft - 10}
                y={y + 4}
                textAnchor="end"
                fill="#76746d"
                fontSize="10"
              >
                {valueFormatter(Math.round(maxVal * t))}
              </text>
            </g>
          );
        })}

        {data.map((d, idx) => {
          const cx = padLeft + groupW * idx + groupW / 2;
          const h1 = Math.max(2, (d.primary / maxVal) * plotH);
          const h2 = Math.max(2, (d.secondary / maxVal) * plotH);
          const isHovered = hoveredIdx === idx;
          return (
            <g
              key={d.label}
              onMouseEnter={() => setHoveredIdx(idx)}
              onMouseLeave={() => setHoveredIdx(null)}
              style={{ cursor: "pointer" }}
            >
              {isHovered && (
                <rect
                  x={padLeft + groupW * idx + 4}
                  y={padTop}
                  width={Math.max(10, groupW - 8)}
                  height={plotH}
                  rx={8}
                  fill="#f4f3ee"
                />
              )}
              <rect
                x={cx - barW - 2}
                y={padTop + plotH - h1}
                width={barW}
                height={h1}
                rx={4}
                fill={primaryColor}
                opacity={hoveredIdx === null || isHovered ? 1 : 0.55}
              />
              <rect
                x={cx + 2}
                y={padTop + plotH - h2}
                width={barW}
                height={h2}
                rx={4}
                fill={secondaryColor}
                opacity={hoveredIdx === null || isHovered ? 1 : 0.55}
              />
              <text
                x={cx}
                y={chartHeight - 10}
                textAnchor="middle"
                fill={isHovered ? "#111111" : "#76746d"}
                fontWeight={isHovered ? 700 : 500}
                fontSize="11"
              >
                {d.label}
              </text>
            </g>
          );
        })}
      </svg>

      {hoveredIdx !== null && data[hoveredIdx] && (
        <div
          className="chart-tooltip tabular"
          style={{
            top: 28,
            right: 12,
          }}
        >
          <div style={{ fontWeight: 700, marginBottom: 4 }}>{data[hoveredIdx].label}</div>
          <div>
            {data[hoveredIdx].primaryLabel}:{" "}
            <strong>{valueFormatter(data[hoveredIdx].primary)}</strong>
          </div>
          <div>
            {data[hoveredIdx].secondaryLabel}:{" "}
            <strong>{valueFormatter(data[hoveredIdx].secondary)}</strong>
          </div>
        </div>
      )}
    </div>
  );
}

export interface DonutSlice {
  label: string;
  value: number;
  color: string;
}

interface InteractiveDonutChartProps {
  slices: DonutSlice[];
  centerCaption: string;
}

export function InteractiveDonutChart({
  slices,
  centerCaption,
}: InteractiveDonutChartProps) {
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const nonZero = [...slices]
    .filter((s) => s.value > 0)
    .sort((a, b) => b.value - a.value);
  const total = nonZero.reduce((sum, s) => sum + s.value, 0);

  if (total <= 0) {
    return (
      <div className="empty-state">
        <div className="cell-primary">No distribution data yet</div>
        <div className="cell-secondary">Distribution appears once verified records exist.</div>
      </div>
    );
  }

  const radius = 64;
  const strokeWidth = 24;
  const circumference = 2 * Math.PI * radius;
  let cumulative = 0;

  const focused = activeIdx !== null ? nonZero[activeIdx] : nonZero[0];
  const focusedPct = Math.round((focused.value / total) * 100);

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16 }}>
      <div style={{ position: "relative", width: 176, height: 176 }}>
        <svg viewBox="0 0 176 176" style={{ width: 176, height: 176, transform: "rotate(-90deg)" }}>
          {nonZero.map((slice, idx) => {
            const fraction = slice.value / total;
            const dash = fraction * circumference;
            const offset = -cumulative * circumference;
            cumulative += fraction;
            const isSelected = activeIdx === idx;
            return (
              <circle
                key={slice.label}
                cx="88"
                cy="88"
                r={radius}
                fill="none"
                stroke={slice.color}
                strokeWidth={isSelected ? strokeWidth + 5 : strokeWidth}
                strokeDasharray={`${Math.max(1, dash - 1.5)} ${circumference}`}
                strokeDashoffset={offset}
                style={{ cursor: "pointer", transition: "stroke-width 0.15s ease" }}
                onMouseEnter={() => setActiveIdx(idx)}
                onMouseLeave={() => setActiveIdx(null)}
              />
            );
          })}
        </svg>
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            pointerEvents: "none",
            textAlign: "center",
          }}
        >
          <div className="tabular" style={{ fontSize: 24, fontWeight: 800, lineHeight: 1.1 }}>
            {focusedPct}%
          </div>
          <div style={{ fontSize: 11, color: "var(--ink-muted)", maxWidth: 96 }}>
            {activeIdx !== null ? focused.label : centerCaption}
          </div>
        </div>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
          gap: "8px 14px",
          width: "100%",
          fontSize: 12,
        }}
      >
        {nonZero.map((slice, idx) => {
          const pct = Math.round((slice.value / total) * 100);
          return (
            <button
              key={slice.label}
              type="button"
              onMouseEnter={() => setActiveIdx(idx)}
              onMouseLeave={() => setActiveIdx(null)}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 6,
                background: activeIdx === idx ? "var(--surface-muted)" : "transparent",
                border: 0,
                borderRadius: 8,
                padding: "4px 6px",
                textAlign: "left",
              }}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6, minWidth: 0 }}>
                <span
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: "50%",
                    background: slice.color,
                    flexShrink: 0,
                  }}
                />
                <span
                  style={{
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                    color: "var(--ink-secondary)",
                  }}
                >
                  {slice.label}
                </span>
              </span>
              <strong className="tabular">{pct}%</strong>
            </button>
          );
        })}
      </div>
    </div>
  );
}

interface MiniSparklineProps {
  values: number[];
  strokeColor?: string;
}

export function MiniSparkline({ values, strokeColor = "#2f7cf6" }: MiniSparklineProps) {
  const safe = values.length >= 2 ? values : [0, values[0] ?? 0, values[0] ?? 0];
  const min = Math.min(...safe);
  const max = Math.max(...safe, min + 1);
  const width = 92;
  const height = 34;

  const points = safe
    .map((v, idx) => {
      const x = (idx / (safe.length - 1)) * width;
      const y = height - 4 - ((v - min) / (max - min)) * (height - 8);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <polyline
        fill="none"
        stroke={strokeColor}
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points}
      />
    </svg>
  );
}
