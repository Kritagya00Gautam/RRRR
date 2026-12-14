import { beforeEach, describe, expect, it } from "vitest";
import { DEMO_PASSWORD, demoLogin, demoSignup } from "./client.js";

// Minimal localStorage so locally created demo accounts persist between calls.
beforeEach(() => {
  const mem = new Map();
  globalThis.localStorage = {
    getItem: (k) => (mem.has(k) ? mem.get(k) : null),
    setItem: (k, v) => mem.set(k, String(v)),
    removeItem: (k) => mem.delete(k),
  };
});

describe("offline demo sign-in", () => {
  it("rejects a random email and password (used to sign in as provincial officer)", async () => {
    await expect(demoLogin("random@gmail.com", "whatever123")).rejects.toThrow("incorrect");
  });

  it("rejects a demo account with the wrong password", async () => {
    await expect(demoLogin("officer@bish.demo", "nope")).rejects.toThrow("incorrect");
  });

  it("signs in a demo account with the demo password and keeps its role", async () => {
    const { user } = await demoLogin("Officer@Bish.demo ", DEMO_PASSWORD);
    expect(user.role).toBe("provincial_officer");
  });

  it("creates read-only accounts that can then sign in, only with the right password", async () => {
    const { user } = await demoSignup("Ram", "ram@gmail.com", "longenough");
    expect(user.role).toBe("viewer");
    expect((await demoLogin("ram@gmail.com", "longenough")).user.role).toBe("viewer");
    await expect(demoLogin("ram@gmail.com", "wrong-password")).rejects.toThrow("incorrect");
    await expect(demoSignup("Ram", "ram@gmail.com", "longenough")).rejects.toThrow("already exists");
  });
});
