// Whether the snake intro should play: once per browser session, for everyone who opens the
// site — except on the emergency page, where nothing may stand between a family and the answer.
// Reduced motion doesn't skip it; it picks the gentle variant (see introVariant).
const KEY = "bish.introPlayed";

export function shouldPlayIntro({ storage, path = "/" }) {
  if (/^\/find(\/|$)/.test(path)) return false;
  try {
    return storage?.getItem(KEY) !== "1";
  } catch {
    return true; // storage blocked (private mode): play, but we can't remember it
  }
}

// "full": the strike at the camera. "gentle": the snake coils, rears and hisses, but no lunge or
// screen shake — the motion that can make people with vestibular disorders unwell.
export function introVariant(reducedMotion) {
  return reducedMotion ? "gentle" : "full";
}

// The real-footage intro is a 1.4 MB WebM clip. Use it unless the person is saving data, is on a
// slow mobile connection, or the browser can't play it; otherwise the drawn SVG snake plays.
const SLOW = new Set(["slow-2g", "2g", "3g"]);
export function canUseFootage({ saveData = false, effectiveType, canPlayWebm }) {
  return Boolean(canPlayWebm) && !saveData && !SLOW.has(effectiveType);
}

export function footageEnvironment() {
  try {
    const c = navigator.connection || {};
    const v = document.createElement("video");
    return {
      saveData: Boolean(c.saveData),
      effectiveType: c.effectiveType,
      canPlayWebm: v.canPlayType('video/webm; codecs="vp9"') !== "",
    };
  } catch {
    return { canPlayWebm: false };
  }
}

// Browser accessors (kept tiny so the logic above stays unit-testable without a DOM).
export function browserSession() {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function prefersReducedMotion() {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

export function markIntroPlayed(storage) {
  try {
    storage?.setItem(KEY, "1");
  } catch {
    /* storage blocked: nothing to remember */
  }
}
