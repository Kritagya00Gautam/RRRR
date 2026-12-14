export function ago(hours) {
  if (hours === Infinity || hours == null) return "never";
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min ago`;
  if (hours < 48) return `${Math.round(hours)} h ago`;
  return `${Math.round(hours / 24)} days ago`;
}

export function hoursSince(ts) {
  return ts ? (Date.now() - ts) / 3600e3 : Infinity;
}

export const mins = (m) => (m < 60 ? `${Math.round(m)} min` : `${Math.floor(m / 60)} h ${Math.round(m % 60)} min`);

export const date = (ts) =>
  ts === Infinity || ts == null ? "unknown" : new Date(ts).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export const time = (ts) => new Date(ts).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });

export const monthLabel = (ym) => {
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString(undefined, { month: "short", year: "2-digit" });
};

export const pct = (x, digits = 0) => (x == null || Number.isNaN(x) ? "—" : `${(x * 100).toFixed(digits)}%`);

export const num = (x, digits = 0) =>
  x == null || Number.isNaN(x) ? "—" : Number(x).toLocaleString(undefined, { maximumFractionDigits: digits });
