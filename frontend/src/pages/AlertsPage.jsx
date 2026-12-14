import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { Card, Empty, ErrorBox, Loading, PageHeader, SeverityBadge, SimBadge } from "../components/ui.jsx";
import { useData } from "../lib/useData.js";

export default function AlertsPage() {
  const { data, error, loading } = useData(() => api.alerts());
  const [severity, setSeverity] = useState("");
  const [type, setType] = useState("");

  if (error) return <ErrorBox error={error} />;
  if (loading && !data) return <Loading />;

  const types = [...new Set(data.map((a) => a.type))].sort();
  const rows = data.filter((a) => (!severity || a.severity === severity) && (!type || a.type === type));

  return (
    <>
      <PageHeader title="Alerts" subtitle="De-duplicated; non-urgent alerts also go out as a daily digest." actions={<SimBadge />} />
      <div className="filters">
        <select className="input" value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="">All severities</option>
          <option value="urgent">Urgent</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
        </select>
        <select className="input" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option>
          {types.map((t) => <option key={t}>{t}</option>)}
        </select>
      </div>
      <Card>
        {rows.length ? (
          <ul className="list">
            {rows.map((a, i) => (
              <li key={i} className="list__row">
                <SeverityBadge severity={a.severity} />
                <div className="grow">
                  <strong>{a.facility ? <Link className="link" to={`/app/facilities/${a.facility.id}`}>{a.facility.name}</Link> : a.district}</strong>
                  <span className="muted small"> · {a.type}</span>
                  <p className="muted small">{a.text}</p>
                </div>
              </li>
            ))}
          </ul>
        ) : <Empty>No alerts match.</Empty>}
      </Card>
    </>
  );
}
