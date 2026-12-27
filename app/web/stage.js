'use strict';
/* Draws the laptop: the lid from behind and the keyboard deck from above, both
   at the same scale, in lid artwork pixels. Three canvases:
   #body   the parts that do not light up
   #deck   keys, eye, base glow (2D, redrawn when a color changes)
   #light  the 810 lid LEDs through their holes (WebGL) */

const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const view = $('#view'), cb = $('#body'), cd = $('#deck'), cl = $('#light'), g2 = cb.getContext('2d'), gd = cd.getContext('2d');
const deckStatic = document.createElement('canvas'), gs = deckStatic.getContext('2d');
const gl = cl.getContext('webgl', {alpha: true, premultipliedAlpha: true, antialias: false, preserveDrawingBuffer: true});
const prog = gl && (() => {
  const mk = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(o)); return o; };
  const p = gl.createProgram();
  gl.attachShader(p, mk(gl.VERTEX_SHADER, `attribute vec2 at; attribute vec2 lum; uniform vec3 cam; uniform vec2 res; uniform float size, soft0; varying vec2 v;
    void main(){ v=lum; vec2 q=(at*cam.z+cam.xy)/res*2.-1.; gl_Position=vec4(q.x,-q.y,0,1); gl_PointSize=size*(soft0>.5?1.:1.+.55*min(1.,lum.x+lum.y)); }`));
  gl.attachShader(p, mk(gl.FRAGMENT_SHADER, `precision highp float; uniform float expo, soft, gain; varying vec2 v;
    void main(){ float r=length(gl_PointCoord-.5)*2.; if(r>1.||v.x+v.y<=0.) discard;
      vec3 L=v.x*vec3(.97,1.,.99)+v.y*vec3(.74,.85,1.);
      vec3 c=pow(1.-exp(-L*expo),vec3(1./2.2));
      float a=soft>.5 ? pow(1.-r,2.2)*gain : smoothstep(1.,.55,r)*gain;
      // Alpha has to cover the color: real GPU compositors clamp rgb to alpha, headless ones do not.
      c*=a; gl_FragColor=vec4(c,max(c.r,max(c.g,c.b))); }`));
  gl.linkProgram(p); gl.useProgram(p); return p;
})();
const U = n => gl.getUniformLocation(prog, n), A = n => gl.getAttribLocation(prog, n);
const buf = data => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW); return b; };
const holeLum = new Float32Array(HOLES.length * 2), ledLum = new Float32Array(N * 2);
let uni, holeAt, ledAt, holeB, ledB;
if (gl) {
  uni = {cam: U('cam'), res: U('res'), size: U('size'), expo: U('expo'), soft: U('soft'), soft0: U('soft0'), gain: U('gain')};
  holeAt = buf(new Float32Array(HOLES.flat())); ledAt = buf(new Float32Array(LED.flatMap(l => [l.x, l.y]))); holeB = buf(holeLum); ledB = buf(ledLum);
  gl.enableVertexAttribArray(A('at')); gl.enableVertexAttribArray(A('lum')); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
}

/* ------------------------------------------------------------------ camera */
const cam = {z: 1, x: 0, y: 0, mode: 'all'}, D = {x: 0, y: 0};       // D: where the deck's back left corner is
let dpr = 1, room = .22, dirty = true, deckDirty = true;
const GAP = 520, dx = x => D.x + x * MM, dy = y => D.y + y * MM;
function fit(mode = cam.mode || 'all') {
  const w = view.clientWidth, h = view.clientHeight; if (!w || !h) return;
  const wide = w / h > 1.25; D.x = wide ? W + GAP : -(DECK_W * MM - W) / 2; D.y = wide ? (H - DECK_H * MM) / 2 : H + GAP - 60;
  const m = 340, box = {
    all: [-90, wide ? -230 : -90, D.x + DECK_W * MM + m, wide ? H + 230 : D.y + DECK_H * MM + m], lid: [-90, -90, W + 90, H + 90],
    deck: [D.x - m, D.y - m, D.x + DECK_W * MM + m, D.y + DECK_H * MM + m], close: [900, 950, 2180, 1900]}[mode];
  if (mode === 'all' && !wide) { box[0] = -m; box[2] = W + m; }
  cam.mode = mode; cam.z = Math.min(w / (box[2] - box[0]), h / (box[3] - box[1])); cam.x = (w - (box[0] + box[2]) * cam.z) / 2; cam.y = (h - (box[1] + box[3]) * cam.z) / 2;
  $$('#zoom button').forEach(x => x.setAttribute('aria-pressed', x.dataset.z === mode)); drawBody();
}
const world = e => { const b = view.getBoundingClientRect(); return [(e.clientX - b.left - cam.x) / cam.z, (e.clientY - b.top - cam.y) / cam.z]; };

