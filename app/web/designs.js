'use strict';
/* ------------------------------------------------------------------- clips */
const clip = (n, fps, fn) => {
  const data = new Uint8Array(n * N);
  for (let f = 0; f < n; f++) {
    const fr = data.subarray(f * N, f * N + N);
    fn({set: (u, k, g) => { const i = UK[k]?.[u]; if (i !== undefined) fr[i] = byte(g); },
        max: (u, k, g) => { const i = UK[k]?.[u]; if (i !== undefined) fr[i] = Math.max(fr[i], byte(g)); },
        each: fg => { for (const l of LED) fr[l.i] = byte(fg(l)); }, raw: fr}, f, f / n);
  }
  return {fps, n, data};
};
const rng = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

/* -------------------------------------------------------------------- type
   Letters live on the band's own grid, so verticals lean the way ASUS's do.
   Block letters are a 3x5 pattern stretched per size. Letters with diagonals
   are drawn by hand for each size. */
const BLOCK = {
  A:'###|#.#|###|#.#|#.#',B:'##.|#.#|##.|#.#|##.',C:'###|#..|#..|#..|###',D:'##.|#.#|#.#|#.#|##.',E:'###|#..|##.|#..|###',
  F:'###|#..|##.|#..|#..',G:'###|#..|#.#|#.#|###',H:'#.#|#.#|###|#.#|#.#',I:'#|#|#|#|#',J:'..#|..#|..#|#.#|###',L:'#..|#..|#..|#..|###',
  O:'###|#.#|#.#|#.#|###',P:'###|#.#|###|#..|#..',Q:'###|#.#|#.#|###|..#',R:'###|#.#|##.|#.#|#.#',S:'###|#..|###|..#|###',
  T:'###|.#.|.#.|.#.|.#.',U:'#.#|#.#|#.#|#.#|###',Z:'###|..#|###|#..|###',
  0:'###|#.#|#.#|#.#|###',1:'##.|.#.|.#.|.#.|###',2:'###|..#|###|#..|###',3:'###|..#|###|..#|###',4:'#.#|#.#|###|..#|..#',5:'###|#..|###|..#|###',
  6:'###|#..|###|#.#|###',7:'###|..#|..#|..#|..#',8:'###|#.#|###|#.#|###',9:'###|#.#|###|..#|###',
  '-':'...|...|###|...|...','.':'.|.|.|.|#','!':'#|#|#|.|#',':':'.|#|.|#|.','_':'...|...|...|...|###',' ':'..|..|..|..|..','+':'...|.#.|###|.#.|...','/':'..#|..#|.#.|#..|#..','=':'...|###|...|###|...'};
const DIAG = {
  5:{K:'#..#|#.#.|##..|#.#.|#..#',M:'#...#|##.##|#.#.#|#...#|#...#',N:'#..#|##.#|#.##|#..#|#..#',V:'#.#|#.#|#.#|#.#|.#.',W:'#...#|#...#|#.#.#|##.##|#...#',X:'#.#|#.#|.#.|#.#|#.#',Y:'#.#|#.#|.#.|.#.|.#.',
     '>':'#..|.#.|..#|.#.|#..','$':'.###.|#.#..|.###.|..#.#|.###.'},
  slim:{'/':'....#|....#|...#.|..#..|.#...|#....|#....',K:'#...#|#..#.|#.#..|##...|#.#..|#..#.|#...#',M:'#...#|##.##|#.#.#|#.#.#|#...#|#...#|#...#',N:'#...#|##..#|##..#|#.#.#|#..##|#..##|#...#',V:'#...#|#...#|#...#|#...#|.#.#.|.#.#.|..#..',W:'#...#|#...#|#...#|#.#.#|#.#.#|##.##|#...#',X:'#...#|#...#|.#.#.|..#..|.#.#.|#...#|#...#',Y:'#...#|#...#|.#.#.|..#..|..#..|..#..|..#..',
     '>':'#...|.#..|..#.|...#|..#.|.#..|#...','$':'..#..|.####|#.#..|.###.|..#.#|####.|..#..'},
  bold:{K:'##..##|##.##.|####..|###...|####..|##.##.|##..##',M:'##...##|###.###|#######|##.#.##|##...##|##...##|##...##',N:'##..##|###.##|###.##|######|##.###|##.###|##..##',V:'##..##|##..##|##..##|##..##|##..##|.####.|..##..',W:'##...##|##...##|##...##|##.#.##|#######|###.###|##...##',X:'##..##|##..##|.####.|..##..|.####.|##..##|##..##',Y:'##..##|##..##|.####.|..##..|..##..|..##..|..##..',
     '>':'##...|.##..|..##.|...##|..##.|.##..|##...','$':'..##..|.#####|##....|.####.|....##|#####.|..##..'},
  wide:{K:'##...##|##..##.|##.##..|####...|##.##..|##..##.|##...##',M:'##....##|###..###|########|##.##.##|##....##|##....##|##....##',N:'##...##|###..##|####.##|##.#.##|##.####|##..###|##...##',V:'##...##|##...##|##...##|##...##|.##.##.|..###..|...#...',W:'##....##|##....##|##....##|##.##.##|########|###..###|##....##',X:'##...##|.##.##.|..###..|..###..|..###..|.##.##.|##...##',Y:'##...##|.##.##.|..###..|...##..|...##..|...##..|...##..',
     '>':'##....|.##...|..##..|...##.|..##..|.##...|##....','$':'...##..|.######|##.##..|.#####.|..##.##|######.|..##...'}};
