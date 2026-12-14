# Snake Intro + Arrival Map Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When the site opens, an original SVG snake strikes at the viewer before the sign-in page appears. After sign-in, a 3D globe flies down to the user's real location, pins them, and shows the nearest verified antivenom.

**Architecture:**
- Pure logic lives in small, unit-tested modules under `src/lib/`: intro gating, the town list, and location description.
- Two presentational components use that logic:
  - `SnakeIntro`: SVG with CSS keyframes. No new dependency.
  - `ArrivalMap`: MapLibre, loaded with a dynamic `import()` on its own route, so other pages never load it.

**Tech Stack:** React 18.3.1, Vite 5.4.11, React Router 7.18.6, maplibre-gl 6.17.0 (new), vitest 3.2.7 (new, dev only).

**Spec:** `docs/superpowers/specs/2026-11-23-snake-intro-and-arrival-map-design.md`

## Global Constraints

- `/find` never shows the intro and never loads maplibre-gl.
- `prefers-reduced-motion: reduce` skips the intro entirely, and the map uses `jumpTo` instead of `flyTo`.
- The intro plays at most once per browser session (sessionStorage key `bish.introPlayed`). A Skip button is always visible; Esc or a click also skips.
- The user's coordinates are never sent to the Bish backend or to a geocoding service. Town names come from the local list only.
- Exact pinned versions: `maplibre-gl@6.17.0`, `vitest@3.2.7`.
- Map attribution is always visible: `OpenFreeMap © OpenMapTiles © OpenStreetMap`.
- Map style URL: `https://tiles.openfreemap.org/styles/dark`, falling back to `https://tiles.openfreemap.org/styles/liberty` if the dark style fails to load.
- Palette and type come from the existing tokens in `src/styles/app.css`: `--navy`, `--yellow`, `--paper`, and `--font-display` (Archivo).

## Review Focus

1. **sessionStorage throws** (private mode, blocked storage). The intro must still play once and must not crash.
   Covered by test `shouldPlayIntro tolerates throwing storage` (Task 1).
2. **Location fix far outside Nepal** (for example London). The card must say "You're N km from Nepal", not "Near Mahendranagar".
   Covered by test `describeLocation abroad` (Task 1).
3. **No facility has verified stock** (all stale or stockout). The nearest-antivenom marker must be absent, not crash.
   Covered by test `nearestStocked returns null when nothing verified` (Task 1).
4. **Geolocation never answers** (the user ignores the prompt). After 10 s the map must fall back to the Nepal overview.
   Covered by the manual check in Task 3 step 6, because it depends on the browser.
5. **WebGL unavailable or MapLibre fails to load.** The static card with the "Enter control tower" button must still appear.
   Covered by the manual check in Task 3 step 6.

---

### Task 1: Pure logic and a test runner

**Files:**
- Modify: `frontend/package.json` (add `"test": "vitest run"`, devDependency `vitest@3.2.7`)
- Create: `frontend/src/lib/intro.js`, `frontend/src/lib/towns.js`, `frontend/src/lib/arrival.js`
- Test: `frontend/src/lib/intro.test.js`, `frontend/src/lib/arrival.test.js`

**Interfaces:**
- Produces:
  - `shouldPlayIntro({ storage, reducedMotion }): boolean`
  - `markIntroPlayed(storage): void`. Key `bish.introPlayed`; storage errors are swallowed.
  - `TOWNS: Array<{ name: string, district: string, lat: number, lon: number }>`. The 18 towns already in `store.js` `GAZETTEER`, plus their districts.
  - `nearestTown(lat, lon): { town, km }`
  - `describeLocation(lat, lon): { kind: "nepal" | "abroad", title: string, subtitle: string }`
    - nepal: `title = "Near " + town.name`, `subtitle = town.district`
    - abroad (nearest town over 150 km away): `title = "You're " + round(km) + " km from Nepal"`, `subtitle = "Outside Bish coverage"`
  - `nearestStocked(facilities, here): { facility, km } | null`. Only facilities with `status === "ok"` and `freshness` in `["verified", "recent"]` count.
  - Distances reuse `haversineKm(a, b)`, exported from `src/api/store.js`.