// What is under a point: a lid LED, the eye, a key, a base zone, or nothing.
function pick(x, y) {
  let b = null, d = 62 ** 2; for (const l of LED) { const q = (l.x - x) ** 2 + ((l.y - y) * 1.25) ** 2; if (q < d) { d = q; b = l; } }
  if (b) return {layer: 'lid', led: b};
  if (x > 2380 && x < 3420 && y > 680 && y < 1270) return {layer: 'eye', id: EYE_LAMP};
  if (x > 0 && x < W && y > 0 && y < H) return {layer: 'lid'};
  const mx = (x - D.x) / MM, my = (y - D.y) / MM;
  for (const k of KEYS) if (Math.abs(mx - k.x) < k.w / 2 + 1.2 && Math.abs(my - k.y) < k.h / 2 + 1.4) return {layer: 'keys', id: k.id, key: k};
  if (mx > -40 && mx < DECK_W + 40 && my > -40 && my < DECK_H + 40 && (mx < 5 || my < 5 || mx > DECK_W - 5 || my > DECK_H - 5)) {
    const px = clamp(mx, 0, DECK_W), py = clamp(my, 0, DECK_H), rim = rimOf(mx < 5 ? 0 : mx > DECK_W - 5 ? DECK_W : px, my < 5 ? 0 : my > DECK_H - 5 ? DECK_H : py);
    return {layer: 'base', id: BASE.reduce((a, q) => gapOnRim(q.rim, rim) < gapOnRim(a.rim, rim) ? q : a).id};
  }
  return mx > 0 && mx < DECK_W && my > 0 && my < DECK_H ? {layer: 'keys'} : null;
}
const gapOnRim = (a, b) => { const d = Math.abs(a - b) % RIM; return Math.min(d, RIM - d); };

/* ------------------------------------------------------- parts that stay dark */
function at1000(s) { const q = new Path2D(); q.addPath(new Path2D(s), new DOMMatrix([1.0742, 0, 0, 1.0742, 2350, 650])); return q; }
const EYE = ['M62 294Q150 385 242 449Q150 432 112 398Q86 360 62 294Z',
  'M188 322Q290 375 330 374Q480 235 610 125Q740 70 917 79Q820 108 700 170Q520 285 370 410Q312 452 338 490Q360 522 396 558Q300 520 255 435Q225 380 188 322Z',
  'M355 461Q560 325 700 230Q800 180 962 156Q955 188 942 203Q820 255 700 310Q560 380 450 456Q560 495 640 497Q700 494 730 450Q765 400 784 348Q690 372 586 404Q700 328 923 246Q880 350 780 490Q720 556 670 556Q520 545 355 461Z'].map(at1000);
const grey = v => { const q = Math.round(v); return `rgb(${q},${q},${Math.round(q * 1.05)})`; };
function drawBody() {
  const w = view.clientWidth, h = view.clientHeight; dpr = Math.min(devicePixelRatio || 1, 2);
  for (const c of [cb, cd, cl, deckStatic]) if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  const s = cam.z * dpr, a = room, tf = g => g.setTransform(s, 0, 0, s, cam.x * dpr, cam.y * dpr);
  g2.setTransform(1, 0, 0, 1, 0, 0); g2.fillStyle = grey(9 + a * 40); g2.fillRect(0, 0, cb.width, cb.height); tf(g2);
  const lid = g2.createLinearGradient(0, 0, W, H); lid.addColorStop(0, grey(15 + a * 92)); lid.addColorStop(.5, grey(13 + a * 74)); lid.addColorStop(1, grey(11 + a * 56));
  g2.fillStyle = lid; g2.beginPath(); g2.roundRect(0, 0, W, 2570, [92, 92, 14, 14]); g2.fill(); g2.beginPath(); g2.roundRect(0, 2596, W, 266, [14, 14, 80, 80]); g2.fill();
  const eye = g2.createLinearGradient(2400, 700, 3380, 1250); eye.addColorStop(0, grey(48 + a * 190)); eye.addColorStop(.55, grey(32 + a * 120)); eye.addColorStop(1, grey(20 + a * 80));
  g2.fillStyle = eye; EYE.forEach(p => g2.fill(p));
  g2.fillStyle = grey(34 + a * 150); g2.font = '600 50px system-ui,sans-serif'; g2.textAlign = 'center'; g2.textBaseline = 'middle';
  [...'FOR THOSE WHO DARE'].forEach((c, i) => { g2.save(); g2.translate(251 + i * 60.1, 244 + i * 41.4); g2.rotate(TH); g2.fillText(c, 0, 0); g2.restore(); });
  g2.fillStyle = grey(3 + a * 40); g2.beginPath(); for (const [x, y] of HOLES) { g2.moveTo(x + 4.4, y); g2.arc(x, y, 4.4, 0, TAU); } g2.fill();

  gs.setTransform(1, 0, 0, 1, 0, 0); gs.clearRect(0, 0, deckStatic.width, deckStatic.height); tf(gs);
  const body = gs.createLinearGradient(D.x, D.y, D.x, dy(DECK_H)); body.addColorStop(0, grey(12 + a * 58)); body.addColorStop(1, grey(17 + a * 88));
  const rr = (x, y, ww, hh, r) => { gs.beginPath(); gs.roundRect(dx(x), dy(y), ww * MM, hh * MM, r * MM); };
  gs.fillStyle = body; rr(0, 0, DECK_W, DECK_H, 11); gs.fill();
  gs.fillStyle = grey(8 + a * 34); rr(24, 50, 352, 131, 4); gs.fill();                       // key well
  gs.strokeStyle = grey(24 + a * 80); gs.lineWidth = .5 * MM; rr(98, 191, 136, 86, 3); gs.stroke();     // touchpad, drawn for orientation only
  gs.fillStyle = grey(6 + a * 26); for (let i = 0; i < 46; i++) { rr(36 + i * 7.2, 14, 3.4, 18, 1.2); gs.fill(); }
  dirty = deckDirty = true;
}

