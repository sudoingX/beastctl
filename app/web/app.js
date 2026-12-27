'use strict';
/* State, the laptop connection, and every control on the page. */

/* ------------------------------------------------------------------- state */
const S = {src: null, out: null, base: 15, fps: 15, frame: 0, playing: true, anchor: performance.now(), id: null, name: '', live: false, tab: 'text', undo: [], edited: false, lidOn: true, scene: null};
const COPY = ['on', 'fx', 'a', 'b', 'level', 'speed'];
const copyLayer = p => ({...Object.fromEntries(COPY.map(k => [k, p[k]])), paint: {...p.paint}, ...(p.clip && {clip: p.clip}), ...(p.react && {react: {...p.react}})});
let HITS = [];                    // key presses drawn on this page, only from this page
const copyLook = l => ({keys: copyLayer(l.keys), eye: copyLayer(l.eye), base: copyLayer(l.base)});
let LOOK = copyLook(SCENES.neural), SEL = 'lid', BRUSH = '#ff2a1f', painting = false, DEMO = false, MODEL = null, DECK = {mode: 'off', error: null, rev: 0};
let BAKED = bakeLook(LOOK), baked = true, lightsFrom = performance.now();
const DARK = new Uint8Array(N), lampNow = new Uint8Array(LAMPS.length * 3), lampWas = new Uint8Array(LAMPS.length * 3), CLIENT = Math.random().toString(36).slice(2);
const crcT = Uint32Array.from({length: 256}, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ n >>> 1 : n >>> 1; return n >>> 0; });
const crc = d => { let c = ~0; for (let i = 0; i < d.length; i++) c = crcT[(c ^ d[i]) & 255] ^ c >>> 8; return ~c >>> 0; };
const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(props)) k in e ? e[k] = v : e.setAttribute(k, v); e.append(...kids); return e; };

/* ---------------------------------------------------------- the lid design */
function load(c, name, id = null, keepUndo = false) {
  S.src = c; S.base = c.fps; S.name = name; S.id = id; S.edited = false; if (!keepUndo) S.undo = [];
  S.frame = 0; S.anchor = performance.now(); S.playing = c.n > 1; $('#name').value = name; $('#scrub').max = c.n - 1;
  if (!S.lidOn) lidLayer(true, false); markCards(); refresh(); listLayers();
}
function refresh() {               // rebuild the exact bytes both the simulator and the lid use
  const level = $('#o-l').value / 100, d = S.src.data;
  S.out = level === 1 ? d.slice() : Uint8Array.from(d, v => Math.round(v * level));
  S.fps = clamp(S.base * 2 ** ($('#o-s').value / 10), .2, 60);
  $('#o-lv').textContent = Math.round(level * 100) + '%'; $('#o-sv').textContent = S.src.n > 1 ? S.fps.toFixed(1) + ' fps' : 'still';
  $('#play').disabled = S.src.n < 2; $('#play').textContent = S.playing ? 'Pause' : 'Play'; $('#undo').disabled = !S.undo.length;
  $('#d-del').disabled = S.src.n < 2; dirty = true; push();
}
const cur = () => S.out.subarray(S.frame * N, S.frame * N + N);
let deckAt = 0;
function tick(now) {
  if (S.src) {
    if (S.playing && S.lidOn) { const f = Math.floor(Math.max(0, now - S.anchor) / 1000 * S.fps) % S.src.n; if (f !== S.frame) { S.frame = f; dirty = true; } }
    if (dirty) { dirty = false; drawLight(S.lidOn ? cur() : DARK); $('#scrub').value = S.frame; $('#frame').textContent = S.src.n > 1 ? `${S.frame + 1} / ${S.src.n}` : '1 frame'; }
    if (!baked) { baked = true; BAKED = bakeLook(LOOK); deckDirty = true; }
    if (deckDirty || HITS.length || (now - deckAt > 32 && Object.values(BAKED).some(c => c.n > 1))) {
      deckAt = now; lampsAt(BAKED, Math.max(0, now - lightsFrom) / 1000, lampNow);
      HITS = HITS.filter(h => now - h.at < 1200); if (HITS.length && LOOK.keys.on && LOOK.keys.react) drawPresses(lampNow, LOOK.keys.react, HITS, now);
      if (deckDirty || lampNow.some((v, i) => v !== lampWas[i])) { deckDirty = false; lampWas.set(lampNow); drawDeck(lampNow); }
    }
  }
  requestAnimationFrame(tick);
}
function setPlaying(on, frame = S.frame) { S.playing = on && S.src.n > 1; S.frame = clamp(frame, 0, S.src.n - 1); S.anchor = performance.now() - S.frame / S.fps * 1000; refresh(); }

