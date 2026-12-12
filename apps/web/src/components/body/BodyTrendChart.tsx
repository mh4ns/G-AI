"use client";

import React from "react";
import type { ApiBodyMeasurement } from "@/lib/api-client";

interface BodyTrendChartProps {
  measurements: ApiBodyMeasurement[];
}

export function BodyTrendChart({ measurements }: BodyTrendChartProps) {
  // Display oldest -> newest left-to-right
  const points = [...measurements].reverse().slice(-14);
  if (points.length < 2) {
    return (
      <p className="rounded-xl border border-dashed border-line p-4 text-xs text-ink-muted">
        Cần ít nhất 2 lần ghi nhận để vẽ biểu đồ xu hướng cân nặng & % mỡ.
      </p>
    );
  }

  const width = 560;
  const height = 160;
  const padX = 28;
  const padY = 20;
  const weights = points.map((p) => p.weight_kg);
  const minW = Math.min(...weights) - 1;
  const maxW = Math.max(...weights) + 1;
  const spanW = Math.max(maxW - minW, 1);

  const coords = points.map((p, idx) => {
    const x = padX + (idx / (points.length - 1)) * (width - padX * 2);
    const y = height - padY - ((p.weight_kg - minW) / spanW) * (height - padY * 2);
    return { x, y, label: p.local_date, weight: p.weight_kg, bf: p.body_fat_pct };
  });

  const polyline = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-xs text-ink-muted">
        <span>Xu hướng cân nặng ({points.length} lần gần nhất)</span>
        <span className="tabular-nums">
          {Math.min(...weights).toFixed(1)} – {Math.max(...weights).toFixed(1)} kg
        </span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Biểu đồ xu hướng cân nặng từ ${points[0].weight_kg} kg đến ${points[points.length - 1].weight_kg} kg`}
        className="h-40 w-full overflow-visible rounded-xl border border-line bg-page p-2"
      >
        <polyline
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="text-accent"
          points={polyline}
        />
        {coords.map((c, idx) => (
          <g key={`${c.label}-${idx}`}>
            <circle cx={c.x} cy={c.y} r="4" className="fill-accent" />
            {(idx === 0 || idx === coords.length - 1) && (
              <text
                x={c.x}
                y={c.y - 9}
                textAnchor={idx === 0 ? "start" : "end"}
                className="fill-current text-[11px] font-medium text-ink"
              >
                {c.weight.toFixed(1)}kg
              </text>
            )}
          </g>
        ))}
      </svg>
    </div>
  );
}
