// Breaks a car's speed sensor and times how long the checks take to notice.
// The same checks as src/racelab/sensors.py, so a test compares the two.
import { random } from '../control-room/engine.js';

const LEARN = 2000, NEEDED = 200, MIN_GEAR = 2, MIN_RPM = 6000, BREAK = 1, SETTLED = 3, GEAR_LAG = 2;
const FAST = 5, SLOW = 80, WIDE = 60, BIG_GAP = 15, PACE_WINDOW = 200, SLOW_RUNNING = 0.85, LOW_GEAR = 3;
export const WARM_UP = 120, LIMIT = 120; // seconds before and after a fault

// Alarm levels for usual and unusual running, from projects/11-sensor-anomaly-detection/results/levels.csv.
export const LEVELS = {
  'Simple limits': [{ Jump: 434.783, Frozen: 3 }, { Jump: 266.667, Frozen: 12.359 }],
  'Both together': [{ Jump: 463.158, Frozen: 3.196, Gap: 43.748, Bias: 6.169, Scatter: 0.367 },
    { Jump: 305.06, Frozen: 14.138, Gap: 45.042, Bias: 6.865, Scatter: 0.379 }],
};

const median = v => { const s = Float64Array.from(v).sort(), n = s.length; return n ? (s[(n - 1) >> 1] + s[n >> 1]) / 2 : NaN; };

// Racing samples for one car from OpenF1: [{t, speed, rpm, gear, brake}], timed from the start of lap 2.
export function telemetry(samples, laps) {
  const time = d => Date.parse(d) / 1000;
  const start = Math.min(...laps.filter(l => l.lap_number >= 2 && l.date_start).map(l => time(l.date_start)));
  const end = Math.max(...laps.filter(l => l.date_start && l.lap_duration).map(l => time(l.date_start) + l.lap_duration));
  let last = -Infinity;
  return samples.map(s => ({ t: time(s.date), speed: s.speed, rpm: s.rpm, gear: s.n_gear, brake: s.brake > 0, ok: s.throttle <= 100 && s.brake <= 100 }))
    .sort((a, b) => a.t - b.t)
    .filter(s => { const fresh = s.t !== last; last = s.t; return fresh && s.ok && s.t >= start && s.t <= end && s.gear >= MIN_GEAR && s.rpm >= MIN_RPM; })
    .map(({ ok, ...s }) => ({ ...s, t: s.t - start }));
}

const settled = car => {
  const changed = car.map((s, i) => !i || s.gear !== car[i - 1].gear || s.brake || s.t - car[i - 1].t > BREAK);
  return car.map((_, i) => !changed.slice(Math.max(0, i - SETTLED + 1), i + 1).some(Boolean));
};

// What a healthy car's opening laps teach: speed per unit of engine speed in each gear, its usual speed, and when watching starts.
export function learn(car) {
  const ok = settled(car), by = {}, early = [];
  let count = 0, from = Infinity;
  car.forEach((s, i) => {
    if (ok[i]) count++;
    if (count > LEARN) { from = Math.min(from, s.t); return; }
    early.push(s.speed);
    if (ok[i]) (by[s.gear] ??= []).push(s.speed / s.rpm);
  });
  return { ratios: Object.fromEntries(Object.entries(by).filter(([, v]) => v.length >= NEEDED).map(([g, v]) => [g, median(v)])), usual: median(early), from };
}

const rolling = (v, size, f) => v.map((_, i) => (i + 1 < size ? NaN : f(v.slice(i + 1 - size, i + 1))));