/* -------------------------------------------------------------- the laptop */
const api = async (p, o) => { const r = await fetch('api/' + p, o), j = await r.json(); if (!r.ok) throw Error(j.error || r.statusText); return j; };
const say = (t, bad) => { const e = $('#status'); e.textContent = t; e.classList.toggle('bad', !!bad); };
let PAGE = 0, pushT = 0, lookT = 0, mine = 0, myRev = -1, busy = false, checked = '';
const outgoing = () => S.playing ? S.out : cur().slice();
function setLive(on) { S.live = on; $('#lid').setAttribute('aria-checked', on); $('#lid span').textContent = DECK.mode !== 'off' ? (on ? 'On the laptop' : 'Show on laptop') : on ? 'Lid is on' : 'Show lid on laptop'; }
const screenOnly = () => !DEMO && DECK.mode === 'off', isShared = () => DECK.mode === 'shared';
// In shared mode the real keys, eye and base get one color: the keys' if they are on, else the base's, else the eye's.
function sharedColor() {
  const k = ['keys', 'base', 'eye'].find(q => LOOK[q].on); if (!k) return {from: null, color: '#000000', effect: 0};
  const p = LOOK[k]; return {from: k, color: hexOf(dim(rgbOf(p.a), p.level / 100)), effect: LIGHTS[p.fx].free ? 2 : p.fx === 'breathe' || p.fx === 'heartbeat' ? 1 : 0};
}
function push() { if (!S.live || !S.lidOn || !hasLid()) return; clearTimeout(pushT); pushT = setTimeout(sendLid, 90); }
const hasLid = () => MODEL?.device;
async function sendLid() {
  if (busy) { pushT = setTimeout(sendLid, 60); return; }
  pushT = 0; busy = true; const d = outgoing(); mine = crc(d); checked = '';
  try {
    const t0 = performance.now(), st = await api(`play?name=${encodeURIComponent(S.name)}&fps=${S.fps}`, {method: 'POST', body: d});
    if (S.playing) S.anchor = (t0 + performance.now()) / 2 - st.lid.playing.elapsed * 1000;
    const v = await api('verify', {method: 'POST'}); checked = v.match === v.leds ? 'all 810 LEDs read back correct' : `only ${v.match} of 810 LEDs read back correct`;
    status(await api('state'));
  } catch (e) { say(e.message, true); if (screenOnly()) setLive(false); }
  busy = false;
}
function sendLook() {
  if (!S.live) return; clearTimeout(lookT);
  lookT = setTimeout(async () => {
    const c = bakeLook(LOOK), sh = sharedColor(), body = JSON.stringify({look: {layers: copyLook(LOOK), scene: S.scene, from: CLIENT}, shared: {color: sh.color.slice(1), effect: sh.effect},
      layers: Object.fromEntries(Object.entries(c).map(([k, v]) => [k, {n: v.n, fps: v.fps, data: b64(v.data)}]))});
    try { const t0 = performance.now(), st = await api('look', {method: 'POST', body}); myRev = st.deck.rev; follow(st.deck, (t0 + performance.now()) / 2); status(st); } catch (e) { say(e.message, true); } lookT = 0; }, 180);
}
// Keep the drawn lights in step with the real ones.
function follow(deck, mid) { if (deck.elapsed != null) { const a = mid - deck.elapsed * 1000; if (Math.abs(a - lightsFrom) > 30) { lightsFrom = a; deckDirty = true; } } }
function status(st) {
  const was = DECK.mode; DECK = st.deck; if (was !== DECK.mode) { listLayers(); setLive(S.live); } MODEL = {...st.model, device: st.lid.device}; noteDeck();
  if (st.deck.error) return say(st.deck.error, true);
  if (st.lid.error) return say(st.lid.error, true);
  if (!st.lid.device && screenOnly()) return say(st.model.lid ? 'Lid controller not found. The simulator still works.' : `${st.model.name} has no 810 LED lid. The simulator still works.`);
  if (!st.on) return say(`${st.model.name}, lights off`);
  const p = st.lid.playing; say(p ? `On the lid: ${p.name}${p.n > 1 ? `, ${p.fps.toFixed(1)} fps` : ''}${checked ? `, ${checked}` : ''}` : `${st.model.name}, lid dark`, checked.startsWith('only'));
  if (!$('#status').classList.contains('bad')) $('#status').textContent += screenOnly() ? '. Keys, eye and base show on screen only.' : isShared() ? '. Keys, eye and base share one color.' : '';
}
const pushPending = () => busy || pushT || (S.live && S.lidOn && crc(outgoing()) !== mine);
async function poll() {
  try {
    const t0 = performance.now(), st = await api('state'), mid = (t0 + performance.now()) / 2; const first = !MODEL;
    PAGE ||= st.page;                                                     // the page files changed: pick up the new version
    if (st.page !== PAGE) { if (!S.edited && !painting && document.activeElement?.type !== 'text') return location.reload(); say('beastctl was updated. Save your work, then reload this page.', true); setTimeout(poll, 4000); return; }
    if (!busy) {
      const p = st.lid.playing; status(st);
      if (st.on && st.deck.rev !== myRev && !lookT) {                     // another tab or device changed the colors
        const j = await api('look'); myRev = j.rev; if (j.look && j.look.from !== CLIENT) { LOOK = copyLook(j.look.layers); S.scene = j.look.scene; baked = false; listLayers(); inspect(); markCards(); }
      }
      if (p && p.crc !== mine && !(S.live && pushPending())) {            // ... or the lid
        const c = await api('playing'); mine = c.crc; checked = ''; setLive(false); $('#o-l').value = 100; $('#o-s').value = 0; const sc = S.scene; load({n: c.n, fps: c.fps, data: unb64(c.data)}, c.name); S.scene = sc; markCards();
      } else if (p) { if (S.playing && p.n === S.src.n) { const a = mid - p.elapsed * 1000; if (Math.abs(a - S.anchor) > 25) S.anchor = a; } }
      else if (st.on && S.live && S.lidOn && hasLid() && !pushPending()) lidLayer(false, false);
      if (first && st.on && !p) lidLayer(false, false);
      if (st.on && !lookT) follow(st.deck, mid);
      setLive(st.on);
    }
    $('#lid').disabled = !st.lid.device && screenOnly();
  } catch {
    if (!MODEL) { DEMO = true; $('#lid').hidden = true; say('Demo. Design here, then install beastctl to play it on your own laptop.'); listLayers(); inspect(); noteDeck(); return; }
    say('Lost the connection to beastctl', true);
  }
  setTimeout(poll, 1500);
}
$('#lid').onclick = async () => {
  if (S.live) { setLive(false); clearTimeout(pushT); clearTimeout(lookT); pushT = lookT = 0; mine = 0; try { status(await api('stop', {method: 'POST'})); } catch (e) { say(e.message, true); } }
  else { setLive(true); say('Sending'); sendLook(); if (S.lidOn && hasLid()) sendLid(); }
};

