import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, daysLeft, isExpired, PRODUCTS } from "../api/client.js";
import { Card, Empty, ErrorBox, FreshnessBadge, Loading, PageHeader, SimBadge, StatCard, StatusBadge } from "../components/ui.jsx";
import { date, hoursSince, mins, time } from "../lib/format.js";
import { useData } from "../lib/useData.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { can } from "../lib/roles.js";

function batchState(b) {
  if (b.expiresAt == null || b.expiresAt === Infinity) return ["Unknown expiry", "muted"];
  if (isExpired(b)) return ["Expired — regulator decision", "bad"];
  const d = daysLeft(b);
  if (d <= 30) return [`${d} days left`, "bad"];
  if (d <= 90) return [`${d} days left`, "warn"];
  return [`${d} days left`, "good"];
}

export default function FacilityDetailPage() {
  const { id } = useParams();
  const { data: f, error, loading, reload } = useData(() => api.getFacility(id), [id]);
  const [qty, setQty] = useState(20);
  const [msg, setMsg] = useState(null);
  const { user } = useAuth();
  const canReport = can(user?.role, "report_stock");

  if (error) return <ErrorBox error={error} />;
  if (loading && !f) return <Loading />;

  const request = async (e) => {
    e.preventDefault();
    try {
      setMsg(await api.sendSms(f.id, `NEED ${qty}`));
      reload();
    } catch (err) {
      setMsg(err.message);
    }
  };

  const exp = (b) => (b.expiresAt == null ? Infinity : b.expiresAt);
  const batches = [...f.batches].sort((a, b) => exp(a) - exp(b));

  return (
    <>
      <p className="crumbs"><Link className="link" to="/app/facilities">Hospitals</Link> / {f.id}</p>
      <PageHeader
        title={f.name}
        subtitle={`${f.district}, ${f.province} · ${f.type.replace("_", " ")} · ${f.phone}`}
        actions={<><StatusBadge status={f.status} /><SimBadge /></>}
      />
      <div className="stats">
        <StatCard label="Usable vials" value={f.usable} tone={f.status === "ok" ? "good" : f.status === "low" ? "warn" : "bad"} />
        <StatCard label="Minimum reserve" value={f.minReserve} />
        <StatCard label="Reserved for transfers" value={f.reserved} />
        <StatCard label="Quarantined" value={f.quarantined} tone={f.quarantined ? "warn" : undefined} />
        <div className="stat">
          <span className="stat__label">Last verified</span>
          <FreshnessBadge freshness={f.freshness} hours={hoursSince(f.lastVerifiedAt)} />
          <span className="stat__hint">{f.coldChain ? "2–8 °C cold chain" : "No cold chain (lyophilised only)"}</span>
        </div>
      </div>

      <div className="grid-2">
        <Card title="Stock by batch (FEFO order)" className="span-2-lg">
          {batches.length ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr><th>Lot</th><th>Product</th><th>Expiry</th><th className="num">Usable</th>
                    <th className="num">Reserved</th><th className="num">Quarantined</th></tr>
                </thead>
                <tbody>
                  {batches.map((b) => {
                    const [label, tone] = batchState(b);
                    return (
                      <tr key={b.id}>
                        <td className="strong">{b.lot}</td>
                        <td>{PRODUCTS[b.product]?.name}</td>
                        <td>{date(b.expiresAt)}<div><span className={`badge badge--${tone}`}>{label}</span></div></td>
                        <td className="num strong">{b.usable}</td>
                        <td className="num">{b.reserved || "—"}</td>
                        <td className="num">{b.quarantined || "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : <Empty>No stock recorded at this facility.</Empty>}
        </Card>

        {canReport && <Card title="Request emergency stock">
          <form className="inline-form" onSubmit={request}>
            <label htmlFor="need-qty">Vials needed</label>
            <input id="need-qty" className="input" type="number" min="1" max="500" value={qty}
                   onChange={(e) => setQty(Number(e.target.value))} />
            <button className="btn" type="submit">Find donors</button>
          </form>
          <p className="muted small">Same as sending <code>NEED {qty}</code> by SMS. Donors never drop below their reserve.</p>
          {msg && <p className="note">{msg}</p>}
        </Card>}

        <Card title="Transfers">
          {f.transfers.length ? (
            <ul className="list">
              {f.transfers.map((t) => (
                <li key={t.id} className="list__row">
                  <span className={`badge badge--${t.status === "received" ? "good" : t.status === "cancelled" ? "muted" : "info"}`}>{t.status}</span>
                  <div>
                    <strong>{t.donorId === f.id ? `Out → ${t.receiverId}` : `In ← ${t.donorId}`}</strong>
                    <p className="muted small">{t.qty} vials · {t.reason.replace("_", " ")} · ~{mins(t.eta)}</p>
                  </div>
                </li>
              ))}
            </ul>
          ) : <Empty>No transfers.</Empty>}
          <Link className="link" to="/app/redistribution">Open redistribution inbox</Link>
        </Card>

        <Card title="SMS history">
          {f.events.length ? (
            <ul className="list">
              {f.events.slice(0, 8).map((e, i) => (
                <li key={i} className="list__row">
                  <code className="sms-code">{e.raw}</code>
                  <p className="muted small">{time(e.at)} · {e.reply}</p>
                </li>
              ))}
            </ul>
          ) : <Empty>No SMS reports yet.</Empty>}
        </Card>
      </div>
    </>
  );
}
