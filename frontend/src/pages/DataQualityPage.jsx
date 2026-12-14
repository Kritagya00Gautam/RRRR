import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { Card, ErrorBox, FreshnessBadge, Loading, PageHeader, SimBadge, StatCard } from "../components/ui.jsx";
import { pct } from "../lib/format.js";
import { useData } from "../lib/useData.js";

export default function DataQualityPage() {
  const { data, error, loading } = useData(() => api.dataQuality());
  if (error) return <ErrorBox error={error} />;
  if (loading && !data) return <Loading />;

  const { rows, verifiedShare, feedback } = data;
  const fb = feedback.searches ? feedback.didntHaveIt / feedback.searches : 0;

  return (
    <>
      <PageHeader title="Data quality" subtitle="Making “in stock” actually mean in stock." actions={<SimBadge />} />
      <div className="stats">
        <StatCard label="Verified ≤ 72 h" value={pct(verifiedShare)} hint="Target ≥ 85%" tone={verifiedShare >= 0.85 ? "good" : "warn"} />
        <StatCard label="“They didn't have it” reports" value={pct(fb, 1)} hint={`${feedback.didntHaveIt} of ${feedback.searches} searches · target < 5%`}
                  tone={fb < 0.05 ? "good" : "bad"} />
        <StatCard label="Stale facilities" value={rows.filter((r) => r.freshness === "stale").length} />
      </div>
      <Card title="Facility reliability (lowest first)">
        <p className="muted small">Reliability = reporting rate × (1 − count discrepancy rate) × (1 − negative feedback rate). Low scores are down-ranked in the public locator.</p>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>Facility</th><th>Freshness</th><th className="num">Reporting</th><th className="num">Discrepancies</th>
                <th className="num">Neg. feedback</th><th>Reliability</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.facility.id}>
                  <td><Link className="link" to={`/app/facilities/${r.facility.id}`}>{r.facility.name}</Link></td>
                  <td><FreshnessBadge freshness={r.freshness} hours={r.hours} /></td>
                  <td className="num">{pct(r.reportingRate)}</td>
                  <td className="num">{pct(r.discrepancyRate)}</td>
                  <td className="num">{pct(r.negFeedback, 1)}</td>
                  <td>
                    <div className="meter"><i style={{ width: pct(r.reliability) }} className={r.reliability < 0.5 ? "bad" : r.reliability < 0.75 ? "warn" : "good"} /></div>
                    <span className="small">{r.reliability.toFixed(2)}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