/* ------------------------------------------------------------------ layers */
function lidLayer(on, tell = true) {
  S.lidOn = on; dirty = true; listLayers(); if (!tell || !S.live) return;
  if (on) push(); else { clearTimeout(pushT); pushT = 0; mine = 0; api('lid-off', {method: 'POST'}).then(status).catch(e => say(e.message, true)); }
}
function touched(scene = null) { S.scene = scene; baked = false; listLayers(); markCards(); sendLook(); }
const swatch = p => !p.on ? 'transparent' : LIGHTS[p.fx].custom ? 'conic-gradient(#fff,#888,#fff,#888,#fff)' : LIGHTS[p.fx].free ? 'conic-gradient(#f33,#fd3,#3f6,#3df,#53f,#f3c,#f33)' : LIGHTS[p.fx].two ? `linear-gradient(120deg,${p.a} 35%,${p.b} 65%)` : p.a;
function listLayers() {
  const row = (key, name, now, bg, on, flip) => { const li = el('li'); li.toggleAttribute('data-on', SEL === key);
    const i = el('i'); i.style.background = bg; const b = el('button', {className: 'pick', onclick: () => select(key)}, i, el('b', {textContent: name}), el('small', {textContent: now})); b.setAttribute('aria-pressed', SEL === key); b.style.color = 'var(--ink)';
    const s = el('button', {className: 'sw', onclick: () => flip(!on)}); s.setAttribute('role', 'switch'); s.setAttribute('aria-checked', on); s.setAttribute('aria-label', `${name} on or off`); li.append(b, s); return li; };
  $('#layers').replaceChildren(row('lid', 'Lid', S.lidOn ? S.name : 'Off', S.lidOn ? '#f4f8ff' : 'transparent', S.lidOn, on => lidLayer(on)),
    ...Object.entries(LAYERS).map(([k, L]) => { const p = LOOK[k], n = Object.keys(p.paint).length; return row(k, L.label, p.on ? LIGHTS[p.fx].label + (n ? `, ${n} painted` : '') + (screenOnly() ? ', on screen only' : isShared() && sharedColor().from !== k ? `, laptop uses the ${sharedColor().from} color` : '') : 'Off', swatch(p), p.on, on => { p.on = on; inspect(); touched(); }); }));
}
function select(key, look = true) {
  SEL = key; painting = false; $('#s-lid').hidden = key !== 'lid'; $('#s-color').hidden = key === 'lid'; listLayers(); inspect(); cursor();
  if (look && cam.mode && cam.mode !== 'all') fit(key === 'keys' || key === 'base' ? 'deck' : 'lid');
}
const cursor = () => view.classList.toggle('paint', SEL === 'lid' ? S.tab === 'draw' : painting);
function inspect() {
  if (SEL === 'lid') return; const L = LAYERS[SEL], p = LOOK[SEL], fx = LIGHTS[p.fx];
  $('#c-part').textContent = L.part;
  $('#c-fx').replaceChildren(...[...L.fx, ...(p.clip ? ['custom'] : [])].map(k => { const b = el('button', {textContent: LIGHTS[k].label, onclick: () => { p.fx = k; p.on = true; if (LIGHTS[k].two && p.b === p.a) p.b = '#000000'; inspect(); touched(); }}); b.setAttribute('aria-pressed', k === p.fx); return b; }));
  $('#c-colors').hidden = (fx.free || fx.custom) && !painting; $('#c-a').value = painting ? BRUSH : p.a; $('#c-a').nextElementSibling.textContent = painting ? 'Brush' : 'Color'; $('#c-bw').hidden = painting || !fx.two; $('#c-b').value = p.b;
  $('#c-sw').replaceChildren(...SWATCHES.map(c => { const b = el('button', {title: c, onclick: () => setColor(c)}); b.setAttribute('aria-label', `Color ${c}`); b.style.background = c; return b; }));
  $('#c-l').value = p.level; $('#c-lv').textContent = p.level + '%'; $('#c-sw2').hidden = !!fx.still || (fx.custom && p.clip?.n === 1); $('#c-s').value = p.speed; $('#c-sv').textContent = (2 ** (p.speed / 10)).toFixed(1) + 'x';
  $('#c-press').hidden = SEL !== 'keys'; const re = LOOK.keys.react;
  $('#c-react').replaceChildren(...[['', 'Nothing'], ...Object.entries(REACT).map(([k, v]) => [k, v.label])].map(([k, label]) => { const b = el('button', {textContent: label, onclick: () => { if (k) { LOOK.keys.react = {fx: k, color: re?.color || '#ffffff'}; LOOK.keys.on = true; HITS.push({...KEYS[63], at: performance.now()}); } else delete LOOK.keys.react; inspect(); touched(); }}); b.setAttribute('aria-pressed', k === (re?.fx || '')); return b; }));
  $('#c-rc').hidden = !re; $('#c-r').value = re?.color || '#ffffff'; $('#c-rn').hidden = !re; $('#c-rn').textContent = DEMO || DECK.react === 'on' ? 'Click a key here to try it.' : DECK.react === 'denied' ? 'Click a key here to try it. The laptop is not allowed to read the keyboard yet: run ./install.sh --react again.' : 'Click a key here to try it. To react to real typing, run ./install.sh --react. It lets beastctl read the keyboard, only to turn presses into light.';
  $('#c-paint').hidden = SEL === 'eye'; $('#c-p').checked = painting; $('#c-pl').textContent = SEL === 'keys' ? 'Paint keys one by one' : 'Paint base zones one by one';
  $('#c-groups').hidden = !painting || SEL !== 'keys'; $('#c-clear').hidden = !Object.keys(p.paint).length; noteDeck();
}
function setColor(c) { if (painting) BRUSH = c; else { LOOK[SEL].a = c; LOOK[SEL].on = true; } inspect(); if (!painting) touched(); }
function noteDeck() { const e = $('#c-note'), t = DEMO ? '' : DECK.error || (screenOnly() ? 'These lights are simulator only on this laptop. The README says which ones are supported.' : isShared() ? 'On the real laptop, keys, eye and base share one color. Breathe and the rainbow effects run there too, the rest hold their main color.' : ''); e.textContent = t; e.hidden = !t; }
$('#c-a').oninput = e => { if (painting) BRUSH = e.target.value; else { LOOK[SEL].a = e.target.value; touched(); } };
$('#c-r').oninput = e => { if (LOOK.keys.react) { LOOK.keys.react.color = e.target.value; touched(); } };
$('#c-b').oninput = e => { LOOK[SEL].b = e.target.value; touched(); };
$('#c-l').oninput = e => { LOOK[SEL].level = +e.target.value; $('#c-lv').textContent = e.target.value + '%'; touched(); };
$('#c-s').oninput = e => { LOOK[SEL].speed = +e.target.value; $('#c-sv').textContent = (2 ** (e.target.value / 10)).toFixed(1) + 'x'; touched(); };
$('#c-p').onchange = e => { painting = e.target.checked; inspect(); cursor(); };
$('#c-clear').onclick = () => { snapLook(); LOOK[SEL].paint = {}; inspect(); touched(); };
$('#c-groups').append(...Object.entries(GROUPS).map(([name, ids]) => el('button', {textContent: name, onclick: () => { snapLook(); LOOK.keys.on = true; for (const i of ids) LOOK.keys.paint[i] = BRUSH; inspect(); touched(); }})));