for (const set of Object.values(DIAG)) set['<'] = set['>'].split('|').map(r => [...r].reverse().join('')).join('|');
const SIZES = {
  huge:{label:'Huge',w:[3,3,3],h:[2,3,2,2,2],diag:'wide',gap:2}, tall:{label:'Tall',w:[2,3,2],h:[2,2,1,2,2],diag:'wide',gap:1},
  wide:{label:'Wide',w:[2,3,2],h:[1,2,1,2,1],diag:'wide',gap:1}, bold:{label:'Bold',w:[2,2,2],h:[1,2,1,2,1],diag:'bold',gap:1},
  slim:{label:'Slim',w:[1,3,1],h:[1,2,1,2,1],diag:'slim',gap:1}, tiny:{label:'Tiny',w:[1,1,1],h:[1,1,1,1,1],diag:5,gap:1}};

function glyph(ch, z) {
  const rows = [], tall = sum(z.h), d = DIAG[z.diag][ch];
  if (d) {
    const p = d.split('|'), wide = Math.round(p[0].length * (tall > 9 ? 9 / 7 : 1));
    for (let y = 0; y < tall; y++) { let s = ''; const q = p[Math.min(p.length - 1, Math.floor((y + .5) * p.length / tall))];
      for (let x = 0; x < wide; x++) s += q[Math.floor((x + .5) * q.length / wide)]; rows.push(s); }
    return rows;
  }
  const side = (sum(z.w) - z.w[0]) >> 1, stem = 'T1+'.includes(ch) ? [side, z.w[0], side] : z.w;   // centre stems as thin as the sides
  (BLOCK[ch] || BLOCK[' ']).split('|').forEach((p, y) => {
    const w = p.length === 1 ? [z.w[0]] : p.length === 2 ? [1, z.w[1]] : stem;
    const s = [...p].map((c, x) => c.repeat(w[x])).join('');
    for (let n = 0; n < z.h[y]; n++) rows.push(s);
  });
  return rows;
}
function layout(text, size) {
  const z = SIZES[size], g = [...text.toUpperCase()].map(c => glyph(c, z)), tall = sum(z.h);
  const rows = Array.from({length: tall}, (_, y) => g.map(q => q[y]).join('.'.repeat(z.gap)));
  return {rows, w: rows[0]?.length || 0, h: tall};
}
// Highest useful placement: centred if it fits, nudged toward the long edge if it needs the room.
function place(b) {
  for (let k = Math.round((15 - b.h) / 2); k >= 1; k--)
    if (b.w <= 68 - 2 * (k + b.h - 1)) return {u: Math.floor((68 - b.w) / 2), k};
  return null;
}
const fits = (text, size) => !!place(layout(text, size));
const autoSize = text => Object.keys(SIZES).find(s => fits(text, s)) || null;
const stamp = (p, b, u0, k0, g = 1) => b.rows.forEach((r, y) => { for (let x = 0; x < r.length; x++) if (r[x] === '#') p.max(u0 + x, k0 + y, g); });

