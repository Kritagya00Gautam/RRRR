import { useCallback, useEffect, useRef, useState } from "react";
import { browserSession, canUseFootage, footageEnvironment, markIntroPlayed } from "../lib/intro.js";
import "../styles/intro.css";


// The body lies coiled on the ground: a spiral flattened into perspective (y squashed), so the
// head can rise above it on a neck. Points run from the head end (inner, at the back) out to the
// tail (outer), so the outer rings — nearer the viewer at the front — paint over the inner ones.
const CX = 200;
const CY = 282;   // centre of the coil on the "ground"
const SQUASH = 0.5;
const HEAD_Y = 128;
const TURNS = 1.75;
const R_IN = 64;
const R_OUT = 182;
const A_END = -Math.PI / 2; // inner end at the back of the coil, where the neck rises

function coilPoints(steps = 120) {
  const pts = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps; // 0 = head end, 1 = tail
    const a = A_END + t * TURNS * 2 * Math.PI;
    const r = R_IN + t * (R_OUT - R_IN);
    pts.push([CX + r * Math.cos(a), CY + SQUASH * r * Math.sin(a)]);
  }
  return pts;
}
const toPath = (pts) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");

const PTS = coilPoints();
const COIL = toPath(PTS);
// Taper the last stretch towards the tail: [fromIndex, strokeWidth]
const TAPER = [[0, 44], [92, 38], [101, 31], [108, 24], [114, 16]].map(([from, w], k, all) => ({
  d: toPath(PTS.slice(from, (all[k + 1]?.[0] ?? PTS.length - 1) + 1)),
  w,
}));
const [NX, NY] = PTS[0];
const NECK = `M${NX.toFixed(1)} ${(NY + 4).toFixed(1)} C${NX} ${NY - 40} ${CX + 22} ${HEAD_Y + 70} ${CX} ${HEAD_Y + 30}`;

function BodyStroke({ d, w, dash }) {
  return (
    <>
      <path d={d} fill="none" stroke="#05070f" strokeWidth={w + 8} strokeLinecap="round" strokeLinejoin="round" />
      <path d={d} fill="none" stroke="#1b2236" strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" />
      <path d={d} fill="none" stroke="#f2c230" strokeWidth={w * 0.62} strokeDasharray={dash}
            strokeLinejoin="round" opacity="0.9" />
      <path d={d} fill="none" stroke="#05070f" strokeWidth={w} strokeDasharray="1.5 6" opacity="0.22" />
      <path d={d} fill="none" stroke="#fff" strokeWidth={w * 0.12} strokeLinecap="round" strokeLinejoin="round"
            opacity="0.08" transform="translate(-3 -6)" />
    </>
  );
}
const BLOTCHES = "7 9 15 11 5 14 11 8";

