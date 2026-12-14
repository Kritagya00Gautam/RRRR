import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client.js";
import { FacilityMap } from "../components/FacilityMap.jsx";
import { Card, ErrorBox, Loading, PageHeader, SimBadge } from "../components/ui.jsx";
import { time } from "../lib/format.js";
import { useData } from "../lib/useData.js";

const QUICK = ["AV 12", "AV 0", "USED 4", "RECV 40 B2501 EXP 0928", "TEMP FAIL", "NEED 20", "STATUS", "SNAKE Tikapur", "HELP"];

export default function SmsSimulatorPage() {
  const navigate = useNavigate();
  const { data, error, loading, reload } = useData(async () => ({
    facilities: await api.listFacilities(),
    log: await api.smsLog(),
  }));
  const [chosen, setFacilityId] = useState("KAI-07");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [sendError, setSendError] = useState(null);

  if (error) return <ErrorBox error={error} />;
  if (loading && !data) return <Loading />;

  const facilityId = data.facilities.some((f) => f.id === chosen)
    ? chosen
    : (data.facilities.find((f) => f.status === "stockout") || data.facilities[0])?.id;

  const send = async (msg) => {
    const body = (msg ?? text).trim();
    if (!body) return;
    setBusy(true);
    setSendError(null);
    try {
      await api.sendSms(facilityId, body);
      setText("");
      reload();
    } catch (e) {
      setSendError(e); // previously swallowed: the message just vanished with no reason given
    } finally {
      setBusy(false);
    }
  };

  const thread = data.log.filter((e) => e.facilityId === facilityId).slice(0, 20).reverse();
  const fac = data.facilities.find((f) => f.id === facilityId);

  return (
    <>
      <PageHeader
        title="SMS simulator"
        subtitle="Send stock reports exactly as a health worker would from a basic phone. The map updates live."
        actions={<SimBadge />}
      />
      <div className="grid-2">
        <Card title="Basic phone">
          <label className="field-label" htmlFor="sender">Sending as</label>
          <select id="sender" className="input" value={facilityId} onChange={(e) => setFacilityId(e.target.value)}>
            {data.facilities.map((f) => <option key={f.id} value={f.id}>{f.name} ({f.id})</option>)}
          </select>

          <div className="phone">
            <div className="phone__screen" aria-live="polite">
              {thread.length === 0 && <p className="muted small center">No messages yet.</p>}
              {thread.map((e, i) => (
                <div key={i}>
                  <div className="bubble bubble--out">{e.raw}<span>{time(e.at)}</span></div>
                  <div className="bubble bubble--in">{e.reply}</div>
                </div>
              ))}
            </div>
            <form className="phone__input" onSubmit={(e) => { e.preventDefault(); send(); }}>
              <input className="input" value={text} onChange={(e) => setText(e.target.value)} placeholder="Type SMS, e.g. AV 12" aria-label="SMS text" />
              <button className="btn btn--small" disabled={busy || !text.trim()}>Send</button>
            </form>
          </div>
          {sendError && <ErrorBox error={sendError} />}
          <div className="chips">
            {QUICK.map((q) => <button key={q} className="chip" onClick={() => send(q)} disabled={busy}>{q}</button>)}
          </div>
        </Card>

        <Card title={fac ? `${fac.name}: ${fac.usable} usable vials` : "Live map"} className="span-2-lg">
          <FacilityMap facilities={data.facilities} highlight={facilityId}
                       onSelect={(f) => (f.id === facilityId ? navigate(`/app/facilities/${f.id}`) : setFacilityId(f.id))} />
          <p className="muted small">Click a facility to send as it. Grammar is deterministic: no AI guesses on life-critical numbers. Devanagari numerals (१२) work too.</p>
        </Card>
      </div>
    </>
  );
}