/* ----------------------------------------------------------------- library */
const unb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)), b64 = d => { let s = ''; for (let i = 0; i < d.length; i += 8192) s += String.fromCharCode(...d.subarray(i, i + 8192)); return btoa(s); };
const items = new Map(), scenes = new Map(), queue = [];
const work = () => { const j = queue.shift(); if (j) { j(); setTimeout(work); } };
const poster = c => { let best = 0, f = 0; for (let q = 0; q < c.n; q += Math.max(1, c.n >> 5)) { let s = 0; for (let i = q * N; i < q * N + N; i += 3) s += c.data[i] > 90 ? 1 : 0; s = s > 150 ? 150 - (s - 150) * .6 : s; if (s > best) { best = s; f = q; } } return f; };
function dots(g, c, k, x0, y0) { const f = c ? poster(c) : 0; for (const l of LED) { const v = c ? c.data[f * N + l.i] / 255 : 0; g.fillStyle = v ? `rgba(240,246,255,${.12 + .88 * Math.sqrt(v)})` : '#232328'; g.fillRect((l.x - x0) * k - 58 * k / 2, (l.y - y0) * k - 12 * k, 68 * k, 26 * k); } }
function thumb(cv, c) { const w = cv.width = 220, h = cv.height = Math.round(w * 2193 / 3127), g = cv.getContext('2d'); g.fillStyle = '#131316'; g.fillRect(0, 0, w, h); dots(g, c, w / 3290, 160, 235); }
function sceneThumb(cv, sc) {
  const w = cv.width = 220, h = cv.height = 176, g = cv.getContext('2d'), c = lampsAt(bakeLook(sc), .9, new Uint8Array(LAMPS.length * 3)); g.fillStyle = '#131316'; g.fillRect(0, 0, w, h);
  dots(g, sc.lid && items.get(sc.lid)?.get(), 150 / 3290, 60, 150);
  const e = [...c.slice(312, 315)], on = sum(e) > 3; g.fillStyle = on ? css(...e) : '#2a2a2f'; g.save(); g.translate(150, 22); g.scale(.062, .062); if (on) { g.shadowColor = css(...e); g.shadowBlur = 14; } EYE_SMALL.forEach(p => g.fill(p)); g.restore();
  const X = 40, Y = 104, k = .35; for (const p of BASE) { const o = p.id * 3, x = X + p.x * k, y = Y + (p.y > 100 ? 58 : 0), gr = g.createRadialGradient(x, y, 0, x, y, 34); gr.addColorStop(0, css(c[o], c[o + 1], c[o + 2], .55)); gr.addColorStop(1, css(c[o], c[o + 1], c[o + 2], 0)); g.fillStyle = gr; g.fillRect(x - 34, y - 34, 68, 68); }
  g.fillStyle = '#17171b'; g.beginPath(); g.roundRect(X, Y, 140, 58, 4); g.fill();
  for (const q of KEYS) { const o = q.id * 3; g.fillStyle = sum([...c.slice(o, o + 3)]) > 3 ? css(c[o], c[o + 1], c[o + 2]) : '#2a2a2f'; g.fillRect(X + (q.x - q.w / 2) * k, Y + (q.y - 52) * k * 1.12, q.w * k - .8, q.h * k - 1); }
}
const EYE_SMALL = ['M62 294Q150 385 242 449Q150 432 112 398Q86 360 62 294Z', 'M188 322Q290 375 330 374Q480 235 610 125Q740 70 917 79Q820 108 700 170Q520 285 370 410Q312 452 338 490Q360 522 396 558Q300 520 255 435Q225 380 188 322Z', 'M355 461Q560 325 700 230Q800 180 962 156Q955 188 942 203Q820 255 700 310Q560 380 450 456Q560 495 640 497Q700 494 730 450Q765 400 784 348Q690 372 586 404Q700 328 923 246Q880 350 780 490Q720 556 670 556Q520 545 355 461Z'].map(s => new Path2D(s));
function card(id, name, note, kind, paint, saved) {
  const cv = el('canvas'), b = el('button', {title: note || name, onclick: () => kind === 'scene' ? openScene(id) : S.tab === 'merge' && SEL === 'lid' ? toggleMerge(id) : open(id)}, cv, el('span', {textContent: name})), c = el('div', {className: kind === 'scene' ? 'card scene' : 'card'}, b);
  c.dataset.id = kind === 'scene' ? 'scene:' + id : id; queue.push(() => paint(cv));
  if (saved) { const x = el('button', {className: 'del', textContent: 'Delete', onclick: async () => { if (confirm(`Delete "${name}"?`)) { await store.remove(kind, id.slice(5)); buildLibrary(); } }}); x.setAttribute('aria-label', `Delete ${name}`); c.append(x); }
  return c;
}
const shelf = (title, cards) => cards.length ? [el('h2', {textContent: title}), el('div', {className: 'shelf'}, ...cards)] : [];
const lidCards = (entries, saved) => entries.map(({id, name, note, make}) => { let c; items.set(id, {name, get: () => c ||= make()}); return card(id, name, note, 'design', cv => thumb(cv, items.get(id).get()), saved); });
const sceneCards = (obj, saved) => Object.entries(obj).map(([id, sc]) => { scenes.set(id, sc); return card(id, sc.name, sc.note, 'scene', cv => sceneThumb(cv, sc), saved); });

// Saved designs and scenes: on the laptop, or in this browser in the demo.
const store = {
  local: k => JSON.parse(localStorage.getItem('beastctl-' + k) || '[]'),
  async all() { if (!DEMO) try { return await api('library'); } catch {} return {asus: [], designs: this.local('designs'), scenes: this.local('scenes')}; },
  async save(kind, name, item) {
    const id = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 48) || 'untitled';
    if (DEMO) { const k = kind + 's'; localStorage.setItem('beastctl-' + k, JSON.stringify([...this.local(k).filter(x => x.id !== id), {...item, id}])); return {id}; }
    return kind === 'design' ? api(`save?name=${encodeURIComponent(name)}&fps=${item.fps}`, {method: 'POST', body: S.src.data}) : api('save-scene', {method: 'POST', body: JSON.stringify(item)});
  },
  async remove(kind, id) { if (DEMO) { const k = kind + 's'; localStorage.setItem('beastctl-' + k, JSON.stringify(this.local(k).filter(x => x.id !== id))); } else await api(`delete?kind=${kind}&id=${encodeURIComponent(id)}`, {method: 'POST'}); },
};
async function buildLibrary() {
  const lib = await store.all(), order = ['strix-still', 'strix-standby', 'game-on', 'see-ya', 'strix-sleep', 'rog-scroll', 'rog-binary', 'rog-glitch'];
  const from = (list, pre) => list.map(p => ({id: pre + p.id, name: p.name, note: p.note, make: () => ({n: p.n, fps: p.fps, data: unb64(p.data)})}));
  lib.asus.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id)); queue.length = 0;
  const own = Object.fromEntries(SHELVES.map(([t, o]) => [t, Object.entries(o).map(([id, [name, note, make]]) => ({id, name, note, make}))]));
  const saved = [...sceneCards(Object.fromEntries(lib.scenes.map(s => ['mine-' + s.id, s])), true), ...lidCards(from(lib.designs, 'mine-'), true)];
  // Lid designs register first so scene thumbnails can use them.
  const fx = lidCards(own['Effects']), ai = lidCards(own['AI and hardware']), asus = lidCards(from(lib.asus, 'asus-')), check = lidCards(own['Check the lid']), sudo = lidCards(own['Designs by sudo']);
  $('#library').replaceChildren(...shelf('Scenes', sceneCards(SCENES)), ...shelf('Saved', saved), ...shelf('Lid effects', fx), ...shelf('Lid, AI and hardware', ai), ...shelf('Lid, from ASUS', asus), ...shelf('Check the lid', check), ...shelf('Scenes by sudo', sceneCards(SUDO_SCENES)), ...shelf('Lid designs by sudo', sudo));
  markCards(); work();
}
function markCards() { $$('.card').forEach(x => x.toggleAttribute('data-on', x.dataset.id === (S.scene ? 'scene:' + S.scene : null) || (!S.scene && x.dataset.id === S.id))); }
function open(id) { const it = items.get(id); if (!it) return false; const c = it.get(); S.scene = null; load({n: c.n, fps: c.fps, data: c.data}, it.name, id); history.replaceState(null, '', '#' + id); return true; }
function openScene(id) {
  const sc = scenes.get(id); if (!sc) return false; LOOK = copyLook(sc); const it = sc.lid && items.get(sc.lid);
  $('#o-l').value = 100; $('#o-s').value = 0;
  if (it) { const c = it.get(); load({n: c.n, fps: c.fps, data: c.data}, it.name, sc.lid); } else if (sc.clip) load({n: sc.clip.n, fps: sc.clip.fps, data: unb64(sc.clip.data)}, sc.clip.name); else lidLayer(false);
  if (painting) painting = false; inspect(); cursor(); touched(id); $('#name').value = sc.name; history.replaceState(null, '', '#scene:' + id); return true;
}
const fromHash = () => { const h = decodeURIComponent(location.hash.slice(1)); return h.startsWith('scene:') ? openScene(h.slice(6)) : h && open(h); };

