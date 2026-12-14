import { useBackendInfo } from "../api/client.js";
import { ago } from "../lib/format.js";

export function Stripes({ className = "" }) {
  return (
    <svg className={`stripes ${className}`} viewBox="0 0 580 150" preserveAspectRatio="none" aria-hidden="true">
      <polygon points="0,0 62,0 30,150 0,150" />
      <polygon points="86,0 126,0 94,150 54,150" />
      <polygon points="176,0 318,0 286,150 144,150" />
      <polygon points="352,0 388,0 356,150 320,150" />
      <polygon points="426,0 580,0 580,150 394,150" />
    </svg>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </div>
      {actions && <div className="page-header__actions">{actions}</div>}
    </header>
  );
}

export function SimBadge({ label = "SIMULATED" }) {
  const info = useBackendInfo();
  if (!info?.demo) return null;
  return (
    <span className="badge badge--sim" title="Demo data. Not real stock.">
      {label}
    </span>
  );
}

const FRESH = {
  verified: ["Verified", "good"],
  recent: ["Recent", "warn"],
  stale: ["Stale", "muted"],
  unknown: ["Unknown", "muted"],
};

export function FreshnessBadge({ freshness, hours }) {
  const [label, tone] = FRESH[freshness] || FRESH.unknown;
  return (
    <span className={`badge badge--${tone}`} title={hours != null ? `Verified ${ago(hours)}` : undefined}>
      <span className={`dot dot--${tone} ${freshness === "stale" || freshness === "unknown" ? "dot--hollow" : ""}`} />
      {label}
      {hours != null && hours !== Infinity && <span className="badge__sub"> · {ago(hours)}</span>}
    </span>
  );
}

const STATUS = {
  ok: ["In stock", "good"],
  low: ["Below reserve", "warn"],
  stockout: ["Stockout", "bad"],
  none: ["No antivenom", "muted"],
};

export function StatusBadge({ status }) {
  const [label, tone] = STATUS[status] || STATUS.none;
  return <span className={`badge badge--${tone}`}>{label}</span>;
}

const SEVERITY = { urgent: "bad", high: "warn", medium: "info" };
export function SeverityBadge({ severity }) {
  return <span className={`badge badge--${SEVERITY[severity] || "muted"}`}>{severity}</span>;
}

export function StatCard({ label, value, hint, tone }) {
  return (
    <div className={`stat ${tone ? `stat--${tone}` : ""}`}>
      <span className="stat__label">{label}</span>
      <span className="stat__value">{value}</span>
      {hint && <span className="stat__hint">{hint}</span>}
    </div>
  );
}

export function Card({ title, actions, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="card__head">
          {title && <h2>{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Loading() {
  return <p className="muted pad">Loading…</p>;
}

export function ErrorBox({ error }) {
  return (
    <p className="error-box" role="alert">
      {error?.message || "Something went wrong."}
    </p>
  );
}

export function Empty({ children }) {
  return <p className="empty">{children}</p>;
}

export function FirstAid() {
  return (
    <div className="first-aid">
      <div>
        <h3>Do</h3>
        <ul>
          <li>Keep the person still and calm</li>
          <li>Immobilise the bitten limb</li>
          <li>Remove rings, watches and tight items</li>
          <li>Go to the hospital fast — call ahead</li>
        </ul>
      </div>
      <div>
        <h3>Don't</h3>
        <ul>
          <li>No tourniquet</li>
          <li>No cutting or sucking the wound</li>
          <li>No ice or herbal remedies</li>
          <li>Don't wait for a traditional healer</li>
        </ul>
      </div>
    </div>
  );
}