/* -------------------------------------------------------- keys, eye, base glow */
const css = (r, g, b, al = 1) => `rgba(${r | 0},${g | 0},${b | 0},${al})`;
const RIM_AT = Array.from({length: 104}, (_, i) => { const q = (i + .5) / 104 * RIM; const [x, y] = q < DECK_W ? [q, 0] : q < DECK_W + DECK_H ? [DECK_W, q - DECK_W] : q < 2 * DECK_W + DECK_H ? [2 * DECK_W + DECK_H - q, DECK_H] : [0, RIM - q];
  const w = BASE.map(b => 1 / (gapOnRim(b.rim, q) + 9) ** 2.2), t = sum(w); return {x, y, w: w.map(v => v / t)}; });
function drawDeck(c) {
  gd.setTransform(1, 0, 0, 1, 0, 0); gd.clearRect(0, 0, cd.width, cd.height); const s = cam.z * dpr; gd.setTransform(s, 0, 0, s, cam.x * dpr, cam.y * dpr);
  const keep = 1 / (1 + 1.4 * room);
  gd.globalCompositeOperation = 'lighter';
  for (const p of RIM_AT) {
    let r = 0, g = 0, b = 0; p.w.forEach((w, i) => { const o = (BASE_AT + i) * 3; r += c[o] * w; g += c[o + 1] * w; b += c[o + 2] * w; }); p.c = [r, g, b]; if (r + g + b < 2) continue;
    const X = dx(p.x), Y = dy(p.y), R = 37 * MM, gr = gd.createRadialGradient(X, Y, 0, X, Y, R); gr.addColorStop(0, css(r, g, b, .30 * keep)); gr.addColorStop(.35, css(r, g, b, .11 * keep)); gr.addColorStop(1, css(r, g, b, 0));
    gd.fillStyle = gr; gd.fillRect(X - R, Y - R, 2 * R, 2 * R);
  }
  gd.globalCompositeOperation = 'source-over';
  gd.save(); gd.setTransform(1, 0, 0, 1, 0, 0); gd.drawImage(deckStatic, 0, 0); gd.restore();
  gd.lineWidth = 1.5 * MM; gd.lineCap = 'butt'; const step = RIM / 104 / 2 + .3;                 // the light bar's own edge
  for (const p of RIM_AT) { const [r, g, b] = p.c; if (r + g + b < 2) continue; const h = p.y === 0 || p.y === DECK_H, x = clamp(p.x, 9, DECK_W - 9), y = clamp(p.y, 9, DECK_H - 9);
    gd.strokeStyle = css(r, g, b, .95); gd.beginPath(); if (h) { gd.moveTo(dx(clamp(p.x - step, 9, DECK_W - 9)), dy(p.y)); gd.lineTo(dx(clamp(p.x + step, 9, DECK_W - 9)), dy(p.y)); } else { gd.moveTo(dx(p.x), dy(clamp(p.y - step, 9, DECK_H - 9))); gd.lineTo(dx(p.x), dy(clamp(p.y + step, 9, DECK_H - 9))); } gd.stroke(); }

  gd.textAlign = 'center'; gd.textBaseline = 'middle'; const cap = grey(15 + room * 62), idle = grey(62 + room * 120), tiny = cam.z * MM < 1.15;
  for (const k of KEYS) {
    const o = k.id * 3, r = c[o], g = c[o + 1], b = c[o + 2], on = r + g + b > 3, x = dx(k.x), y = dy(k.y), w = k.w * MM, h = k.h * MM;
    if (on) { gd.fillStyle = css(r, g, b, .20 * keep); gd.beginPath(); gd.roundRect(x - w / 2 - 14, y - h / 2 - 14, w + 28, h + 28, 26); gd.fill(); gd.fillStyle = css(r, g, b, .75); gd.beginPath(); gd.roundRect(x - w / 2 - 4, y - h / 2 - 4, w + 8, h + 8, 18); gd.fill(); }
    gd.fillStyle = cap; gd.beginPath(); gd.roundRect(x - w / 2, y - h / 2, w, h, 15); gd.fill();
    if (tiny) { if (on) { gd.fillStyle = css(r, g, b, .55); gd.beginPath(); gd.roundRect(x - w / 4, y - h / 4, w / 2, h / 2, 8); gd.fill(); } continue; }
    gd.fillStyle = on ? css(r + (255 - r) * .25, g + (255 - g) * .25, b + (255 - b) * .25) : idle; gd.font = `600 ${k.label.length > 1 ? 36 : 58}px system-ui,sans-serif`; if (k.label) gd.fillText(k.label, x, y + 2);
  }
  const o = EYE_LAMP * 3, r = c[o], g = c[o + 1], b = c[o + 2];
  if (r + g + b > 3) { gd.save(); gd.shadowColor = css(r, g, b, .9 * keep); gd.shadowBlur = 90 * s; gd.fillStyle = css(r + (255 - r) * .12, g + (255 - g) * .12, b + (255 - b) * .12); EYE.forEach(p => gd.fill(p)); gd.restore(); }
}

