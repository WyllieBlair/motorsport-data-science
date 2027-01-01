// Fits the car to a real pole lap of Interlagos, tests it on laps it never saw, and writes what the page needs.
// Run: node projects/38-race-engineer/fit.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import { SETUP, aero, buildTrack, drive, frontWing, lapOf, quickestPlan, quickestSetup, raceCar, runRace, sectionAt, SIZE } from '../../docs/race-engineer/engine.js';

const read = path => JSON.parse(readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8'));
const circuit = read('docs/race-engineer/circuit.json'), laps = read('projects/38-race-engineer/results/laps.json'), wings = read('docs/aero-setup/wing.json');
wings.half = new Float64Array(Uint8Array.from(readFileSync(new URL("../../docs/aero-setup/wing-sure.bin", import.meta.url))).buffer);
const usual = (({ downforce, drag }) => ({ downforce, drag }))(frontWing(wings, SETUP));
// The car from "What makes a lap fast", fitted to 12 circuits, is where the search starts and what it is held loosely to.
const SHARED = { grip: 2.0453, downforce: 5.3154, drag: 1.5458, power: 581790, traction: 0.6, braking: 0.95, openDrag: 0.7582 };
const names = Object.keys(SHARED), DRY = 798, LOOSE = 0.1, FUEL = 10;

const simulate = (track, car, air) => { const t = { ...track, density: air }; return drive(t, car, aero(car, SETUP, usual, usual), { mass: DRY + FUEL, brakes: SETUP.brakes }); };
const slowness = (run, real) => real.map((v, i) => 1000 * (1 / run.speed[i] - 1 / v));
const soft = e => Math.sign(e) * Math.sqrt(2 * (Math.sqrt(1 + e * e) - 1)); // large misses count less, as lines differ in places

function fit(track, { speed: real, air, seconds }) {
  const car = x => Object.fromEntries(names.map((k, i) => [k, SHARED[k] * Math.exp(x[i])]));
  const errors = x => { const run = simulate(track, car(x), air); return [...slowness(run, real).filter((_, i) => i % 3 === 0).map(soft), 20 * (run.lap - seconds), ...x.map((v, i) => 3 * v / (i === 4 ? 0.5 : LOOSE))]; };
  let x = names.map(() => 0), e = errors(x), cost = e.reduce((s, v) => s + v * v, 0), damp = 1;
  for (let turn = 0; turn < 60; turn++) {
    const J = names.map((_, k) => { const y = [...x]; y[k] += 2e-3; return errors(y).map((v, i) => (v - e[i]) / 2e-3); });
    const A = J.map((a, i) => J.map((b, j) => a.reduce((s, v, m) => s + v * b[m], 0) * (i === j ? 1 + damp : 1))), b = J.map(a => -a.reduce((s, v, m) => s + v * e[m], 0));
    for (let i = 0; i < A.length; i++) for (let j = i + 1; j < A.length; j++) { const f = A[j][i] / A[i][i]; for (let k = i; k < A.length; k++) A[j][k] -= f * A[i][k]; b[j] -= f * b[i]; }
    const d = new Array(A.length); for (let i = A.length - 1; i >= 0; i--) d[i] = (b[i] - d.slice(i + 1).reduce((s, v, k) => s + v * A[i][i + 1 + k], 0)) / A[i][i];
    const y = x.map((v, i) => v + d[i]), g = errors(y), now = g.reduce((s, v) => s + v * v, 0);
    if (now < cost) { const done = cost - now < 1e-6 * cost; [x, e, cost, damp] = [y, g, now, damp / 3]; if (done) break; } else damp *= 4;
  }
  return car(x);
}
const score = (track, car, lap, grip = 1) => { const run = simulate(track, { ...car, grip: car.grip * grip }, lap.air), miss = lap.speed.map((v, i) => Math.abs(run.speed[i] - v) * 3.6); return { time: +run.lap.toFixed(3), error: +(100 * (run.lap / lap.seconds - 1)).toFixed(2), speed: +(miss.reduce((a, b) => a + b) / miss.length).toFixed(1) }; };

const hilly = buildTrack(circuit), flat = buildTrack(circuit, { hills: false }), pole = laps[0];
const car = fit(hilly, pole), level = fit(flat, pole);

const round = (v, d) => +v.toFixed(d), mean = list => list.reduce((a, b) => a + b, 0) / list.length;
const tests = laps.map(l => ({ session: l.session, driver: l.driver, tyre: l.tyre, seconds: l.seconds, ...score(hilly, car, l), flat: score(flat, level, l).speed }));
const unseen = tests.slice(1), check = { fitted: tests[0], laps: unseen.length, time: round(mean(unseen.map(t => Math.abs(t.error))), 2), speed: round(mean(unseen.map(t => t.speed)), 1), flat: round(mean(unseen.map(t => t.flat)), 1) };
console.table(tests); console.log('unseen', check);

// The race. Tyres and fuel were measured in real races here as seconds a lap, so turn those seconds into the grip that explains them.
const day = read('docs/stops/model.json').circuits.Interlagos, TANK = 100; // kg at the start, assumed: the rules allowed up to 110
const model = { car: { ...car, dry: DRY }, usual, tyres: { SOFT: 0, MEDIUM: 0 }, race: { laps: day.laps, fuel: TANK, grip: 1, pitLoss: day.pitLoss, offset: { SOFT: 0, MEDIUM: 0 }, wear: { SOFT: 0, MEDIUM: 0 } } };
const half = { ...SETUP, fuel: TANK / 2, tyre: 'SOFT' }, raceLap = (grip, fuel = TANK / 2) => lapOf(model, hilly, { ...half, fuel }, usual, { flap: false, grip }).lap;
const target = day.base + day.fuel * (day.laps + 1) / 2;
let lo = 0.6, hi = 1.1; for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; if (raceLap(m) > target) lo = m; else hi = m; }
model.race.grip = lo;
const worth = (raceLap(lo) - raceLap(lo * 1.02)) / 0.02; // seconds for all of the grip, near race pace
for (const t of ['SOFT', 'MEDIUM']) { model.race.offset[t] = -day.offset[t] / worth; model.race.wear[t] = day.wear[t] / worth; }
const quick = (simulate(hilly, car, circuit.density).lap - simulate(hilly, { ...car, grip: car.grip * 1.02 }, circuit.density).lap) / 0.02;
model.tyres.MEDIUM = day.offset.SOFT / quick;
const time = raceCar(model, hilly, SETUP, usual), burn = (raceLap(lo, TANK) - raceLap(lo, 0)) / day.laps;


