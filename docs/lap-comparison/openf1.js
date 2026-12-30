// Rebuilds a qualifying lap from OpenF1's feed, as src/racelab/telemetry.py does.
//
// The feed samples about four times a second and its clock is out by a different amount
// on each lap. Speed gives the shape of the lap, position on a stored reference line stops
// it drifting, and official sector times pin it down.

import { gridOf, interp } from './engine.js';

export const MARGIN = 5; // seconds of data fetched either side of a lap
const FROZEN = 4; // seconds without any change that mean the feed had stuck
const POSITION_NOISE = 4, DRIFT = 0.2, PIN = 0.1, KNOT = 1, SEARCH = 200;

// The lap on which an official time was set, if it was timed in full.
export function findLap(laps, number, seconds) {
  const lap = laps.find(l => l.driver_number === number && Math.abs(l.lap_duration - seconds) < 0.0015);
  if (!lap) return null;
  const sectors = [1, 2, 3].map(i => lap[`duration_sector_${i}`]);
  if (sectors.some(s => !s) || Math.abs(sectors[0] + sectors[1] + sectors[2] - seconds) > 0.005) return null;
  return { number, start: stamp(lap.date_start), seconds, lines: [0, sectors[0], sectors[0] + sectors[1], seconds] };
}

// The parts of qualifying in which both drivers set a time and were timed in full, latest first.
export function shared(results, laps, a, b) {
  const times = n => [].concat(results.find(r => r.driver_number === n)?.duration ?? []);
  return [2, 1, 0].flatMap(q => {
    const pair = [a, b].map(n => times(n)[q] ? findLap(laps, n, times(n)[q]) : null);
    return pair[0] && pair[1] ? [{ part: `Q${q + 1}`, pair }] : [];
  });
}

export function stamp(date) { // microseconds matter here, and Date.parse may drop them
  const [, whole, part = '0'] = date.match(/^(.*?:\d\d:\d\d)(?:\.(\d+))?/);
  return Date.parse(`${whole}Z`) / 1000 + +`0.${part}`;
}

function stuck(rows, value) {
  let since = rows[0];
  for (const row of rows) {
    if (value(row) !== value(since)) since = row;
    else if (row.t - since.t > FROZEN) return true;
  }
  return false;
}

export function readFeed(found, car, position) {
  const tidy = rows => {
    const seen = new Set();
    return rows.map(r => ({ ...r, t: stamp(r.date) - found.start })).sort((a, b) => a.t - b.t)
      .filter(r => !seen.has(r.t) && seen.add(r.t));
  };
  const cars = tidy(car), places = tidy(position).filter(p => p.x || p.y);
  const inside = cars.filter(c => c.t >= 0 && c.t <= found.seconds);
  if (inside.length < 2 * found.seconds || places.length < found.seconds) return null;
  if (stuck(inside, c => c.speed) || stuck(places.filter(p => p.t >= 0 && p.t <= found.seconds), p => p.x)) return null;
  return { ...found, t: cars.map(c => c.t), speed: cars.map(c => c.speed / 3.6),
    throttle: cars.map(c => Math.min(Math.max(c.throttle, 0), 100) / 100), brake: cars.map(c => +(c.brake > 0)),
    at: places.map(p => p.t), points: places.map(p => [p.x / 10, p.y / 10, p.z / 10]) };
}

// Distance since the start of the lap from speed alone, exact for straight lines between samples.
function summed(lap) {
  const { t, speed } = lap, total = [0];
  for (let i = 1; i < t.length; i++) total.push(total[i - 1] + (speed[i] + speed[i - 1]) / 2 * (t[i] - t[i - 1]));
  const at = x => {
    if (x <= t[0]) return 0;
    if (x >= t.at(-1)) return total.at(-1);
    let a = 0, b = t.length - 1;
    while (b - a > 1) { const m = (a + b) >> 1; if (t[m] <= x) a = m; else b = m; }
    const d = x - t[a], slope = (speed[b] - speed[a]) / (t[b] - t[a]);
    return total[a] + d * (speed[a] + slope * d / 2);
  };
  const zero = at(0);
  return x => at(x) - zero;
}

// Distance along the reference line of each position sample.
export function project(lap, reference) {
  const { points, length } = reference, n = points.length, step = length / n;
  const distance = summed(lap), scale = length / distance(lap.seconds);
  return lap.points.map((p, i) => {
    const near = distance(lap.at[i]) * scale; // only look near here, in case a circuit crosses itself
    const from = Math.floor((near - SEARCH) / step), to = Math.floor((near + SEARCH) / step);
    const line = j => points[((j % n) + n) % n];
    let best = from + 1, least = Infinity;
    for (let j = from + 1; j < to; j++) {
      const q = line(j), d = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2;
      if (d < least) { least = d; best = j; }
    }
    const a = line(best - 1), b = line(best + 1), chord = b.map((v, k) => v - a[k]);
    const along = chord.reduce((s, c, k) => s + c * (p[k] - a[k]), 0) / chord.reduce((s, c) => s + c * c, 0);
    return (best - 1 + 2 * Math.min(Math.max(along, 0), 1)) * step;
  });
}