/* ---------------------------------------------------------- editing the lid */
function snapshot() { S.undo.push({c: {n: S.src.n, fps: S.src.fps, data: S.src.data.slice()}, name: S.name, id: S.id, frame: S.frame}); if (S.undo.length > 40) S.undo.shift(); }
function snapLook() { S.undo.push({look: copyLook(LOOK)}); if (S.undo.length > 40) S.undo.shift(); $('#undo').disabled = false; }
function own() { if (!S.edited) { S.src = {n: S.src.n, fps: S.src.fps, data: S.src.data.slice()}; S.edited = true; if (S.id && !S.id.startsWith('mine-')) { S.name += ' edit'; $('#name').value = S.name; } S.id = S.scene = null; markCards(); listLayers(); } }
$('#undo').onclick = () => { const u = S.undo.pop(); if (!u) return; if (u.look) { LOOK = u.look; inspect(); touched(); $('#undo').disabled = !S.undo.length; return; } const keep = S.undo; load(u.c, u.name, u.id, true); S.undo = keep; S.edited = true; setPlaying(false, u.frame); };
let drag = null; const brush = {on: 1};
function dab(l) {
  const v = brush.on && !drag.erase ? byte($('#d-g').value / 100) : 0, set = [l.i];
  if ($('#d-big').checked) for (const o of LED) if (o !== l && Math.hypot(o.x - l.x, o.y - l.y) < 64) set.push(o.i);
  const all = $('#d-all').checked; for (let f = all ? 0 : S.frame; f < (all ? S.src.n : S.frame + 1); f++) for (const i of set) S.src.data[f * N + i] = v;
  refresh();
}
function dabLamp(h) { if (!h || h.layer !== SEL || h.id === undefined) return; const p = LOOK[SEL]; p.on = true; if (drag.erase) delete p.paint[h.id]; else p.paint[h.id] = BRUSH; touched(); }
view.addEventListener('pointerdown', e => {
  if (e.target.closest('#zoom')) return; view.setPointerCapture(e.pointerId); const [x, y] = world(e), h = pick(x, y);
  if (SEL === 'lid' && S.tab === 'draw' && e.button !== 1 && h?.layer === 'lid') { const l = h.led; if (S.playing) setPlaying(false); snapshot(); own(); drag = {paint: 'lid', erase: e.button === 2, last: l, x, y}; if (l) dab(l); }
  else if (painting && e.button !== 1 && h?.layer === SEL) { snapLook(); drag = {paint: 'lamp', erase: e.button === 2, last: h.id}; dabLamp(h); }
  else { if (h?.key && LOOK.keys.react) HITS.push({...h.key, at: performance.now()});
    drag = {x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, hit: h}; view.style.cursor = 'grabbing'; }
});
view.addEventListener('pointermove', e => {
  const [x, y] = world(e), h = pick(x, y), l = h?.led;
  $('#where').textContent = l ? `LED ${l.i + 1}, row ${l.r + 1}, value ${S.out && S.lidOn ? cur()[l.i] : 0}` : h?.key ? `${h.key.label ? h.key.label.toUpperCase() + ' key' : 'Key'}, light ${h.id}, ${hexOf([...lampNow.slice(h.id * 3, h.id * 3 + 3)])}` : h?.layer === 'base' ? `Base zone ${h.id - BASE_AT + 1} of 12` : h?.layer === 'eye' ? 'The eye' : '';
  if (!drag) return;
  if (drag.paint === 'lid') { const n = Math.ceil(Math.hypot(x - drag.x, y - drag.y) / 25) || 1; for (let i = 1; i <= n; i++) { const q = pick(drag.x + (x - drag.x) * i / n, drag.y + (y - drag.y) * i / n)?.led; if (q && q !== drag.last) { drag.last = q; dab(q); } } drag.x = x; drag.y = y; }
  else if (drag.paint) { if (h && h.id !== drag.last) { drag.last = h.id; dabLamp(h); } }
  else { cam.x += e.clientX - drag.x; cam.y += e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY; drawBody(); }
});
view.addEventListener('pointerup', e => { if (drag?.hit && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 5 && drag.hit.layer !== SEL) select(drag.hit.layer, false); if (drag?.paint === 'lamp') inspect(); drag = null; view.style.cursor = ''; });
view.addEventListener('pointercancel', () => { drag = null; view.style.cursor = ''; });
view.addEventListener('contextmenu', e => e.preventDefault());
view.addEventListener('wheel', e => { e.preventDefault(); const b = view.getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top, z = clamp(cam.z * Math.exp(-e.deltaY * .0015), .03, 4), k = z / cam.z;
  cam.x = px - (px - cam.x) * k; cam.y = py - (py - cam.y) * k; cam.z = z; $$('#zoom button').forEach(x => x.setAttribute('aria-pressed', false)); cam.mode = null; drawBody(); }, {passive: false});
$$('#zoom button').forEach(b => b.onclick = () => fit(b.dataset.z));
new ResizeObserver(() => cam.mode ? fit(cam.mode) : drawBody()).observe(view);

$$('#d-mode button').forEach(b => b.onclick = () => { brush.on = +b.dataset.m; $$('#d-mode button').forEach(x => x.setAttribute('aria-pressed', x === b)); });
$('#d-g').oninput = e => $('#d-gv').textContent = e.target.value + '%';
$('#d-new').onclick = () => { snapshot(); const u = S.undo; load({n: 1, fps: 12, data: new Uint8Array(N)}, 'Untitled', null, true); S.undo = u; S.edited = true; refresh(); };
$('#d-dup').onclick = () => { snapshot(); own(); const d = new Uint8Array(S.src.data.length + N), at = (S.frame + 1) * N; d.set(S.src.data.subarray(0, at)); d.set(S.src.data.subarray(at - N, at), at); d.set(S.src.data.subarray(at), at + N);
  if (S.src.n === 1 && S.base < 4) S.base = S.src.fps = 12; S.src.data = d; S.src.n++; $('#scrub').max = S.src.n - 1; setPlaying(false, S.frame + 1); };
