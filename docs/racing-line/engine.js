// The arithmetic behind the racing line map. No page code here, so it can be tested alone.

export const LINES = ['Fastest', 'Borrowed', 'Smoothest', 'Shortest'];
export const CARS = { F1: 'F1 car', Supercar: 'Supercar' };
export const other = car => car === 'F1' ? 'Supercar' : 'F1';

const wrap = (i, n) => ((i % n) + n) % n;

// Turn a circuit file into points in metres, x to the right and y down as screens draw it.
// Every line is driven by the chosen car. Borrowed is the line that suits the other car best.
export function buildCircuit(data, car = 'F1') {
  const n = data.centre.length;
  const left = data.centre.map((_, i) => {
    const [ax, ay] = data.centre[wrap(i - 1, n)], [bx, by] = data.centre[wrap(i + 1, n)];
    const length = Math.hypot(bx - ax, by - ay);
    return [-(by - ay) / length, (bx - ax) / length];
  });
  const across = offsets => data.centre.map(([x, y], i) => [x + offsets[i] * left[i][0], -(y + offsets[i] * left[i][1])]);
  const lines = Object.fromEntries(LINES.map(name => {
    const key = { Fastest: car, Borrowed: other(car) }[name] ?? name;
    return [name, { ...data.cars[car][key], points: across(data.offsets[key]) }];
  }));
  return { name: data.name, source: data.source, car, step: data.step, n, centre: across(data.centre.map(() => 0)),
    right: across(data.low), left: across(data.high), lines };
}

// Seconds from the start line to a place, given in points and allowed to run past the finish.
export function timeAt(line, place) {
  const n = line.speed.length, laps = Math.floor(place / n), at = place - laps * n, i = Math.floor(at);
  return laps * line.time[n] + line.time[i] + (at - i) * (line.time[i + 1] - line.time[i]);
}

// The opposite: where a car is after some seconds.
export function placeAt(line, time) {
  const n = line.speed.length, laps = Math.floor(time / line.time[n]), left = time - laps * line.time[n];
  let low = 0, high = n;
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (line.time[middle] <= left) low = middle; else high = middle;
  }
  return laps * n + low + (left - line.time[low]) / (line.time[high] - line.time[low]);
}

// A value or a point part of the way between two samples.
export function between(values, place) {
  const n = values.length, i = Math.floor(place), part = place - i, a = values[wrap(i, n)], b = values[wrap(i + 1, n)];
  return Array.isArray(a) ? a.map((v, k) => v + part * (b[k] - v)) : a + part * (b - a);
}

// How far one line is behind another between two places, in seconds.
export const lost = (line, best, from, to) => (timeAt(line, to) - timeAt(line, from)) - (timeAt(best, to) - timeAt(best, from));

// The stretches where one line loses most to another, apart from each other, in lap order.
export function biggestLosses(circuit, slower, best, count = 4, metres = 300) {
  const width = Math.round(metres / circuit.step);
  const all = Array.from({ length: circuit.n }, (_, from) =>
    ({ from, seconds: lost(circuit.lines[slower], circuit.lines[best], from, from + width) }));
  const found = [];
  for (const stretch of all.sort((a, b) => b.seconds - a.seconds)) {
    const apart = f => Math.min(wrap(f.from - stretch.from, circuit.n), wrap(stretch.from - f.from, circuit.n));
    if (found.every(f => apart(f) >= width)) found.push(stretch);
    if (found.length === count) break;
  }
  return found.sort((a, b) => a.from - b.from).map(f => ({ ...f, middle: (f.from + width / 2) % circuit.n }));
}

export function nearest(points, x, y) {
  let best = 0, least = Infinity;
  points.forEach(([px, py], i) => {
    const d = (px - x) ** 2 + (py - y) ** 2;
    if (d < least) [best, least] = [i, d];
  });
  return best;
}
