// Measures Interlagos for the motorsport homepage and prints how well two sources agree.
//   The track and its edges: TUM racetrack database, already in docs/racing-line/circuits/.
//   The pole lap, the pit lane and the check on the shape: car positions from OpenF1.
// Run it again only to change the lap: NODE_USE_ENV_PROXY=1 node scripts/home_circuit.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import { interp } from '../docs/lap-comparison/engine.js';
import { findLap, readFeed, rebuild, stamp } from '../docs/lap-comparison/openf1.js';

const QUALIFYING = 9865, RACE = 9869, DRIVER = 4, POLE = 69.511; // Norris, 8 November 2025
const EVERY = 0.2; // seconds between the car positions kept
const SAMPLE = 5; // metres between the points of the TUM track
const PIT_STOPS = 8, OFF = 10; // stops averaged, and metres from the middle of the track that count as the pit lane
// Metres from TUM's first point to each corner, from the bends in the track itself. Numbers and names are Mercedes F1's and Wikipedia's.
const TURNS = [[375, 'Senna S'], [464, 'Senna S'], [744, 'Curva do Sol'], [1424, 'Descida do Lago'], [1595, 'Descida do Lago'],
  [2033, 'Ferradura'], [2190, 'Ferradura'], [2322, 'Laranjinha'], [2457, 'Pinheirinho'], [2781, 'Bico de Pato'], [3016, 'Mergulho'],
  [3271, 'Junção'], [3390, 'Café'], [3670, 'Subida dos Boxes'], [4050, 'Arquibancadas']];

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const round = (v, digits = 1) => +v.toFixed(digits);
const mean = list => list.reduce((s, v) => s + v, 0) / list.length;
async function get(path) {
  for (let tries = 0; tries < 5; tries++) {
    const reply = await fetch(`https://api.openf1.org/v1/${path}`);
    if (reply.ok) return reply.json();
    await new Promise(r => setTimeout(r, 3000));
  }
  throw new Error(`OpenF1 did not answer: ${path}`);
}
const during = (from, to) => `date>=${new Date(from * 1000).toISOString().slice(0, -1)}&date<=${new Date(to * 1000).toISOString().slice(0, -1)}`;

const track = read('../docs/racing-line/circuits/interlagos.json'), middle = track.centre, n = middle.length;
const reference = read(`../docs/lap-comparison/circuits/${QUALIFYING}.json`);

// The nearest place on the middle of the track: how far along it, and how far to the left.
function nearest([x, y]) {
  let best = [Infinity];
  for (let i = 0; i < n; i++) {
    const [ax, ay] = middle[i], [bx, by] = middle[(i + 1) % n], dx = bx - ax, dy = by - ay, long = Math.hypot(dx, dy);
    const f = Math.min(Math.max(((x - ax) * dx + (y - ay) * dy) / long ** 2, 0), 1);
    const away = Math.hypot(x - ax - f * dx, y - ay - f * dy);
    if (away < best[0]) best = [away, (i + f) % n, ((x - ax) * dy - (y - ay) * dx) / long > 0 ? -away : away, [ax + f * dx, ay + f * dy]];
  }
  return { away: best[0], at: best[1], left: best[2], spot: best[3] };
}
const onTrack = (values, at) => { const i = Math.floor(at), f = at - i; return values[i % n] * (1 - f) + values[(i + 1) % n] * f; };

// Lay OpenF1's positions over the TUM track: one turn, one size and one shift for the whole lap.
let fit = { re: 1, im: 0, x: mean(middle.map(p => p[0])) - mean(reference.points.map(p => p[0])), y: mean(middle.map(p => p[1])) - mean(reference.points.map(p => p[1])) };
const place = ([x, y]) => [fit.re * x - fit.im * y + fit.x, fit.im * x + fit.re * y + fit.y];
for (let round = 0; round < 60; round++) {
  const a = reference.points, b = a.map(p => nearest(place(p)).spot), [ax, ay, bx, by] = [a, b].flatMap(s => [mean(s.map(p => p[0])), mean(s.map(p => p[1]))]);
  let re = 0, im = 0, size = 0;
  a.forEach(([x, y], i) => { const [p, q, u, v] = [x - ax, y - ay, b[i][0] - bx, b[i][1] - by]; re += p * u + q * v; im += p * v - q * u; size += p * p + q * q; });
  re /= size; im /= size;
  fit = { re, im, x: bx - re * ax + im * ay, y: by - im * ax - re * ay };
}
const gaps = reference.points.map(p => nearest(place(p)));
const width = mean(track.high.map((h, i) => h - track.low[i]));
const area = middle.reduce((s, [x, y], i) => { const [u, v] = middle[(i + 1) % n]; return s + x * v - u * y; }, 0) / 2;
const length = middle.reduce((s, p, i) => s + Math.hypot(p[0] - middle[(i + 1) % n][0], p[1] - middle[(i + 1) % n][1]), 0);