const MOVES = {still:'Still', glitch:'Glitch', sweep:'Sweep', breathe:'Breathe', type:'Type', scroll:'Scroll'};
function textClip(text, size, move, inverse) {
  text = text.trim() ? text : ' ';
  let s = size === 'auto' ? (move === 'scroll' ? 'huge' : autoSize(text)) : size;
  let b = layout(text, s || 'slim'), at = place(b);
  if (!at && move !== 'scroll') move = 'scroll';
  const kMid = Math.round((15 - b.h) / 2), rand = rng(7 + text.length);
  let c;
  if (move === 'scroll') c = clip(b.w + 68, 20, (p, f) => stamp(p, b, 67 - f, kMid));
  else if (move === 'still') c = clip(1, 1, p => stamp(p, b, at.u, at.k));
  else if (move === 'breathe') c = clip(60, 20, (p, f, q) => stamp(p, b, at.u, at.k, .16 + .84 * (.5 - .5 * Math.cos(q * TAU))));
  else if (move === 'sweep') c = clip(84, 24, (p, f) => {
    const head = f * 1.9 - 8, tail = (f - 46) * 1.9 - 8, col = u => u;
    b.rows.forEach((r, y) => { for (let x = 0; x < r.length; x++) if (r[x] === '#' && at.u + x < head && at.u + x > tail) p.set(at.u + x, at.k + y, 1); });
    for (const e of [head, tail]) for (let k = 0; k < 15; k++) for (let d = 0; d < 7; d++) p.max(Math.round(e - d), k, .8 * (1 - d / 7) ** 2);
  });
  else if (move === 'type') {
    const z = SIZES[s], chars = [...text], step = 5, hold = 44, ends = []; let x = 0;
    chars.forEach(ch => { x += glyph(ch.toUpperCase(), z)[0].length + z.gap; ends.push(x); });
    const cw = sum(z.w), wide = b.w + z.gap + cw, u0 = Math.max(at.k + b.h - 1, Math.floor((68 - wide) / 2));
    c = clip(chars.length * step + hold + 10, 15, (p, f) => {
      const n = f < 6 ? 0 : Math.min(chars.length, Math.floor((f - 6) / step) + 1), end = n ? ends[n - 1] : 0;
      b.rows.forEach((r, y) => { for (let q = 0; q < Math.min(end, r.length); q++) if (r[q] === '#') p.set(u0 + q, at.k + y, 1); });
      if (n < chars.length || (f >> 3) % 2 === 0) for (let q = 0; q < cw; q++) for (let y = b.h - Math.max(1, z.h[0], b.h > 6 ? 2 : 1); y < b.h; y++) p.max(u0 + end + q, at.k + y, 1);   // underscore, a block reads as an I
    });
  } else {   // glitch, paced like the ROG one: tear in, hold, tear, hold, tear out
    const amp = f => f < 7 ? 16 - 2 * f : f >= 26 && f < 31 ? 6 : f >= 44 && f < 46 ? 3 : f >= 56 ? (f - 55) * 3 : 0;
    c = clip(63, 15.625, (p, f) => {
      const a = amp(f);
      b.rows.forEach((r, y) => {
        const off = a ? Math.round((rand() - .5) * 2 * a * (rand() < .6 ? 1 : .2)) : 0;
        if (a && rand() < .02 * a) return;
        for (let x = 0; x < r.length; x++) if (r[x] === '#') p.set(at.u + x + off, at.k + y, 1);
      });
      for (let n = 0; n < a * .9; n++) { const k = Math.floor(rand() * 15), u = Math.floor(rand() * 68), l = 2 + rand() * 11; for (let q = 0; q < l; q++) p.max(u + q, k, rand() < .3 ? .5 : 1); }
    });
  }
  if (inverse) for (let i = 0; i < c.data.length; i++) c.data[i] = 255 - c.data[i];
  return c;
}

/* ----------------------------------------------------------------- designs */
// One staff laid along the band: knob, a pair of wings, two snakes in antiphase.
// shift slides it along the band (pitches), q is the snakes' phase, 0 to 1.
function staff(l, shift, q) {
  const t = l.t + 10.2 - shift, s = l.s, a = Math.abs(s); let g = 0;
  const line = (d, w) => clamp(1.5 - Math.abs(d) / w, 0, 1);
  if (Math.hypot(t - .3, s) < .95) g = 1;
  if (t > .3 && t < 20.4) g = Math.max(g, .5 * line(s, .3));
  if (a > .5 && a < 4.1) {                            // wing: swept back, three feathers
    const root = 1.7 - (a - .5) * .35, tip = root + 4.3 - (a - .5) * .72;
    if (t > root && t < tip) g = Math.max(g, 1);
  }
  if (t > 6.6 && t < 19.6) {
    const v = (t - 6.6) / 13, A = 3.1 - 1.7 * v, w = TAU * 1.5, ph = v * w - q * TAU;
    for (const m of [0, Math.PI]) g = Math.max(g, line((s - A * Math.sin(ph + m)) / Math.hypot(1, A * w / 13 * Math.cos(ph + m)), .36));
  }
  return g;
}
const caduceus = () => clip(48, 16, (p, f, q) => p.each(l => staff(l, 0, q)));

/* ------------------------------------------------- joins: frame a into frame b
   p runs 0 to 1 across the join, r is seeded noise, th is one threshold per LED. */