$('#d-del').onclick = () => { if (S.src.n < 2) return; snapshot(); own(); const d = new Uint8Array(S.src.data.length - N), at = S.frame * N; d.set(S.src.data.subarray(0, at)); d.set(S.src.data.subarray(at + N), at); S.src.data = d; S.src.n--; $('#scrub').max = S.src.n - 1; setPlaying(false, Math.min(S.frame, S.src.n - 1)); };

$('#play').onclick = () => setPlaying(!S.playing);
$('#scrub').oninput = e => setPlaying(false, +e.target.value);
for (const i of ['#o-l', '#o-s']) $(i).oninput = () => { const f = S.frame; refresh(); S.anchor = performance.now() - f / S.fps * 1000; };
$('#o-r').oninput = e => { room = e.target.value / 100; $('#o-rv').textContent = e.target.value + '%'; drawBody(); };
$('#name').oninput = e => S.name = e.target.value || 'Untitled';
const flash = (b, t) => { const was = b.textContent; b.textContent = t; setTimeout(() => b.textContent = was, 1400); };
$('#save').onclick = async e => { const b = e.currentTarget, n = $('#name').value.trim() || 'Untitled'; try { const r = await store.save('design', n, {name: n, fps: S.base, n: S.src.n, data: DEMO ? b64(S.src.data) : ''}); S.id = 'mine-' + r.id; S.name = n; S.scene = null; await buildLibrary(); flash(b, 'Saved'); } catch (x) { say(x.message, true); } };
$('#save-scene').onclick = async e => {
  const b = e.currentTarget, n = $('#name').value.trim() || 'My scene', known = S.lidOn && S.id && !S.edited && items.has(S.id);
  const item = {name: n, note: 'Saved scene', lid: known ? S.id : null, ...copyLook(LOOK)}; if (S.lidOn && !known) item.clip = {name: S.name, fps: S.base, n: S.src.n, data: b64(S.src.data)};
  try { const r = await store.save('scene', n, item); S.scene = 'mine-' + r.id; await buildLibrary(); flash(b, 'Saved'); } catch (x) { say(x.message, true); }
};

/* text */
const TX = {size: 'auto', move: 'still'};
function radios(box, opts, key) { for (const [v, label] of Object.entries(opts)) { const b = el('button', {textContent: label}); b.dataset.v = v; b.setAttribute('aria-pressed', TX[key] === v); b.onclick = () => { TX[key] = v; [...box.children].forEach(x => x.setAttribute('aria-pressed', x === b)); makeText(); }; box.append(b); } }
radios($('#t-size'), {auto: 'Auto', ...Object.fromEntries(Object.entries(SIZES).map(([k, v]) => [k, v.label]))}, 'size'); radios($('#t-move'), MOVES, 'move');
function sizeHints() { const t = $('#t-text').value; [...$('#t-size').children].forEach(b => { if (b.dataset.v !== 'auto') b.style.opacity = !t || TX.move === 'scroll' || fits(t, b.dataset.v) ? 1 : .45; });
  const s = TX.size === 'auto' ? autoSize(t) : TX.size, ok = s && fits(t, s); $('#t-fit').textContent = !t.trim() ? '' : TX.move === 'scroll' ? 'Scrolls past, any length works.' : ok ? `${SIZES[s].label} fits: ${layout(t, s).w} LEDs long, ${layout(t, s).h} tall.` : 'Too long to sit still at this size, so it scrolls.'; }
function makeText() { const t = $('#t-text').value; sizeHints(); if (t.trim()) { S.scene = null; load(textClip(t, TX.size, TX.move, $('#t-inv').checked), t.trim() + (TX.move === 'still' ? '' : ' ' + TX.move)); } }
$('#t-text').oninput = makeText; $('#t-inv').onchange = makeText;

