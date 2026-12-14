import { monthLabel } from "../lib/format.js";

// Monthly actuals (line) + forecast P10–P90 band and P50 line. Plain SVG, no chart library.
export default function BandChart({ series, height = 260, scale = 1, unit = "bites" }) {
  const W = 720;
  const H = height;
  const pad = { l: 44, r: 12, t: 12, b: 28 };
  const n = series.length;
  const vals = series.flatMap((r) => [r.actual, r.p90].filter((v) => v != null)).map((v) => v * scale);
  const max = Math.max(...vals, 1) * 1.1;
  const x = (i) => pad.l + (i * (W - pad.l - pad.r)) / Math.max(1, n - 1);
  const y = (v) => H - pad.b - (v * scale * (H - pad.t - pad.b)) / max;

  const actual = series.map((r, i) => (r.actual != null ? [x(i), y(r.actual)] : null)).filter(Boolean);
  const fIdx = series.map((r, i) => (r.p50 != null ? i : null)).filter((i) => i != null);
  const band =
    fIdx.map((i) => `${x(i)},${y(series[i].p90)}`).join(" ") +
    " " +
    [...fIdx].reverse().map((i) => `${x(i)},${y(series[i].p10)}`).join(" ");
  const p50 = fIdx.map((i) => `${x(i)},${y(series[i].p50)}`).join(" ");
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => (t * max) / scale);
  const firstF = fIdx[0];

  return (
    <figure className="band-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Monthly ${unit}: actuals and forecast band`}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} className="grid" />
            <text x={pad.l - 6} y={y(v) + 4} textAnchor="end" className="axis">
              {Math.round(v * scale)}
            </text>
          </g>
        ))}
        {series.map((r, i) =>
          i % 3 === 0 ? (
            <text key={r.date} x={x(i)} y={H - 8} textAnchor="middle" className="axis">
              {monthLabel(r.date)}
            </text>
          ) : null
        )}
        {firstF != null && (
          <line x1={x(firstF)} x2={x(firstF)} y1={pad.t} y2={H - pad.b} className="divider" />
        )}
        {fIdx.length > 0 && <polygon points={band} className="band" />}
        <polyline points={actual.map((p) => p.join(",")).join(" ")} className="line line--actual" />
        {fIdx.length > 0 && <polyline points={p50} className="line line--forecast" />}
      </svg>
      <figcaption className="legend">
        <span><i className="sw sw--actual" /> Reported</span>
        <span><i className="sw sw--forecast" /> Forecast P50</span>
        <span><i className="sw sw--band" /> P10–P90 range</span>
      </figcaption>
    </figure>
  );
}