function tear(d, a, b, p, amp, r, th) {
  for (let k = 0; k < 15; k++) {
    const from = th[k] < p ? b : a, off = Math.round((r() - .5) * 2 * amp * (r() < .6 ? 1 : .2));
    if (r() < .012 * amp) continue;
    for (let u = k; u <= 67 - k; u++) { const i = UK[k][u - off]; if (i !== undefined) d[UK[k][u]] = from[i]; }
  }
  for (let n = Math.round(amp * .8); n > 0; n--) {
    const k = Math.floor(r() * 15), u = Math.floor(r() * 68), len = 2 + r() * 11, v = r() < .3 ? 64 : 255;
    for (let q = 0; q < len; q++) { const i = UK[k][u + q]; if (i !== undefined) d[i] = Math.max(d[i], v); }
  }
}
const JOINS = {
  glitch: {label: 'Glitch', n: 14, draw: (d, a, b, p, r, th) => tear(d, a, b, p, 15 * Math.sin(p * Math.PI), r, th)},
  sweep: {label: 'Sweep', n: 22, draw: (d, a, b, p) => { const head = p * 84 - 8; for (const l of LED) { const x = head - l.u; d[l.i] = Math.max(x > 0 ? b[l.i] : a[l.i], x >= 0 && x < 7 ? byte(.95 * (1 - x / 7)) : 0); } }},
  dissolve: {label: 'Dissolve', n: 20, draw: (d, a, b, p, r, th) => { for (let i = 0; i < N; i++) d[i] = th[i] < p ? b[i] : a[i]; }},
  cut: {label: 'Cut', n: 0}};
const MAX_FRAMES = 6000;              // same limit as server.py

// Several clips as one loop. Stills hold, animations play whole loops so nothing is cut off.
function merge(parts, join, hold) {
  const run = parts.map(c => c.n < 2 ? hold : Math.max(1, Math.round(hold / (c.n / c.fps))) * c.n / c.fps), secs = sum(run);
  const j = parts.length > 1 ? JOINS[join] : JOINS.cut, fps = Math.min(30, Math.floor(MAX_FRAMES / (secs + parts.length * (j.n + 2) / 30)));
  const len = run.map(s => Math.max(1, Math.round(s * fps))), jn = Math.round(j.n * fps / 30), n = sum(len) + jn * parts.length, data = new Uint8Array(n * N);
  const at = (c, sec) => { const f = Math.floor(sec * c.fps + 1e-4) % c.n; return c.data.subarray(f * N, f * N + N); }, r = rng(42); let o = 0;
  parts.forEach((c, i) => {
    for (let f = 0; f < len[i]; f++, o++) data.set(at(c, f / fps), o * N);
    const next = parts[(i + 1) % parts.length], a = at(c, (len[i] - 1) / fps), b = at(next, 0), th = Float32Array.from({length: N}, r);
    for (let f = 0; f < jn; f++, o++) j.draw(data.subarray(o * N, o * N + N), a, b, (f + 1) / (jn + 1), r, th);
  });
  return {fps, n, data};
}

// Helpers for building one long animation shot by shot. Every shot appends frames to out.
function film(seed) {
  const out = [], r = rng(seed), put = fn => { const d = new Uint8Array(N); fn(d); out.push(d); };
  const thresholds = () => Float32Array.from({length: N}, r);
  const join = (kind, a, b, n = JOINS[kind].n) => { const th = thresholds(); for (let f = 1; f <= n; f++) put(d => JOINS[kind].draw(d, a, b, f / (n + 1), r, th)); };
  const hold = (a, n, amp = () => 0, over) => { const th = new Float32Array(N).fill(2); for (let f = 0; f < n; f++) { const m = amp(f); put(d => { m ? tear(d, a, a, 0, m, r, th) : d.set(a); over?.(d, f); }); } };
  const done = fps => { const data = new Uint8Array(out.length * N); out.forEach((d, i) => data.set(d, i * N)); return {fps, n: out.length, data}; };
  return {out, put, join, hold, done};
}
const still = fn => { const d = new Uint8Array(N); fn(d); return d; };
const word = (text, size) => { const b = layout(text, size), at = place(b); return clip(1, 1, p => stamp(p, b, at.u, at.k)).data; };

// The staff flies in, tears into HERMES, into SUDO, INGX types on, the staff flies back and wipes it.
function hermesSudo() {
  const {out, put, join, hold, done} = film(21), glitch = (a, b) => join('glitch', a, b);
  const fly = (d, shift) => { const q = out.length / 80; for (const l of LED) d[l.i] = Math.max(d[l.i], byte(staff(l, shift, q))); };

  for (let f = 0; f < 34; f++) put(d => fly(d, 33 * (1 - f / 34) ** 2.4));
  for (let f = 0; f < 76; f++) put(d => fly(d, 0));
  const hermes = word('HERMES', 'wide'), sudo = word('SUDO', 'huge'), b = layout('SUDOINGX', 'bold'), at = place(b), z = SIZES.bold;
  glitch(out.at(-1), hermes); hold(hermes, 66, f => f > 25 && f < 32 ? 7 : f > 43 && f < 47 ? 3 : 0);
  glitch(hermes, sudo); hold(sudo, 22); hold(sudo.map(v => 255 - v), 3); hold(sudo, 26, f => f > 12 && f < 16 ? 4 : 0);

  const ends = []; let x = 0; for (const ch of 'SUDOINGX') { x += glyph(ch, z)[0].length + z.gap; ends.push(x); }
  const typed = (n, cursor) => clip(1, 1, p => { b.rows.forEach((q, y) => { for (let i = 0; i < ends[n - 1] && i < q.length; i++) if (q[i] === '#') p.set(at.u + i, at.k + y, 1); if (cursor && y >= b.h - 2) for (let c = 0; c < 6; c++) p.max(at.u + ends[n - 1] + c, at.k + y, 1); }); }).data;
  glitch(sudo, typed(4, true)); for (let f = 0; f < 4; f++) hold(typed(4, f % 2), 6);
  for (let n = 5; n < 8; n++) hold(typed(n, true), 7);
  const name = typed(8, false); hold(name, 40);
  for (let f = 0; f < 30; f++) put(d => { const p = f / 29, base = 1 - .55 * Math.sin(p * Math.PI); for (const l of LED) if (name[l.i]) d[l.i] = byte(Math.max(base, 1 - Math.abs(l.u - p * 84 + 8) / 9)); });
  hold(name, 14);
  for (let f = 0; f < 46; f++) put(d => { const shift = 33 - 66 * f / 45; for (const l of LED) if (l.t < shift - 11) d[l.i] = name[l.i]; fly(d, shift); });
  hold(new Uint8Array(N), 8);
  return done(30);
}

