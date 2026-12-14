import { useNavigate, Link, Navigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext.jsx";
import { can } from "../lib/roles.js";
import { api } from "../api/client.js";
import { FacilityMap } from "../components/FacilityMap.jsx";
import { Card, ErrorBox, Loading, PageHeader, SeverityBadge, SimBadge, StatCard } from "../components/ui.jsx";
import { pct, time } from "../lib/format.js";
import { useData } from "../lib/useData.js";

async function load() {
  const [facilities, alerts, risks, transfers, sms] = await Promise.all([
    api.listFacilities(), api.alerts(), api.expiryRisks(), api.transfers(), api.smsLog(),
  ]);
  return { facilities, alerts, risks, transfers, sms };
}

export default function DashboardPage() {
  const { user } = useAuth();
  // Researchers can't read live stock: send them to the page they can use instead of an error.
  if (!can(user?.role, "read_dashboard")) return <Navigate to="/app/forecast" replace />;
  return <Dashboard />;
}

function Dashboard() {
  const navigate = useNavigate();
  const { data, error, loading } = useData(load);
  if (error) return <ErrorBox error={error} />;
  if (loading && !data) return <Loading />;

  const { facilities, alerts, risks, transfers, sms } = data;
  const stocking = facilities.filter((f) => f.type !== "health_post");
  const total = stocking.reduce((s, f) => s + f.usable, 0);
  const verified = stocking.filter((f) => f.freshness === "verified" || f.freshness === "recent").length;
  const stockouts = stocking.filter((f) => f.status === "stockout").length;
  const expiring = risks.filter((r) => r.status !== "expired").reduce((s, r) => s + r.batch.usable, 0);
  const verifiedShare = stocking.length ? verified / stocking.length : 0;
  const open = transfers.filter((t) => ["proposed", "approved", "dispatched"].includes(t.status)).length;

  return (
    <>
      <PageHeader title="National control tower" subtitle="Live antivenom stock, alerts and expiry risk."
                  actions={<SimBadge />} />
      <div className="stats">
        <StatCard label="Usable vials" value={total} hint={`${stocking.length} hospitals`} />
        <StatCard label="Verified ≤ 72 h" value={pct(verifiedShare)} hint="Target ≥ 85% in season"
                  tone={verifiedShare >= 0.85 ? "good" : "warn"} />
        <StatCard label="Stockouts" value={stockouts} tone={stockouts ? "bad" : "good"} />
        <StatCard label="Vials expiring ≤ 90 d" value={expiring} tone={expiring ? "warn" : undefined} />
        <StatCard label="Open transfers" value={open} />
      </div>

      <div className="grid-2">
        <Card title="Stock map" className="span-2-lg">
          <FacilityMap facilities={facilities} onSelect={(f) => navigate(`/app/facilities/${f.id}`)} />
        </Card>

        <Card title="Urgent alerts" actions={<Link to="/app/alerts" className="link">All alerts</Link>}>
          <ul className="list">
            {alerts.slice(0, 6).map((a, i) => (
              <li key={i} className="list__row">
                <SeverityBadge severity={a.severity} />
                <div>
                  <strong>{a.facility?.name || a.district}</strong>
                  <p className="muted small">{a.text}</p>
                </div>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Expiry risk" actions={<Link to="/app/redistribution" className="link">Plan transfers</Link>}>
          <ul className="list">
            {risks.filter((r) => r.status !== "expired").slice(0, 6).map((r) => (
              <li key={r.facility.id + r.batch.id} className="list__row">
                <span className={`pill ${r.daysLeft <= 30 ? "pill--bad" : r.daysLeft <= 60 ? "pill--warn" : ""}`}>
                  {r.daysLeft} d
                </span>
                <div>
                  <strong>{r.facility.name}</strong>
                  <p className="muted small">
                    Lot {r.batch.lot}: {r.batch.usable} vials · {r.surplus} likely unused · {r.transferable} transferable
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Latest SMS reports" actions={<Link to="/app/sms" className="link">Open simulator</Link>}>
          <ul className="list">
            {sms.slice(0, 6).map((e, i) => (
              <li key={i} className="list__row">
                <code className="sms-code">{e.raw}</code>
                <div>
                  <strong>{facilities.find((f) => f.id === e.facilityId)?.name || e.facilityId}</strong>
                  <p className="muted small">{time(e.at)} · {e.reply}</p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
