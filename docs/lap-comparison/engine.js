// The arithmetic behind the lap comparison. No page code here, so it can be tested alone.
//
// A lap on the shared grid has a `time` (seconds) and `speed` (m/s) at every point,
// `throttle` and `brake` from 0 to 1, and for simulator laps `steering`, `abs` and `off`.

export const STEP = 2; // metres between points
const DIP = 4; // m/s both laps must slow by, on average, for a corner to count
const APART = 50; // metres between the slowest points of two corners
const EARLY = 150; // metres before the fastest point to look for the first braking
const PRESSED = 0.05, FLAT = 0.95;
const HELD = 50; // metres the throttle must stay flat for

export function interp(xs, x, y) {
  let i = 0;
  return xs.map(at => {
    if (at <= x[0]) return y[0];
    if (at >= x.at(-1)) return y.at(-1);
    while (x[i + 1] < at) i++;
    while (x[i] > at) i--;
    return y[i] + (at - x[i]) / (x[i + 1] - x[i]) * (y[i + 1] - y[i]);
  });
}

export const gridOf = length => {
  const n = Math.floor(length / STEP);
  return Array.from({ length: n + 1 }, (_, i) => i * length / n);
};

// Dips at least `size` deep, measured from the lower of the two peaks beside them.
function dips(v, size) {
  const found = [];
  let peak = v[0], low = 0, falling = false;
  for (let i = 1; i < v.length; i++) {
    if (falling) {
      if (v[i] < v[low]) low = i;
      if (v[i] > v[low] + size) { found.push(low); falling = false; peak = v[i]; }
    } else {
      peak = Math.max(peak, v[i]);
      if (v[i] < peak - size) { falling = true; low = i; }
    }
  }
  return found;
}

const highest = (v, a, b) => { let at = a; for (let i = a; i < b; i++) if (v[i] > v[at]) at = i; return at; };

// Every place where the cars slow down. Corners split at the fastest point between them,
// or just before the first braking on either lap if that comes sooner.
export function corners(laps, step = STEP) {
  const typical = laps[0].speed.map((v, i) => (v + laps[1].speed[i]) / 2);
  const slowest = [];
  for (const i of dips(typical, DIP)) {
    const last = slowest.at(-1);
    if (last !== undefined && (i - last) * step < APART) {
      if (typical[i] < typical[last]) slowest[slowest.length - 1] = i;
    } else slowest.push(i);
  }
  const edges = [0];
  for (let k = 1; k < slowest.length; k++) {
    const a = slowest[k - 1], fastest = highest(typical, a, slowest[k]);
    const from = Math.max((a + fastest) >> 1, fastest - Math.round(EARLY / step)); // stay clear of the last corner
    let edge = fastest;
    for (let i = from; i < fastest; i++) {
      if (laps.some(lap => lap.brake[i] >= PRESSED)) { edge = Math.max(from, i - Math.round(10 / step)); break; }
    }
    edges.push(edge);
  }
  edges.push(typical.length - 1);
  return slowest.map((low, k) => ({ number: k + 1, start: edges[k], slowest: low, end: edges[k + 1] }));
}

// Where a rising or falling channel passes a level, between grid points.
function crossing(y, i, level) {
  return i === 0 || y[i] === y[i - 1] ? i : i - 1 + (level - y[i - 1]) / (y[i] - y[i - 1]);
}

// What one lap did through one corner. Places are in metres from the corner's shared slowest point.
export function describe(lap, corner, step = STEP) {
  const { start, end, slowest } = corner;
  let low = start, peak = start;
  for (let i = start; i <= end; i++) {
    if (lap.speed[i] < lap.speed[low]) low = i;
    if (i <= slowest && lap.brake[i] > lap.brake[peak]) peak = i;
  }
  const out = { arrival: 3.6 * lap.speed[highest(lap.speed, start, low + 1)], lowest: 3.6 * lap.speed[low],
    exit: 3.6 * lap.speed[end] };
  if (lap.steering) { // pedals are only sampled finely enough in the simulator
    if (lap.brake[peak] > 2 * PRESSED) {
      let on = start;
      while (lap.brake[on] < PRESSED) on++;
      out.brakePoint = (slowest - crossing(lap.brake, on, PRESSED)) * step;
      out.brakePeak = 100 * lap.brake[peak];
    }
    // The first place after the slowest point from which the throttle stays flat.
    let flat = low;
    for (let i = low; i <= end && i - flat < HELD / step; i++) if (lap.throttle[i] < FLAT) flat = i + 1;
    if (flat > low && (end - flat) * step >= HELD) out.fullThrottle = (crossing(lap.throttle, flat, FLAT) - slowest) * step;
    if (lap.abs) {
      out.abs = 0;
      for (let i = start + 1; i <= end; i++) if (lap.abs[i] > 0.5) out.abs += lap.time[i] - lap.time[i - 1];
    }
    out.off = lap.off?.slice(start, end + 1).some(v => v > 0.5) ?? false;
  }
  return out;
}

// Two laps on one grid, ordered by lap time, with the time lost by the slower one at each corner.
export function compare(one, two, grid) {
  const [fast, slow] = one.time.at(-1) <= two.time.at(-1) ? [one, two] : [two, one];
  const step = grid[1] - grid[0];
  const delta = slow.time.map((t, i) => t - fast.time[i]);
  const places = corners([fast, slow], step).map(c => ({ ...c,
    lost: delta[c.end] - delta[c.start], before: delta[c.slowest] - delta[c.start],
    fast: describe(fast, c, step), slow: describe(slow, c, step) }));
  const worst = places.filter(c => c.lost > 0.0005).sort((a, b) => b.lost - a.lost).slice(0, 3);
  worst.forEach((c, i) => { c.rank = i + 1; });
  return { fast, slow, grid, step, delta, corners: places, worst, gap: delta.at(-1) };
}
