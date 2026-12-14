import { describe, expect, test } from "vitest";
import { canUseFootage, introVariant, markIntroPlayed, shouldPlayIntro } from "./intro.js";

function fakeStorage() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
  };
}

const throwingStorage = {
  getItem() {
    throw new Error("SecurityError");
  },
  setItem() {
    throw new Error("SecurityError");
  },
};

describe("intro gating", () => {
  test("plays on first visit", () => {
    expect(shouldPlayIntro({ storage: fakeStorage(), path: "/login" })).toBe(true);
  });

  test("not after markIntroPlayed", () => {
    const s = fakeStorage();
    markIntroPlayed(s);
    expect(shouldPlayIntro({ storage: s, path: "/login" })).toBe(false);
  });

  test("still plays when the device asks for reduced motion", () => {
    // everyone who opens the site sees the snake; reduced motion only changes the variant
    expect(shouldPlayIntro({ storage: fakeStorage(), path: "/login", reducedMotion: true })).toBe(true);
  });

  test("plays when the site is opened on an app page too", () => {
    expect(shouldPlayIntro({ storage: fakeStorage(), path: "/app" })).toBe(true);
  });

  test("never on the emergency page", () => {
    expect(shouldPlayIntro({ storage: fakeStorage(), path: "/find" })).toBe(false);
    expect(shouldPlayIntro({ storage: fakeStorage(), path: "/find/" })).toBe(false);
  });

  test("tolerates throwing storage", () => {
    expect(shouldPlayIntro({ storage: throwingStorage, path: "/login" })).toBe(true);
    expect(() => markIntroPlayed(throwingStorage)).not.toThrow();
  });
});

describe("real footage or drawn snake", () => {
  const ok = { saveData: false, effectiveType: "4g", canPlayWebm: true };

  test("uses the real footage on a normal connection", () => {
    expect(canUseFootage(ok)).toBe(true);
  });

  test("unknown connection info still tries the footage", () => {
    expect(canUseFootage({ canPlayWebm: true })).toBe(true);
  });

  test("falls back when the browser can't play WebM", () => {
    expect(canUseFootage({ ...ok, canPlayWebm: false })).toBe(false);
  });

  test("respects data saver", () => {
    expect(canUseFootage({ ...ok, saveData: true })).toBe(false);
  });

  test("skips the 1.4 MB clip on slow mobile connections", () => {
    for (const effectiveType of ["slow-2g", "2g", "3g"]) {
      expect(canUseFootage({ ...ok, effectiveType })).toBe(false);
    }
  });
});

describe("intro variant", () => {
  test("full strike normally", () => {
    expect(introVariant(false)).toBe("full");
  });

  test("gentle (no lunge, no shake) under reduced motion", () => {
    expect(introVariant(true)).toBe("gentle");
  });
});