/* --------------------------------------------------------- AI and hardware */
const lit = (d, i, g) => { if (i !== undefined) d[i] = Math.max(d[i], byte(g)); };
const EDGE = (() => { const p = []; for (let u = 0; u < 68; u++) p.push(UK[0][u]); for (let k = 1; k < 15; k++) p.push(UK[k][67 - k]); for (let u = 52; u >= 14; u--) p.push(UK[14][u]); for (let k = 13; k > 0; k--) p.push(UK[k][k]); return p; })();
const orbit = (d, f) => { for (const o of [0, EDGE.length >> 1]) for (let q = 0; q < 26; q++) lit(d, EDGE[(Math.round(f * 2.4) - q + o + EDGE.length * 20) % EDGE.length], (1 - q / 26) ** 1.4); };

// A small network firing left to right. One wave is 30 frames, the pattern repeats every 3 waves.
const NET = (() => {
  const at = [[-11.4, 3], [-3.8, 4], [3.8, 4], [11.4, 3]].map(([t, n]) => Array.from({length: n}, (_, i) => [t, (i - (n - 1) / 2) * (n === 3 ? 2.9 : 2.25)]));
  const r = rng(17), waves = Array.from({length: 3}, () => [0, 1, 2].map(g => at[g].flatMap((_, i) => { const j = Math.min(at[g + 1].length - 1, Math.floor(r() * at[g + 1].length)); return r() < .8 || i === 0 ? [[i, j]] : []; })));
  return {at, waves};
})();
function drawNet(d, f) {
  const w = NET.waves[Math.floor(f / 30) % 3], x = (f % 30) / 30 * 3.6;             // x: where the wave is, in layers
  NET.at.forEach((layer, g) => { const heat = Math.max(0, 1 - Math.abs(x - g - .15) * 2.6); for (const [t, s] of layer) for (const l of LED) { const q = Math.hypot(l.t - t, l.s - s); if (q < 1.05) lit(d, l.i, clamp(1.9 - q * 1.5, 0, 1) * (.62 + .38 * heat)); } });
  w.forEach((edges, g) => { for (const [i, j] of edges) {
    const [ax, ay] = NET.at[g][i], [bx, by] = NET.at[g + 1][j], L = Math.hypot(bx - ax, by - ay), ux = (bx - ax) / L, uy = (by - ay) / L, head = (x - g - .15) * L;
    for (const l of LED) { const a = (l.t - ax) * ux + (l.s - ay) * uy, c = Math.abs(-(l.t - ax) * uy + (l.s - ay) * ux); if (a > .9 && a < L - .9 && c < .42) { const tail = head - a; lit(d, l.i, tail >= 0 && tail < 3.4 ? 1 - tail / 4 : head > 0 && head < L + 6 ? .2 : 0); } }
  } });
}

// An editor writing code: indented lines of tokens, newest at the bottom. 14 lines, 8 frames each.
const SRC = (() => { const r = rng(29), ind = [0, 1, 2, 2, 3, 2, 1, 1, 2, 3, 3, 2, 1, 0]; return ind.map(n => { const line = []; let u = n * 3; const end = 14 + Math.floor(r() * 24); while (u < end) { const len = 2 + Math.floor(r() * 6), g = [.45, .7, 1][Math.floor(r() * 3)]; for (let q = 0; q < len && u < 39; q++) line.push([u++, g]); u++; } return {line, end: u}; }); })();
function drawCode(d, f) {
  const n = Math.floor(f / 8), part = (f % 8 + 1) / 7;
  for (let row = 0; row < 7; row++) { const no = n - row, src = SRC[((no % 14) + 14) % 14], k = 13 - row * 2, upto = row ? 99 : src.end * part; for (const [u, g] of src.line) if (u < upto) lit(d, UK[k][14 + u], g); if (!row) for (let q = 0; q < 2; q++) lit(d, UK[k][14 + Math.round(Math.min(upto, src.end)) + q], 1); }
}

