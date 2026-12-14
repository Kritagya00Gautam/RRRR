# Snake intro + "you are here" arrival map — design

Date: 2026-11-23 · Status: awaiting approval · Size: small–medium (frontend only)

## Intent

Bish is going into the owner's portfolio. It needs two first-impression moments:

1. **Opening the site:** a snake strikes at the viewer before the sign-in page appears.
2. **After sign-in:** a map flies from space down to where the user physically is and pins them, then hands off to the dashboard.

Success means the moments feel crafted and original, not like a template.

## Goals

- An original, hand-built SVG snake intro in the Bish navy/yellow palette.
- A 3D globe that flies down to the user's real location, with a "you are here" pin.
- Both look sharp at any screen size and run smoothly on a mid-range phone.

## Non-goals (for now)

- Restyling the dashboard and inner pages. That is the next step, done separately.
- IP-based location, 3D buildings, and sound.

## Anti-goals (a failure even if it "works")

- Anything that slows down the emergency page `/find`.
- An intro that can't be skipped, or that replays on every page load.
- Sending the user's coordinates to a third party for reverse geocoding.

## Constraints

- **Emergency path:** `/find` never shows the intro and never loads the map library.
- **Reduced motion:** with `prefers-reduced-motion`, the intro is skipped and the map jumps instead of flying.
- **Stack:** existing React 18 + Vite + React Router 7. No backend changes.
- **Dependency version:** pin versions at least two weeks old. The latest MapLibre (6.19.0, published 2026-11-17) is too new, so this uses **maplibre-gl 6.17.0** (2026-11-07), which supports globe projection.

## Approaches (decided)

**Snake strike**
- **Picked: A. Hand-drawn vector snake.** Inline SVG animated with CSS keyframes and the Web Animations API. Original, sharp at any size, and a few KB to download.
- Rejected: B. Zooming the existing photo. It is only 580 px wide, goes blurry, and reads as a zoom rather than a strike.
- Rejected: C. Video clip. It needs licensed footage and would load slowly on Nepali mobile data.

**Arrival map**
- **Picked: A. MapLibre 3D globe with free OpenFreeMap tiles.** No key or account needed. Adds about 250 KB compressed, loaded only after sign-in.
- Rejected: B. Leaflet flat-map zoom. It needs nothing new, but the effect is much flatter.

## Design

### 1. Snake intro (`SnakeIntro` overlay)

**Where it plays:** when the site opens. *My call:* `/` now leads to `/login`, and the intro plays over it. Today `/` goes to `/find`. Emergency users reach `/find` directly from SMS replies or QR posters, and the sign-in page keeps its "Snake-bite emergency? Find antivenom now" link at the top.

**Sequence (about 2.8 s), full-screen navy:**

1. **0–0.6 s:** a coiled snake fades in at the centre. Yellow bands on a dark body echo the photo. The tongue flicks twice.
2. **0.6–1.4 s:** the body uncoils into an S-curve and the head pulls back. Anticipation comes from a slow ease-in.
3. **1.4–2.2 s:** **the strike.** The head lunges at the camera and scales from about 1× to 14× with a fast ease-out and a slight blur on the way. The jaws open and the fangs show. The mouth's dark interior fills the screen.
4. **2.2–2.8 s:** the yellow diagonal stripes from the sign-in page sweep across and reveal it underneath.

**Rules:**
- Plays once per browser session (remembered in sessionStorage).
- A "Skip" button is always visible; Esc or a click also skips.
- Hidden from screen readers (`aria-hidden`). Focus lands on the sign-in form afterwards.
- With reduced motion, the intro is skipped entirely.

### 2. Arrival map (`ArrivalMap`, route `/app/welcome`)

**When it shows:** after a successful sign-in, navigation goes to `/app/welcome` instead of straight to the dashboard. It shows once per sign-in; later visits to `/app` go straight to the dashboard.

**Sequence:**

1. **Start:** a full-screen dark globe, slowly rotating, at zoom about 1.5 over South Asia, with the caption "Locating you…". The browser asks for location permission.
2. **On a GPS fix:**
   - A `flyTo` of about 5 s down to the user, ending at zoom 11 with a slight pitch.
   - A pulsing navy/yellow "You are here" pin drops in.
   - A card reads: "Near **Tikapur**, Kailali" (the nearest town from Bish's own town list). If the user is outside Nepal, it reads "You're 1,240 km from Nepal".
   - A second marker shows the **nearest facility with verified antivenom**, with its distance. This uses data already on the dashboard (the demo store or `/api/v1/facilities`).
3. **If permission is denied, location is unavailable, or 10 s pass:** fly to a Nepal overview with "Location not shared".
4. **To leave:** an "Enter control tower →" button goes to `/app`. *My call:* no automatic redirect, so portfolio viewers can take it in.

**Details:**
- MapLibre and its CSS are loaded with a dynamic `import()` on this route only.
- Style: OpenFreeMap `dark` if it exists, otherwise `liberty` tinted with the Bish palette.
- Attribution is always shown: "OpenFreeMap © OpenMapTiles © OpenStreetMap".
- **Privacy:**
  - Coordinates stay in the browser and are not sent to the Bish backend.
  - The town name comes from the local list (no reverse-geocoding call).
  - Map tiles for the user's area are still downloaded from OpenFreeMap, which therefore sees the rough area. This is noted on the screen.
- If MapLibre fails to load or WebGL is unavailable, a static card shows the same text plus the "Enter" button.

## Left to the builder

- The exact SVG paths and easing curves, tuned by eye in the browser.
- The pin's pulse styling and the card layout, using the existing tokens in `styles/app.css`.

## Verification

- `npm run build` passes.
- Manual browser check of each case:
  - first visit, then reload (no replay)
  - Skip
  - reduced motion
  - location allowed, denied, and timed out
  - narrow phone width
  - `/find` loads without the intro and without MapLibre in its network requests
