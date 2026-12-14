// Single entry point for data. Two modes:
//   * live (VITE_USE_API=1): calls the FastAPI backend at VITE_API_URL (default: same origin,
//     proxied to http://localhost:8000 by vite.config.js in development)
//   * demo (default): in-browser SIMULATED store (store.js), no backend needed
import { useEffect, useState } from "react";
import * as store from "./store.js";
import { can, deniedMessage } from "../lib/roles.js";

const USE_API = ["1", "true", "yes"].includes(String(import.meta.env.VITE_USE_API || "").toLowerCase());
const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
export const MODE = USE_API ? "live" : "demo";
const POLL_MS = 15000;
const SERVER_DOWN = "Can't reach the Bish server. Start it by double-clicking start.bat, then try again.";

async function http(path, { method = "GET", body } = {}) {
  let token = null;
  try {
    token = sessionStorage.getItem("bish.token");
  } catch {
    /* storage unavailable */
  }
  let res;
  try {
    res = await fetch(`${BASE}/api/v1${path}`, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error(SERVER_DOWN);
  }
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
      // Not JSON: when the backend is off, the Vite dev proxy answers 500/502/503/504 with no JSON body.
      if (res.status >= 500) msg = SERVER_DOWN;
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

// ---- offline demo accounts (mirror the backend's seeded demo users, see README)
// Without this, the offline demo used to let ANY email + password in as a provincial officer.
export const DEMO_PASSWORD = "bish-demo-2026";
export const DEMO_ACCOUNTS = [
  { email: "officer@bish.demo", name: "Provincial officer", role: "provincial_officer" },
  { email: "admin@bish.demo", name: "National admin", role: "national_admin" },
  { email: "incharge@bish.demo", name: "Facility in-charge", role: "facility_incharge" },
  { email: "researcher@bish.demo", name: "Researcher", role: "researcher" },
];
const LOCAL_USERS = "bish.demoUsers";
const BAD_LOGIN = "Email or password is incorrect.";

async function digest(text) {
  // crypto.subtle only exists on https / localhost; elsewhere fall back to a tagged plain value.
  if (!globalThis.crypto?.subtle) return `plain:${text}`;
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function readLocalUsers() {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_USERS)) || {};
  } catch {
    return {};
  }
}

export async function demoLogin(email, password) {
  const key = String(email || "").trim().toLowerCase();
  if (!key || !password) throw new Error("Email and password are required.");
  const seeded = DEMO_ACCOUNTS.find((a) => a.email === key);
  if (seeded) {
    if (password !== DEMO_PASSWORD) throw new Error(BAD_LOGIN);
    return { token: "demo", user: { ...seeded, facilityId: null, province: null } };
  }
  const local = readLocalUsers()[key];
  if (!local || local.hash !== (await digest(`${key}:${password}`))) throw new Error(BAD_LOGIN);
  return { token: "demo", user: local.user };
}

export async function demoSignup(name, email, password) {
  const key = String(email || "").trim().toLowerCase();
  const users = readLocalUsers();
  if (users[key] || DEMO_ACCOUNTS.some((a) => a.email === key)) {
    throw new Error("An account with this email already exists.");
  }
  // Same rule as the backend: new accounts are read-only viewers until an admin assigns a role.
  const user = { email: key, name: name.trim(), role: "viewer", facilityId: null, province: null };
  users[key] = { hash: await digest(`${key}:${password}`), user };
  try {
    localStorage.setItem(LOCAL_USERS, JSON.stringify(users));
  } catch {
    /* storage unavailable: account lasts for this session only */
  }
  return { token: "demo", user };
}

// Offline demo: enforce the same role rules as the server (it used to let any role do anything).
export function demoRequire(capability) {
  let role = null;
  try {
    role = JSON.parse(sessionStorage.getItem("bish.user"))?.role ?? null;
  } catch {
    /* storage unavailable */
  }
  if (!can(role, capability)) throw new Error(deniedMessage(role));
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
    return demoLogin(email, password);
  },

  async signup(name, email, password) {
    if (MODE === "live") return http("/auth/signup", { method: "POST", body: { name, email, password } });
    return demoSignup(name, email, password);
  },

  async listFacilities() {
    if (MODE === "live") return http("/facilities");
    demoRequire("read_dashboard");
    return store.state.facilities.map(enrich);
  },

  async getFacility(id) {
    if (MODE === "live") return http(`/facilities/${encodeURIComponent(id)}/stock`);
    demoRequire("read_dashboard");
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
    demoRequire("read_dashboard");
    return store.alerts();
  },

  async expiryRisks() {
    if (MODE === "live") return http("/expiry/risks");
    demoRequire("read_dashboard");
    return store.expiryRisks();
  },

  async transfers() {
    if (MODE === "live") return http("/transfers");
    demoRequire("read_dashboard");
    return [...store.state.transfers].reverse();
  },

  async generatePlan() {
    if (MODE === "live") return http("/redistribution/plan", { method: "POST" });
    demoRequire("plan");
    return store.generatePlan();
  },

  async advanceTransfer(id, next) {
    if (MODE === "live") return http(`/transfers/${id}/${next}`, { method: "POST" });
    demoRequire("manage_transfers");
    return store.advanceTransfer(id, next);
  },

  async forecast() {
    if (MODE === "live") return http("/forecast");
    demoRequire("read_forecast");
    return {
      districts: store.state.districts,
      leaderboard: store.LEADERBOARD,
      demand: store.state.demand,
      facilities: store.state.facilities.map(enrich),
    };
  },

  async setDemandParams(p) {
    if (MODE === "live") return http("/forecast/demand-params", { method: "POST", body: p });
    demoRequire("plan");
    store.setDemand(p);
    return store.state.demand;
  },

  async dataQuality() {
    if (MODE === "live") return http("/data-quality");
    demoRequire("read_dashboard");
    return store.dataQuality();
  },

  async sendSms(facilityId, text) {
    if (MODE === "live") return http("/sms/simulate", { method: "POST", body: { facilityId, text } });
    demoRequire("report_stock");
    return store.handleSms(facilityId, text);
  },

  async smsLog() {
    if (MODE === "live") return http("/sms/log");
    demoRequire("read_dashboard");
    return store.state.events.slice(0, 50);
  },
};

export { PRODUCTS, daysLeft, isExpired } from "./store.js";
