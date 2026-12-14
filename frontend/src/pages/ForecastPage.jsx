import { useMemo, useState } from "react";
import { api } from "../api/client.js";
import BandChart from "../components/BandChart.jsx";
import { DistrictMap } from "../components/FacilityMap.jsx";
import { Card, ErrorBox, Loading, PageHeader, SimBadge } from "../components/ui.jsx";
import { monthLabel, num, pct } from "../lib/format.js";
import { useData } from "../lib/useData.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { can } from "../lib/roles.js";

const METRICS = {
  p50: "Bites — P50 forecast",
  p90: "Bites — P90 (bad season)",
  incidence: "Incidence per 100k (last 12 m)",
  mortality: "Mortality per 100k (last 12 m)",
  cfr: "Case fatality rate",
  priority: "Priority index",
};

export default function ForecastPage() {
  const { data, error, loading, reload } = useData(() => api.forecast());
  const { user } = useAuth();
  const canPlan = can(user?.role, "plan");
  const [monthIdx, setMonthIdx] = useState(null);
  const [metric, setMetric] = useState("p50");
  const [selected, setSelected] = useState(null);
  const [basis, setBasis] = useState("reported");

  const forecastMonths = useMemo(
    () => (data ? data.districts[0].series.filter((r) => r.p50 != null).map((r) => r.date) : []),
    [data]
  );

  if (error) return <ErrorBox error={error} />;
  if (loading && !data) return <Loading />;

  const { districts, leaderboard, demand, facilities } = data;
  // default: the next July (pre-monsoon planning), else first forecast month
  const defaultIdx = Math.max(0, forecastMonths.findIndex((m) => m.endsWith("-07")));
  const mi = monthIdx ?? defaultIdx;
  const month = forecastMonths[mi];
  const rowOf = (d) => d.series.find((r) => r.date === month);
  const vialsPerBite = demand.pEnvenomed * demand.vialsPerCase;

  const rows = districts.map((d) => {
    const r = rowOf(d);
    const stock = facilities.filter((f) => f.district === d.name).reduce((s, f) => s + f.usable, 0);
    const vials50 = r.p50 * vialsPerBite;
    const coverage = vials50 > 0 ? stock / vials50 : Infinity;
    return { d, r, stock, vials50, vials90: r.p90 * vialsPerBite, coverage };
  });
  const maxV = Math.max(...rows.map((x) => x.vials90), 1);
  const maxPop = Math.max(...districts.map((d) => d.population));
  const maxCfr = Math.max(...districts.map((d) => d.cfr || 0), 0.0001);
  rows.forEach((x) => {
    x.priority = (x.vials90 / maxV) * (1 - Math.min(1, x.coverage)) * ((x.d.cfr || 0) / maxCfr) * (x.d.population / maxPop);
  });
  const maxPr = Math.max(...rows.map((x) => x.priority), 1e-9);

  const valueOf = (x) => ({
    p50: x.r.p50, p90: x.r.p90, incidence: x.d.incidence, mortality: x.d.mortality,
    cfr: x.d.cfr || 0, priority: x.priority / maxPr,
  })[metric];

  // under-reporting: show estimated true burden as a range (community studies: several-fold undercount)
  const factor = basis === "reported" ? [1, 1] : [5, 10];
  const sorted = [...rows].sort((a, b) => valueOf(b) - valueOf(a));
  const sel = rows.find((x) => x.d.name === (selected || sorted[0].d.name));
  const fmt = (v) => (metric === "cfr" ? pct(v, 1) : metric === "priority" ? v.toFixed(2) : num(v, 1));

  return (
    <>
      <PageHeader
        title="Forecast & burden atlas"
        subtitle="Where bites will spike, how many vials that needs, and where people die."
        actions={<SimBadge label="SIMULATED · MODELLED" />}
      />

      <div className="filters">
        <select className="input" value={mi} onChange={(e) => setMonthIdx(Number(e.target.value))}>
          {forecastMonths.map((m, i) => <option key={m} value={i}>{monthLabel(m)}</option>)}
        </select>
        <select className="input" value={metric} onChange={(e) => setMetric(e.target.value)}>
          {Object.entries(METRICS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <div className="seg" role="group" aria-label="Burden basis">
          <button className={basis === "reported" ? "is-active" : ""} onClick={() => setBasis("reported")}>Reported</button>
          <button className={basis === "true" ? "is-active" : ""} onClick={() => setBasis("true")}>Estimated true (range)</button>
        </div>
      </div>
      {basis === "true" && (
        <p className="note">
          Reported counts are a large undercount (one Nepal study found ~8.5× more bites and ~18× more deaths in the
          community than officially recorded). Estimated true burden is shown as a 5–10× range, never a single number.
          Vial planning still uses facility-reported demand.
        </p>
      )}

      <div className="grid-2">
        <Card title={`${METRICS[metric]} · ${monthLabel(month)}`} className="span-2-lg">
          <DistrictMap districts={districts} valueOf={(d) => valueOf(rows.find((x) => x.d === d))}
                       selected={sel.d.name} onSelect={(d) => setSelected(d.name)} />
          <p className="muted small">Bubble size = value. A district-boundary choropleth replaces this once boundary GeoJSON is loaded.</p>
        </Card>

        <Card title={`${sel.d.name} district`}>
          <div className="kv">
            <div><span>Forecast bites ({monthLabel(month)})</span>
              <strong>{num(sel.r.p50 * factor[0])}{factor[1] > 1 ? `–${num(sel.r.p50 * factor[1])}` : ""}</strong>
              <small>P10–P90: {num(sel.r.p10 * factor[0])}–{num(sel.r.p90 * factor[1])}</small></div>
            <div><span>Vial need (P50 / P90)</span><strong>{num(sel.vials50)} / {num(sel.vials90)}</strong></div>
            <div><span>Current stock</span><strong>{sel.stock} vials</strong></div>
            <div><span>Stock covers</span>
              <strong className={sel.coverage < 1 ? "text-bad" : "text-good"}>
                {sel.coverage === Infinity ? "—" : pct(Math.min(sel.coverage, 9.99))}</strong>
              <small>of P50 vial need</small></div>
            <div><span>Case fatality rate</span><strong>{pct(sel.d.cfr, 1)}</strong></div>
          </div>
          <h3 className="h3">Why (SHAP drivers)</h3>
          <ul className="drivers">
            {(sel.d.drivers?.[month] || []).map(([k, v]) => (
              <li key={k}>
                <span>{k}</span>
                <span className="bar"><i className={v > 0 ? "up" : "down"} style={{ width: `${Math.min(100, Math.abs(v) * 2)}%` }} /></span>
                <strong className={v > 0 ? "text-bad" : "text-good"}>{v > 0 ? "+" : ""}{v}%</strong>
              </li>
            ))}
          </ul>
        </Card>

        <Card title={`${sel.d.name}: monthly bites`} className="span-2-lg">
          <BandChart series={sel.d.series} />
        </Card>

        <Card title="District ranking">
          <ol className="ranking">
            {sorted.slice(0, 10).map((x) => (
              <li key={x.d.name}>
                <button className={`link-btn ${x.d.name === sel.d.name ? "is-active" : ""}`} onClick={() => setSelected(x.d.name)}>
                  {x.d.name}
                </button>
                <span className="muted small">{x.d.province}</span>
                <strong>{fmt(valueOf(x))}</strong>
              </li>
            ))}
          </ol>
        </Card>

        <Card title="Vial demand assumptions">
          <p className="muted small">Set these from the national guideline and local hospital records. Bish never hard-codes clinical doses.</p>
          {!canPlan && <p className="muted small">Only provincial officers and admins can change these.</p>}
          <div className="inline-form">
            <label htmlFor="penv">Share of bites needing antivenom</label>
            <input id="penv" className="input" type="number" step="0.05" min="0" max="1" value={demand.pEnvenomed} disabled={!canPlan}
                   onChange={(e) => api.setDemandParams({ pEnvenomed: Math.min(1, Math.max(0, Number(e.target.value))) }).then(reload)} />
            <label htmlFor="vpc">Mean vials per treated case</label>
            <input id="vpc" className="input" type="number" step="1" min="1" value={demand.vialsPerCase} disabled={!canPlan}
                   onChange={(e) => api.setDemandParams({ vialsPerCase: Math.max(1, Number(e.target.value)) }).then(reload)} />
          </div>
        </Card>

        <Card title="Model validation (rolling-origin back-test)">
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Model</th><th className="num">MAE</th><th className="num">vs naive</th><th className="num">P10–P90 coverage</th><th className="num">Peak month hit</th></tr></thead>
              <tbody>
                {leaderboard.map((m) => (
                  <tr key={m.model}>
                    <td>{m.model}</td><td className="num">{m.mae}</td><td className="num">{m.relMae}</td>
                    <td className="num">{pct(m.coverage)}</td><td className="num">{pct(m.peak)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small">Deployment gate: the model must beat seasonal naive (vs naive &lt; 1). Target coverage ≈ 80%. Scores are from the simulated panel.</p>
        </Card>
      </div>
    </>
  );
}