/* images, GIFs, painted templates, saved clips */
let IMG = null;
function sampleImage() {
  if (!IMG) return; const fitAll = IMG.fit, s = $('#i-s').value / 100, a = fitAll ? 0 : $('#i-a').value * Math.PI / 180, k = $('#i-k').value / 100, inv = $('#i-inv').checked;
  $('#i-sv').textContent = fitAll ? 'whole lid' : $('#i-s').value + '%'; $('#i-av').textContent = $('#i-a').value + ' deg'; $('#i-kv').textContent = $('#i-k').value + '%'; $$('#i-ctl [data-a]').forEach(b => b.setAttribute('aria-pressed', b.dataset.a === 'fit' ? !!fitAll : !fitAll && $('#i-a').value === b.dataset.a));
  const px = fitAll ? W / IMG.w : 1400 * s / Math.max(IMG.w, IMG.h), ca = Math.cos(a), sa = Math.sin(a), mt = fitAll ? 0 : +$('#i-t').value, mc = fitAll ? 0 : +$('#i-c').value, cx = fitAll ? W / 2 : MID.x + mt * CT - mc * ST, cy = fitAll ? H / 2 : MID.y + mt * ST + mc * CT;
  const spots = []; for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) if (Math.abs(i) + Math.abs(j) < 4) spots.push([i * 13, j * 9]);    // area average over one LED cell
  S.scene = null; load(clip(IMG.n, IMG.fps, (p, f) => p.each(l => { let v = 0; for (const [ox, oy] of spots) { const dx = l.x + ox - cx, dy = l.y + oy - cy, u = Math.floor((dx * ca + dy * sa) / px + IMG.w / 2), w = Math.floor((-dx * sa + dy * ca) / px + IMG.h / 2);
    if (u >= 0 && w >= 0 && u < IMG.w && w < IMG.h) { const g = IMG.data[(f * IMG.h + w) * IMG.w + u] / 255; v += inv ? 1 - g : g; } } return clamp((v / spots.length - .5) * k + .5 * Math.min(1, k), 0, 1) * (v ? 1 : 0); })), IMG.name);
}
async function decode(file) {
  const cv = document.createElement('canvas'), g = cv.getContext('2d', {willReadFrequently: true}), grey = (src, w, h, max) => { const k = Math.min(1, max / Math.max(w, h)); cv.width = Math.max(1, Math.round(w * k)); cv.height = Math.max(1, Math.round(h * k)); g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(src, 0, 0, cv.width, cv.height);
    const d = g.getImageData(0, 0, cv.width, cv.height).data, o = new Uint8Array(cv.width * cv.height); for (let i = 0; i < o.length; i++) o[i] = .299 * d[i * 4] + .587 * d[i * 4 + 1] + .114 * d[i * 4 + 2]; return o; };
  if (file.type === 'image/gif' && window.ImageDecoder) {
    const dec = new ImageDecoder({data: await file.arrayBuffer(), type: file.type}); await dec.tracks.ready; const n = Math.min(300, dec.tracks.selectedTrack.frameCount), parts = []; let us = 0;
    for (let i = 0; i < n; i++) { const {image} = await dec.decode({frameIndex: i}); parts.push(grey(image, image.displayWidth, image.displayHeight, 256)); us += image.duration || 1e5; image.close(); }
    const data = new Uint8Array(parts[0].length * n); parts.forEach((p, i) => data.set(p, i * p.length)); return {w: cv.width, h: cv.height, n, fps: clamp(1e6 * n / us, 1, 60), data};
  }
  if (file.type === 'image/gif' && !DEMO) { const r = await api('decode', {method: 'POST', body: file}); return {...r, data: unb64(r.data)}; }
  const url = URL.createObjectURL(file), im = new Image(); im.src = url; try { await im.decode(); } catch { throw Error('That image could not be read'); } finally { setTimeout(() => URL.revokeObjectURL(url)); }
  const w = im.naturalWidth || 1024, h = im.naturalHeight || 1024, data = grey(im, w, h, 1884); return {w: cv.width, h: cv.height, n: 1, fps: 1, data};
}
// Images and JSON for the keys, eye and base. Returns what it did, for the page to say.
async function takeLights(files) {
  files = [...files].sort((a, b) => a.name.localeCompare(b.name, undefined, {numeric: true})); const f = files[0], svg = files.filter(x => /\.svg$/i.test(x.name)); let r, what;
  if (svg.length > 1) { r = templatesToLights(await Promise.all(svg.map(x => x.text()))); what = `${svg.length} painted frames`; }
  else if (/\.json$/i.test(f.name)) { r = jsonToLights(JSON.parse(await f.text())); what = r.name || f.name; }
  else { const img = await decodeColor(f); r = pictureToLights(img); what = `${f.name}, ${img.n === 1 ? 'still' : img.n + ' frames'}${r.whole ? ', laid over the whole deck' : ''}`; }
  snapLook();
  for (const key of Object.keys(LAYERS)) if (r[key]) { const p = LOOK[key], d = unb64(r[key].data), m = [0, 0, 0]; for (let i = 0; i < d.length; i++) m[i % 3] += d[i]; Object.assign(p, {clip: r[key], fx: 'custom', on: true, speed: 0, paint: {}, a: hexOf(m.map(v => v / (d.length / 3)))}); }
  if (r.lid) { S.scene = null; load(r.lid, f.name.replace(/\.\w+$/, '')); }
  touched(); if (SEL === 'lid') select('keys', false); else inspect(); return what;
}
const isLights = async f => /\.json$/i.test(f.name) && /"(keys|eye|base)"\s*:/.test((await f.text()).slice(0, 4e6));
async function importLights(files) { const say = $('#k-say'); if (!files.length) return; say.hidden = false; say.textContent = 'Reading ' + files[0].name;
  try { const one = files.length === 1 && /\.svg$/i.test(files[0].name); if (one) { await takeFile(files[0]); say.textContent = $('#drop').textContent; inspect(); } else say.textContent = await takeLights(files) + '. It is the "Yours" effect now.'; } catch (e) { say.textContent = e.message; } }
$('#k-pick').onclick = () => $('#k-file').click(); $('#k-file').onchange = e => { importLights([...e.target.files]); e.target.value = ''; };
async function takeFile(f) {
  if (!f) return; const d = $('#drop'), name = f.name.replace(/\.\w+$/, ''); d.textContent = 'Reading ' + f.name;
  try {
    if (/\.json$/i.test(f.name)) { const j = JSON.parse(await f.text()), data = unb64(j.data || ''); if (!data.length || data.length % N) throw Error('That JSON is not a lid design'); S.scene = null; load({n: data.length / N, fps: +j.fps || 15, data}, j.name || name); d.textContent = `${f.name} loaded.`; return; }
    if (/\.svg$/i.test(f.name)) { const text = await f.text(); if (/id="(led|key|base)-\d|id="eye/.test(text)) { const t = readTemplate(text); snapLook(); if (t.lid) { S.scene = null; load({n: 1, fps: 1, data: t.lid}, name); }
      for (const [id, c] of Object.entries(t.lamps)) { const k = id < 104 ? 'keys' : id < 105 ? 'eye' : 'base'; LOOK[k].on = true; LOOK[k].level = 100; if (k === 'eye') { LOOK.eye.fx = 'still'; LOOK.eye.a = c; } else LOOK[k].paint[id] = c; } touched(); inspect(); $('#i-ctl').hidden = true; d.textContent = `${f.name}: ${t.count} painted lights loaded.`; return; } }
    const r = await decode(f); IMG = {...r, name, fit: Math.abs(r.w / r.h - W / H) < .012}; $('#i-k').value = IMG.fit ? 100 : 120; $('#i-ctl').hidden = false; d.textContent = `${f.name}, ${r.n === 1 ? 'still' : r.n + ' frames'}${IMG.fit ? ', matches the lid template' : ''}. Drop another to replace it.`; sampleImage();
  } catch (e) { d.textContent = e.message; }
}
$('#drop').onclick = () => $('#i-file').click(); $('#drop').onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('#i-file').click(); } }; $('#i-file').onchange = e => { takeFile(e.target.files[0]); e.target.value = ''; };
addEventListener('dragover', e => { e.preventDefault(); $('#drop').classList.add('over'); }); addEventListener('dragleave', () => $('#drop').classList.remove('over'));
addEventListener('drop', async e => { e.preventDefault(); $('#drop').classList.remove('over'); const files = [...e.dataTransfer.files]; if (!files.length) return;
  if (SEL !== 'lid' || files.length > 1 || await isLights(files[0])) { if (SEL === 'lid') select('keys', false); importLights(files); } else { tab('image'); takeFile(files[0]); } });
$$('#i-ctl input').forEach(i => i.oninput = () => { if (IMG && ['i-s', 'i-a', 'i-t', 'i-c'].includes(i.id)) IMG.fit = false; sampleImage(); });
$$('#i-ctl [data-a]').forEach(b => b.onclick = () => { IMG.fit = b.dataset.a === 'fit'; if (!IMG.fit) $('#i-a').value = b.dataset.a; sampleImage(); });

