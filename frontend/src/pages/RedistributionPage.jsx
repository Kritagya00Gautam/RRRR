import { useState } from "react";
import { api } from "../api/client.js";
import { Card, Empty, ErrorBox, Loading, PageHeader, SimBadge } from "../components/ui.jsx";
import { date, mins } from "../lib/format.js";
import { useData } from "../lib/useData.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { can } from "../lib/roles.js";

const TABS = [
  ["proposed", "Proposed"],
  ["approved", "Approved"],
  ["dispatched", "In transit"],
  ["done", "Done"],
];

const NEXT = {
  proposed: [["approved", "Approve", "btn--small"], ["cancelled", "Reject", "btn--small btn--secondary"]],
  approved: [["dispatched", "Mark dispatched", "btn--small"], ["cancelled", "Cancel", "btn--small btn--secondary"]],
  dispatched: [["received", "Confirm received", "btn--small"], ["failed", "Mark failed", "btn--small btn--secondary"]],
  failed: [["proposed", "Re-plan", "btn--small btn--secondary"]],
};

const REASON = {
  emergency: ["Emergency", "bad"],
  expiry_prevention: ["Expiry prevention", "warn"],
  pre_season: ["Pre-season", "info"],
};

export default function RedistributionPage() {
  const { data, error, loading, reload } = useData(async () => ({
    transfers: await api.transfers(),
    facilities: await api.listFacilities(),
  }));
  const [tab, setTab] = useState("proposed");
  const [notice, setNotice] = useState(null);
  const { user } = useAuth();
  const canPlan = can(user?.role, "plan");
  const canManage = can(user?.role, "manage_transfers");

  if (error) return <ErrorBox error={error} />;
  if (loading && !data) return <Loading />;

  const name = (id) => data.facilities.find((f) => f.id === id)?.name || id;
  const rows = data.transfers.filter((t) =>
    tab === "done" ? ["received", "cancelled", "failed"].includes(t.status) : t.status === tab);
  const count = (s) => data.transfers.filter((t) => (s === "done" ? ["received", "cancelled", "failed"].includes(t.status) : t.status === s)).length;

  const generate = async () => {
    try {
      const n = await api.generatePlan();
      reload();
      setNotice({ tone: "info", text: n ? `${n} new transfer(s) proposed.` : "No new transfers needed right now." });
      setTab("proposed");
    } catch (e) {
      // e.g. a read-only account: say why instead of silently doing nothing
      setNotice({ tone: "bad", text: e.message });
    }
  };

  const act = async (t, next) => {
    try {
      await api.advanceTransfer(t.id, next);
      reload();
      setNotice({ tone: "info", text: `Transfer #${t.id}: ${next}.` + (next === "approved" ? ` Donor notified: "Reply OK ${t.code} to confirm."` : "") });
    } catch (e) {
      setNotice({ tone: "bad", text: e.message });
    }
  };

  return (
    <>
      <PageHeader
        title="Redistribution"
        subtitle="Smart reverse pooling: emergency moves, expiry prevention and pre-season rebalancing."
        actions={<><SimBadge />{canPlan && <button className="btn" onClick={generate}>Generate plan</button>}</>}
      />
      <div className="rules">
        <span>✔ Donors keep their minimum reserve</span>
        <span>✔ Liquid antivenom only to 2–8 °C sites</span>
        <span>✔ Only donors verified in the last 72 h</span>
        <span>✔ Near-expiry batches move first</span>
      </div>
      {notice && <p className={notice.tone === "bad" ? "error-box" : "note"}>{notice.text}</p>}

      <div className="tabs tabs--inline" role="tablist">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} className={`tab ${tab === key ? "is-active" : ""}`}
                  onClick={() => setTab(key)}>
            {label} <span className="tab__count">{count(key)}</span>
          </button>
        ))}
      </div>

      <Card>
        {rows.length ? (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr><th>#</th><th>From → To</th><th className="num">Vials</th><th>Batch</th><th>Road time</th><th>Why</th><th /></tr>
              </thead>
              <tbody>
                {rows.map((t) => {
                  const [label, tone] = REASON[t.reason] || [t.reason, "muted"];
                  return (
                    <tr key={t.id}>
                      <td className="muted">{t.id}</td>
                      <td><strong>{name(t.donorId)}</strong><div className="muted small">→ {name(t.receiverId)}</div></td>
                      <td className="num strong">{t.qty}</td>
                      <td>{t.batchId?.split(":")[1]}<div className="muted small">exp {date(t.expiresAt)}</div></td>
                      <td>~{mins(t.eta)}</td>
                      <td><span className={`badge badge--${tone}`}>{label}</span>
                        {tab === "done" && <div className="muted small">{t.status}</div>}</td>
                      <td className="actions">
                        {(canManage ? NEXT[t.status] || [] : []).map(([next, text, cls]) => (
                          <button key={next} className={`btn ${cls}`} onClick={() => act(t, next)}>{text}</button>
                        ))}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>{tab === "proposed" ? canPlan ? "No proposals. Click “Generate plan” to run the engine." : "No proposals right now." : "Nothing here."}</Empty>
        )}
      </Card>
    </>
  );
}
