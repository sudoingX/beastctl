'use strict';
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, TAU = Math.PI * 2;
const sum = a => a.reduce((p, q) => p + q, 0);

/* ---------------------------------------------------------------- geometry
   Units are pixels of ASUS's own 3768x2862 lid artwork for the SCAR 18.
   The hole lattice was fitted to all 7290 mask holes, worst error 0.31 px.
   68 rows, 810 LEDs, each under a 3x3 diamond of holes, band slope 35.0 deg. */
const W = 3768, H = 2862, HX = 14.4752995, HY = 10.1348563, X0 = 239.0142, Y0 = 332.7443;
const N = 810, PITCH = 6 * HX, TH = Math.atan2(HY, HX), CT = Math.cos(TH), ST = Math.sin(TH);
const LED = [], UK = Array.from({length: 15}, () => []);
for (let r = 0, i = 0; r < 68; r++) {
  const len = r < 28 ? (r >> 1) + 1 : 15, first = r < 28 ? 0 : (r - 28) >> 1;
  for (let j = 0; j < len; j++, i++) {
    const c = 2 * (first + j) + r % 2, x = X0 + 3 * HX * c, y = Y0 + 3 * HY * r;
    // u runs along the band, k across it: 15 rows, row k spans u = k .. 67-k
    const u = (c + r) / 2, k = (r - c) / 2;
    LED.push({i, r, c, x, y, u, k});
    UK[k][u] = i;
  }
}
const MID = {x: (LED[UK[7][33]].x + LED[UK[7][34]].x) / 2, y: (LED[UK[7][33]].y + LED[UK[7][34]].y) / 2};
for (const l of LED) {            // t along the band, s across it, in pitches, from the band centre
  l.t = ((l.x - MID.x) * CT + (l.y - MID.y) * ST) / PITCH;
  l.s = (-(l.x - MID.x) * ST + (l.y - MID.y) * CT) / PITCH;
}
const HOLES = [];
for (let b = -8; b <= 212; b++) for (let a = -7; a <= 212; a++)
  if (!((a + b) & 1) && a - b >= -88 && a - b <= 4 && !(a === -7 && b === 81) && !(a === 212 && b === 212))
    HOLES.push([X0 + a * HX, Y0 + b * HY]);

/* Light per hole. The falloff was measured on a photo of a lit SCAR 18: the
   next hole over gets 44%, a hole one LED away about 1%, with a blue tail. */
const LINK = [];                  // hole, led, weight, isCore
HOLES.forEach(([x, y], h) => LED.forEach(l => {
  const dx = x - l.x, dy = y - l.y;
  if (Math.abs(dx) < 76 && Math.abs(dy) < 76) {
    const d = Math.hypot(dx, dy) / PITCH;
    if (d < .85) LINK.push(h, l.i, Math.exp(-Math.pow(d / .235, 1.35)), d < .1 ? 1 : 0);
  }
}));
const LK = {h: new Uint16Array(LINK.length / 4), l: new Uint16Array(LINK.length / 4), w: new Float32Array(LINK.length / 4), c: new Uint8Array(LINK.length / 4)};
for (let i = 0, j = 0; i < LINK.length; i += 4, j++) { LK.h[j] = LINK[i]; LK.l[j] = LINK[i + 1]; LK.w[j] = LINK[i + 2]; LK.c[j] = LINK[i + 3]; }

/* The lid is linear light. Armoury Crate squares its greys before sending, so
   a grey g on screen is byte 255*g*g on the wire. Everything authored here
   goes through this. */
const byte = g => Math.round(255 * clamp(g, 0, 1) ** 2);

/* ------------------------------------------------------- keys, eye, base light
   Read from the laptop itself over HID LampArray: [x mm, y mm, HID key code].
   y grows from the hinge to the front edge, the box is 400 x 290 mm.
   0-103 keys, 104 the eye on the lid, 105-116 the base light. */