// A two fan graphics card with fins in the middle, bracket on the left, PCIe fingers underneath.
function drawCard(d, turn) {
  for (const l of LED) {
    const {t, s} = l; let g = 0;
    if (Math.abs(t) < 11.6 && Math.abs(s) < 3.75) {
      if (Math.abs(t) > 11 || Math.abs(s) > 3.4) g = .6;
      else if (Math.abs(t) < 2.7) g = l.u % 3 ? 0 : .5;
      else { const c = Math.sign(t) * 7, q = Math.hypot(t - c, s), a = Math.atan2(s, t - c); g = q < .75 ? 1 : q > .95 && q < 3.3 && Math.cos(3 * (a - Math.sign(t) * turn) + q * .55) > .05 ? .95 : 0; }
    }
    if (t > -12.9 && t < -11.9 && Math.abs(s) < 4.2) g = 1;
    if (s > 3.8 && t > -6 && t < 5 && (l.u & 1)) g = .8;
    if (g) lit(d, l.i, g);
  }
}

// Readout on top, 40 columns of something underneath.
function readout(d, text, size, cols) {
  const b = layout(text, size), u0 = Math.floor((68 - b.w) / 2); b.rows.forEach((q, y) => { for (let x = 0; x < q.length; x++) if (q[x] === '#') lit(d, UK[1 + y][u0 + x], 1); });
  for (let c = 0; c < 40; c++) for (let y = 0; y < 5; y++) lit(d, UK[13 - y][14 + c], cols(c, y));
}
// 24 GB as eight 3 GB chips.
const drawVram = (d, gb) => readout(d, `VRAM ${String(Math.floor(gb)).padStart(2, '0')}GB`, 'slim', (c, y) => c % 5 === 4 ? 0 : gb >= (Math.floor(c / 5) * 3) + (c % 5 + 1) * .75 ? 1 : y === 0 || y === 4 || c % 5 === 0 || c % 5 === 3 ? .3 : 0);
/* Measured on this laptop: Qwen4-35B-A3B went from 146.8 to 241.4 tok/s with MTP
   and -bs (qwen4-35b-mtp/README.md). The counter climbs to the first, then jumps. */
const toks = f => f < 34 ? 146.8 * (1 - (1 - f / 34) ** 2.2) : f < 50 ? 146.8 : f < 66 ? 146.8 + 94.6 * (1 - (1 - (f - 50) / 16) ** 2.5) : 241.4;
const drawToks = (d, f) => readout(d, `${String(Math.round(toks(f))).padStart(3, '0')} TPS`, 'bold', (c, y) => { const v = toks(c / 40 * 78); return c / 40 * 78 <= f && y < Math.max(1, Math.round(v / 241.4 * 5)) ? (v > 200 ? 1 : .55) : 0; });
const shot = (n, fps, draw) => clip(n, fps, (p, f) => draw(p.raw, f));

