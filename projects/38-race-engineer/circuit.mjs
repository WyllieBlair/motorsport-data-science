// Puts the real hills on Interlagos for the race engineer page and prints how well the sources agree.
//   The track, its edges and the racing line: docs/racing-line/circuits/interlagos.json (TUM racetrack database).
//   The height of the road: car positions from OpenF1, already averaged in docs/lap-comparison/circuits/9865.json.
//   The pit lane and the names of the corners: scripts/templates/interlagos.json.
// Run: node projects/38-race-engineer/circuit.mjs
import { readFileSync, writeFileSync } from 'node:fs';

const read = path => JSON.parse(readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8'));
const track = read('docs/racing-line/circuits/interlagos.json'), cars = read('docs/lap-comparison/circuits/9865.json').points, home = read('scripts/templates/interlagos.json');
const middle = track.centre, n = middle.length, STEP = track.step, SMOOTH = 15; // metres, averaging width of the heights
const round = (v, digits) => +v.toFixed(digits), mean = list => list.reduce((s, v) => s + v, 0) / list.length;

function nearest([x, y]) {
  let best = [Infinity];
  for (let i = 0; i < n; i++) {
    const [ax, ay] = middle[i], [bx, by] = middle[(i + 1) % n], dx = bx - ax, dy = by - ay;
    const f = Math.min(Math.max(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0), 1), away = Math.hypot(x - ax - f * dx, y - ay - f * dy);
    if (away < best[0]) best = [away, i + f, [ax + f * dx, ay + f * dy]];
  }
  return best;
}

// Turn, scale and slide the cars' positions onto the track, as scripts/home_circuit.mjs does.
let fit = { re: 1, im: 0, x: mean(middle.map(p => p[0])) - mean(cars.map(p => p[0])), y: mean(middle.map(p => p[1])) - mean(cars.map(p => p[1])) };
const place = ([x, y]) => [fit.re * x - fit.im * y + fit.x, fit.im * x + fit.re * y + fit.y];
for (let turn = 0; turn < 60; turn++) {
  const spots = cars.map(p => nearest(place(p))[2]), [ax, ay, bx, by] = [cars, spots].flatMap(s => [mean(s.map(p => p[0])), mean(s.map(p => p[1]))]);
  let re = 0, im = 0, size = 0;
  cars.forEach(([x, y], i) => { const [p, q, u, v] = [x - ax, y - ay, spots[i][0] - bx, spots[i][1] - by]; re += p * u + q * v; im += p * v - q * u; size += p * p + q * q; });
  re /= size; im /= size;
  fit = { re, im, x: bx - re * ax + im * ay, y: by - im * ax - re * ay };
}
// Height at each point of the track: nearby positions, weighted by how near they are along the lap.
const along = cars.map(p => [nearest(place(p))[1], p[2]]);
const raw = middle.map((_, i) => {
  let sum = 0, weight = 0;
  for (const [at, z] of along) {
    const far = ((at - i + n * 1.5) % n - n / 2) * STEP, w = Math.exp(-0.5 * (far / SMOOTH) ** 2);
    sum += w * z; weight += w;
  }
  return sum / weight;
});
const low = Math.min(...raw), height = raw.map(z => round(z - low, 2));
const length = middle.reduce((s, p, i) => s + Math.hypot(p[0] - middle[(i + 1) % n][0], p[1] - middle[(i + 1) % n][1]), 0);
writeFileSync(new URL('../../docs/race-engineer/circuit.json', import.meta.url), `${JSON.stringify({
  name: 'Interlagos', step: STEP, start: home.line, base: round(low, 1), middle, low: track.low, high: track.high, line: track.offsets.F1, height,
  flap: track.flap, density: round(track.density, 4), turns: home.turns, pit: home.pit,
})}\n`);
const slope = height.map((h, i) => (height[(i + 1) % n] - h) / STEP);
console.log(`${n} points, ${Math.round(length)} m round, ${Math.max(...height)} m from lowest to highest. Steepest climb ${(100 * Math.max(...slope)).toFixed(1)}%, drop ${(-100 * Math.min(...slope)).toFixed(1)}%.`);
console.log(`Size difference between the sources ${(100 * (Math.hypot(fit.re, fit.im) - 1)).toFixed(2)}%.`);
console.log(JSON.stringify(fit));
