// Real laps of Interlagos, as speed at each point of the track, for fitting the car and for testing it.
// Run: NODE_USE_ENV_PROXY=1 node projects/38-race-engineer/laps.mjs   (about two minutes, from OpenF1)
import { readFileSync, writeFileSync } from 'node:fs';
import { interp } from '../../docs/lap-comparison/engine.js';
import { findLap, readFeed, rebuild } from '../../docs/lap-comparison/openf1.js';

const read = path => JSON.parse(readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8'));
const circuit = read('docs/race-engineer/circuit.json'), reference = read('docs/lap-comparison/circuits/9865.json'), n = circuit.middle.length;
const SESSIONS = [[9865, '2025 qualifying'], [9860, '2025 sprint qualifying'], [9631, '2024 sprint qualifying'], [9304, '2023 qualifying'], [9308, '2023 sprint qualifying']];
const EACH = 3; // fastest drivers from each session

async function get(path) {
  for (let tries = 0; tries < 6; tries++) {
    await new Promise(r => setTimeout(r, 2200));
    const reply = await fetch(`https://api.openf1.org/v1/${path}`);
    if (reply.ok) return reply.json();
  }
  throw new Error(`OpenF1 did not answer: ${path}`);
}
const day = seconds => new Date(seconds * 1000).toISOString().slice(0, -1);

// Both the reference line and the track are closed loops, so one table turns distance round one into a place on the other.
const turn = { re: 1.0010203676992118, im: 0.004083082830011549, x: 143.4759470340519, y: 281.195482052688 }; // printed by circuit.mjs
const places = reference.points.map(([x, y]) => {
  const p = turn.re * x - turn.im * y + turn.x, q = turn.im * x + turn.re * y + turn.y;
  let best = [Infinity];
  circuit.middle.forEach(([ax, ay], i) => {
    const [bx, by] = circuit.middle[(i + 1) % n], dx = bx - ax, dy = by - ay, f = Math.min(Math.max(((p - ax) * dx + (q - ay) * dy) / (dx * dx + dy * dy), 0), 1);
    const away = Math.hypot(p - ax - f * dx, q - ay - f * dy);
    if (away < best[0]) best = [away, i + f];
  });
  return best[1];
});
for (let i = 1; i < places.length; i++) while (places[i] < places[i - 1] - n / 2) places[i] += n;

const out = [];
for (const [key, session] of SESSIONS) {
  const laps = (await get(`laps?session_key=${key}`)).filter(l => l.lap_duration), stints = await get(`stints?session_key=${key}`), weather = await get(`weather?session_key=${key}`);
  const wet = weather.some(w => w.rainfall), air = weather.reduce((s, w) => s + w.pressure * 100 / (287.05 * (w.air_temperature + 273.15)), 0) / weather.length;
  const best = Object.values(Object.groupBy(laps, l => l.driver_number)).map(l => l.sort((a, b) => a.lap_duration - b.lap_duration)[0]).sort((a, b) => a.lap_duration - b.lap_duration).slice(0, EACH);
  const names = await get(`drivers?session_key=${key}`);
  for (const l of best) {
    const lap = findLap(laps, l.driver_number, l.lap_duration), who = names.find(d => d.driver_number === l.driver_number)?.name_acronym;
    if (!lap) { console.log(session, who, 'not timed in full'); continue; }
    const window = `date>=${day(lap.start - 5)}&date<=${day(lap.start + lap.seconds + 5)}`;
    const feed = readFeed(lap, await get(`car_data?session_key=${key}&driver_number=${l.driver_number}&${window}`), await get(`location?session_key=${key}&driver_number=${l.driver_number}&${window}`));
    if (!feed) { console.log(session, who, 'feed froze'); continue; }
    const built = rebuild(feed, reference), step = reference.length / reference.points.length;
    const at = built.grid.map(d => { const a = (d + reference.lines[0]) / step, i = Math.floor(a), m = places.length, j = ((i % m) + m) % m, turns = Math.floor(i / m); const u = places[j] + turns * n, v = (j + 1 < m ? places[j + 1] : places[0] + n) + turns * n; return u + (a - i) * (v - u); });
    for (let i = 1; i < at.length; i++) at[i] = Math.max(at[i], at[i - 1] + 1e-6);
    const first = Math.ceil(at[0]), speed = interp(Array.from({ length: n }, (_, i) => first + i), at, built.speed), ordered = new Array(n);
    speed.forEach((v, i) => { ordered[(first + i + n) % n] = +v.toFixed(2); });
    const tyre = stints.find(s => s.driver_number === l.driver_number && l.lap_number >= s.lap_start && l.lap_number <= s.lap_end)?.compound;
    out.push({ session, driver: who, seconds: lap.seconds, tyre, wet, air: +air.toFixed(4), check: +built.check.toFixed(3), speed: ordered });
    console.log(session, who, lap.seconds, tyre, wet ? 'rain in session' : 'dry', air.toFixed(3), 'timing lines', built.check.toFixed(3), 'top', Math.round(3.6 * Math.max(...speed)));
  }
}
writeFileSync(new URL('results/laps.json', import.meta.url), `${JSON.stringify(out)}\n`);