// A prompt boots an agent. It loops, thinks, writes code, spins up the card, fills VRAM, hits the real tok/s.
function sudoAgentic() {
  const {out, put, join, hold, done} = film(77), last = () => out.at(-1), run = (n, draw) => { for (let f = 0; f < n; f++) put(d => draw(d, f)); };
  const hits = (...at) => f => at.some(a => f >= a && f < a + 4) ? 6 : 0, off = new Uint8Array(N);
  const b = layout('$ SUDO', 'bold'), at = place({w: b.w + 7, h: 7}), ends = []; let x = 0; for (const ch of '$ SUDO') { x += glyph(ch, SIZES.bold)[0].length + 1; ends.push(x); }
  const prompt = (n, cur) => still(d => { const e = n ? ends[n - 1] : 0; b.rows.forEach((q, y) => { for (let i = 0; i < e && i < q.length; i++) if (q[i] === '#') lit(d, UK[at.k + y][at.u + i], 1); if (cur && y > 4) for (let c = 0; c < 6; c++) lit(d, UK[at.k + y][at.u + e + c], 1); }); });

  for (let f = 0; f < 3; f++) hold(prompt(0, !(f & 1)), 6);
  for (let n = 1; n <= 6; n++) hold(prompt(n, true), 4);
  for (let f = 0; f < 4; f++) hold(prompt(6, f & 1), 6);
  const agent = word('AGENT', 'tall'), code = word('<CODE>', 'wide'), card = word('RTX 5090', 'bold'), local = word('LOCAL AI', 'bold'), sudo = word('SUDO', 'huge');
  join('glitch', last(), agent); hold(agent, 76, hits(40), orbit);                    // the agent loop
  join('dissolve', last(), still(d => drawNet(d, 0)), 14); run(90, drawNet);          // thinking
  join('sweep', last(), still(d => drawCode(d, 56))); run(72, (d, f) => drawCode(d, 56 + f));
  join('glitch', last(), code); hold(code, 42, hits(20));
  join('sweep', last(), still(d => drawCard(d, 0))); let turn = 0; run(80, (d, f) => { turn += .27 * Math.min(1, f / 34); drawCard(d, turn); });
  join('glitch', last(), card); hold(card, 40, hits(18));
  join('glitch', last(), still(d => drawVram(d, 0)), 12); run(50, (d, f) => drawVram(d, 24 * Math.min(1, f / 44))); const full = last(); for (let f = 0; f < 4; f++) hold(f & 1 ? full : full.map(v => v >> 2), 4); hold(full, 8);
  join('dissolve', last(), still(d => drawToks(d, 0)), 12); run(100, drawToks);
  join('glitch', last(), local); hold(local, 44, hits(24));
  join('glitch', last(), sudo); hold(sudo, 18); hold(sudo.map(v => 255 - v), 3); hold(sudo, 34, hits(16));
  join('dissolve', last(), off, 14); hold(off, 6);
  return done(30);
}
const AI = {
  'net': ['Neural net', 'Waves firing through 4 layers', () => shot(90, 30, drawNet)],
  'agent-loop': ['AGENT loop', 'Two comets circling the word', () => { const a = word('AGENT', 'tall'), n = Math.round(EDGE.length / 2 / 2.4); return shot(n, 30, (d, f) => { d.set(a); orbit(d, f * (EDGE.length / 2 / 2.4) / n); }); }],
  'code-stream': ['Code stream', 'An editor that never stops', () => shot(112, 30, drawCode)],
  'code': ['<CODE>', '', () => textClip('<CODE>', 'wide', 'glitch')],
  'gpu': ['GPU fans', 'Two fans, opposite spin', () => shot(24, 30, (d, f) => drawCard(d, f / 24 * TAU / 3))],
  'vram': ['VRAM fill', '24 GB, eight 3 GB chips', () => shot(90, 30, (d, f) => drawVram(d, 24 * Math.min(1, f / 60)))],
  'local-ai': ['LOCAL AI', '', () => textClip('LOCAL AI', 'bold', 'glitch')],
};