const LAMPS = [
  [74,60,0],[93,60,0],[112,60,0],[131,60,0],[150,60,0],[36,78,41],[74,78,58],[93,78,59],[113,78,60],[133,78,61],
  [157,78,62],[176,78,63],[196,78,64],[215,78,65],[240,78,66],[259,78,67],[278,78,68],[297,78,69],[318,78,76],
  [334,78,72],[350,78,70],[366,78,74],[36,94,53],[55,94,30],[74,94,31],[93,94,32],[112,94,33],[131,94,34],[150,94,35],
  [169,94,36],[188,94,37],[207,94,38],[226,94,39],[245,94,45],[264,94,46],[290,94,42],[318,94,83],[334,94,84],
  [350,94,85],[366,94,86],[40,113,43],[64,113,20],[83,113,26],[102,113,8],[121,113,21],[140,113,23],[159,113,28],
  [178,113,24],[197,113,12],[216,113,18],[235,113,19],[254,113,47],[273,113,48],[295,113,49],[318,113,95],
  [334,113,96],[350,113,97],[366,122,87],[43,131,57],[69,131,4],[88,131,22],[107,131,7],[126,131,9],[145,131,10],
  [164,131,11],[183,131,13],[202,131,14],[221,131,15],[240,131,51],[259,131,52],[289,131,40],[318,131,92],
  [334,131,93],[350,131,94],[47,151,225],[78,151,29],[97,151,27],[116,151,6],[135,151,25],[154,151,5],[173,151,17],
  [192,151,16],[211,151,54],[230,151,55],[249,151,56],[274,151,229],[298,151,82],[318,151,89],[334,151,90],
  [350,151,91],[367,159,88],[39,169,224],[59,169,0],[78,169,227],[97,169,226],[154,169,44],[212,169,230],[231,169,70],
  [250,169,228],[279,169,80],[298,169,81],[317,169,79],[334,169,98],[350,169,99],[86,183,0],[394,0,0],[6,0,0],
  [400,0,0],[0,0,0],[400,6,0],[0,6,0],[400,284,0],[0,284,0],[400,290,0],[0,290,0],[394,290,0],[6,290,0],
];
const MM = W / 399, DECK_W = 400, DECK_H = 290;         // lid pixels per millimetre
const LEGEND = {4:'A',5:'B',6:'C',7:'D',8:'E',9:'F',10:'G',11:'H',12:'I',13:'J',14:'K',15:'L',16:'M',17:'N',18:'O',19:'P',20:'Q',21:'R',22:'S',23:'T',24:'U',25:'V',26:'W',27:'X',28:'Y',29:'Z',
  30:'1',31:'2',32:'3',33:'4',34:'5',35:'6',36:'7',37:'8',38:'9',39:'0',40:'enter',41:'esc',42:'backspace',43:'tab',44:'',45:'-',46:'=',47:'[',48:']',49:'\\',51:';',52:"'",53:'`',54:',',55:'.',56:'/',57:'caps',
  58:'F1',59:'F2',60:'F3',61:'F4',62:'F5',63:'F6',64:'F7',65:'F8',66:'F9',67:'F10',68:'F11',69:'F12',70:'prt',72:'pause',74:'home',76:'del',79:'\u2192',80:'\u2190',81:'\u2193',82:'\u2191',83:'num',84:'/',85:'*',86:'-',87:'+',88:'ent',
  89:'1',90:'2',91:'3',92:'4',93:'5',94:'6',95:'7',96:'8',97:'9',98:'0',99:'.',224:'ctrl',225:'shift',226:'alt',227:'win',228:'ctrl',229:'shift',230:'alt'};
const WIDE = {43: 24, 57: 30, 225: 38, 224: 22, 44: 94, 42: 30, 49: 22, 40: 38, 229: 28};      // key caps in mm, 16 if not listed
const KEYS = LAMPS.slice(0, 104).map(([x, y, code], id) => {
  const pad = x > 310 && id !== 101, w = WIDE[code] || (pad ? 13.6 : 16), h = code === 87 || code === 88 ? 32 : y === 60 ? 10 : y === 78 ? 12.5 : 15.6;
  return {id, x, y, code, w, h, label: id < 5 ? ['vol-', 'vol+', 'mic', 'fan', 'rog'][id] : id === 92 ? 'fn' : id === 97 ? '' : LEGEND[code] ?? ''};
});
const EYE_LAMP = 104, BASE_AT = 105, BASE = LAMPS.slice(105).map(([x, y], i) => ({id: BASE_AT + i, x, y}));
// Distance along the rim, clockwise from the back left corner, for effects that run around it.
const RIM = 2 * (DECK_W + DECK_H);
const rimOf = (x, y) => y <= 0 ? x : x >= DECK_W ? DECK_W + y : y >= DECK_H ? DECK_W + DECK_H + (DECK_W - x) : 2 * DECK_W + DECK_H + (DECK_H - y);
for (const b of BASE) b.rim = rimOf(b.x, b.y);
const GROUPS = {
  'WASD': [42, 59, 60, 61], 'Arrows': [86, 99, 100, 101], 'Letters': KEYS.filter(k => k.code >= 4 && k.code <= 29).map(k => k.id),
  'Numbers': KEYS.filter(k => k.code >= 30 && k.code <= 39).map(k => k.id), 'F keys': KEYS.filter(k => k.code >= 58 && k.code <= 69).map(k => k.id),
  'Number pad': KEYS.filter(k => k.x > 310 && k.y > 80 && k.id !== 101).map(k => k.id), 'Modifiers': KEYS.filter(k => [43, 57, 224, 225, 226, 227, 228, 229, 230, 40, 42].includes(k.code) || k.id === 92).map(k => k.id), 'Top row': [0, 1, 2, 3, 4]};