function SnakeArt() {
  return (
    <svg className="snake" viewBox="0 0 400 400" aria-hidden="true" focusable="false">
      <defs>
        <mask id="coil-reveal" maskUnits="userSpaceOnUse" x="-100" y="-100" width="600" height="600">
          <path className="snake__reveal" d={COIL} pathLength="1" fill="none" stroke="#fff" strokeWidth="70"
                strokeLinecap="round" strokeLinejoin="round" />
        </mask>
        <filter id="soft" x="-20%" y="-50%" width="140%" height="200%">
          <feGaussianBlur stdDeviation="14" />
        </filter>
        <radialGradient id="head-shade" cx="50%" cy="35%" r="70%">
          <stop offset="0%" stopColor="#2a3456" />
          <stop offset="100%" stopColor="#111727" />
        </radialGradient>
        <radialGradient id="mouth-shade" cx="50%" cy="40%" r="65%">
          <stop offset="0%" stopColor="#7a1a2c" />
          <stop offset="100%" stopColor="#2a0710" />
        </radialGradient>
      </defs>

      {/* ground shadow */}
      <ellipse cx={CX} cy={CY + 18} rx="205" ry="78" fill="#000" opacity="0.38" filter="url(#soft)" />

      {/* body coiled on the ground */}
      <g className="snake__coil">
        <g mask="url(#coil-reveal)">
          {TAPER.map((seg) => <BodyStroke key={seg.w} d={seg.d} w={seg.w} dash={BLOTCHES} />)}
        </g>
      </g>

      {/* raised neck */}
      <g className="snake__neck">
        <BodyStroke d={NECK} w={40} dash="6 10 12 9" />
      </g>

      {/* head, front view, held above the coil */}
      <g transform={`translate(${CX} ${HEAD_Y})`}>
        <g className="snake__head">
          <ellipse className="snake__mouth" cx="0" cy="20" rx="44" ry="31" fill="url(#mouth-shade)" />
          <path className="snake__tongue" d="M0 22 L0 56 M0 56 L-7 67 M0 56 L7 67" stroke="#e0435c"
                strokeWidth="3.2" strokeLinecap="round" fill="none" />

          <g className="snake__upper">
            <path d="M-28 14 Q-26 33 -20 46 Q-20 30 -16 14 Z" fill="#f4f2ed" />
            <path d="M28 14 Q26 33 20 46 Q20 30 16 14 Z" fill="#f4f2ed" />
            <path d="M-62 -10 C-62 -46 -26 -64 0 -64 C26 -64 62 -46 62 -10 C62 5 52 15 41 19 L-41 19 C-52 15 -62 5 -62 -10 Z"
                  fill="url(#head-shade)" stroke="#070a14" strokeWidth="3" />
            {/* carpet-python blotches */}
            <path d="M-34 -50 Q0 -36 34 -50" stroke="#f2c230" strokeWidth="7" strokeLinecap="round" fill="none" opacity="0.9" />
            <path d="M-18 -30 Q0 -22 18 -30" stroke="#f2c230" strokeWidth="5" strokeLinecap="round" fill="none" opacity="0.75" />
            <circle cx="-46" cy="-30" r="4" fill="#f2c230" opacity="0.8" />
            <circle cx="46" cy="-30" r="4" fill="#f2c230" opacity="0.8" />
            {/* eyes */}
            <g className="snake__eyes">
              <ellipse cx="-31" cy="-12" rx="10" ry="8" fill="#f2c230" />
              <ellipse cx="31" cy="-12" rx="10" ry="8" fill="#f2c230" />
              <ellipse cx="-31" cy="-12" rx="2" ry="7" fill="#070a14" />
              <ellipse cx="31" cy="-12" rx="2" ry="7" fill="#070a14" />
              <circle cx="-28" cy="-15" r="1.8" fill="#fff" opacity="0.9" />
              <circle cx="34" cy="-15" r="1.8" fill="#fff" opacity="0.9" />
            </g>
            <circle cx="-9" cy="7" r="2.2" fill="#070a14" />
            <circle cx="9" cy="7" r="2.2" fill="#070a14" />
          </g>

          <path className="snake__lower" d="M-41 19 L41 19 C33 33 16 45 0 47 C-16 45 -33 33 -41 19 Z"
                fill="#161c30" stroke="#070a14" strokeWidth="3" />
        </g>
      </g>
    </svg>
  );
}

// ---------------------------------------------------------------- real footage
// Edited excerpt of a Pixabay clip (see public/intro/CREDITS.txt). 2.2 s, played at 0.85x.
const FOOTAGE = "/intro/snake-strike.webm";
const POSTER = "/intro/snake-poster.jpg";
const LOAD_TIMEOUT_MS = 3000;  // give up on the clip and draw the snake instead (fresh loads take ~1 s)
const STRIKE_MS = 2450;        // the cut: footage freezes as the punch-in starts
const SCENE_MS = {
  svg: { full: 4000, gentle: 2900 },
  real: { full: 4000, gentle: 3000 },
};

