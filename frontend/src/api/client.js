// Single entry point for data. Two modes:
//   * live (VITE_USE_API=1): calls the FastAPI backend at VITE_API_URL (default: same origin,
//     proxied to http://localhost:8000 by vite.config.js in development)
//   * demo (default): in-browser SIMULATED store (store.js), no backend needed
import { useEffect, useState } from "react";
import * as store from "./store.js";

const USE_API = ["1", "true", "yes"].includes(String(import.meta.env.VITE_USE_API || "").toLowerCase());
const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
export const MODE = USE_API ? "live" : "demo";
const POLL_MS = 15000;

async function http(path, { method = "GET", body } = {}) {
  let token = null;
  try {
    token = sessionStorage.getItem("bish.token");
  } catch {
    /* storage unavailable */
  }
  const res = await fetch(`${BASE}/api/v1${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/auth/")) {
    window.dispatchEvent(new Event("bish:unauthorized"));
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail)) msg = j.detail.map((d) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
}

// ---- backend info (is the backend serving SIMULATED data?)
let infoPromise = null;
function backendInfo() {
  if (MODE === "demo") return Promise.resolve({ demo: true });
  if (!infoPromise) {
    infoPromise = fetch(`${BASE}/health`)
      .then((r) => r.json())
      .catch(() => ({ demo: true, unreachable: true }));
  }
  return infoPromise;
}

export function useBackendInfo() {
  const [info, setInfo] = useState(MODE === "demo" ? { demo: true } : null);
  useEffect(() => {
    let alive = true;
    backendInfo().then((i) => alive && setInfo(i));
    return () => {
      alive = false;
    };
  }, []);
  return info;
}

const enrich = (f) => ({
  ...f,
  usable: store.usable(f),
  reserved: store.reserved(f),
  quarantined: store.quarantined(f),
  status: store.stockStatus(f),
  freshness: store.freshness(f),
});

export const api = {
  // demo: re-render on every store change; live: poll the backend
  subscribe(fn) {
    if (MODE === "demo") return store.subscribe(fn);
    const id = setInterval(fn, POLL_MS);
    return () => clearInterval(id);
  },

  async login(email, password) {
    if (MODE === "live") return http("/auth/login", { method: "POST", body: { email, password } });
    if (!email || !password) throw new Error("Email and password are required.");
    return { token: "demo", user: { email, name: email.split("@")[0], role: "provincial_officer" } };
  },

  async signup(name, email, password) {
    if (MODE === "live") return http("/auth/signup", { method: "POST", body: { name, email, password } });
    return { token: "demo", user: { email, name, role: "provincial_officer" } };
  },

  async listFacilities() {
    if (MODE === "live") return http("/facilities");
    return store.state.facilities.map(enrich);
  },

  async getFacility(id) {
    if (MODE === "live") return http(`/facilities/${encodeURIComponent(id)}/stock`);
    const f = store.state.facilities.find((x) => x.id === id);
    if (!f) throw new Error("Facility not found");
    return {
      ...enrich(f),
      transfers: store.state.transfers.filter((t) => t.donorId === id || t.receiverId === id),
      events: store.state.events.filter((e) => e.facilityId === id),
    };
  },

  async locate(params) {
    if (MODE === "live") {
      const q = new URLSearchParams({ lat: params.lat, lon: params.lon, limit: 3 });
      if (params.neurotoxic) q.set("neurotoxic", "true");
      return http(`/locator?${q}`);
    }
    return store.locate(params);
  },

  async reportNoStock(facilityId) {
    if (MODE === "live") return http("/locator/feedback", { method: "POST", body: { facilityId } });
    store.state.feedback.didntHaveIt += 1;
    return { ok: true };
  },

  geocode(place) {
    return store.GAZETTEER[place.trim().toLowerCase()] || null;
  },

  places: () => Object.keys(store.GAZETTEER),

  async alerts() {
    if (MODE === "live") return http("/alerts");
    return store.alerts();
  },

  async expiryRisks() {
    if (MODE === "live") return http("/expiry/risks");
    return store.expiryRisks();
  },

  async transfers() {
    if (MODE === "live") return http("/transfers");
    return [...store.state.transfers].reverse();
  },

  async generatePlan() {
    if (MODE === "live") return http("/redistribution/plan", { method: "POST" });
    return store.generatePlan();
  },

  async advanceTransfer(id, next) {
    if (MODE === "live") return http(`/transfers/${id}/${next}`, { method: "POST" });
    return store.advanceTransfer(id, next);
  },

  async forecast() {
    if (MODE === "live") return http("/forecast");
    return {
      districts: store.state.districts,
      leaderboard: store.LEADERBOARD,
      demand: store.state.demand,
      facilities: store.state.facilities.map(enrich),
    };
  },

  async setDemandParams(p) {
    if (MODE === "live") return http("/forecast/demand-params", { method: "POST", body: p });
    store.setDemand(p);
    return store.state.demand;
  },

  async dataQuality() {
    if (MODE === "live") return http("/data-quality");
    return store.dataQuality();
  },

  async sendSms(facilityId, text) {
    if (MODE === "live") return http("/sms/simulate", { method: "POST", body: { facilityId, text } });
    return store.handleSms(facilityId, text);
  },

  async smsLog() {
    if (MODE === "live") return http("/sms/log");
    return store.state.events.slice(0, 50);
  },
};

export { PRODUCTS, daysLeft, isExpired } from "./store.js";
