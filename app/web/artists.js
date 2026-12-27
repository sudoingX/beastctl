'use strict';
/* Artist kit: templates with every light as its own named shape, data tables,
   and the way back in. Paint a template in Illustrator, Figma, Inkscape or
   anything that keeps ids, import it, and each shape drives its own LED. */

const download = (name, text, type) => { const a = document.createElement('a'); a.href = URL.createObjectURL(text instanceof Blob ? text : new Blob([text], {type})); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
const f1 = v => +v.toFixed(1);

const KIT = {
  // One diamond per LED, exactly the 3x3 holes above it. Black is off, white is full.
  lidSvg() {
    const w = 3 * HX, h = 3 * HY, leds = LED.map(l => `<path id="led-${l.i + 1}" d="M${f1(l.x - w)} ${f1(l.y)}L${f1(l.x)} ${f1(l.y - h)}L${f1(l.x + w)} ${f1(l.y)}L${f1(l.x)} ${f1(l.y + h)}Z"/>`).join('\n');
    return `<svg xmlns="http://www.w3.org/2000/svg" width="399mm" height="303mm" viewBox="0 0 ${W} ${H}">
<title>ROG Strix SCAR 18 lid, 810 LEDs</title>
<desc>Fill any shape in the "leds" group. Black is off, white is full, greys work. Keep the ids. Then import this file in beastctl.</desc>
<g id="guide" fill="none" stroke="#777" stroke-width="4"><rect id="guide-lid" width="${W}" height="2570" rx="92" fill="#1b1b1e"/><rect id="guide-hinge" y="2596" width="${W}" height="266" rx="60" fill="#1b1b1e"/>
<path id="guide-holes" stroke="#4a4a50" stroke-width="8.8" stroke-linecap="round" d="${HOLES.map(([x, y]) => `M${f1(x)} ${f1(y)}h.1`).join('')}"/></g>
<g id="leds" fill="#000" stroke="#3a3a40" stroke-width="1.5">
${leds}
</g></svg>`;
  },
  // Outlines only, on transparent, to lay over a painting of the same size.
  lidPng() {
    const c = document.createElement('canvas'); c.width = W; c.height = H; const g = c.getContext('2d'); g.strokeStyle = 'rgba(255,60,50,.8)'; g.lineWidth = 2; g.font = '17px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = 'rgba(255,60,50,.9)';
    for (const l of LED) { g.beginPath(); g.moveTo(l.x - 3 * HX, l.y); g.lineTo(l.x, l.y - 3 * HY); g.lineTo(l.x + 3 * HX, l.y); g.lineTo(l.x, l.y + 3 * HY); g.closePath(); g.stroke(); g.fillText(l.i + 1, l.x, l.y); }
    g.strokeRect(1, 1, W - 2, H - 2); c.toBlob(b => download('scar18-lid-guide.png', b));
  },
  deckSvg() {
    const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    return `<svg xmlns="http://www.w3.org/2000/svg" width="460mm" height="470mm" viewBox="-30 -150 460 470">
<title>ROG Strix SCAR 18 keys, base light and eye, 117 lights</title>
<desc>Fill the shapes with any color. Black is off. Keep the ids. Then import this file in beastctl.</desc>
<g id="guide" fill="#1b1b1e"><rect id="guide-deck" width="400" height="290" rx="11"/></g>
<g id="keys" fill="#000" stroke="#555" stroke-width=".4">
${KEYS.map(k => `<rect id="key-${k.id}" x="${f1(k.x - k.w / 2)}" y="${f1(k.y - k.h / 2)}" width="${k.w}" height="${k.h}" rx="1.8"/>`).join('\n')}
</g>
<g id="base" fill="#000" stroke="#555" stroke-width=".4">
${BASE.map((b, i) => { const px = b.x < 10 ? (b.x === 0 ? 0 : 1) : b.x === 400 ? 0 : -1, py = b.y < 10 ? (b.y === 0 ? 0 : 1) : b.y === 290 ? 0 : -1, cx = b.x < 200 ? -14 + px * 60 : 414 + px * 60, cy = b.y < 145 ? -14 + py * 60 : 304 + py * 60; return `<circle id="base-${i + 1}" cx="${cx}" cy="${cy}" r="7"/>`; }).join('\n')}
</g>
<g transform="translate(150 -140) scale(.11)"><path id="eye" fill="#000" stroke="#555" stroke-width="4" d="M62 294Q150 385 242 449Q150 432 112 398Q86 360 62 294ZM188 322Q290 375 330 374Q480 235 610 125Q740 70 917 79Q820 108 700 170Q520 285 370 410Q312 452 338 490Q360 522 396 558Q300 520 255 435Q225 380 188 322ZM355 461Q560 325 700 230Q800 180 962 156Q955 188 942 203Q820 255 700 310Q560 380 450 456Q560 495 640 497Q700 494 730 450Q765 400 784 348Q690 372 586 404Q700 328 923 246Q880 350 780 490Q720 556 670 556Q520 545 355 461Z"/></g>
<g id="labels" fill="#9a9a9a" font-family="sans-serif" font-size="4" text-anchor="middle" pointer-events="none">
${KEYS.filter(k => k.label).map(k => `<text x="${k.x}" y="${k.y + 1.4}">${esc(k.label)}</text>`).join('\n')}
</g></svg>`;
  },
  deckPng() {
    const k = 8, c = document.createElement('canvas'); c.width = DECK_W * k; c.height = DECK_H * k; const g = c.getContext('2d'); g.strokeStyle = g.fillStyle = 'rgba(255,60,50,.9)'; g.lineWidth = 3; g.font = '26px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
    for (const q of KEYS) { g.strokeRect((q.x - q.w / 2) * k, (q.y - q.h / 2) * k, q.w * k, q.h * k); g.fillText(q.id, q.x * k, q.y * k); } g.strokeRect(2, 2, c.width - 4, c.height - 4);
    for (const b of BASE) { g.beginPath(); g.arc(clamp(b.x, 9, DECK_W - 9) * k, clamp(b.y, 9, DECK_H - 9) * k, 16, 0, TAU); g.stroke(); } c.toBlob(b => download('scar18-keyboard-guide.png', b));
  },
  ledsCsv: () => 'led,row,col,x_mm,y_mm,along,across\n' + LED.map(l => [l.i + 1, l.r + 1, UKcol(l), f1(l.x / MM), f1(l.y / MM), l.u, l.k].join(',')).join('\n') + '\n',
  lampsCsv: () => 'lamp,layer,label,x_mm,y_mm,hid_key_code\n' + LAMPS.map(([x, y, code], i) => [i, i < 104 ? 'keys' : i === 104 ? 'eye' : 'base', i < 104 ? `"${KEYS[i].label.replace(/"/g, '""')}"` : '', x, y, code].join(',')).join('\n') + '\n',
};
const UKcol = l => LED.filter(o => o.r === l.r && o.i <= l.i).length;

// Read a painted template. Returns {lid: 810 bytes or null, lamps: {id: '#rrggbb'}, count}.
function readTemplate(text) {
  const doc = new DOMParser().parseFromString(text, 'image/svg+xml'); if (doc.querySelector('parsererror')) throw Error('That SVG could not be read');
  const rules = {}; for (const s of doc.querySelectorAll('style')) for (const m of s.textContent.matchAll(/\.([\w-]+)[^{}]*\{([^}]*)\}/g)) { const f = /(?:^|;)\s*fill:\s*([^;]+)/.exec(m[2]); if (f) rules[m[1]] = f[1].trim(); }
  const g = document.createElement('canvas').getContext('2d'), fill = el => {
    for (let e = el; e && e.getAttribute; e = e.parentNode) { const v = /(?:^|;)\s*fill:\s*([^;]+)/.exec(e.getAttribute('style') || '')?.[1] || (e.getAttribute('class') || '').split(/\s+/).map(c => rules[c]).find(Boolean) || e.getAttribute('fill'); if (v && v !== 'inherit') return v.trim(); } return '#000'; };
  const rgb = el => { const v = fill(el); if (v === 'none' || v.startsWith('url')) return [0, 0, 0]; g.fillStyle = '#000'; g.fillStyle = v; g.clearRect(0, 0, 1, 1); g.fillRect(0, 0, 1, 1); const p = g.getImageData(0, 0, 1, 1).data, a = p[3] / 255; return [p[0] * a, p[1] * a, p[2] * a]; };
  const out = {lid: null, lamps: {}, count: 0};
  for (const el of doc.querySelectorAll('[id]')) {
    const m = /^(led|key|base|eye)(?:-(\d+))?/.exec(el.id); if (!m || el.tagName === 'g') continue; const n = +m[2], c = rgb(el);
    if (m[1] === 'led' && n >= 1 && n <= N) { out.lid ||= new Uint8Array(N); out.lid[n - 1] = byte((.299 * c[0] + .587 * c[1] + .114 * c[2]) / 255); out.count++; }
    else if (m[1] === 'key' && n >= 0 && n < 104) { out.lamps[n] = hexOf(c); out.count++; }
    else if (m[1] === 'base' && n >= 1 && n <= 12) { out.lamps[BASE_AT + n - 1] = hexOf(c); out.count++; }
    else if (m[1] === 'eye') { out.lamps[EYE_LAMP] = hexOf(c); out.count++; }
  }
  if (!out.count) throw Error('No led-, key-, base- or eye shapes in that SVG. Start from the template and keep its ids.');
  return out;
}