// The front wing at every setting of its two sliders, so the page can search set-ups without solving the air each time.
const FRONTS = Array.from({ length: 13 }, (_, i) => 1 + i / 2), HEIGHTS = [0.12, 0.15, 0.18, 0.21, 0.25, 0.3, 0.35, 0.4, 0.45];
model.sections = { fronts: FRONTS, heights: HEIGHTS, answers: HEIGHTS.map(height => FRONTS.map(front => { const s = frontWing(wings, { front, height }); return s.settles ? [round(s.downforce, 4), round(s.drag, 5)] : null; })) };

// Each setting on its own, and how much the two assumed sizes matter to what the page advises.
const at = change => { const s = { ...SETUP, ...change }; return lapOf(model, hilly, s, sectionAt(model, s)); }, base = at({});
const sweeps = Object.fromEntries(Object.entries({ front: [2, 3, 4, 5, 6], height: [0.15, 0.2, 0.25, 0.3, 0.4], rear: [4, 7, 10, 13, 16], brakes: [0.5, 0.56, 0.6, 0.64, 0.68], fuel: [10, 50, 100] }).map(([k, list]) => [k, list.map(v => [v, round(at({ [k]: v }).lap - base.lap, 3)])]));
const settle = race => { const b = quickestSetup(model, hilly, SETUP, race); return { ...b.setup, saved: round(b.saved, 2) }; };
const assumed = {};
for (const [name, list] of [['frontShare', [0.2, 0.25, 0.3]], ['height', [0.25, 0.3, 0.35]]]) { const was = SIZE[name]; assumed[name] = list.map(v => { SIZE[name] = v; return { value: v, best: settle(false) }; }); SIZE[name] = was; }
const race = { model: round(burn, 4), measured: -day.fuel };
const checks = { check, fuel: race, sweeps, best: settle(false), bestInRace: settle(true), assumed, plans: [1, 2, 3].map(stops => { const plan = quickestPlan(day, stops); return { ...plan, total: round(runRace(model, time, plan).total, 1) }; }) };
console.log(JSON.stringify(checks, null, 1));
const tidy = v => typeof v === 'number' ? +v.toPrecision(6) : Array.isArray(v) ? v.map(tidy) : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, tidy(x)])) : v;
const write = (path, data) => writeFileSync(new URL(`../../${path}`, import.meta.url), `${JSON.stringify(data)}\n`);
write('docs/race-engineer/model.json', { ...tidy(model), day, pole: { driver: pole.driver, seconds: pole.seconds, speed: pole.speed.map(v => round(v * 3.6, 0)) } });
writeFileSync(new URL('results/checks.json', import.meta.url), `${JSON.stringify({ car: tidy(model.car), ...checks, laps: tests }, null, 1)}\n`);
