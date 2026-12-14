import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { ErrorBox, FreshnessBadge, Loading, PageHeader, SimBadge, StatusBadge } from "../components/ui.jsx";
import { hoursSince } from "../lib/format.js";
import { useData } from "../lib/useData.js";

export default function FacilitiesPage() {
  const { data, error, loading } = useData(() => api.listFacilities());
  const [q, setQ] = useState("");
  const [province, setProvince] = useState("");
  const [status, setStatus] = useState("");

  const rows = useMemo(() => {
    if (!data) return [];
    return data
      .filter((f) => !q || `${f.name} ${f.district} ${f.id}`.toLowerCase().includes(q.toLowerCase()))
      .filter((f) => !province || f.province === province)
      .filter((f) => !status || f.status === status)
      .sort((a, b) => a.usable - a.minReserve - (b.usable - b.minReserve));
  }, [data, q, province, status]);

  if (error) return <ErrorBox error={error} />;
  if (loading && !data) return <Loading />;
  const provinces = [...new Set(data.map((f) => f.province))].sort();

  return (
    <>
      <PageHeader title="Hospitals" subtitle="Antivenom stock at every hospital and treatment centre. Click a name for details." actions={<SimBadge />} />
      <div className="filters">
        <input className="input" placeholder="Search name, district or code" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" value={province} onChange={(e) => setProvince(e.target.value)}>
          <option value="">All provinces</option>
          {provinces.map((p) => <option key={p}>{p}</option>)}
        </select>
        <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option>
          <option value="stockout">Stockout</option>
          <option value="low">Below reserve</option>
          <option value="ok">In stock</option>
        </select>
      </div>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Hospital</th><th>District</th><th className="num">Usable</th><th className="num">Reserve</th>
              <th className="num">Quarantined</th><th>Status</th><th>Freshness</th><th>Cold chain</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((f) => (
              <tr key={f.id}>
                <td><Link className="link" to={`/app/facilities/${f.id}`}>{f.name}</Link><div className="muted small">{f.id}</div></td>
                <td>{f.district}<div className="muted small">{f.province}</div></td>
                <td className="num strong">{f.usable}</td>
                <td className="num">{f.minReserve}</td>
                <td className="num">{f.quarantined || "—"}</td>
                <td><StatusBadge status={f.status} /></td>
                <td><FreshnessBadge freshness={f.freshness} hours={hoursSince(f.lastVerifiedAt)} /></td>
                <td>{f.coldChain ? "2–8 °C ✔" : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