- [ ] **Step 1: Install vitest and add the script.**
  Run `npm install -D vitest@3.2.7 --save-exact`, then add `"test": "vitest run"` to `scripts`.

- [ ] **Step 2: Write the failing tests.**
  `intro.test.js`:
  - `plays on first visit`: `shouldPlayIntro({storage: fakeStorage(), reducedMotion: false}) === true`
  - `not after markIntroPlayed`: false once marked
  - `skipped for reduced motion`: false
  - `tolerates throwing storage`: storage whose `getItem` and `setItem` throw; `shouldPlayIntro` returns true, and `markIntroPlayed` does not throw

  `arrival.test.js`:
  - `nearestTown Tikapur`: at (28.53, 81.12), name is `"Tikapur"` and km < 2
  - `describeLocation nepal`: at (28.53, 81.12), `{kind:"nepal", title:"Near Tikapur", subtitle:"Kailali"}`
  - `describeLocation abroad`: at (51.5, -0.12) London, kind `"abroad"` and title matching `/^You're \d[\d,]* km from Nepal$/`
  - `nearestStocked picks closest verified`: two ok/verified facilities plus one closer stale one; returns the closer verified one
  - `nearestStocked returns null when nothing verified`

- [ ] **Step 3: Run the tests and confirm they fail.**
  Run `npm test`. Expected: FAIL, modules not found.

- [ ] **Step 4: Implement the three modules.**
  Format `km` for "abroad" with `toLocaleString("en")`.

- [ ] **Step 5: Run the tests and confirm they pass.**
  Run `npm test`. Expected: all 9 pass.

---

### Task 2: Snake intro

**Files:**
- Create: `frontend/src/components/SnakeIntro.jsx`, `frontend/src/styles/intro.css`
- Modify: `frontend/src/App.jsx`. `/` redirects to `/login`. `LoginRoute` renders `<SnakeIntro onDone={…}/>` over `LoginPage` while `showIntro` is true.

**Interfaces:**
- Consumes: `shouldPlayIntro`, `markIntroPlayed` (Task 1).
- Produces: `<SnakeIntro onDone: () => void />`. Calls `onDone` exactly once, when the sequence ends or on Skip, Esc, or click. Marks the intro as played before calling it.

- [ ] **Step 1: Build `SnakeIntro`.**
  A full-viewport fixed overlay (`z-index: 1000`, background `--navy`, `aria-hidden="true"`) holding one inline SVG (`viewBox="0 0 400 400"`). Groups:
  - `.coil`: a body path with a dark fill and `--yellow` band strokes
  - `.head`: a jaw-upper and jaw-lower pair with two fang paths
  - `.tongue`

  Phases, set by CSS classes on the root from timers (total 2.8 s):

  | Time | Phase | What happens |
  |---|---|---|
  | 0–0.6 s | appear | fade in; tongue flicks twice |
  | 0.6–1.4 s | uncoil | body path morphs to an S-curve; head pulls back with `cubic-bezier(.6,0,.9,.4)` |
  | 1.4–2.2 s | strike | `.head` scales 1 → 14 around the snout with `cubic-bezier(.2,.9,.1,1)`; jaws rotate apart ±28°; `filter: blur(2px)` mid-lunge |
  | 2.2–2.8 s | wipe | five yellow diagonal bars (same polygons as `Stripes`) sweep left to right; then `onDone()` |

  Skip control:
  - A focusable `<button className="intro__skip">Skip</button>`, visible top-right.
  - Clicking the overlay or pressing Esc also skips.
  - Clear all timers on unmount.