const FX = {
  'boot-ripple': ['Boot ripple', 'The one beast-on runs', () => { // exact port of beastctl_anime.py --ripple
    const c = {n: 48, fps: 15, data: new Uint8Array(48 * N)};
    for (let f = 0; f < 48; f++) for (const l of LED) {
      const d = Math.hypot(l.c - 34, (l.r >> 1) - 20); let v = 0;
      for (let o = 0; o < 48; o += 12) { const ring = (f * .25 + o) % 48; if (Math.abs(d - ring) < .6) v = Math.max(v, Math.max(40, 255 - Math.trunc(ring * 5))); }
      c.data[f * N + l.i] = v;
    } return c; }],
  'ripple': ['Round ripple', 'Circles in real lid space', () => clip(40, 20, (p, f, q) => p.each(l => {
    const d = Math.hypot(l.t, l.s), w = ((d / 4.2 - q) % 1 + 1) % 1; return Math.max(0, 1 - Math.abs(w - .5) * 5.2) * clamp(1.15 - d / 17, .12, 1); }))],
  'plasma': ['Plasma', '', () => clip(120, 20, (p, f, q) => p.each(l => {
    const T = q * TAU, v = Math.sin(l.t * .55 + T) + Math.sin(l.s * .9 - 2 * T) + Math.sin(l.t * .3 + l.s * .7 + T) + Math.sin(Math.hypot(l.t - 4 * Math.cos(T), l.s - 2 * Math.sin(T)) * .9 - T); return clamp((v + 2.2) / 5, 0, 1); }))],
  'comet': ['Comet', 'Runs the edge of the band', () => {
    const path = []; for (let u = 0; u < 68; u++) path.push(UK[0][u]); for (let k = 1; k < 15; k++) path.push(UK[k][67 - k]);
    for (let u = 52; u >= 14; u--) path.push(UK[14][u]); for (let k = 13; k > 0; k--) path.push(UK[k][k]);
    return clip(path.length, 60, (p, f) => { for (const o of [0, path.length >> 1]) for (let d = 0; d < 30; d++) { const i = path[(f - d + o + path.length * 2) % path.length]; p.raw[i] = Math.max(p.raw[i], byte((1 - d / 30) ** 1.4)); } }); }],
  'rain': ['Rain', '', () => { const r = rng(5), drops = Array.from({length: 26}, () => ({c: Math.floor(r() * 68), o: r(), v: 1 + Math.floor(r() * 2), l: 8 + r() * 14}));
    return clip(80, 20, (p, f, q) => p.each(l => { let g = 0; for (const d of drops) if (Math.abs(l.c - d.c) < 1) { const y = ((q * d.v + d.o) % 1) * 96 - 10, b = y - l.r; if (b >= 0 && b < d.l) g = Math.max(g, (1 - b / d.l) ** 1.3); } return g; })); }],
  'bars': ['Equalizer', 'Made-up levels, not audio', () => { const r = rng(11), ph = Array.from({length: 17}, () => [r() * TAU, r() * TAU, 1 + Math.floor(r() * 3), 2 + Math.floor(r() * 4)]);
    return clip(96, 24, (p, f, q) => { for (let b = 0; b < 17; b++) { const [a, c, m, n] = ph[b], v = .5 + .28 * Math.sin(q * TAU * m + a) + .22 * Math.sin(q * TAU * n + c), top = Math.round(v * 14);
      for (let x = 0; x < 3; x++) for (let j = 0; j <= top; j++) p.set(b * 4 + x, 14 - j, j === top ? 1 : .62); } }); }],
  'sparkle': ['Sparkle', '', () => { const r = rng(3), st = Array.from({length: 150}, () => [Math.floor(r() * N), r(), .05 + r() * .09]);
    return clip(90, 20, (p, f, q) => { for (const [i, o, w] of st) { const d = Math.abs(((q - o + 1.5) % 1) - .5); if (d < w) p.raw[i] = Math.max(p.raw[i], byte(1 - d / w)); } }); }],
  'breathe': ['Breathe', '', () => clip(80, 20, (p, f, q) => p.each(l => (.5 - .5 * Math.cos(q * TAU)) * clamp(1.1 - Math.abs(l.s) * .12, 0, 1)))],
};
const CHECKS = {
  'edges': ['Edges', 'Outline plus the 4 corner LEDs', () => clip(2, 2, (p, f) => { for (let k = 0; k < 15; k++) for (let u = k; u <= 67 - k; u++) {
    const edge = k === 0 || k === 14 || u === k || u === 67 - k, corner = (k === 0 || k === 14) && (u === k || u === 67 - k); if (edge) p.set(u, k, corner ? (f ? 0 : 1) : .5); } })],
  'rows': ['Row walk', 'Rows 1 to 68 in wire order', () => clip(68, 10, (p, f) => p.each(l => l.r === f ? 1 : 0))],
  'greys': ['Grey steps', 'All 32 levels ASUS uses', () => clip(1, 1, p => p.each(l => Math.min(31, Math.floor((l.u - 2) / 2) < 0 ? 0 : Math.floor((l.u - 2) / 2)) / 31))],
  'full': ['Every LED', '810 on', () => clip(1, 1, p => p.each(() => 1))],
};

/* ----------------------------------------------------------------- library */
const T = (text, size, move, inv) => () => textClip(text, size, move, inv);
const SUDO = {
  'hermes-sudo': ['Hermes x SUDO', 'Staff, HERMES, SUDO, SUDOINGX in one loop', hermesSudo],
  'sudo-agentic': ['SUDO x agentic', 'Prompt, agent, net, code, GPU, VRAM, tok/s', sudoAgentic],
  'sudo': ['SUDO', '', T('SUDO', 'huge', 'still')], 'sudoingx': ['SUDOINGX', '', T('SUDOINGX', 'bold', 'still')],
  'sudo-glitch': ['SUDO glitch', '', T('SUDO', 'huge', 'glitch')], 'sudoingx-glitch': ['SUDOINGX glitch', '', T('SUDOINGX', 'bold', 'glitch')],
  'sudo-type': ['$ SUDO', '', T('$ SUDO', 'bold', 'type')], 'sudoingx-sweep': ['SUDOINGX sweep', '', T('SUDOINGX', 'bold', 'sweep')],
  'sudo-dark': ['SUDO dark', '', T('SUDO', 'huge', 'still', true)], 'sudoingx-scroll': ['SUDOINGX scroll', '', T('SUDOINGX', 'huge', 'scroll')],
  'caduceus': ['Caduceus', '', caduceus], 'hermes': ['HERMES', '', T('HERMES', 'wide', 'still')],
  'hermes-glitch': ['HERMES glitch', '', T('HERMES', 'wide', 'glitch')], 'hermes-agent': ['HERMES AGENT', '', T('HERMES AGENT', 'huge', 'scroll')],
  'rtx': ['RTX 5090', '', () => textClip('RTX 5090', 'bold', 'glitch')],
  'toks': ['241 TPS', 'Tokens per second, measured: Qwen4-35B on this laptop, 146.8 to 241.4 with MTP', () => shot(120, 30, drawToks)],
};
// Order on the page. ASUS and saved designs are slotted in by app.js.
const SHELVES = [['Effects', FX], ['AI and hardware', AI], ['Check the lid', CHECKS], ['Designs by sudo', SUDO]];