/* ---------------------------------------------------------- the 810 lid LEDs */
function drawLight(fr) {
  if (!gl) return drawLightFlat(fr);
  holeLum.fill(0);
  for (let j = 0; j < LK.h.length; j++) { const v = fr[LK.l[j]]; if (v) holeLum[LK.h[j] * 2 + 1 - LK.c[j]] += v / 255 * LK.w[j]; }
  for (let i = 0; i < N; i++) ledLum[i * 2] = fr[i] / 255;
  gl.viewport(0, 0, cl.width, cl.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
  gl.uniform3f(uni.cam, cam.x * dpr, cam.y * dpr, cam.z * dpr); gl.uniform2f(uni.res, cl.width, cl.height);
  const s = cam.z * dpr, ex = 2.5 / (1 + 1.6 * room);
  const pass = (at, lb, data, n, size, soft, gain) => {
    gl.bindBuffer(gl.ARRAY_BUFFER, at); gl.vertexAttribPointer(A('at'), 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, lb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, data); gl.vertexAttribPointer(A('lum'), 2, gl.FLOAT, false, 0, 0);
    gl.uniform1f(uni.size, size); gl.uniform1f(uni.soft, soft); gl.uniform1f(uni.soft0, soft); gl.uniform1f(uni.gain, gain); gl.uniform1f(uni.expo, ex); gl.drawArrays(gl.POINTS, 0, n); };
  pass(ledAt, ledB, ledLum, N, PITCH * 1.7 * s, 1, .05);                                     // glow on the metal
  const hole = 11 * s, size = Math.max(hole, 1.6);
  pass(holeAt, holeB, holeLum, HOLES.length, size, 0, clamp(hole / size, .42, 1));           // light through the holes
}

// The same light without WebGL, for browsers where it is off. Slower, no glow.
const flat = gl ? null : cl.getContext('2d');
function drawLightFlat(fr) {
  flat.setTransform(1, 0, 0, 1, 0, 0); flat.clearRect(0, 0, cl.width, cl.height); if (!fr.some(Boolean)) return;
  const L = new Float32Array(HOLES.length); for (let j = 0; j < LK.h.length; j++) { const v = fr[LK.l[j]]; if (v) L[LK.h[j]] += v / 255 * LK.w[j]; }
  const s = cam.z * dpr, ex = 2.5 / (1 + 1.6 * room), r = Math.max(11 * s, 1.6), bins = Array.from({length: 24}, () => []);
  L.forEach((v, h) => { const c = (1 - Math.exp(-v * ex)) ** (1 / 2.2); if (c > .05) bins[Math.min(23, Math.floor(c * 24))].push(h); });
  bins.forEach((hs, b) => { if (!hs.length) return; const q = Math.round((b + .5) / 24 * 255); flat.fillStyle = `rgb(${q},${q},${Math.min(255, q + 8)})`; flat.beginPath(); for (const h of hs) { const x = HOLES[h][0] * s + cam.x * dpr, y = HOLES[h][1] * s + cam.y * dpr; flat.moveTo(x + r / 2, y); flat.arc(x, y, r / 2, 0, TAU); } flat.fill(); });
}
