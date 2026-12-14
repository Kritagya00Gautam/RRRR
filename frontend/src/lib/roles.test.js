import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it } from "vitest";
import { demoRequire } from "../api/client.js";
import { CAN, can } from "./roles.js";

describe("roles", () => {
  it("match the server's CAN table exactly (backend/bish_api/security.py)", () => {
    const py = readFileSync(new URL("../../../backend/bish_api/security.py", import.meta.url), "utf8");
    const block = py.slice(py.indexOf("CAN = {"), py.indexOf("}\n", py.indexOf("CAN = {")));
    const server = {};
    for (const [, cap, roles] of block.matchAll(/"(\w+)":\s*\{([^}]*)\}/g)) {
      server[cap] = [...roles.matchAll(/"(\w+)"/g)].map((m) => m[1]).sort();
    }
    const client = Object.fromEntries(Object.entries(CAN).map(([k, v]) => [k, [...v].sort()]));
    expect(client).toEqual(server);
  });

  it("viewers read but cannot plan", () => {
    expect(can("viewer", "read_dashboard")).toBe(true);
    expect(can("viewer", "plan")).toBe(false);
    expect(can(undefined, "read_dashboard")).toBe(false);
  });
});

describe("offline demo enforces roles", () => {
  let mem;
  beforeEach(() => {
    mem = new Map();
    globalThis.sessionStorage = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
  });
  const signedInAs = (role) => mem.set("bish.user", JSON.stringify({ role }));

  it("blocks a viewer from planning, with the server's wording", () => {
    signedInAs("viewer");
    expect(() => demoRequire("plan")).toThrow("Your role (viewer) cannot do this.");
    expect(() => demoRequire("read_dashboard")).not.toThrow();
  });

  it("lets an officer plan and blocks a signed-out visitor", () => {
    signedInAs("provincial_officer");
    expect(() => demoRequire("plan")).not.toThrow();
    mem.clear();
    expect(() => demoRequire("read_dashboard")).toThrow("signed out");
  });
});