// The pole lap.
const lap = findLap(await get(`laps?session_key=${QUALIFYING}&driver_number=${DRIVER}`), DRIVER, POLE);
const window = during(lap.start - 5, lap.start + POLE + 5);
const built = rebuild(readFeed(lap, await get(`car_data?session_key=${QUALIFYING}&driver_number=${DRIVER}&${window}`),
  await get(`location?session_key=${QUALIFYING}&driver_number=${DRIVER}&${window}`)), reference);
const step = reference.length / reference.points.length, count = reference.points.length;
const path = built.grid.map(d => {
  const at = (((d + reference.lines[0]) / step) % count + count) % count, i = Math.floor(at), f = at - i, a = reference.points[i], b = reference.points[(i + 1) % count];
  const spot = nearest(place([a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])]));
  // Positions are good to a few metres, so a car that strays over an edge is kept just inside it.
  const i0 = Math.floor(spot.at), [x, y] = spot.spot, [p, q] = [middle[i0], middle[(i0 + 1) % n]], long = Math.hypot(q[0] - p[0], q[1] - p[1]);
  const left = Math.min(Math.max(spot.left, onTrack(track.low, spot.at) + 1), onTrack(track.high, spot.at) - 1);
  return [x - left * (q[1] - p[1]) / long, y + left * (q[0] - p[0]) / long];
});
const times = Array.from({ length: Math.floor(POLE / EVERY) + 1 }, (_, i) => i * EVERY);
const along = channel => interp(times, built.time, channel);
const [xs, ys, speed, brake] = [along(path.map(p => p[0])), along(path.map(p => p[1])), along(built.speed), along(built.brake)];

// The pit lane: the average path of cars that stopped.
const stops = (await get(`pit?session_key=${RACE}`)).filter(p => p.lane_duration < 26).slice(0, PIT_STOPS), lanes = [];
for (const stop of stops) {
  const t = stamp(stop.date), rows = await get(`location?session_key=${RACE}&driver_number=${stop.driver_number}&${during(t - 45, t + 45)}`);
  const spots = rows.sort((a, b) => a.date < b.date ? -1 : 1).map(r => place([r.x / 10, r.y / 10])), far = spots.map(p => nearest(p).away > OFF);
  const lane = spots.slice(far.indexOf(true) - 1, far.lastIndexOf(true) + 2).filter((p, i, all) => !i || Math.hypot(p[0] - all[i - 1][0], p[1] - all[i - 1][1]) > 0.5);
  const run = [0]; for (let i = 1; i < lane.length; i++) run.push(run[i - 1] + Math.hypot(lane[i][0] - lane[i - 1][0], lane[i][1] - lane[i - 1][1]));
  const even = Array.from({ length: 81 }, (_, i) => run.at(-1) * i / 80);
  lanes.push([0, 1].map(k => interp(even, run, lane.map(p => p[k]))));
}
const pit = lanes[0][0].map((_, i) => [0, 1].map(k => round(mean(lanes.map(l => l[k][i])))));

const edge = side => middle.map(([x, y], i) => { const [a, b] = [middle[(i + n - 1) % n], middle[(i + 1) % n]], long = Math.hypot(b[0] - a[0], b[1] - a[1]);
  return [round(x - side[i] * (b[1] - a[1]) / long), round(y + side[i] * (b[0] - a[0]) / long)]; });
const line = nearest(path[0]).at;
const match = { apart: round(mean(gaps.map(g => g.away))), width: round(width), inside: round(100 * mean(gaps.map(g => +(g.left > onTrack(track.low, g.at) && g.left < onTrack(track.high, g.at)))), 0) };
writeFileSync(new URL('templates/interlagos.json', import.meta.url), `${JSON.stringify({
  driver: 'Lando Norris', session: '2025 pole lap', time: POLE, every: EVERY, match,
  left: edge(track.high), right: edge(track.low), middle: middle.map(p => p.map(v => round(v))), pit, line: round(line),
  turns: TURNS.map(([metres, name]) => ({ name, at: Math.round(metres / SAMPLE) })),
  lap: times.map((_, i) => [round(xs[i]), round(ys[i]), Math.round(3.6 * speed[i]), Math.round(brake[i])]),
})}\n`);
console.log(`${Math.round(length)} m round, ${area > 0 ? 'anticlockwise' : 'clockwise'}, ${TURNS.length} corners, start line ${Math.round(line * SAMPLE)} m from TUM's first point`);
console.log(`Size difference ${round(100 * (Math.hypot(fit.re, fit.im) - 1), 2)}%. Cars ran ${match.apart} m from the middle on average, on a track ${match.width} m wide, and ${match.inside}% of positions fall between its edges.`);
console.log(`Timing lines agree within ${round(built.check, 3)} s. Top speed ${Math.max(...speed.map(v => Math.round(3.6 * v)))} km/h.`);
