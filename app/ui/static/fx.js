// Optional motion libraries. Loaded from a pinned CDN build; if offline, the page keeps working without animation.
const GSAP_URL = 'https://cdn.jsdelivr.net/npm/gsap@3.12.5/index.js';
const THREE_URL = 'https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.min.js';

async function load(url) {
  try { return await import(url); } catch (e) { console.warn('[fx] could not load', url, e); return null; }
}

const [g, t] = await Promise.all([load(GSAP_URL), load(THREE_URL)]);

// Minimal stand-in so callers never branch on availability: jumps straight to the end state.
const noop = {
  to: (el, v) => applyEnd(el, v), from: () => ({}), fromTo: (el, _a, b) => applyEnd(el, b), set: (el, v) => applyEnd(el, v),
  timeline: () => { const tl = { to: (el, v) => (applyEnd(el, v), tl), from: () => tl, fromTo: (el, _a, b) => (applyEnd(el, b), tl), set: (el, v) => (applyEnd(el, v), tl), add: () => tl, call: (f) => (f(), tl) }; return tl; },
  killTweensOf: () => {}, utils: { toArray: (x) => Array.from(typeof x === 'string' ? document.querySelectorAll(x) : x) },
  matchMedia: () => ({ add: () => {} }),
};
function applyEnd(el, v) {
  const list = typeof el === 'string' ? document.querySelectorAll(el) : (el?.length !== undefined && !el.style ? el : [el]);
  for (const n of list) {
    if (!n) continue;
    if (n.style) {
      if (v.opacity !== undefined) n.style.opacity = v.opacity;
      if (v.autoAlpha !== undefined) { n.style.opacity = v.autoAlpha; n.style.visibility = v.autoAlpha ? 'visible' : 'hidden'; }
    } else if (typeof n === 'object') { // plain object tween (counters, uniforms): jump to the numbers
      for (const [k, val] of Object.entries(v)) if (typeof val === 'number' && k in n) n[k] = val;
    }
  }
  v.onUpdate?.(); v.onComplete?.();
  return {};
}

export const gsap = g?.gsap || g?.default || noop;
export const THREE = t;
export const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
if (reducedMotion && g) gsap.globalTimeline.timeScale(4); // keep state changes, drop most of the travel
