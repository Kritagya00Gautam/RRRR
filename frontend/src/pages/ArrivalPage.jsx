import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { SimBadge } from "../components/ui.jsx";
import { describeLocation, nearestStocked } from "../lib/arrival.js";
import { prefersReducedMotion } from "../lib/intro.js";
import "../styles/arrival.css";
// MapLibre 6 looks for its worker next to its own chunk, which Vite doesn't copy; emit it as an asset.
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

const STYLE_DARK = "https://tiles.openfreemap.org/styles/dark";
const STYLE_FALLBACK = "https://tiles.openfreemap.org/styles/liberty";
const NEPAL = { lat: 28.2, lon: 84.1 };
const LOCATE_TIMEOUT_MS = 10000;
const MIN_GLOBE_MS = 1600;      // let the spinning globe be seen before diving in
const REVEAL_FAILSAFE_MS = 9000; // reveal the answer even if the camera never reports landing

// MapLibre positions the marker root with `transform`, so the animated dot lives one level down.
function markerEl(className) {
  const el = document.createElement("div");
  el.className = "arrival-marker";
  el.innerHTML = `<div class="${className}"><span></span></div>`;
  return el;
}

export default function ArrivalPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const mapEl = useRef(null);
  const [phase, setPhase] = useState("locating"); // locating | found | denied
  const [place, setPlace] = useState(null);
  const [stock, setStock] = useState(null);
  const [mapFailed, setMapFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let map = null;
    let ml = null;
    let mapReady = false;
    let spinning = true;
    let target = null; // { here, stock, where } once located, or { here: null } when not shared
    let landed = false;
    let noMap = false;
    let mapLoadedAt = 0;
    let revealed = false;
    let failsafe = null;

    // The card keeps saying "Locating you" until the camera lands, so the answer is the payoff.
    const reveal = () => {
      if (cancelled || revealed || !target) return;
      revealed = true;
      clearTimeout(failsafe);
      if (!target.here) {
        setPhase("denied");
        return;
      }
      setPlace(target.where);
      setStock(target.stock);
      setPhase("found");
    };
    const reduced = prefersReducedMotion();
    const facilities = api.listFacilities().catch(() => []);

    // Keep the globe slowly turning until we know where to go.
    const spin = () => {
      if (reduced || !spinning || !map) return; // reduced motion: a still globe
      const c = map.getCenter();
      map.easeTo({ center: [c.lng + 12, c.lat], duration: 1200, easing: (t) => t });
    };

    const applyCamera = () => {
      if (!target) return;
      if (noMap) return reveal();
      if (!map || !mapReady) return;
      const wait = MIN_GLOBE_MS - (performance.now() - mapLoadedAt);
      if (wait > 0) return void setTimeout(() => !cancelled && applyCamera(), wait);
      spinning = false;
      map.stop();
      map.once("moveend", reveal);
      const move = (cam, duration) =>
        reduced ? map.jumpTo(cam) : map.flyTo({ ...cam, duration, essential: true, curve: 1.6 });

      if (!target.here) {
        move({ center: [NEPAL.lon, NEPAL.lat], zoom: 6, pitch: 0 }, 3500);
        reveal(); // a refusal has no payoff to build up to: say so straight away
        return;
      }
      const here = [target.here.lon, target.here.lat];
      new ml.Marker({ element: markerEl("arrival-pin") }).setLngLat(here).addTo(map);
      let cam = { center: here, zoom: 11, pitch: 45, bearing: -15 };
      if (target.stock) {
        const f = target.stock.facility;
        new ml.Marker({ element: markerEl("arrival-stock") }).setLngLat([f.lon, f.lat]).addTo(map);
        const fit = map.cameraForBounds(
          [[Math.min(here[0], f.lon), Math.min(here[1], f.lat)], [Math.max(here[0], f.lon), Math.max(here[1], f.lat)]],
          { padding: { top: 120, bottom: 320, left: 160, right: 160 } }
        );
        if (fit) cam = { ...cam, center: fit.center, zoom: Math.min(fit.zoom, 11.5) };
      }
      move(cam, 5200);
    };

    const land = async (here) => {
      if (cancelled || landed) return;
      landed = true;
      clearTimeout(fallbackTimer);
      failsafe = setTimeout(reveal, REVEAL_FAILSAFE_MS);
      if (!here) {
        target = { here: null };
        applyCamera();
        return;
      }
      const where = describeLocation(here.lat, here.lon);
      const near = where.kind === "nepal" ? nearestStocked(await facilities, here) : null;
      if (cancelled) return;
      target = { here, stock: near, where };
      applyCamera();
    };

    const fallbackTimer = setTimeout(() => land(null), LOCATE_TIMEOUT_MS);
    if (!navigator.geolocation) land(null);
    else
      navigator.geolocation.getCurrentPosition(
        (p) => land({ lat: p.coords.latitude, lon: p.coords.longitude }),
        () => land(null),
        { timeout: LOCATE_TIMEOUT_MS, maximumAge: 60000 }
      );

    (async () => {
      try {
        ml = await import("maplibre-gl");
        await import("maplibre-gl/dist/maplibre-gl.css");
        if (cancelled) return;
        ml.setWorkerUrl(maplibreWorkerUrl);
        let styleLoaded = false;
        let fellBack = false;
        map = new ml.Map({
          container: mapEl.current,
          style: STYLE_DARK,
          center: [NEPAL.lon - 30, 18],
          zoom: 1.4,
          attributionControl: { compact: false },
          dragRotate: false,
        });
        map.on("style.load", () => {
          styleLoaded = true;
          map.setProjection({ type: "globe" });
        });
        map.on("error", () => {
          if (styleLoaded || noMap) return;
          if (!fellBack) {
            fellBack = true;
            map.setStyle(STYLE_FALLBACK);
            return;
          }
          // Both styles failed (offline or tiles blocked): switch to the static card now.
          noMap = true;
          setMapFailed(true);
          applyCamera();
        });
        map.on("moveend", spin);
        map.once("load", () => {
          mapReady = true;
          mapLoadedAt = performance.now();
          if (target) applyCamera();
          else spin();
        });
      } catch {
        if (cancelled) return;
        noMap = true;
        setMapFailed(true);
        applyCamera(); // reveals straight away if we already know where they are
      }
    })();

    return () => {
      cancelled = true;
      spinning = false;
      clearTimeout(fallbackTimer);
      clearTimeout(failsafe);
      map?.remove();
    };
  }, []);

  const title =
    phase === "found" ? place.title : phase === "denied" ? "Location not shared" : "Locating you";
  const subtitle =
    phase === "found" ? place.subtitle : phase === "denied" ? "Showing Nepal" : "Allow location to see where you are.";

  return (
    <div className={`arrival ${mapFailed ? "arrival--nomap" : ""}`}>
      <div ref={mapEl} className="arrival__map" aria-hidden="true" />
      <div className="arrival__vignette" aria-hidden="true" />

      <header className="arrival__top">
        <span className="arrival__logo">BISH</span>
        <SimBadge />
      </header>

      <section className={`arrival__card arrival__card--${phase}`} aria-live="polite">
        <p className="arrival__eyebrow">
          {phase === "found" ? "You are here" : `Signed in as ${user?.name || "you"}`}
        </p>
        <h1 key={title} className="arrival__title">
          {title}
          {phase === "locating" && <span className="arrival__dots" aria-hidden="true"><i /><i /><i /></span>}
        </h1>
        <p className="arrival__subtitle">{subtitle}</p>

        {phase === "found" && place.kind === "nepal" && (
          <p className="arrival__stock">
            {stock ? (
              <>
                <span className="arrival__stock-dot" /> Nearest verified antivenom:{" "}
                <strong>{stock.facility.name}</strong> · {stock.km < 10 ? stock.km.toFixed(1) : Math.round(stock.km)} km
              </>
            ) : (
              "No verified antivenom stock nearby right now."
            )}
          </p>
        )}

        <button className="arrival__enter" onClick={() => navigate("/app")}>
          Enter control tower <span aria-hidden="true">→</span>
        </button>
        <button className="arrival__enter arrival__enter--secondary" onClick={() => navigate("/app/facilities")}>
          See hospitals <span aria-hidden="true">→</span>
        </button>
        <p className="arrival__privacy">Your location stays in this browser. Map tiles load from OpenFreeMap.</p>
      </section>
    </div>
  );
}
