import { describe, expect, test } from "vitest";
import { describeLocation, nearestStocked, nearestTown } from "./arrival.js";

const TIKAPUR = [28.53, 81.12];

describe("nearestTown", () => {
  test("nearestTown Tikapur", () => {
    const { town, km } = nearestTown(...TIKAPUR);
    expect(town.name).toBe("Tikapur");
    expect(km).toBeLessThan(2);
  });
});

describe("describeLocation", () => {
  test("describeLocation nepal", () => {
    expect(describeLocation(...TIKAPUR)).toEqual({ kind: "nepal", title: "Near Tikapur", subtitle: "Kailali" });
  });

  test("describeLocation abroad", () => {
    const d = describeLocation(51.5, -0.12); // London
    expect(d.kind).toBe("abroad");
    expect(d.title).toMatch(/^You're \d[\d,]* km from Nepal$/);
    expect(d.subtitle).toBe("Outside Bish coverage");
  });
});

describe("nearestStocked", () => {
  const here = { lat: 28.53, lon: 81.12 };
  const fac = (id, lat, lon, status, freshness) => ({ id, name: id, lat, lon, status, freshness });

  test("nearestStocked picks closest verified", () => {
    const list = [
      fac("far-ok", 28.7, 80.59, "ok", "verified"),
      fac("near-ok", 28.63, 81.2, "ok", "recent"),
      fac("closest-stale", 28.531, 81.121, "ok", "stale"),
      fac("closest-out", 28.532, 81.122, "stockout", "verified"),
    ];
    const r = nearestStocked(list, here);
    expect(r.facility.id).toBe("near-ok");
    expect(r.km).toBeGreaterThan(5);
    expect(r.km).toBeLessThan(20);
  });

  test("nearestStocked returns null when nothing verified", () => {
    const list = [fac("a", 28.6, 81.2, "ok", "stale"), fac("b", 28.7, 80.6, "low", "verified")];
    expect(nearestStocked(list, here)).toBeNull();
  });
});
