// The alarm rules, kept apart from the page so that a test can check them against Python.
export const ENOUGH = 10; // recordings that must be left for an alarm to be in time

// `highs` lists every recording at which the score has been higher, five times in a row, than ever before.
export function alarm(highs, limit) {
  const hit = highs.find(([, value]) => value > limit);
  return hit ? { at: hit[0], left: hit[2] } : null;
}

export function verdict(found, recordings) {
  if (!found || recordings - found.at < ENOUGH) return 'late';
  return found.at < recordings / 2 ? 'early' : 'useful';
}

export function judge(bearings, method, limit) {
  return bearings.map(b => { const found = alarm(b.methods[method].highs, limit); return { b, found, verdict: verdict(found, b.recordings) }; });
}

// Which part of the bearing is hit. -----------------------------------------------------------------------------------
// The Paderborn bearings have 19 balls of 3.18 mm on a circle of 35.5 mm. That alone fixes how often a damaged spot is
// hit in each turn of the shaft. `fault_orders` in src/racelab/vibration.py is the same sum.
const BALLS = 19, SHARE = 3.18 / 35.5;
export const PARTS = [
  { name: 'Ball', order: (1 - SHARE ** 2) / (2 * SHARE) },
  { name: 'Outer ring', order: BALLS / 2 * (1 - SHARE) },
  { name: 'Inner ring', order: BALLS / 2 * (1 + SHARE) },
];
const BAND = [1500, 6000]; // Hz. Knocks ring the metal up here, clear of the slower shaking of the shaft
const CLEAR = 5; // times the background, before a beat is worth naming

function fft(re, im, back = false) { // in place, for lengths that are powers of two
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; }
  }
  for (let size = 2; size <= n; size *= 2) {
    const half = size / 2, turn = (back ? 2 : -2) * Math.PI / size;
    for (let k = 0; k < half; k++) {
      const c = Math.cos(turn * k), s = Math.sin(turn * k);
      for (let i = k; i < n; i += size) {
        const j = i + half, a = re[j] * c - im[j] * s, b = re[j] * s + im[j] * c;
        re[j] = re[i] - a; im[j] = im[i] - b; re[i] += a; im[i] += b;
      }
    }
  }
  if (back) for (let i = 0; i < n; i++) { re[i] /= n; im[i] /= n; }
}

/** The envelope spectrum: how strongly the vibration swells and fades, at each number of beats for a turn of the shaft. */
export function envelope(signal, rate, turns, most = 14) {
  const n = 2 ** Math.floor(Math.log2(signal.length)), re = Float64Array.from(signal.subarray(0, n)), im = new Float64Array(n);
  fft(re, im);
  for (let i = 0; i < n; i++) { // keep the band, and only positive frequencies, which leaves the outline of the vibration
    const f = i * rate / n, keep = f >= BAND[0] && f <= BAND[1] ? 2 : 0;
    re[i] *= keep; im[i] *= keep;
  }
  fft(re, im, true);
  const swell = re.map((v, i) => Math.hypot(v, im[i])), mean = swell.reduce((a, b) => a + b) / n;
  const real = swell.map((v, i) => (v - mean) * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / n))), other = new Float64Array(n);
  fft(real, other);
  const found = [];
  for (let i = 1; i * rate / n / turns <= most; i++) found.push([i * rate / n / turns, Math.hypot(real[i], other[i]) / n]);
  return found;
}

/** The part whose beat stands furthest above the background around it, or null if none is clear. */
export function suspect(spectrum) {
  const sizes = (from, to) => spectrum.filter(([o]) => o >= from && o <= to).map(p => p[1]).sort((a, b) => a - b);
  const rated = PARTS.map(p => {
    const near = sizes(p.order - 1, p.order + 1), peak = spectrum.filter(([o]) => Math.abs(o / p.order - 1) < 0.01).reduce((a, b) => b[1] > a[1] ? b : a);
    return { ...p, at: peak[0], times: peak[1] / near[near.length >> 1] };
  }).sort((a, b) => b.times - a.times);
  return rated[0].times >= CLEAR ? rated[0] : null;
}