function solve(A, b) { // Cholesky, for the symmetric system of a least squares fit
  const n = b.length;
  for (let i = 0; i < n; i++) {
    for (let j = 0; j <= i; j++) {
      let s = A[i][j];
      for (let k = 0; k < j; k++) s -= A[i][k] * A[j][k];
      A[i][j] = i === j ? Math.sqrt(s) : s / A[j][j];
    }
  }
  const x = [...b];
  for (let i = 0; i < n; i++) { for (let k = 0; k < i; k++) x[i] -= A[i][k] * x[k]; x[i] /= A[i][i]; }
  for (let i = n - 1; i >= 0; i--) { for (let k = i + 1; k < n; k++) x[i] -= A[k][i] * x[k]; x[i] /= A[i][i]; }
  return x;
}

// Summed speed corrected by a scale, a clock offset between the two feeds and a slowly
// wandering drift, fitted to the positions and to any [times, distances] it must pass through.
function distanceAt(lap, projected, pins) {
  const distance = summed(lap), knots = Math.ceil((lap.seconds + 2 * MARGIN + KNOT) / KNOT - 1e-9), width = knots + 2;
  const design = t => {
    const place = (t + MARGIN) / KNOT, i = Math.min(Math.max(Math.ceil(place) - 1, 0), knots - 2);
    const part = Math.min(Math.max(place - i, 0), 1);
    return [[0, distance(t) * 0.02], [1, interp([t], lap.t, lap.speed)[0] * 0.2], [i + 2, 1 - part], [i + 3, part]];
  };
  const A = Array.from({ length: width }, () => new Float64Array(width)), b = new Array(width).fill(0);
  const add = (row, target, noise) => {
    for (const [i, u] of row) {
      b[i] += u * target / noise ** 2;
      for (const [j, v] of row) A[i][j] += u * v / noise ** 2;
    }
  };
  add([[0, 1]], 0, 1);
  add([[1, 1]], 0, 1);
  for (let k = 1; k < knots; k++) add([[k + 1, -1], [k + 2, 1]], 0, DRIFT * Math.sqrt(KNOT));
  lap.at.forEach((t, i) => {
    if (t > lap.t[0] && t < lap.t.at(-1)) add(design(t), projected[i] - distance(t), POSITION_NOISE);
  });
  pins?.[0].forEach((t, i) => add(design(t), pins[1][i] - distance(t), PIN));
  const fit = solve(A, b);
  return t => distance(t) + design(t).reduce((s, [i, v]) => s + v * fit[i], 0);
}

// One lap on the grid, crossing every timing line at its official time. `used` lists the lines
// to rely on, so that a test can hold one back.
export function rebuild(lap, reference, used = [0, 1, 2, 3]) {
  const { lines } = reference, projected = lap.projected ?? project(lap, reference);
  const rough = distanceAt(lap, projected);
  const late = lap.lines.map((t, i) => (rough(t) - lines[i]) / interp([t], lap.t, lap.speed)[0]);
  const error = used.reduce((s, i) => s + late[i], 0) / used.length;
  const check = Math.max(...late.map(e => Math.abs(e - error))); // seconds the timing lines disagree by
  const shifted = { ...lap, t: lap.t.map(t => t + error), at: lap.at.map(t => t + error) };
  const place = distanceAt(shifted, projected, [used.map(i => lap.lines[i]), used.map(i => lines[i])]);
  const times = [], along = [];
  let far = -Infinity;
  for (let t = -1; t <= lap.seconds + 1; t += 0.01) {
    far = Math.max(place(t), far + 1e-9);
    times.push(t);
    along.push(far);
  }
  const grid = gridOf(lines[3] - lines[0]);
  const time = interp(grid.map(d => d + lines[0]), along, times);
  time[0] = 0;
  time[time.length - 1] = lap.seconds;
  const at = channel => interp(time, shifted.t, channel);
  return { grid, time, speed: at(lap.speed), throttle: at(lap.throttle), brake: at(lap.brake), clock: error, check, projected, shifted };
}

// The circuit from above, at each point of the grid.
export function shapeOf(reference, grid) {
  const { points, length, lines } = reference, n = points.length;
  return grid.map(d => {
    const at = (((d + lines[0]) / length * n) % n + n) % n, i = Math.floor(at), f = at - i, a = points[i], b = points[(i + 1) % n];
    return [a[0] + f * (b[0] - a[0]), -(a[1] + f * (b[1] - a[1]))];
  });
}
