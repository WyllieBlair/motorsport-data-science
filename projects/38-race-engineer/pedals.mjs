// Throttle and brake on real laps of Interlagos, and how often the model's pedals agree with them.
// Run: NODE_USE_ENV_PROXY=1 node projects/38-race-engineer/pedals.mjs   (about two minutes the first time, from OpenF1, then a second from data/pedals/)
//
// OpenF1 gives the brake only as on or off, and both pedals about four times a second. A change is placed half way between the two samples
// it happened between, so each real braking point is uncertain by half that gap. The gap is measured below rather than assumed.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { SETUP, buildTrack, lapOf, pedals } from '../../docs/race-engineer/engine.js';
import { interp } from '../../docs/lap-comparison/engine.js';
import { findLap, readFeed, rebuild } from '../../docs/lap-comparison/openf1.js';

const read = path => JSON.parse(readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8'));
const circuit = read('docs/race-engineer/circuit.json'), model = read('docs/race-engineer/model.json'), known = read('projects/38-race-engineer/results/laps.json');
const reference = read('docs/lap-comparison/circuits/9865.json'), n = circuit.middle.length, store = new URL('data/pedals/', import.meta.url);
const SESSIONS = { '2025 qualifying': 9865, '2025 sprint qualifying': 9860, '2024 sprint qualifying': 9631, '2023 qualifying': 9304, '2023 sprint qualifying': 9308 };
// Set before looking at any result. The model's brake is a force, so a light touch has to count as off for a fair match with an on or off signal.
const FULL = 0.95, ON = 0.05, NEAR = 150; // share of the throttle, share of the brakes, metres within which two braking points are the same one

mkdirSync(store, { recursive: true });
async function get(path, name) {
  const file = new URL(`${name}.json`, store);
  if (existsSync(file)) return JSON.parse(readFileSync(file, 'utf8'));
  for (let tries = 0; tries < 6; tries++) {
    await new Promise(r => setTimeout(r, 2200));
    const reply = await fetch(`https://api.openf1.org/v1/${path}`);
    if (reply.ok) { const data = await reply.json(); writeFileSync(file, JSON.stringify(data)); return data; }
  }
  throw new Error(`OpenF1 did not answer: ${path}`);
}
const day = seconds => new Date(seconds * 1000).toISOString().slice(0, -1);

// The same table from distance to place as laps.mjs, so both files share their places.
const turn = { re: 1.0010203676992118, im: 0.004083082830011549, x: 143.4759470340519, y: 281.195482052688 };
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

const laps = [];
for (const was of known) {
  const key = SESSIONS[was.session], number = (await get(`drivers?session_key=${key}`, `${key}-drivers`)).find(d => d.name_acronym === was.driver).driver_number;
  const lap = findLap(await get(`laps?session_key=${key}`, `${key}-laps`), number, was.seconds), window = `session_key=${key}&driver_number=${number}&date>=${day(lap.start - 5)}&date<=${day(lap.start + lap.seconds + 5)}`;
  const car = await get(`car_data?${window}`, `${key}-${number}-car`), feed = readFeed(lap, car, await get(`location?${window}`, `${key}-${number}-place`));
  const built = rebuild(feed, reference), step = reference.length / reference.points.length;
  const at = built.grid.map(d => { const a = (d + reference.lines[0]) / step, i = Math.floor(a), m = places.length, j = ((i % m) + m) % m, turns = Math.floor(i / m); const u = places[j] + turns * n, v = (j + 1 < m ? places[j + 1] : places[0] + n) + turns * n; return u + (a - i) * (v - u); });
  for (let i = 1; i < at.length; i++) at[i] = Math.max(at[i], at[i - 1] + 1e-6);
  const first = Math.ceil(at[0]), put = list => { const out = new Array(n); interp(Array.from({ length: n }, (_, i) => first + i), at, list).forEach((v, i) => { out[(first + i + n) % n] = v; }); return out; };
  const speed = put(built.speed), drift = Math.max(...speed.map((v, i) => Math.abs(v - was.speed[i])));
  if (drift > 0.02) throw new Error(`${was.session} ${was.driver}: speed is ${drift} m/s from results/laps.json`);
  const inside = built.shifted.t.map((t, i) => i).filter(i => built.shifted.t[i] > 0 && built.shifted.t[i] < lap.seconds), presses = inside.filter(i => feed.brake[i] && !feed.brake[i - 1]);
  laps.push({ ...was, throttle: put(built.throttle), brake: put(built.brake), bad: car.filter(c => c.throttle > 100 || ![0, 100].includes(c.brake)).length,
    wait: inside.slice(1).map(i => feed.t[i] - feed.t[i - 1]), gaps: presses.map(i => (feed.t[i] - feed.t[i - 1]) * (feed.speed[i] + feed.speed[i - 1]) / 2) });
}

const round = (v, d = 1) => +v.toFixed(d), mean = list => list.reduce((a, b) => a + b, 0) / list.length, middle = list => [...list].sort((a, b) => a - b)[list.length >> 1], percent = list => round(100 * mean(list.map(Number)));
const wrap = d => d - n * Math.round(d / n);
const starts = on => on.flatMap((v, i) => v && !on[(i + n - 1) % n] ? [i] : []);
const base = buildTrack(circuit), order = base.start;
const turnOf = i => { const d = circuit.turns.map(t => wrap(t.at - i)); let best = 0; d.forEach((v, k) => { if (v > -4 && (d[best] <= -4 || v < d[best])) best = k; }); return circuit.turns[best].name; };
const tests = laps.map(l => {
  const track = { ...base, density: l.air }, run = lapOf(model, track, SETUP, model.usual), mine = pedals(track, model, run, SETUP);
  const full = l.throttle.map(v => v >= FULL), on = l.brake.map(v => v >= 0.5), myFull = Array.from(mine.throttle, v => v >= FULL), myOn = Array.from(mine.brake, v => v >= ON);
  const timed = (list, speed) => { let all = 0, some = 0; list.forEach((v, i) => { const t = track.step[i] / speed[i]; all += t; if (v) some += t; }); return round(100 * some / all); };
  const ours = starts(myOn), points = starts(on).map(i => { const near = ours.reduce((a, b) => Math.abs(wrap(b - i)) < Math.abs(wrap(a - i)) ? b : a); return { turn: turnOf(i), metres: round(((i - order + n) % n) * 5, 0), apart: wrap(near - i) * 5 }; });
  // The same sum on the real lap's own speed, to tell driving differently from adding up the forces differently.
  const asked = pedals(track, model, { ...run, speed: l.speed }, SETUP);
  const grip = Array.from(run.limit, v => v === 1 || v === 2), out = Array.from(run.limit, v => v === 4), pick = (list, which) => Array.from(list).filter((_, i) => which[i]);
  return { session: l.session, driver: l.driver, fullAgree: percent(full.map((v, i) => v === myFull[i])), brakeAgree: percent(on.map((v, i) => v === myOn[i])),
    full: { real: percent(full), model: percent(myFull), realTime: timed(full, l.speed), modelTime: timed(myFull, run.speed) }, brake: { real: percent(on), model: percent(myOn) },
    corner: { real: percent(pick(l.throttle, grip)), model: percent(pick(mine.throttle, grip)), realSpeedNeeds: percent(pick(asked.throttle, grip)) }, exit: { real: percent(pick(l.throttle, out)), model: percent(pick(mine.throttle, out)), realSpeedNeeds: percent(pick(asked.throttle, out)) },
    partBrake: { realOnModelOff: percent(on.map((v, i) => v && !myOn[i])), realOffModelOn: percent(on.map((v, i) => !v && myOn[i])) },
    coast: { real: percent(l.throttle.map((v, i) => v < 0.05 && !on[i])), model: percent(Array.from(mine.throttle, (v, i) => v < 0.05 && !myOn[i])) },
    points, samples: { seconds: round(mean(l.wait), 3), metres: round(mean(l.gaps), 0), bad: l.bad } };
});
const unseen = tests.slice(1), of = f => round(mean(unseen.map(f))), points = unseen.flatMap(t => t.points), same = points.filter(p => Math.abs(p.apart) <= NEAR);
const check = { laps: unseen.length, rules: { full: FULL, modelBrakeOn: ON, sameBrakingPointWithin: NEAR },
  fullAgree: of(t => t.fullAgree), ifAlwaysFull: of(t => t.full.real), brakeAgree: of(t => t.brakeAgree), ifNeverBraking: round(100 - of(t => t.brake.real)),
  full: { real: of(t => t.full.real), model: of(t => t.full.model), realTime: of(t => t.full.realTime), modelTime: of(t => t.full.modelTime) }, brake: { real: of(t => t.brake.real), model: of(t => t.brake.model) },
  brakeDisagree: { realOnModelOff: of(t => t.partBrake.realOnModelOff), realOffModelOn: of(t => t.partBrake.realOffModelOn) }, coast: { real: of(t => t.coast.real), model: of(t => t.coast.model) },
  throttleAtGripLimit: { real: of(t => t.corner.real), model: of(t => t.corner.model), realSpeedNeeds: of(t => t.corner.realSpeedNeeds) }, throttleOutOfCorners: { real: of(t => t.exit.real), model: of(t => t.exit.model), realSpeedNeeds: of(t => t.exit.realSpeedNeeds) },
  brakingPoints: { real: points.length, matched: same.length, metresApart: round(middle(same.map(p => Math.abs(p.apart))), 0), meanApart: round(mean(same.map(p => Math.abs(p.apart))), 0), modelLaterBy: round(mean(same.map(p => p.apart)), 0),
    byTurn: Object.fromEntries(Object.entries(Object.groupBy(points, p => p.turn)).map(([k, list]) => { const near = list.filter(p => Math.abs(p.apart) <= NEAR); return [k, { points: list.length, matched: near.length, modelLaterBy: near.length ? round(mean(near.map(p => p.apart)), 0) : null }]; })) },
  sampling: { secondsApart: round(mean(unseen.map(t => t.samples.seconds)), 2), metresApartWhenBrakingStarts: round(mean(laps.slice(1).flatMap(l => l.gaps)), 0) },
  notes: ['Shares are of the length of the lap unless the name ends in Time. Norris\'s 2025 pole, which the car was fitted to, is in laps but not in these averages.',
    'The real brake is only on or off, sampled about four times a second, so each real braking point is uncertain by about half the distance between samples.',
    'realSpeedNeeds is the throttle the model\'s sums give for the real lap\'s own speed. It is as low as the model\'s, so the gap to the real pedal in corners comes from the sums and not from how the model drives. They leave out the drag of tyres sliding sideways, and treat the pedal as a share of engine force, which a real pedal need not be.'] };
console.log(JSON.stringify(check, null, 1)); console.table(tests.map(({ session, driver, fullAgree, brakeAgree, full, samples }) => ({ session, driver, fullAgree, brakeAgree, real: full.real, model: full.model, bad: samples.bad })));
writeFileSync(new URL('results/pedals.json', import.meta.url), `${JSON.stringify({ check, laps: tests }, null, 1)}\n`);
const pole = laps[0];
writeFileSync(new URL('../../docs/race-engineer/pedals.json', import.meta.url), `${JSON.stringify({ driver: pole.driver, session: pole.session, seconds: pole.seconds, throttle: pole.throttle.map(v => Math.round(100 * v)), brake: pole.brake.map(v => +(v >= 0.5)) })}\n`);
