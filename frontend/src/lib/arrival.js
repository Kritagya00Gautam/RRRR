// Pure helpers for the post-sign-in "you are here" map.
import { haversineKm } from "../api/store.js";
import { TOWNS } from "./towns.js";

const ABROAD_KM = 150; // farther than this from every Bish town = outside Nepal coverage

export function nearestTown(lat, lon) {
  let best = null;
  for (const town of TOWNS) {
    const km = haversineKm({ lat, lon }, town);
    if (!best || km < best.km) best = { town, km };
  }
  return best;
}

export function describeLocation(lat, lon) {
  const { town, km } = nearestTown(lat, lon);
  if (km > ABROAD_KM) {
    return {
      kind: "abroad",
      title: `You're ${Math.round(km).toLocaleString("en")} km from Nepal`,
      subtitle: "Outside Bish coverage",
    };
  }
  return { kind: "nepal", title: `Near ${town.name}`, subtitle: town.district };
}

const FRESH = new Set(["verified", "recent"]);

export function nearestStocked(facilities, here) {
  let best = null;
  for (const f of facilities || []) {
    if (f.status !== "ok" || !FRESH.has(f.freshness)) continue;
    const km = haversineKm(here, f);
    if (!best || km < best.km) best = { facility: f, km };
  }
  return best;
}