- [ ] **Step 2: Wire it into the login route.**
  - `const [showIntro] = useState(() => shouldPlayIntro({ storage: sessionStorage, reducedMotion: matchMedia("(prefers-reduced-motion: reduce)").matches }))`.
    Guard `sessionStorage` access in try/catch; `shouldPlayIntro` already tolerates a throwing storage.
  - After `onDone`, focus `#email`.

- [ ] **Step 3: Build and check by hand.**
  Run `npm run build` (expect success). Then `npm run dev` and open http://localhost:5173/:
  - the strike plays once
  - reloading does not replay it
  - Skip works
  - with DevTools "Emulate prefers-reduced-motion", it never plays
  - http://localhost:5173/find shows no intro

---

### Task 3: Arrival map

**Files:**
- Modify: `frontend/package.json` (dependency `maplibre-gl@6.17.0`)
- Create: `frontend/src/pages/ArrivalPage.jsx`, `frontend/src/styles/arrival.css`
- Modify: `frontend/src/App.jsx`
  - Add the route `/app/welcome`, inside `RequireAuth` but **outside** `AppShell`, so it is full screen.
  - After sign-in, `LoginRoute` navigates to `location.state?.from || "/app/welcome"`.

**Interfaces:**
- Consumes: `describeLocation`, `nearestStocked` (Task 1); `api.listFacilities()` (existing).
- Produces: the `/app/welcome` page. "Enter control tower →" navigates to `/app`.

- [ ] **Step 1: Install MapLibre.**
  Run `npm install maplibre-gl@6.17.0 --save-exact`.

- [ ] **Step 2: Load the map.**
  In `ArrivalPage`, inside `useEffect`:
  - `const { default: maplibregl } = await import("maplibre-gl"); await import("maplibre-gl/dist/maplibre-gl.css");`
  - Create the map with `projection: { type: "globe" }`, centre `[84.1, 28.2]`, zoom 1.5, and the dark style (switch to liberty on the style's `error` event).
  - Keep the globe slowly rotating with `easeTo` until a fix arrives.
  - If MapLibre throws (no WebGL, failed import), set `mapFailed` and render the static card only.

- [ ] **Step 3: Get the location.**
  - Call `navigator.geolocation.getCurrentPosition` with `timeout: 10000`, plus a 10 s fallback timer.
  - **On a fix:** stop the rotation, then `flyTo({ center, zoom: 11, pitch: 45, duration: 5000 })` (or `jumpTo` under reduced motion). Add a "You are here" marker: a `div.arrival-pin` with a pulsing yellow ring. Set the card from `describeLocation`.
  - **On denial or timeout:** `flyTo({ center: [84.1, 28.2], zoom: 6 })`, with card title "Location not shared" and subtitle "Showing Nepal".

- [ ] **Step 4: Show the nearest antivenom.**
  - Fetch `api.listFacilities()` and compute `nearestStocked(facilities, here)`.
  - If there is a match, add a second marker (`div.arrival-stock`) and a card line: `Nearest verified antivenom: {name} · {km} km`.

- [ ] **Step 5: Lay out the card.**
  - Bottom-left card using the existing tokens: Archivo title, the `SimBadge` component, and the primary "Enter control tower →" button.
  - Privacy note in small text: "Your location stays in this browser. Map tiles load from OpenFreeMap."
  - Remove the map in the effect cleanup.

- [ ] **Step 6: Build and check by hand.**
  Run `npm run build`. Expect success, with maplibre-gl in its own chunk, separate from the main bundle.
  Then check by hand:
  - sign in, the globe flies to you, the pin and card are right
  - block location, the map falls back to Nepal
  - ignore the prompt for 10 s, the map falls back to Nepal
  - DevTools → Rendering → "Disable WebGL" (or a forced import failure), the static card appears
  - narrow phone width
  - `/find` network log shows no maplibre request

- [ ] **Step 7: Run the unit tests again.**
  Run `npm test`. Expected: 9 passed.