/* merge */
const MG = {ids: [], join: 'glitch', on: false};
$('#m-join').append(...Object.entries(JOINS).map(([k, v]) => { const b = el('button', {textContent: v.label, onclick: () => { MG.join = k; [...$('#m-join').children].forEach(x => x.setAttribute('aria-pressed', x === b)); if (MG.on) showMerge(); }}); b.setAttribute('aria-pressed', k === MG.join); return b; }));
function listMerge() {
  MG.ids = MG.ids.filter(id => items.has(id)); $('#m-hv').textContent = (+$('#m-h').value).toFixed(1) + ' s';
  $('#m-list').replaceChildren(...MG.ids.map((id, i) => {
    const name = items.get(id).name, li = el('li', {}, el('span', {}, el('b', {textContent: i + 1}), name));
    const act = (label, title, fn, off) => { const b = el('button', {textContent: label, title, disabled: !!off, onclick: () => { fn(); changedMerge(); }}); b.setAttribute('aria-label', `${title} ${name}`); li.append(b); };
    act('\u2191', 'Move up', () => MG.ids.splice(i - 1, 0, ...MG.ids.splice(i, 1)), !i); act('\u2193', 'Move down', () => MG.ids.splice(i + 1, 0, ...MG.ids.splice(i, 1)), i === MG.ids.length - 1); act('\u00d7', 'Remove', () => MG.ids.splice(i, 1));
    return li;
  }));
  $$('.card').forEach(c => { const i = MG.ids.indexOf(c.dataset.id); i < 0 ? c.removeAttribute('data-n') : c.dataset.n = i + 1; });
  $('#m-go').disabled = !MG.ids.length; if (!MG.ids.length) $('#m-sum').textContent = 'Nothing picked yet.'; else if (!MG.on) $('#m-sum').textContent = '';
}
function showMerge() {
  if (!MG.ids.length) return; const c = merge(MG.ids.map(id => items.get(id).get()), MG.join, +$('#m-h').value), names = MG.ids.map(id => items.get(id).name); S.scene = null;
  load(c, names.length > 3 ? `Merge of ${names.length}` : names.join(' + ').slice(0, 60)); MG.on = true;
  $('#m-sum').textContent = `${names.length} design${names.length > 1 ? 's' : ''}, ${(c.n / c.fps).toFixed(1)} s loop. Name it and save it to keep it.`;
}
function changedMerge() { listMerge(); if (MG.on) showMerge(); }
function toggleMerge(id) { const i = MG.ids.indexOf(id); i < 0 ? MG.ids.push(id) : MG.ids.splice(i, 1); MG.on = true; changedMerge(); }
$('#m-go').onclick = showMerge; $('#m-h').oninput = changedMerge;
const fill = t => Object.keys(Object.fromEntries(SHELVES)[t]).filter(k => k !== 'hermes-sudo' && k !== 'sudo-agentic');
for (const [label, get] of [['Effects', () => fill('Effects')], ['AI and hardware', () => fill('AI and hardware')], ['By sudo', () => fill('Designs by sudo')], ['Everything', () => [...fill('Effects'), ...fill('AI and hardware'), ...[...items.keys()].filter(k => k.startsWith('asus-')), ...fill('Designs by sudo')]], ['Clear', () => []]])
  $('#m-fill').append(el('button', {textContent: label, onclick: () => { MG.ids = get(); if (MG.ids.length) MG.on = true; changedMerge(); }}));

function tab(t) { S.tab = t; $$('.tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === t)); for (const p of ['text', 'draw', 'image', 'merge']) $('#p-' + p).hidden = p !== t; cursor(); document.body.classList.toggle('merging', t === 'merge'); if (t === 'merge') listMerge(); }
$$('.tabs button').forEach(b => b.onclick = () => tab(b.dataset.tab));

/* artists */
const kit = {lid: () => download('scar18-lid-template.svg', KIT.lidSvg(), 'image/svg+xml'), deck: () => download('scar18-keys-base-eye-template.svg', KIT.deckSvg(), 'image/svg+xml'), png: () => KIT.lidPng(), deckpng: () => KIT.deckPng(), lights: () => download('key-lights.json', JSON.stringify({name: $('#name').value, ...Object.fromEntries(Object.entries(bakeLook(LOOK)).map(([k, c]) => [k, pack(c.n, c.fps, c.data)]))}), 'application/json'), leds: () => download('scar18-lid-leds.csv', KIT.ledsCsv(), 'text/csv'), lamps: () => download('scar18-key-lights.csv', KIT.lampsCsv(), 'text/csv'),
  clip: () => download(`${S.name.replace(/[^\w-]+/g, '-') || 'design'}.json`, JSON.stringify({name: S.name, fps: S.base, n: S.src.n, data: b64(S.src.data)}), 'application/json')};
$$('[data-kit]').forEach(b => b.onclick = () => kit[b.dataset.kit]());

addEventListener('keydown', e => { if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && e.target.type !== 'range') return;
  if (e.key === ' ' && e.target.tagName !== 'BUTTON') { e.preventDefault(); $('#play').click(); } else if ((e.ctrlKey || e.metaKey) && e.key === 'z') { e.preventDefault(); $('#undo').click(); }
  else if (e.target.type !== 'range' && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) setPlaying(false, (S.frame + (e.key === 'ArrowRight' ? 1 : -1) + S.src.n) % S.src.n); });
// Typing on this page shows the key press effect here too. Nothing leaves the page.
const CODE = {Escape: 41, Enter: 40, Backspace: 42, Tab: 43, Space: 44, Minus: 45, Equal: 46, BracketLeft: 47, BracketRight: 48, Backslash: 49, Semicolon: 51, Quote: 52, Backquote: 53, Comma: 54, Period: 55, Slash: 56, CapsLock: 57, ArrowRight: 79, ArrowLeft: 80, ArrowDown: 81, ArrowUp: 82, ControlLeft: 224, ShiftLeft: 225, AltLeft: 226, MetaLeft: 227, ControlRight: 228, ShiftRight: 229, AltRight: 230};
addEventListener('keydown', e => { if (!LOOK.keys.react || e.repeat || e.target.type === 'text') return; const c = e.code, u = CODE[c] ?? (/^Key[A-Z]$/.test(c) ? c.charCodeAt(3) - 61 : /^Digit\d$/.test(c) ? 30 + (+c[5] + 9) % 10 : /^F\d+$/.test(c) ? 57 + +c.slice(1) : 0), k = u && KEYS.find(q => q.code === u); if (k) HITS.push({...k, at: performance.now()}); });
addEventListener('hashchange', fromHash);

/* ------------------------------------------------------------------- start */
$('#o-rv').textContent = $('#o-r').value + '%'; sizeHints();
{ const c = AI.net[2](); load({n: c.n, fps: c.fps, data: c.data}, 'Neural net', 'net'); } S.scene = 'neural';
fit('all'); requestAnimationFrame(tick);
poll().then(buildLibrary).then(() => { if (location.hash) fromHash(); else if (!S.live) { S.scene = 'neural'; $('#name').value = SCENES.neural.name; markCards(); } });