// Full-screen bite that slams shut on the viewer after the strike.
function Fangs() {
  return (
    <svg className="bite" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="fang" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#fffdf6" />
          <stop offset="100%" stopColor="#d9d2c0" />
        </linearGradient>
      </defs>
      <g className="bite__upper">
        <path d="M0 0 H100 V20 C82 27 66 30 50 30 C34 30 18 27 0 20 Z" fill="#0b0f1c" />
        <path d="M27 26 C28.5 42 31 58 35.5 74 C36.5 60 38.5 42 40 28 Z" fill="url(#fang)" />
        <path d="M73 26 C71.5 42 69 58 64.5 74 C63.5 60 61.5 42 60 28 Z" fill="url(#fang)" />
      </g>
      <g className="bite__lower">
        <path d="M0 100 H100 V84 C82 78 66 76 50 76 C34 76 18 78 0 84 Z" fill="#0b0f1c" />
        <path d="M40 77 L43 66 L46 76.5 Z" fill="url(#fang)" />
        <path d="M60 77 L57 66 L54 76.5 Z" fill="url(#fang)" />
      </g>
    </svg>
  );
}

export default function SnakeIntro({ onDone, variant = "full" }) {
  const finished = useRef(false);
  const videoRef = useRef(null);
  // loading -> real (footage playing) | svg (drawn snake fallback)
  const [mode, setMode] = useState(() => (canUseFootage(footageEnvironment()) ? "loading" : "svg"));

  const finish = useCallback(() => {
    if (finished.current) return;
    finished.current = true;
    videoRef.current?.pause();
    markIntroPlayed(browserSession());
    onDone();
  }, [onDone]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") finish();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [finish]);

  // Wait (briefly) for the clip; if it can't play smoothly in time, draw the snake instead.
  useEffect(() => {
    if (mode !== "loading") return undefined;
    const v = videoRef.current;
    let settled = false;
    const fallback = () => {
      if (settled) return;
      settled = true;
      setMode("svg");
    };
    const start = () => {
      if (settled) return;
      settled = true;
      v.playbackRate = 0.85;
      v.play().then(() => setMode("real"), () => setMode("svg"));
    };
    const timer = setTimeout(fallback, LOAD_TIMEOUT_MS);
    v.addEventListener("canplaythrough", start);
    v.addEventListener("error", fallback);
    if (v.readyState >= 4) start();
    return () => {
      clearTimeout(timer);
      v.removeEventListener("canplaythrough", start);
      v.removeEventListener("error", fallback);
    };
  }, [mode]);

  // The sequence clock starts when a scene actually starts, not while the clip loads.
  useEffect(() => {
    if (mode === "loading") return undefined;
    const end = setTimeout(finish, SCENE_MS[mode][variant] ?? SCENE_MS[mode].full);
    const cut = mode === "real" && variant === "full"
      ? setTimeout(() => videoRef.current?.pause(), STRIKE_MS)
      : null;
    return () => {
      clearTimeout(end);
      clearTimeout(cut);
    };
  }, [mode, variant, finish]);

  const started = mode !== "loading";

  return (
    <div className={`intro intro--${variant} intro--${mode}`} onClick={finish}>
      {mode === "svg" ? (
        <div className="intro__scene" aria-hidden="true">
          <div className="intro__bg" />
          <div className="intro__stage">
            <SnakeArt />
          </div>
          <div className="intro__maw" />
          <p className="intro__mark">BISH <span>बिष</span></p>
        </div>
      ) : (
        <div className="real" aria-hidden="true">
          <div className="real__stage">
            <div className="real__reel">
              <video ref={videoRef} className="real__video" src={FOOTAGE} poster={POSTER}
                     muted playsInline preload="auto" disablePictureInPicture />
            </div>
          </div>
          <div className="real__grade" />
          <div className="real__bars"><i /><i /></div>
          {mode === "loading" && <p className="real__loading">BISH</p>}
          {mode === "real" && (
            <>
              <p className="intro__mark real__mark">BISH <span>बिष</span></p>
              <div className="real__flash" />
              <div className="real__maw" />
              <Fangs />
            </>
          )}
        </div>
      )}
      {started && (
        <div className="intro__wipe" aria-hidden="true">
          <span /><span /><span /><span /><span />
        </div>
      )}
      {/* eslint-disable-next-line jsx-a11y/no-autofocus -- the only interactive thing on screen */}
      <button type="button" className="intro__skip" autoFocus onClick={(e) => { e.stopPropagation(); finish(); }}>
        Skip intro
      </button>
    </div>
  );
}
