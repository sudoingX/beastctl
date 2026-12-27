'use strict';
/* Colors for the keys, the eye and the base light.
   An effect is a function of one lamp and where we are in its loop:
   (l, q, p) => [r, g, b], 0 to 255. l has x and y in mm (and rim for the base),
   q runs 0 to 1 over loop seconds, p is the layer. Every effect ends where it
   starts, so a layer can be baked into a short clip and played forever. */

const rgbOf = hex => [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
const hexOf = c => '#' + c.map(v => Math.round(clamp(v, 0, 255)).toString(16).padStart(2, '0')).join('');
const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
const dim = (c, k) => c.map(v => v * k);
const hue = h => [0, 2, 1].map(n => { const k = ((h % 1 + 1) % 1 * 6 + n * 2) % 6; return 255 * clamp(Math.abs(k - 3) - 1, 0, 1); });
const noise = (a, b) => { const s = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return s - Math.floor(s); };
const pulse = q => Math.exp(-(((q % 1 + 1) % 1 - .12) ** 2) / .003) + .7 * Math.exp(-(((q % 1 + 1) % 1 - .32) ** 2) / .004);

const frac = v => v - Math.floor(v);
const LIGHTS = {
  still: {label: 'Still', still: true, at: (l, q, p) => p.A},
  gradient: {label: 'Gradient', still: true, two: true, at: (l, q, p) => mix(p.A, p.B, clamp((l.x - 20) / 360, 0, 1))},
  breathe: {label: 'Breathe', loop: 4, at: (l, q, p) => dim(p.A, .06 + .94 * (.5 - .5 * Math.cos(q * TAU)))},
  heartbeat: {label: 'Heartbeat', loop: 1.5, at: (l, q, p) => dim(p.A, .07 + .93 * Math.min(1, pulse(q)))},
  cycle: {label: 'Cycle', loop: 12, free: true, at: (l, q) => hue(q)},
  rainbow: {label: 'Rainbow', loop: 6, free: true, at: (l, q) => hue((l.rim === undefined ? l.x / 400 + l.y / 1400 : l.rim / RIM) - q)},
  wave: {label: 'Wave', loop: 3.3, two: true, at: (l, q, p) => mix(p.B, p.A, (.5 + .5 * Math.sin(((l.rim === undefined ? l.x / 400 : l.rim / RIM * 2) - q) * TAU)) ** 1.6)},
  ripple: {label: 'Ripple', loop: 2, two: true, at: (l, q, p) => mix(p.B, p.A, Math.max(0, 1 - Math.abs(frac(Math.hypot(l.x - 175, (l.y - 118) * 1.4) / 130 - q) - .5) * 4))},
  rain: {label: 'Rain', loop: 7, two: true, at: (l, q, p) => { const c = Math.floor(l.x / 15), d = frac(q * (3 + Math.floor(noise(c, 3) * 4)) + noise(c, 9)) * 285 + 30 - l.y; return mix(p.B, p.A, d >= 0 && d < 62 ? (1 - d / 62) ** 1.3 : 0); }},
  stars: {label: 'Stars', loop: 12.8, two: true, at: (l, q, p) => { const s = q * 4 + noise(l.x, l.y) * 7, n = Math.floor(s) % 4; return mix(p.B, p.A, noise(l.x * .7 + n, l.y) > .62 ? Math.sin(frac(s) * Math.PI) ** 2 : 0); }},
  fire: {label: 'Fire', loop: 4, two: true, at: (l, q, p) => { const n = Math.floor(q * 36 + 1e-6) % 36, c = Math.floor(l.x / 17), h = clamp((l.y - 50) / 125, 0, 1), f = .5 * noise(c, n) + .5 * noise(c + 40, (n + 1) % 36), k = clamp(h * 1.05 + f * .75 - .55, 0, 1); return dim(mix(p.A, p.B, clamp(k * 1.5 - .5, 0, 1)), Math.min(1, k * 1.5)); }},
  chase: {label: 'Chase', loop: 2.6, two: true, at: (l, q, p) => { const d = frac(q - (l.rim ?? 0) / RIM); return mix(p.B, p.A, d < .4 ? (1 - d / .4) ** 1.5 : 0); }},
};
LIGHTS.custom = {label: 'Yours', loop: 1, custom: true, at: () => [0, 0, 0]};      // plays p.clip, see import.js
const LAYERS = {
  keys: {label: 'Keys', part: 'Every key on its own', fx: ['still', 'gradient', 'breathe', 'heartbeat', 'cycle', 'rainbow', 'wave', 'ripple', 'rain', 'stars', 'fire'], lamps: KEYS},
  eye: {label: 'Eye', part: 'The ROG logo on the lid', fx: ['still', 'breathe', 'heartbeat', 'cycle'], lamps: [{id: EYE_LAMP, x: 200, y: 0}]},
  base: {label: 'Base', part: 'The light under the laptop, 12 zones', fx: ['still', 'gradient', 'breathe', 'heartbeat', 'cycle', 'rainbow', 'wave', 'chase'], lamps: BASE},
};
const layer = (fx, a, b = '#000000', level = 100, speed = 0) => ({on: true, fx, a, b, level, speed, paint: {}});
const offLayer = (a = '#ffffff') => ({...layer('still', a), on: false});

/* Bake one layer into a loop: n frames of (lamps x 3) bytes. The page draws these
   bytes and the laptop plays the same ones. */
const LIGHT_FPS = 20, LIGHT_MAX = 1200;                  // same limit as server.py
const unpacked = new WeakMap(), clipBytes = c => { if (!unpacked.has(c)) unpacked.set(c, unb64(c.data)); return unpacked.get(c); };
function bakeLayer(key, p) {
  if (p.fx === 'custom' && p.clip && p.on) {
    const {n, fps} = p.clip, ids = LAYERS[key].lamps, data = Uint8Array.from(clipBytes(p.clip), v => Math.round(v * p.level / 100));
    ids.forEach((l, i) => { if (p.paint[l.id]) { const c = dim(rgbOf(p.paint[l.id]), p.level / 100).map(Math.round); for (let f = 0; f < n; f++) data.set(c, (f * ids.length + i) * 3); } });
    return {n, fps: n > 1 ? clamp(fps * 2 ** (p.speed / 10), .1, 60) : 1, data};
  }
  const lamps = LAYERS[key].lamps, fx = LIGHTS[p.fx] || LIGHTS.still, k = p.on ? p.level / 100 : 0, secs = (fx.loop || 1) / 2 ** (p.speed / 10);
  const n = !k || fx.still ? 1 : clamp(Math.round(secs * LIGHT_FPS), 2, LIGHT_MAX), data = new Uint8Array(n * lamps.length * 3), q = {...p, A: rgbOf(p.a), B: rgbOf(p.b)};
  if (k) for (let f = 0, o = 0; f < n; f++) for (const l of lamps) { const c = p.paint[l.id] ? rgbOf(p.paint[l.id]) : fx.at(l, f / n, q); for (let i = 0; i < 3; i++) data[o++] = Math.round(clamp(c[i] * k, 0, 255)); }
  return {n, fps: n > 1 ? n / secs : 1, data};
}
const bakeLook = look => Object.fromEntries(Object.keys(LAYERS).map(k => [k, bakeLayer(k, look[k])]));
// All 117 lamps at time t, out of a baked look.
function lampsAt(baked, t, out) {
  for (const [key, L] of Object.entries(LAYERS)) { const c = baked[key], m = L.lamps.length * 3, f = c.n > 1 ? Math.floor(t * c.fps + 1e-6) % c.n : 0; out.set(c.data.subarray(f * m, f * m + m), L.lamps[0].id * 3); }
  return out;
}

/* Key press effects, drawn over whatever the keys are doing. dist in mm, age in
   seconds. The laptop does the same math, see react() in server.py. */
const REACT = {fade: {label: 'Fade', life: .7}, ripple: {label: 'Ripple', life: 1.1}, glow: {label: 'Glow', life: .9}};
function reactAt(fx, dist, age) {
  const life = REACT[fx].life; if (age < 0 || age >= life) return 0;
  if (fx === 'fade') return dist < 1 ? (1 - age / life) ** 1.4 : 0;
  if (fx === 'glow') return Math.exp(-((dist / 26) ** 2)) * (1 - age / life) ** 1.4;
  return Math.max(0, 1 - Math.abs(dist - age * 260) / 17) * (1 - age / life);
}
function drawPresses(out, react, hits, now) {
  const c = rgbOf(react.color);
  for (const k of KEYS) { let s = 0; for (const h of hits) s = Math.max(s, reactAt(react.fx, Math.hypot(k.x - h.x, k.y - h.y), (now - h.at) / 1000)); if (s > 0) for (let i = 0; i < 3; i++) out[k.id * 3 + i] = Math.round(out[k.id * 3 + i] * (1 - s) + c[i] * s); }
}

const SWATCHES = ['#ffffff', '#ffd9a8', '#ff2a1f', '#ff7a18', '#ffc21a', '#2bff5e', '#00e5c8', '#1ea7ff', '#3b4dff', '#a14bff', '#ff3fb4', '#000000'];

/* ------------------------------------------------------------------ scenes
   A scene is the whole laptop at once. lid is a design id, or null for dark. */
const SCENES = {
  'stealth': {name: 'Stealth', note: 'Everything off', lid: null, keys: offLayer(), eye: offLayer(), base: offLayer()},
  'night': {name: 'Night desk', note: 'Dim red keys, nothing else', lid: null, keys: layer('still', '#ff2a1f', '#000000', 35), eye: offLayer(), base: offLayer()},
  'white': {name: 'White desk', note: 'Clean and bright', lid: 'sparkle', keys: layer('still', '#ffffff'), eye: layer('still', '#ffffff'), base: layer('still', '#ffd9a8', '#000000', 60)},
  'scarlet': {name: 'Scarlet', note: '', lid: 'comet', keys: layer('wave', '#ff2a1f', '#3a0400'), eye: layer('heartbeat', '#ff2a1f'), base: layer('chase', '#ff2a1f', '#200200')},
  'ocean': {name: 'Deep ocean', note: '', lid: 'ripple', keys: layer('ripple', '#00e5c8', '#04145c'), eye: layer('breathe', '#00e5c8'), base: layer('gradient', '#1ea7ff', '#00e5c8')},
  'terminal': {name: 'Terminal', note: '', lid: 'code-stream', keys: layer('rain', '#2bff5e', '#011c06'), eye: layer('still', '#2bff5e'), base: layer('still', '#2bff5e', '#000000', 45)},
  'neural': {name: 'Neural', note: '', lid: 'net', keys: layer('wave', '#a14bff', '#1430c8'), eye: layer('breathe', '#a14bff'), base: layer('wave', '#ff3fb4', '#2a10a0')},
  'ember': {name: 'Ember', note: '', lid: 'plasma', keys: layer('fire', '#ff3a08', '#ffc21a'), eye: layer('breathe', '#ff7a18'), base: layer('breathe', '#ff5a10')},
  'cruise': {name: 'Night drive', note: '', lid: 'bars', keys: layer('gradient', '#ff3fb4', '#1ea7ff'), eye: layer('still', '#ff3fb4'), base: layer('gradient', '#1ea7ff', '#ff3fb4')},
  'starlight': {name: 'Starlight', note: '', lid: 'rain', keys: layer('stars', '#ffffff', '#060b2e'), eye: layer('still', '#3b4dff'), base: layer('still', '#1a24a8')},
  'spectrum': {name: 'Spectrum', note: '', lid: 'breathe', keys: layer('rainbow', '#ffffff'), eye: layer('cycle', '#ffffff'), base: layer('rainbow', '#ffffff')},
  'gpu': {name: 'Full load', note: '', lid: 'gpu', keys: layer('heartbeat', '#ff7a18'), eye: layer('heartbeat', '#ff2a1f'), base: layer('chase', '#ff7a18', '#3a0400', 100, 6)},
};
const SUDO_SCENES = {
  'sudo-hermes': {name: 'Hermes gold', note: 'By sudo', lid: 'hermes-sudo', keys: layer('gradient', '#ffc21a', '#ff7a18'), eye: layer('breathe', '#ffc21a'), base: layer('still', '#ff9a1a', '#000000', 70)},
  'sudo-agent': {name: 'Agentic', note: 'By sudo', lid: 'sudo-agentic', keys: layer('wave', '#00e5c8', '#0a1a5c'), eye: layer('still', '#00e5c8'), base: layer('chase', '#1ea7ff', '#041038')},
};
