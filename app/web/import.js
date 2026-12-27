'use strict';
/* Your own animation on the keys, the eye and the base.
   In: an image, a GIF, several painted templates (one per frame), or JSON.
   Out: {keys, eye, base}, each {n, fps, data} with data as base64 RGB. */

const MAX_IN = 300;
const pack = (n, fps, data) => ({n, fps, data: b64(data)});

async function decodeColor(file) {
  const cv = document.createElement('canvas'), g = cv.getContext('2d', {willReadFrequently: true});
  const rgb = (src, w, h, max) => { const k = Math.min(1, max / Math.max(w, h)); cv.width = Math.max(1, Math.round(w * k)); cv.height = Math.max(1, Math.round(h * k)); g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(src, 0, 0, cv.width, cv.height);
    const d = g.getImageData(0, 0, cv.width, cv.height).data, o = new Uint8Array(cv.width * cv.height * 3); for (let i = 0, j = 0; i < d.length; i += 4) { o[j++] = d[i]; o[j++] = d[i + 1]; o[j++] = d[i + 2]; } return o; };
  if (file.type === 'image/gif' && window.ImageDecoder) {
    const dec = new ImageDecoder({data: await file.arrayBuffer(), type: file.type}); await dec.tracks.ready; const n = Math.min(MAX_IN, dec.tracks.selectedTrack.frameCount), parts = []; let us = 0;
    for (let i = 0; i < n; i++) { const {image} = await dec.decode({frameIndex: i}); parts.push(rgb(image, image.displayWidth, image.displayHeight, 256)); us += image.duration || 1e5; image.close(); }
    const data = new Uint8Array(parts[0].length * n); parts.forEach((p, i) => data.set(p, i * p.length)); return {w: cv.width, h: cv.height, n, fps: clamp(1e6 * n / us, 1, 60), data};
  }
  if (file.type === 'image/gif' && !DEMO) { const r = await api('decode?color=1', {method: 'POST', body: file}); return {...r, data: unb64(r.data)}; }
  const url = URL.createObjectURL(file), im = new Image(); im.src = url; try { await im.decode(); } catch { throw Error('That image could not be read'); } finally { setTimeout(() => URL.revokeObjectURL(url)); }
  const data = rgb(im, im.naturalWidth || 1024, im.naturalHeight || 725, 1024); return {w: cv.width, h: cv.height, n: 1, fps: 1, data};
}

/* A picture shaped like the deck (400 x 290) is laid over it one to one. Anything
   else covers the block of keys, cropped to fit. The base takes its colors from the
   picture's rim and the eye from its average. */
function pictureToLights(img) {
  const whole = Math.abs(img.w / img.h - DECK_W / DECK_H) < .012, box = whole ? [0, 0, DECK_W, DECK_H] : [24, 53, 376, 180];
  const k = Math.max((box[2] - box[0]) / img.w, (box[3] - box[1]) / img.h), cx = (box[0] + box[2]) / 2, cy = (box[1] + box[3]) / 2, frame = img.w * img.h * 3;
  const px = (f, x, y) => { const u = clamp(Math.floor(whole ? x / DECK_W * img.w : (x - cx) / k + img.w / 2), 0, img.w - 1), v = clamp(Math.floor(whole ? y / DECK_H * img.h : (y - cy) / k + img.h / 2), 0, img.h - 1); return f * frame + (v * img.w + u) * 3; };
  const area = (f, x, y, w, h) => { const c = [0, 0, 0]; for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) { const o = px(f, x + i * w / 5, y + j * h / 5); for (let q = 0; q < 3; q++) c[q] += img.data[o + q] / 25; } return c; };
  const keys = new Uint8Array(img.n * 312), eye = new Uint8Array(img.n * 3), base = new Uint8Array(img.n * 36);
  for (let f = 0; f < img.n; f++) {
    for (const q of KEYS) keys.set(area(f, q.x, q.y, q.w, q.h).map(Math.round), (f * 104 + q.id) * 3);
    BASE.forEach((b, i) => { const x = whole ? clamp(b.x, 9, DECK_W - 9) : box[0] + 8 + b.x / DECK_W * (box[2] - box[0] - 16), y = whole ? clamp(b.y, 9, DECK_H - 9) : box[1] + 8 + b.y / DECK_H * (box[3] - box[1] - 16); base.set(area(f, x, y, 18, 18).map(Math.round), (f * 12 + i) * 3); });
    const m = [0, 0, 0]; let n = 0; for (let o = f * frame; o < (f + 1) * frame; o += 3 * 17) { for (let q = 0; q < 3; q++) m[q] += img.data[o + q]; n++; } const top = Math.max(...m) / n, up = top > 4 ? Math.min(255, top * 1.8) / top : 0; eye.set(m.map(v => Math.round(v / n * up)), f * 3);
  }
  return {keys: pack(img.n, img.fps, keys), eye: pack(img.n, img.fps, eye), base: pack(img.n, img.fps, base), whole};
}

// Several painted templates, in name order, one frame each. The lid may be in them too.
function templatesToLights(texts, fps = 8) {
  const t = texts.map(readTemplate), out = {}, n = t.length;
  for (const [key, ids] of [['keys', KEYS.map(k => k.id)], ['eye', [EYE_LAMP]], ['base', BASE.map(b => b.id)]]) {
    if (!t.some(x => ids.some(i => i in x.lamps))) continue;
    const d = new Uint8Array(n * ids.length * 3); t.forEach((x, f) => ids.forEach((id, i) => d.set(rgbOf(x.lamps[id] || '#000000'), (f * ids.length + i) * 3))); out[key] = pack(n, fps, d);
  }
  if (t.some(x => x.lid)) { const d = new Uint8Array(n * N); t.forEach((x, f) => x.lid && d.set(x.lid, f * N)); out.lid = {n, fps, data: d}; }
  return out;
}

/* JSON: {"name": "...", "keys": {...}, "eye": {...}, "base": {...}}, any of the three.
   Each is {"fps": 12, "frames": [["#ff0000", ...one per light], ...]}, or the packed
   form this page exports, {"n", "fps", "data"}. */
function jsonToLights(j) {
  const out = {name: j.name};
  for (const [key, L] of Object.entries(LAYERS)) {
    const p = j[key]; if (!p) continue; const m = L.lamps.length; let data, n;
    if (p.frames) { n = p.frames.length; data = new Uint8Array(n * m * 3); p.frames.forEach((fr, f) => { if (fr.length !== m) throw Error(`${L.label}: frame ${f + 1} has ${fr.length} colors, it needs ${m}`); fr.forEach((c, i) => { if (!/^#[0-9a-f]{6}$/i.test(c)) throw Error(`${L.label}: "${c}" is not a color like #ff8800`); data.set(rgbOf(c), (f * m + i) * 3); }); }); }
    else { data = unb64(p.data || ''); n = data.length / (m * 3); }
    if (!n || n % 1 || n > LIGHT_MAX) throw Error(`${L.label}: the frame data has the wrong size`);
    out[key] = pack(n, clamp(+p.fps || 10, .2, 60), data);
  }
  if (!out.keys && !out.eye && !out.base) throw Error('No keys, eye or base in that JSON'); return out;
}