// The warning signs at every sample, using only the past. Bigger means more suspicious.
export function checks(car, { ratios, usual }) {
  const gaps = car.map((s, i) => {
    let best = NaN;
    for (let lag = 0; lag <= GEAR_LAG; lag++) {
      const gap = s.speed - s.rpm * (ratios[car[i + lag]?.gear] ?? NaN);
      if (Number.isFinite(gap) && !(Math.abs(gap) >= Math.abs(best))) best = gap;
    }
    return car.slice(Math.max(0, i - SETTLED + 1), i + 1).some(x => x.brake) ? NaN : best;
  });
  const at = [], known = [];
  car.forEach((_, i) => { const g = gaps[i - GEAR_LAG]; if (Number.isFinite(g)) { at.push(i); known.push(g); } });
  const spread = v => {
    const out = new Float64Array(car.length);
    let k = 0, last = NaN;
    for (let i = 0; i < car.length; i++) { if (at[k] === i) { if (Number.isFinite(v[k])) last = v[k]; k++; } out[i] = Number.isFinite(last) ? last : 0; }
    return out;
  };
  const Gap = spread(rolling(known, FAST, v => Math.abs(median(v)))), Bias = spread(rolling(known, SLOW, v => Math.abs(median(v))));
  const Scatter = spread(rolling(known.map(g => +(Math.abs(g) > BIG_GAP)), WIDE, v => v.reduce((a, b) => a + b) / WIDE));
  let moved = car[0]?.t;
  return car.map((s, i) => {
    const before = car[i - 1], step = before ? s.t - before.t : NaN;
    if (!(before && s.speed === before.speed && step <= BREAK)) moved = s.t;
    const odd = median(car.slice(Math.max(0, i - PACE_WINDOW + 1), i + 1).map(x => x.speed)) < SLOW_RUNNING * usual
      || car.slice(Math.max(0, i - 2 * FAST + 1), i + 1).some(x => x.gear <= LOW_GEAR);
    return { t: s.t, Jump: before && step <= BREAK ? Math.abs(s.speed - before.speed) / step : 0, Frozen: s.t - moved,
      Gap: Gap[i], Bias: Bias[i], Scatter: Scatter[i], odd };
  });
}

export const FAULTS = {
  stuck: { name: 'Stick at one value' },
  dropout: { name: 'Drop out to zero' },
  low: { name: 'Read too low', size: { min: 1, max: 10, step: 1, start: 5, unit: '% low' } },
  drift: { name: 'Drift slowly', size: { min: 0.1, max: 2, step: 0.1, start: 0.5, unit: ' km/h more each second' } },
  spikes: { name: 'Spike at random', size: { min: 2, max: 30, step: 1, start: 10, unit: '% of samples' } },
};

export function addFault(car, fault, start, size, next = random(1)) {
  const held = car.findLast(s => s.t < start)?.speed ?? 0;
  return car.map(s => {
    if (s.t < start) return s;
    const change = { stuck: () => held, dropout: () => 0, low: () => Math.round(s.speed * (1 - size / 100)), drift: () => Math.round(s.speed + size * (s.t - start)),
      spikes: () => (next() < size / 100 ? Math.max(0, Math.round(s.speed + (20 + 40 * next()) * (next() < 0.5 ? -1 : 1))) : s.speed) }[fault];
    return { ...s, speed: change() };
  });
}

// Breaks the sensor at `start` and finds when each method raises the alarm, and which sign did it.
export function trial(car, known, fault, start, size, seed = 1) {
  const near = addFault(car.filter(s => s.t >= start - WARM_UP && s.t <= start + LIMIT), fault, start, size, random(seed)), signs = checks(near, known), found = {};
  for (const [method, levels] of Object.entries(LEVELS)) {
    found[method] = null;
    for (const s of signs) {
      if (s.t < start) continue;
      const over = Object.entries(levels[+s.odd]).map(([sign, level]) => [sign, s[sign] / level]).filter(([, v]) => v > 1).sort((a, b) => b[1] - a[1])[0];
      if (over) { found[method] = { after: s.t - start, sign: over[0] }; break; }
    }
  }
  // Was the alarm already sounding before anything broke?
  const early = signs.some(s => s.t < start && s.t > start - 10 && Object.entries(LEVELS['Both together'][+s.odd]).some(([sign, level]) => s[sign] > level));
  // How near the full set of checks is to sounding, where 1 is the alarm.
  const close = signs.map(s => ({ t: s.t, share: Math.max(...Object.entries(LEVELS['Both together'][+s.odd]).map(([sign, level]) => s[sign] / level)) }));
  return { near, found, early, close };
}

// Moments that can be broken: once watching has started, with room left to notice.
export const moments = (car, known) => car.filter(s => s.t >= known.from + WARM_UP && s.t < car.at(-1).t - LIMIT);

export function manyTrials(car, known, fault, size, count = 40, seed = 3) {
  const next = random(seed), free = moments(car, known);
  const waits = Array.from({ length: count }, (_, i) => trial(car, known, fault, free[Math.floor(next() * free.length)].t + 0.01, size, i + 1).found);
  return Object.fromEntries(Object.keys(LEVELS).map(m => {
    const v = waits.map(w => w[m]?.after ?? Infinity).sort((a, b) => a - b);
    return [m, { minute: v.filter(x => x <= 60).length / count, typical: v[count >> 1] }];
  }));
}
