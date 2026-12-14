// In-browser demo data + logic. Every number here is SIMULATED.
// It mirrors the rules in core/bish_core (ledger, locator, expiry, redistribution)
// so the UI behaves realistically before the backend exists. When VITE_API_URL is
// set, client.js talks to the real API instead and this file is unused.

const HOUR = 3600e3;
const DAY = 24 * HOUR;
export const STALE_HOURS = 72;
export const VERIFIED_HOURS = 24;

export const PRODUCTS = {
  PSV: { code: "PSV", name: "Polyvalent ASV (lyophilised)", formulation: "lyophilised" },
  PSL: { code: "PSL", name: "Polyvalent ASV (liquid)", formulation: "liquid" },
};

// ---------------------------------------------------------------- seeded RNG
function mulberry32(seed) {
  return function () {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------------------------------------------------------------- facilities
// [id, name, district, province, lat, lon, type, coldChain, ventilator, minReserve,
//  hoursSinceVerified, batches: [product, lot, daysToExpiry, usable]]
const RAW_FACILITIES = [
  ["JHA-01", "Charali STC", "Jhapa", "Koshi", 26.653, 87.981, "stc", true, false, 8, 3, [["PSV", "B2401", 300, 34], ["PSV", "B2318", 48, 22]]],
  ["JHA-02", "Damak Hospital", "Jhapa", "Koshi", 26.66, 87.70, "hospital", true, true, 10, 9, [["PSV", "B2402", 410, 26]]],
  ["MOR-01", "Koshi Hospital, Biratnagar", "Morang", "Koshi", 26.455, 87.273, "hospital", true, true, 12, 5, [["PSV", "B2403", 520, 40], ["PSL", "L1102", 160, 12]]],
  ["SUN-01", "BPKIHS Dharan", "Sunsari", "Koshi", 26.812, 87.283, "hospital", true, true, 15, 1, [["PSV", "B2404", 600, 52]]],
  ["SAP-01", "Rajbiraj Hospital", "Saptari", "Madhesh", 26.541, 86.749, "hospital", false, false, 8, 30, [["PSV", "B2320", 70, 14]]],
  ["DHA-01", "Janakpur Provincial Hospital", "Dhanusha", "Madhesh", 26.729, 85.925, "hospital", true, true, 10, 4, [["PSV", "B2405", 380, 28]]],
  ["PAR-01", "Narayani Hospital, Birgunj", "Parsa", "Madhesh", 27.012, 84.877, "hospital", true, true, 10, 110, [["PSV", "B2406", 450, 20]]],
  ["CHT-01", "Bharatpur Hospital", "Chitwan", "Bagmati", 27.683, 84.434, "hospital", true, true, 10, 2, [["PSV", "B2311", 410, 18], ["PSL", "L0912", 180, 6]]],
  ["CHT-02", "Ratnanagar PHC", "Chitwan", "Bagmati", 27.618, 84.508, "phc", false, false, 4, 30, [["PSV", "B2312", 260, 6]]],
  ["CHT-03", "Khairahani Health Post", "Chitwan", "Bagmati", 27.601, 84.561, "health_post", false, false, 0, 200, []],
  ["RUP-01", "Lumbini Provincial Hospital, Butwal", "Rupandehi", "Lumbini", 27.70, 83.448, "hospital", true, true, 10, 6, [["PSV", "B2407", 500, 30]]],
  ["RUP-02", "Bhairahawa STC", "Rupandehi", "Lumbini", 27.505, 83.452, "stc", true, false, 8, 14, [["PSV", "B2321", 62, 25], ["PSV", "B2408", 520, 6]]],
  ["DAN-01", "Rapti Provincial Hospital, Tulsipur", "Dang", "Lumbini", 28.131, 82.297, "hospital", true, true, 10, 20, [["PSV", "B2409", 330, 16]]],
  ["BAN-01", "Bheri Hospital, Nepalgunj", "Banke", "Lumbini", 28.05, 81.617, "hospital", true, true, 12, 3, [["PSV", "B2410", 470, 38]]],
  ["BAR-01", "Gulariya Hospital", "Bardiya", "Lumbini", 28.206, 81.35, "hospital", false, false, 8, 40, [["PSV", "B2411", 290, 11]]],
  ["KAI-01", "Seti Provincial Hospital, Dhangadhi", "Kailali", "Sudurpashchim", 28.70, 80.59, "hospital", true, true, 12, 2, [["PSV", "B2412", 420, 24]]],
  ["KAI-07", "Kailali STC, Lamki", "Kailali", "Sudurpashchim", 28.628, 81.20, "stc", true, false, 8, 0.1, []],
  ["KAI-02", "Tikapur Hospital", "Kailali", "Sudurpashchim", 28.528, 81.118, "hospital", true, true, 8, 1, [["PSV", "B2413", 360, 18]]],
  ["KAN-01", "Mahakali Hospital, Mahendranagar", "Kanchanpur", "Sudurpashchim", 28.963, 80.178, "hospital", true, false, 8, 26, [["PSV", "B2414", 310, 15]]],
  ["DAD-01", "Dadeldhura Hospital", "Dadeldhura", "Sudurpashchim", 29.298, 80.58, "hospital", false, false, 6, 5, [["PSV", "B2322", 58, 26]]],
  ["KAS-01", "Pokhara Academy Hospital", "Kaski", "Gandaki", 28.21, 83.985, "hospital", true, true, 8, 8, [["PSV", "B2415", 540, 21]]],
];

// ---------------------------------------------------------------- districts (forecast)
// [name, province, lat, lon, population, terai(0..1)]
const RAW_DISTRICTS = [
  ["Jhapa", "Koshi", 26.64, 87.89, 998000, 1], ["Morang", "Koshi", 26.66, 87.46, 1148000, 0.9],
  ["Sunsari", "Koshi", 26.67, 87.17, 934000, 0.85], ["Saptari", "Madhesh", 26.62, 86.73, 706000, 1],
  ["Dhanusha", "Madhesh", 26.82, 86.03, 867000, 1], ["Parsa", "Madhesh", 27.13, 84.83, 654000, 1],
  ["Chitwan", "Bagmati", 27.53, 84.35, 720000, 0.8], ["Rupandehi", "Lumbini", 27.53, 83.38, 1121000, 0.95],
  ["Dang", "Lumbini", 28.0, 82.3, 674000, 0.6], ["Banke", "Lumbini", 28.15, 81.78, 603000, 0.9],
  ["Bardiya", "Lumbini", 28.39, 81.41, 461000, 1], ["Kailali", "Sudurpashchim", 28.68, 80.95, 912000, 0.9],
  ["Kanchanpur", "Sudurpashchim", 28.88, 80.33, 518000, 0.95], ["Dadeldhura", "Sudurpashchim", 29.3, 80.58, 143000, 0.1],
  ["Kaski", "Gandaki", 28.33, 83.99, 600000, 0.05],
];

const DEFAULT_DEMAND = { pEnvenomed: 0.5, vialsPerCase: 10 }; // placeholders: set from the national guideline

function seasonal(month) {
  // month 1..12, monsoon peak ~ July/August
  return 0.35 + 2.3 * Math.exp(-0.5 * ((month - 7.4) / 1.25) ** 2);
}

function buildDistricts(now) {
  const rng = mulberry32(20260801);
  const start = new Date(now.getFullYear(), now.getMonth() - 24, 1);
  return RAW_DISTRICTS.map(([name, province, lat, lon, population, terai]) => {
    const annualRate = 1.5 + 6 * terai + rng() * 1.5; // facility-reported bites per 100k / year (simulated)
    const districtFx = 0.8 + rng() * 0.4;
    const series = [];
    for (let k = 0; k < 24 + 12; k++) {
      const d = new Date(start.getFullYear(), start.getMonth() + k, 1);
      const mu = (population / 1e5) * (annualRate / 12) * seasonal(d.getMonth() + 1) * districtFx;
      const isForecast = k >= 24;
      const noise = isForecast ? 1 : 0.8 + rng() * 0.4;
      const p50 = mu * noise;
      const width = 0.22 + 0.25 * (isForecast ? (k - 23) / 12 : 0) + 1.3 / Math.sqrt(Math.max(p50, 1));
      series.push({
        date: d.toISOString().slice(0, 7),
        actual: isForecast ? null : Math.round(p50),
        p10: isForecast ? Math.max(0, p50 * (1 - width)) : null,
        p50: isForecast ? p50 : null,
        p90: isForecast ? p50 * (1 + width * 1.25) : null,
      });
    }
    const annualBites = series.slice(12, 24).reduce((s, r) => s + r.actual, 0);
    const accessPenalty = terai > 0.5 ? 1 : 1.8;
    const deaths = Math.round(annualBites * 0.045 * accessPenalty * (0.8 + rng() * 0.4));
    const driversFor = (ym) => {
      const month = Number(ym.slice(5));
      const r = mulberry32(name.length * 1000 + month * 37 + Number(ym.slice(0, 4)));
      const monsoon = month >= 6 && month <= 9;
      return [
        ["60-day rainfall", monsoon ? 25 + Math.round(r() * 20) : -(20 + Math.round(r() * 15))],
        ["Paddy transplanting", terai > 0.5 && month >= 6 && month <= 8 ? 15 + Math.round(r() * 12) : 0],
        ["Low elevation (Terai)", Math.round(terai * 18 - 6)],
        ["Temperature (last month)", monsoon ? 8 + Math.round(r() * 6) : -(10 + Math.round(r() * 10))],
      ]
        .filter(([, v]) => v !== 0)
        .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
        .slice(0, 3);
    };
    const drivers = Object.fromEntries(series.filter((x) => x.p50 != null).map((x) => [x.date, driversFor(x.date)]));
    return {
      name, province, lat, lon, population, terai,
      series, annualBites, deaths, drivers,
      incidence: (annualBites / population) * 1e5,
      mortality: (deaths / population) * 1e5,
      cfr: annualBites ? deaths / annualBites : null,
    };
  });
}

// ---------------------------------------------------------------- state
const listeners = new Set();
export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
function emit() {
  listeners.forEach((fn) => fn());
}

function init() {
  const now = Date.now();
  const facilities = RAW_FACILITIES.map(
    ([id, name, district, province, lat, lon, type, coldChain, ventilator, minReserve, hrs, batches]) => ({
      id, name, district, province, lat, lon, type, coldChain, ventilator, minReserve,
      phone: "0xx-xxxxxx",
      lastVerifiedAt: now - hrs * HOUR,
      dataSource: "simulated",
      batches: batches.map(([product, lot, days, usable]) => ({
        id: `${product}:${lot}`, product, lot, expiresAt: now + days * DAY,
        usable, reserved: 0, quarantined: 0,
      })),
    })
  );
  // scripted cold-chain breach at Rajbiraj: liquid stock quarantined
  const raj = facilities.find((f) => f.id === "SAP-01");
  raj.batches.push({ id: "PSL:L1009", product: "PSL", lot: "L1009", expiresAt: now + 200 * DAY, usable: 0, reserved: 0, quarantined: 8 });
  raj.coldChainBreachAt = now - 5 * HOUR;

  return {
    facilities,
    districts: buildDistricts(new Date(now)),
    transfers: [],
    events: [
      { at: now - 6 * 60e3, facilityId: "KAI-07", channel: "sms", raw: "AV 0", reply: "OK Kailali STC, Lamki: 0 vials PSV recorded." },
      { at: now - 5 * HOUR, facilityId: "SAP-01", channel: "sms", raw: "TEMP FAIL", reply: "8 liquid vials quarantined pending review." },
    ],
    feedback: { searches: 412, didntHaveIt: 9 },
    demand: { ...DEFAULT_DEMAND },
    nextTransferId: 1,
  };
}

export const state = init();

export function setDemand(p) {
  Object.assign(state.demand, p);
  emit();
}

// ---------------------------------------------------------------- helpers
const toRad = (d) => (d * Math.PI) / 180;
export function haversineKm(a, b) {
  const dLat = toRad(b.lat - a.lat);
  const dLon = toRad(b.lon - a.lon);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}
// Demo has no OSRM: estimate road time from straight-line distance (flagged in the UI).
export const etaMinutes = (a, b) => (haversineKm(a, b) * 1.5) / 30 * 60;

export const isExpired = (b, now = Date.now()) => b.expiresAt <= now;
export const daysLeft = (b, now = Date.now()) => Math.floor((b.expiresAt - now) / DAY);

export function usable(f, product = null, now = Date.now()) {
  return f.batches
    .filter((b) => (!product || b.product === product) && !isExpired(b, now))
    .reduce((s, b) => s + b.usable, 0);
}
export const reserved = (f) => f.batches.reduce((s, b) => s + b.reserved, 0);
export const quarantined = (f) => f.batches.reduce((s, b) => s + b.quarantined, 0);

export function hoursSince(ts, now = Date.now()) {
  return ts ? (now - ts) / HOUR : Infinity;
}
export function freshness(f, now = Date.now()) {
  const h = hoursSince(f.lastVerifiedAt, now);
  if (h === Infinity) return "unknown";
  if (h < VERIFIED_HOURS) return "verified";
  if (h <= STALE_HOURS) return "recent";
  return "stale";
}
export function stockStatus(f) {
  const u = usable(f);
  if (f.type === "health_post" && u === 0) return "none";
  if (u === 0) return "stockout";
  if (u < f.minReserve) return "low";
  return "ok";
}

function fefo(f, product) {
  return f.batches
    .filter((b) => b.product === product && b.usable > 0 && !isExpired(b))
    .sort((a, b) => a.expiresAt - b.expiresAt);
}

function deduct(f, product, qty) {
  let left = qty;
  for (const b of fefo(f, product)) {
    const n = Math.min(left, b.usable);
    b.usable -= n;
    left -= n;
    if (!left) break;
  }
  return qty - left;
}

// expected daily vial use at a facility (district forecast split across its facilities)
export function dailyDemand(f, monthOffset = 0) {
  const d = state.districts.find((x) => x.name === f.district);
  if (!d) return 0.05;
  const row = d.series[24 + monthOffset];
  const n = state.facilities.filter((x) => x.district === f.district && x.type !== "health_post").length || 1;
  return (row.p50 * state.demand.pEnvenomed * state.demand.vialsPerCase) / 30 / n;
}

// ---------------------------------------------------------------- locator
export function locate({ lat, lon, neurotoxic = false, minCourse = 10 }) {
  const now = Date.now();
  const origin = { lat, lon };
  const rows = state.facilities
    .map((f) => {
      const eta = etaMinutes(origin, f);
      const hrs = hoursSince(f.lastVerifiedAt, now);
      const staleness = Math.min(1, hrs / STALE_HOURS);
      const lacks = neurotoxic && !f.ventilator;
      return {
        facility: f, eta, vials: usable(f), freshness: freshness(f, now), hours: hrs,
        score: eta * (1 + 0.5 * staleness) + (lacks ? 30 : 0),
      };
    })
    .filter((m) => haversineKm(origin, m.facility) <= 150);
  const eligible = rows.filter((m) => m.vials >= minCourse);
  return {
    verified: eligible.filter((m) => ["verified", "recent"].includes(m.freshness))
      .sort((a, b) => a.score - b.score).slice(0, 3),
    unconfirmed: eligible.filter((m) => ["stale", "unknown"].includes(m.freshness))
      .sort((a, b) => a.eta - b.eta).slice(0, 3),
    nearestAny: [...rows].sort((a, b) => a.eta - b.eta)[0] || null,
    routingEstimated: true,
  };
}

export const GAZETTEER = {
  tikapur: { lat: 28.528, lon: 81.118 }, lamki: { lat: 28.628, lon: 81.2 },
  dhangadhi: { lat: 28.7, lon: 80.59 }, bharatpur: { lat: 27.683, lon: 84.434 },
  ratnanagar: { lat: 27.618, lon: 84.508 }, nepalgunj: { lat: 28.05, lon: 81.617 },
  butwal: { lat: 27.7, lon: 83.448 }, birgunj: { lat: 27.012, lon: 84.877 },
  janakpur: { lat: 26.729, lon: 85.925 }, biratnagar: { lat: 26.455, lon: 87.273 },
  dharan: { lat: 26.812, lon: 87.283 }, damak: { lat: 26.66, lon: 87.7 },
  rajbiraj: { lat: 26.541, lon: 86.749 }, gulariya: { lat: 28.206, lon: 81.35 },
  mahendranagar: { lat: 28.963, lon: 80.178 }, tulsipur: { lat: 28.131, lon: 82.297 },
  pokhara: { lat: 28.21, lon: 83.985 }, dadeldhura: { lat: 29.298, lon: 80.58 },
};

// ---------------------------------------------------------------- expiry
export function expiryRisks() {
  const now = Date.now();
  const out = [];
  for (const f of state.facilities) {
    let transferableLeft = Math.max(0, usable(f) - f.minReserve);
    let consumed = 0;
    const perDay = dailyDemand(f);
    for (const b of [...f.batches].sort((a, c) => a.expiresAt - c.expiresAt)) {
      if (b.usable + b.reserved === 0) continue;
      const dl = daysLeft(b, now);
      if (dl <= 0) {
        out.push({ facility: f, batch: b, daysLeft: dl, surplus: b.usable, transferable: 0, status: "expired" });
        continue;
      }
      const demandUntil = perDay * dl;
      const use = Math.min(b.usable, Math.max(0, demandUntil - consumed));
      consumed += use;
      const surplus = Math.round(b.usable - use);
      const transferable = Math.min(surplus, transferableLeft);
      transferableLeft -= transferable;
      if (dl <= 90 || (surplus > 0 && dl < 120)) {
        out.push({ facility: f, batch: b, daysLeft: dl, expectedUse: use, surplus, transferable,
          status: dl <= 30 ? "30" : dl <= 60 ? "60" : "90" });
      }
    }
  }
  return out.sort((a, b) => a.daysLeft - b.daysLeft);
}

// ---------------------------------------------------------------- redistribution
function canStore(f, product) {
  return PRODUCTS[product].formulation === "lyophilised" || f.coldChain;
}

function emergencyFor(receiver, qty) {
  const options = [];
  for (const donor of state.facilities) {
    if (donor.id === receiver.id || hoursSince(donor.lastVerifiedAt) > STALE_HOURS) continue;
    let cap = Math.max(0, usable(donor) - donor.minReserve);
    if (!cap) continue;
    const eta = etaMinutes(donor, receiver);
    if (eta > 8 * 60) continue;
    const batches = donor.batches
      .filter((b) => b.usable > 0 && !isExpired(b) && canStore(receiver, b.product))
      .sort((a, b) => a.expiresAt - b.expiresAt);
    for (const b of batches) {
      const take = Math.min(b.usable, cap);
      if (take > 0) options.push({ eta, donor, batch: b, qty: take });
      cap -= take;
    }
  }
  options.sort((a, b) => a.eta - b.eta || a.batch.expiresAt - b.batch.expiresAt);
  const proposals = [];
  let left = qty;
  for (const o of options) {
    if (!left) break;
    const take = Math.min(o.qty, left);
    proposals.push({ donorId: o.donor.id, receiverId: receiver.id, product: o.batch.product,
      batchId: o.batch.id, expiresAt: o.batch.expiresAt, qty: take, eta: o.eta, reason: "emergency" });
    left -= take;
  }
  return { proposals, shortfall: left };
}

function expiryPreventionProposals() {
  const out = [];
  const need = new Map();
  const needOf = (f, until) => {
    if (!need.has(f.id)) {
      const days = Math.min(90, Math.max(0, (until - Date.now()) / DAY));
      need.set(f.id, Math.max(0, dailyDemand(f) * days * 2 + f.minReserve - usable(f)));
    }
    return need.get(f.id);
  };
  for (const r of expiryRisks().filter((x) => x.transferable > 0 && x.status !== "expired")) {
    let left = r.transferable;
    const receivers = state.facilities
      .filter((f) => f.id !== r.facility.id && f.type !== "health_post" && canStore(f, r.batch.product))
      .sort((a, b) => etaMinutes(r.facility, a) - etaMinutes(r.facility, b));
    for (const f of receivers) {
      if (!left) break;
      const n = Math.min(left, Math.floor(needOf(f, r.batch.expiresAt)));
      if (n <= 0) continue;
      out.push({ donorId: r.facility.id, receiverId: f.id, product: r.batch.product, batchId: r.batch.id,
        expiresAt: r.batch.expiresAt, qty: n, eta: etaMinutes(r.facility, f), reason: "expiry_prevention" });
      need.set(f.id, need.get(f.id) - n);
      left -= n;
    }
  }
  return out;
}

export function generatePlan() {
  const active = new Set(
    state.transfers.filter((t) => ["proposed", "approved", "dispatched"].includes(t.status))
      .map((t) => `${t.donorId}>${t.receiverId}>${t.batchId}`)
  );
  const fresh = [];
  for (const f of state.facilities) {
    const status = stockStatus(f);
    if (status === "stockout" || status === "low") {
      const want = Math.max(f.minReserve * 2 - usable(f), 10);
      fresh.push(...emergencyFor(f, want).proposals);
    }
  }
  fresh.push(...expiryPreventionProposals());
  let added = 0;
  for (const p of fresh) {
    const key = `${p.donorId}>${p.receiverId}>${p.batchId}`;
    if (active.has(key)) continue;
    active.add(key);
    state.transfers.push({ ...p, id: state.nextTransferId++, status: "proposed",
      code: String(1000 + Math.floor(Math.random() * 9000)),
      history: [{ at: Date.now(), status: "proposed", actor: "engine" }] });
    added++;
  }
  emit();
  return added;
}

const ALLOWED = {
  proposed: ["approved", "cancelled"],
  approved: ["dispatched", "cancelled"],
  dispatched: ["received", "failed"],
  failed: ["proposed"],
  received: [],
  cancelled: [],
};

export function advanceTransfer(id, next, actor = "you") {
  const t = state.transfers.find((x) => x.id === id);
  if (!t) throw new Error("Transfer not found");
  if (!ALLOWED[t.status].includes(next)) throw new Error(`Cannot go from ${t.status} to ${next}`);
  const fac = (fid) => state.facilities.find((f) => f.id === fid);
  const donor = fac(t.donorId);
  const recv = fac(t.receiverId);
  const batch = donor.batches.find((b) => b.id === t.batchId);

  if (next === "approved") {
    if (usable(donor) - donor.minReserve < t.qty) throw new Error("Donor would drop below its minimum reserve");
    if (!batch || batch.usable < t.qty) throw new Error("Batch no longer has enough vials");
    batch.usable -= t.qty;
    batch.reserved += t.qty;
  } else if (next === "cancelled" && t.status === "approved") {
    batch.reserved -= t.qty;
    batch.usable += t.qty;
  } else if (next === "dispatched") {
    batch.reserved -= t.qty;
  } else if (next === "received") {
    if (!canStore(recv, t.product)) throw new Error("Receiver has no 2–8 °C cold chain for liquid antivenom");
    const existing = recv.batches.find((b) => b.id === t.batchId);
    if (existing) existing.usable += t.qty;
    else recv.batches.push({ id: t.batchId, product: t.product, lot: batch.lot, expiresAt: batch.expiresAt,
      usable: t.qty, reserved: 0, quarantined: 0 });
    recv.lastVerifiedAt = Date.now();
  }
  t.status = next;
  t.history.push({ at: Date.now(), status: next, actor });
  emit();
  return t;
}

// ---------------------------------------------------------------- alerts
export function alerts() {
  const now = Date.now();
  const out = [];
  for (const f of state.facilities) {
    if (f.type === "health_post") continue;
    const u = usable(f);
    if (u === 0) out.push({ type: "STOCKOUT", severity: "urgent", facility: f, text: `${f.name} has no usable antivenom.` });
    else if (u < f.minReserve)
      out.push({ type: "STOCK_BELOW_RESERVE", severity: "high", facility: f, text: `${u} vials, below the ${f.minReserve}-vial reserve.` });
    if (hoursSince(f.lastVerifiedAt, now) > STALE_HOURS)
      out.push({ type: "STALE_REPORT", severity: "medium", facility: f,
        text: `No stock report for ${Math.round(hoursSince(f.lastVerifiedAt, now) / 24)} days.` });
    if (f.coldChainBreachAt && quarantined(f) > 0)
      out.push({ type: "COLD_CHAIN_BREACH", severity: "urgent", facility: f,
        text: `${quarantined(f)} liquid vials quarantined after TEMP FAIL.` });
  }
  for (const r of expiryRisks()) {
    if (r.status === "expired") continue;
    out.push({ type: `EXPIRY_${r.status}`, severity: r.status === "30" ? "high" : "medium", facility: r.facility,
      text: `Batch ${r.batch.lot}: ${r.batch.usable} vials expire in ${r.daysLeft} days (${r.surplus} likely unused).` });
  }
  for (const d of state.districts) {
    const next = d.series[25];
    const vials = next.p50 * state.demand.pEnvenomed * state.demand.vialsPerCase;
    const stock = state.facilities.filter((f) => f.district === d.name).reduce((s, f) => s + usable(f), 0);
    if (vials > 1.5 * stock && vials > 5)
      out.push({ type: "FORECAST_SURGE", severity: "medium", facility: null, district: d.name,
        text: `${d.name}: next month P50 need ≈ ${Math.round(vials)} vials vs ${stock} in stock.` });
  }
  const rank = { urgent: 0, high: 1, medium: 2 };
  return out.sort((a, b) => rank[a.severity] - rank[b.severity]);
}

// ---------------------------------------------------------------- SMS (demo parser)
// Mirrors core/bish_core/sms.py for the common commands. Production uses the Python parser.
const DEV = "०१२३४५६७८९";
const ALIAS = { ASV: "AV", ANTIVENOM: "AV", "एभी": "AV", "बिष": "AV", USE: "USED", "प्रयोग": "USED", "सर्प": "SNAKE" };

export function parseSms(text) {
  let t = text.replace(/[०-९]/g, (c) => String(DEV.indexOf(c))).toUpperCase().replace(/[:;,=#./]+/g, " ");
  let toks = t.split(/\s+/).filter(Boolean);
  if (!toks.length) return { error: "Empty message." };
  const glued = toks[0].match(/^([A-Z]+)(\d+)$/);
  if (glued) toks = [glued[1], glued[2], ...toks.slice(1)];
  toks = toks.filter((x) => !["VIAL", "VIALS"].includes(x));
  toks[0] = ALIAS[toks[0]] || toks[0];
  const [cmd, ...args] = toks;
  const num = (s) => (/^\d{1,4}$/.test(s || "") ? parseInt(s, 10) : null);
  switch (cmd) {
    case "AV":
    case "NEED":
      if (num(args[0]) === null || args.length > 2) return { error: `Use ${cmd} <number>.` };
      return { cmd, qty: num(args[0]), product: args[1] || null };
    case "USED":
      if (num(args[0]) === null) return { error: "Use USED <number>." };
      return { cmd, qty: num(args[0]), lot: args[1] || null };
    case "RECV": {
      if (num(args[0]) === null || args[2] !== "EXP" || !/^\d{4}$/.test(args[3] || ""))
        return { error: "Use RECV <number> <lot> EXP <MMYY>." };
      const mm = parseInt(args[3].slice(0, 2), 10);
      const yy = 2000 + parseInt(args[3].slice(2), 10);
      if (mm < 1 || mm > 12) return { error: "Expiry must be MMYY." };
      return { cmd, qty: num(args[0]), lot: args[1], expiresAt: new Date(yy, mm, 0).getTime() };
    }
    case "TEMP":
      if (args[0] === "OK" || args[0] === "FAIL") return { cmd, ok: args[0] === "OK" };
      return { error: "Send TEMP OK or TEMP FAIL." };
    case "STATUS":
    case "HELP":
      return { cmd };
    case "SNAKE":
      return args.length ? { cmd, place: text.trim().split(/\s+/).slice(1).join(" ") } : { error: "Send SNAKE <place>." };
    default:
      return { error: `Unknown command '${cmd}'.` };
  }
}

export const HELP_TEXT =
  "Bish: AV 12 | RECV 40 LOT EXP MMYY | USED 4 | TEMP OK/FAIL | NEED 20 | STATUS | SNAKE place";

export function handleSms(facilityId, text) {
  const now = Date.now();
  const p = parseSms(text);
  const f = state.facilities.find((x) => x.id === facilityId);
  let reply;
  const hhmm = new Date(now).toTimeString().slice(0, 5);
  if (p.error) reply = `Bish: could not read that. ${p.error} Send HELP.`;
  else if (p.cmd === "HELP") reply = HELP_TEXT;
  else if (p.cmd === "SNAKE") {
    const loc = GAZETTEER[p.place.toLowerCase()];
    if (!loc) reply = "Bish: place not found. Call 102 or go to the nearest hospital. No tourniquet, no cutting.";
    else {
      const r = locate(loc);
      const parts = r.verified.slice(0, 2).map((m) =>
        `${m.facility.name.split(",")[0]} ${Math.round(m.eta)}min ${m.vials} vials (${Math.max(1, Math.round(m.hours))}h ago)`);
      reply = `BISH: ${parts.join(". ") || "No verified stock nearby. Call 102"}. No tourniquet, no cutting. Go now. (SIM)`;
    }
  } else if (!f) reply = "Bish: this number is not registered to a facility.";
  else if (p.cmd === "AV") {
    const product = p.product || "PSV";
    const current = usable(f, product);
    const diff = p.qty - current;
    if (diff < 0) deduct(f, product, -diff);
    else if (diff > 0) {
      let un = f.batches.find((b) => b.id === `${product}:UNBATCHED`);
      if (!un) {
        un = { id: `${product}:UNBATCHED`, product, lot: "UNBATCHED", expiresAt: Infinity, usable: 0, reserved: 0, quarantined: 0 };
        f.batches.push(un);
      }
      un.usable += diff;
    }
    f.lastVerifiedAt = now;
    reply = `OK ${f.name}: ${p.qty} vials ${product} recorded ${hhmm}. Wrong? Reply UNDO`;
  } else if (p.cmd === "USED") {
    const moved = deduct(f, "PSV", p.qty);
    reply = `OK ${f.name}: ${moved} used, ${usable(f, "PSV")} left.`;
  } else if (p.cmd === "RECV") {
    const id = `PSV:${p.lot}`;
    const b = f.batches.find((x) => x.id === id);
    if (b) b.usable += p.qty;
    else f.batches.push({ id, product: "PSV", lot: p.lot, expiresAt: p.expiresAt, usable: p.qty, reserved: 0, quarantined: 0 });
    f.lastVerifiedAt = now;
    reply = `OK ${f.name}: received ${p.qty} PSV lot ${p.lot}.`;
  } else if (p.cmd === "TEMP") {
    if (p.ok) reply = `OK ${f.name}: cold chain OK ${hhmm}.`;
    else {
      let n = 0;
      f.batches.filter((b) => PRODUCTS[b.product].formulation === "liquid").forEach((b) => {
        n += b.usable;
        b.quarantined += b.usable;
        b.usable = 0;
      });
      f.coldChainBreachAt = now;
      reply = `Bish: ${n} liquid vials at ${f.name} quarantined pending review.`;
    }
  } else if (p.cmd === "NEED") {
    const plan = emergencyFor(f, p.qty);
    plan.proposals.forEach((pr) =>
      state.transfers.push({ ...pr, id: state.nextTransferId++, status: "proposed",
        code: String(1000 + Math.floor(Math.random() * 9000)),
        history: [{ at: now, status: "proposed", actor: "NEED sms" }] }));
    reply = `Bish: request for ${p.qty} received. ${plan.proposals.length} donor transfer(s) proposed` +
      (plan.shortfall ? `, ${plan.shortfall} short.` : ".");
  } else if (p.cmd === "STATUS") {
    reply = `Bish ${f.name}: ${usable(f)} usable, ${quarantined(f)} quarantined.`;
  }
  state.events.unshift({ at: now, facilityId, channel: "sms", raw: text, reply });
  emit();
  return reply;
}

// ---------------------------------------------------------------- data quality
export function dataQuality() {
  const now = Date.now();
  const rows = state.facilities.filter((f) => f.type !== "health_post").map((f) => {
    const h = hoursSince(f.lastVerifiedAt, now);
    const rng = mulberry32(f.id.split("").reduce((s, c) => s + c.charCodeAt(0), 0));
    const reportingRate = h > STALE_HOURS ? 0.35 + rng() * 0.3 : 0.75 + rng() * 0.25;
    const discrepancyRate = rng() * 0.18;
    const negFeedback = rng() * 0.06;
    return { facility: f, hours: h, freshness: freshness(f, now), reportingRate, discrepancyRate, negFeedback,
      reliability: reportingRate * (1 - discrepancyRate) * (1 - negFeedback) };
  });
  const verifiedShare = rows.filter((r) => r.hours <= STALE_HOURS).length / rows.length;
  return { rows: rows.sort((a, b) => a.reliability - b.reliability), verifiedShare, feedback: state.feedback };
}

export const LEADERBOARD = [
  // Back-test on the SIMULATED district panel (core/bish_core, rolling-origin CV).
  { model: "XGBoost (Poisson + calibrated quantiles)", mae: 21.66, relMae: 0.546, coverage: 0.81, peak: 0.54 },
  { model: "Poisson GLM", mae: 37.47, relMae: 0.938, coverage: 0.17, peak: 0.44 },
  { model: "Seasonal naive", mae: 41.62, relMae: 1.0, coverage: 0.3, peak: 0.24 },
];
