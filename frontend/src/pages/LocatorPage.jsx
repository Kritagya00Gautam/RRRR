import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { ErrorBox, FirstAid, FreshnessBadge, SimBadge, Stripes } from "../components/ui.jsx";
import { ago, mins } from "../lib/format.js";
import { navigationUrl, osmDirectionsUrl } from "../lib/navigation.js";

function NavigateButtons({ facility, origin }) {
  return (
    <>
      <a className="btn btn--small" target="_blank" rel="noreferrer" href={navigationUrl(facility, origin)}
         aria-label={`Start navigation to ${facility.name}`}>
        Navigate ➜
      </a>
      {origin && (
        <a className="btn btn--small btn--secondary" target="_blank" rel="noreferrer"
           href={osmDirectionsUrl(facility, origin)} title="Route on OpenStreetMap">
          OSM route
        </a>
      )}
    </>
  );
}

function ResultCard({ m, tone, origin }) {
  const f = m.facility;
  const [reported, setReported] = useState(false);
  return (
    <article className={`result result--${tone}`}>
      <div className="result__main">
        <h3>{f.name}</h3>
        <p className="result__eta">{mins(m.eta)} by road</p>
        <p className="muted">
          {m.vials} vials Polyvalent ASV · verified {ago(m.hours)}
          {f.ventilator ? " · ventilator ✔" : ""}
        </p>
        <div className="result__badges">
          <FreshnessBadge freshness={m.freshness} />
          <SimBadge />
        </div>
      </div>
      <div className="result__actions">
        <NavigateButtons facility={f} origin={origin} />
        <a className="btn btn--small btn--secondary" href={`tel:${f.phone}`}>Call {f.phone}</a>
        <button className="btn btn--small btn--secondary" disabled={reported}
                onClick={() => api.reportNoStock(f.id).then(() => setReported(true)).catch(() => setReported(true))}>
          {reported ? "Thanks, reported" : "They didn't have it"}
        </button>
      </div>
    </article>
  );
}

export default function LocatorPage() {
  const [place, setPlace] = useState("");
  const [neurotoxic, setNeurotoxic] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [gpsOrigin, setGpsOrigin] = useState(null); // only a real GPS fix, never a town centroid

  const search = async (coords) => {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.locate({ ...coords, neurotoxic }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (e) => {
    e.preventDefault();
    const coords = api.geocode(place);
    setGpsOrigin(null); // typed town: let the maps app use the phone's live location
    if (!coords) {
      setResult(null);
      setError(new Error(`We couldn't find "${place}". Try a nearby town, or call 102 now.`));
      return;
    }
    search(coords);
  };

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setError(new Error("Location is not available on this device. Type your town instead."));
      return;
    }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const here = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        setGpsOrigin(here);
        search(here);
      },
      () => {
        setBusy(false);
        setError(new Error("Location permission denied. Type your town instead."));
      },
      { timeout: 8000 }
    );
  };

  return (
    <div className="locator">
      <header className="locator__hero">
        <div className="locator__hero-inner">
          <div className="locator__top">
            <Link className="logo" to="/find">BISH</Link>
            <Link className="link-light" to="/login">Health worker sign in</Link>
          </div>
          <h1>Find antivenom<br />near you, now.</h1>
          <p>Only clinics with recently verified stock are shown. If someone is struggling to breathe, call 102.</p>
          <form className="locator__form" onSubmit={onSubmit}>
            <label htmlFor="place" className="sr-only">Village or town</label>
            <input id="place" list="places" value={place} onChange={(e) => setPlace(e.target.value)}
                   placeholder="Village or town, e.g. Tikapur" autoComplete="off" />
            <datalist id="places">
              {api.places().map((p) => <option key={p} value={p[0].toUpperCase() + p.slice(1)} />)}
            </datalist>
            <button className="btn" type="submit" disabled={busy || !place.trim()}>
              {busy ? "Searching…" : "Find antivenom"}
            </button>
            <button className="btn btn--ghost-light" type="button" onClick={useMyLocation} disabled={busy}>
              Use my location
            </button>
          </form>
          <label className="check check--light">
            <input type="checkbox" checked={neurotoxic} onChange={(e) => setNeurotoxic(e.target.checked)} />
            Drooping eyelids, trouble swallowing or breathing (prefer hospitals with a ventilator)
          </label>
          <p className="locator__sms">No internet? SMS <code>SNAKE &lt;your town&gt;</code> to the Bish short code.</p>
        </div>
        <Stripes className="locator__stripes" />
      </header>

      <main className="locator__body">
        {error && <ErrorBox error={error} />}
        {result && (
          <>
            {result.routingEstimated && (
              <p className="note">Travel times are estimated from distance. Roads in the hills can take longer.</p>
            )}
            <h2 className="section-title">Has antivenom</h2>
            {result.verified.length ? (
              result.verified.map((m) => <ResultCard key={m.facility.id} m={m} tone="good" origin={gpsOrigin} />)
            ) : (
              <p className="error-box">No clinic nearby has verified stock right now. Call 102 and go to the nearest hospital.</p>
            )}

            {result.unconfirmed.length > 0 && (
              <>
                <h2 className="section-title">May have stock — call first</h2>
                {result.unconfirmed.map((m) => <ResultCard key={m.facility.id} m={m} tone="warn" origin={gpsOrigin} />)}
              </>
            )}

            {result.nearestAny && (
              <>
                <h2 className="section-title">Nearest health facility (stabilise &amp; refer)</h2>
                <article className="result result--muted">
                  <div className="result__main">
                    <h3>{result.nearestAny.facility.name}</h3>
                    <p className="result__eta">{mins(result.nearestAny.eta)} by road</p>
                    <p className="muted">{result.nearestAny.vials ? `${result.nearestAny.vials} vials recorded` : "No antivenom recorded"}</p>
                  </div>
                  <div className="result__actions">
                    <NavigateButtons facility={result.nearestAny.facility} origin={gpsOrigin} />
                  </div>
                </article>
              </>
            )}
          </>
        )}

        <h2 className="section-title">First aid</h2>
        <FirstAid />
        <p className="muted small">
          Bish shows where antivenom is. It does not give dosing advice; clinicians follow the national snakebite
          management guideline.
        </p>
      </main>
    </div>
  );
}
