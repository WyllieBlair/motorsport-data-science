// Fits fuel and tyre wear to one driver's race, by hand or with every car's laps.
import { cleanLaps, fitTyres } from '../control-room/engine.js';

export const FUEL = [-0.12, 0.02], WEAR = [-0.02, 0.2]; // seconds a lap: the range of the sliders and the map

// One driver's clean laps, without laps that were clearly slowed by something else.
export function driverLaps(race, name) {
  const d = race.cars.findIndex(c => c.name === name), rows = cleanLaps(race, race.total).filter(r => r.d === d);
  const v = rows.map(r => r.time).sort((a, b) => a - b), middle = v[v.length >> 1];
  return rows.filter(r => r.time < middle * 1.03);
}

// How well a fuel effect and a wear rate explain the laps. Each type of tyre gets its own starting pace.
export function explain(rows, fuel, wear) {
  const groups = Object.groupBy(rows, r => r.tyre), base = {};
  for (const [tyre, v] of Object.entries(groups)) base[tyre] = v.reduce((a, r) => a + r.time - fuel * r.lap - wear * r.age, 0) / v.length;
  const error = Math.sqrt(rows.reduce((a, r) => a + (r.time - base[r.tyre] - fuel * r.lap - wear * r.age) ** 2, 0) / rows.length);
  return { base, error };
}

// The typical miss for every pair of fuel and wear, as rows of a grid.
export function errorMap(rows, across = 28, down = 22) {
  const at = ([a, b], i, n) => a + (b - a) * (i + 0.5) / n;
  return Array.from({ length: down }, (_, j) => Array.from({ length: across }, (_, i) => {
    const fuel = at(FUEL, i, across), wear = at(WEAR, j, down);
    return { fuel, wear, error: explain(rows, fuel, wear).error };
  }));
}

// The best pair for these laps alone, and how unsure it is about wear. The pair is null if
// they can't be told apart. The laps have to separate
// fuel, which falls all race, from tyre age, which starts again at each stop.
export function alone(rows) {
  const groups = Object.values(Object.groupBy(rows, r => r.tyre));
  const mean = (v, f) => v.reduce((a, r) => a + f(r), 0) / v.length;
  let ll = 0, la = 0, aa = 0, lt = 0, at = 0;
  for (const v of groups) {
    const l = mean(v, r => r.lap), a = mean(v, r => r.age), t = mean(v, r => r.time);
    for (const r of v) {
      const x = r.lap - l, y = r.age - a, z = r.time - t;
      ll += x * x; la += x * y; aa += y * y; lt += x * z; at += y * z;
    }
  }
  const det = ll * aa - la * la;
  // With one stint on each type, lap and age rise together, so only their sum can be known.
  if (det < 1e-6 * ll * aa) return { fuel: null, wear: null, spread: Infinity, error: explain(rows, 0, at / aa).error };
  const fuel = (aa * lt - la * at) / det, wear = (ll * at - la * lt) / det, { error } = explain(rows, fuel, wear);
  return { fuel, wear, error, spread: error * Math.sqrt(ll / det) };
}

// The answer from every car in the race, with its 80% range. Averages the types of tyre this driver used, by laps.
export function everyone(race, circuit, model, rows) {
  const fit = fitTyres(race, race.total, circuit, model), average = f => rows.reduce((a, r) => a + f(r.tyre), 0) / rows.length;
  const wear = average(t => fit.wear[t]), spread = average(t => fit.spread[t]);
  return { fuel: fit.at.fuel, wear, low: wear - 1.28 * spread, high: wear + 1.28 * spread, laps: fit.laps, error: explain(rows, fit.at.fuel, wear).error };
}
