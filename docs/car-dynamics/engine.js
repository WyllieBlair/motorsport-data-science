// The arithmetic behind the car dynamics page. No page code here, so it can be tested alone.

export const LIMITS = ['Power', 'Brakes', 'Corner'];

const wrap = (i, n) => ((i % n) + n) % n;

// Turn a lap file into points for the screen, with y down.
export function buildLap(data) {
  const line = data.line.map(([x, y]) => [x, -y]);
  return { ...data, line, n: line.length };
}

// Seconds from the finish line to a place on the lap, given in points.
export function timeAt(lap, place) {
  const at = wrap(place, lap.n), i = Math.floor(at);
  return lap.time[i] + (at - i) * (lap.time[i + 1] - lap.time[i]);
}

// The opposite: where the car is after some seconds.
export function placeAt(lap, seconds) {
  const left = wrap(seconds, lap.time[lap.n]);
  let low = 0, high = lap.n;
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (lap.time[middle] <= left) low = middle; else high = middle;
  }
  return low + (left - lap.time[low]) / (lap.time[high] - lap.time[low]);
}

export function between(values, place) {
  const n = values.length, i = Math.floor(place), part = place - i, a = values[wrap(i, n)], b = values[wrap(i + 1, n)];
  return Array.isArray(a) ? a.map((v, k) => v + part * (b[k] - v)) : a + part * (b - a);
}

// Everything the page shows about one place. Forces are in g, where 1 is the car's own weight.
export function stateAt(lap, place) {
  const [side, ahead, drag, downforce, speed, throttle, brake] =
    ['side', 'ahead', 'drag', 'downforce', 'speed', 'throttle', 'brake'].map(name => between(lap[name], place));
  const load = 1 + downforce;
  // The tyres speed the car up and also beat the drag. When braking, drag does part of their work.
  return { side, ahead, drag, load, speed, throttle, brake, push: ahead + drag, most: lap.grip * load,
    limit: LIMITS[lap.limit[wrap(Math.floor(place), lap.n)]] };
}

// Stretches of the lap with the same limit, as [limit, first point, last point].
export function stretches(lap) {
  const found = [];
  lap.limit.forEach((limit, i) => {
    if (found.length && found.at(-1)[0] === LIMITS[limit]) found.at(-1)[2] = i + 1;
    else found.push([LIMITS[limit], i, i + 1]);
  });
  return found;
}

// Share of the lap time spent against each limit.
export function shares(lap) {
  const total = Object.fromEntries(LIMITS.map(name => [name, 0]));
  lap.limit.forEach((limit, i) => { total[LIMITS[limit]] += (lap.time[i + 1] - lap.time[i]) / lap.time[lap.n]; });
  return total;
}

// Places worth a look: the hardest braking, the hardest cornering and the most weight on the tyres.
export function highlights(lap) {
  const top = score => score.indexOf(Math.max(...score));
  return [
    { name: 'Hardest braking', place: top(lap.ahead.map(v => -v)), value: v => `${Math.abs(v.ahead).toFixed(1)} g` },
    { name: 'Hardest cornering', place: top(lap.side.map(Math.abs)), value: v => `${Math.abs(v.side).toFixed(1)} g` },
    { name: 'Heaviest on its tyres', place: top(lap.downforce), value: v => `${v.load.toFixed(1)} × its weight` },
  ].map(({ value, ...h }) => ({ ...h, value: value(stateAt(lap, h.place)) }));
}

export function nearest(points, x, y) {
  let best = 0, least = Infinity;
  points.forEach(([px, py], i) => {
    const d = (px - x) ** 2 + (py - y) ** 2;
    if (d < least) [best, least] = [i, d];
  });
  return best;
}
