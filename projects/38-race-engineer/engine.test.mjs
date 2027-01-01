// node --test projects/38-race-engineer/engine.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { RANGE, SETUP, aero, buildTrack, drive, frontWing, lapOf, placeAt, quickestPlan, quickestSetup, raceCar, runRace, sectionAt, timeAt } from '../../docs/race-engineer/engine.js';

const read = path => JSON.parse(readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8'));
const model = read('docs/race-engineer/model.json'), circuit = read('docs/race-engineer/circuit.json'), checks = read('projects/38-race-engineer/results/checks.json');
const track = buildTrack(circuit), lap = (change = {}, extra) => { const s = { ...SETUP, ...change }; return lapOf(model, track, s, sectionAt(model, s), extra); }, base = lap();

test('the page drives the lap the fit was checked with', () => {
  assert.ok(Math.abs(base.lap - checks.check.fitted.time) < 0.01);
  for (const [k, list] of Object.entries(checks.sweeps)) for (const [v, change] of list) assert.ok(Math.abs(lap({ [k]: v }).lap - base.lap - change) < 0.005, `${k} ${v}`);
});

test('on a plain circle the speed is the one worked out by hand', () => {
  const n = 400, step = 2, radius = n * step / (2 * Math.PI), car = { ...model.car, power: 1e9, traction: 1 }, air = { nose: 0, tail: 0, drag: 0, open: 0 };
  const ring = { n, step: new Float64Array(n).fill(step), bend: new Float64Array(n).fill(1 / radius), slope: new Float64Array(n), flap: new Uint8Array(n), density: 1.1, start: 0 };
  assert.ok(Math.abs(drive(ring, car, air, { mass: 800, brakes: 0.56 }).speed[0] - Math.sqrt(car.grip * 9.81 * radius)) < 1e-6);
});

test('the car never uses more sideways grip than either axle has', () => {
  const s = { ...SETUP, rear: 16 }, run = lap({ rear: 16 }), mass = model.car.dry + s.fuel, q = track.density / 2;
  run.speed.forEach((v, i) => { for (const [share, press] of [[0.4525, run.air.nose], [0.5475, run.air.tail]]) assert.ok(share * mass * v * v * Math.abs(track.bend[i]) <= model.car.grip * (share * mass * 9.81 + q * press * v * v) * 1.0001); });
});

test('weight, worn tyres and a closed flap all cost time, and hills cancel out in height', () => {
  assert.ok(lap({ fuel: 100 }).lap > base.lap + 1);
  assert.ok(lap({ tyre: 'MEDIUM' }).lap > base.lap);
  assert.ok(lap({}, { grip: 0.95 }).lap > base.lap && lap({}, { flap: false }).lap > base.lap);
  assert.ok(Math.abs(track.slope.reduce((s, v, i) => s + v * track.step[i], 0)) < 1e-6);
});

test('wings move downforce the right way', () => {
  const at = change => lap(change).air;
  assert.ok(at({ front: 6 }).share > base.air.share && at({ rear: 14 }).share < base.air.share);
  assert.ok(at({ rear: 14 }).total > base.air.total && at({ rear: 14 }).drag > base.air.drag);
  assert.ok(Math.abs(aero(model.car, SETUP, model.usual, model.usual).total - model.car.downforce) < 1e-9);
});

test('the stored front wing answers are the solved ones, and too low and steep has none', () => {
  const wings = read('docs/aero-setup/wing.json');
  wings.half = new Float64Array(Uint8Array.from(readFileSync(new URL('../../docs/aero-setup/wing-sure.bin', import.meta.url))).buffer);
  for (const [front, height] of [[4, 0.25], [2.5, 0.19], [5.5, 0.33]]) { const near = sectionAt(model, { front, height }), real = frontWing(wings, { front, height }); assert.ok(Math.abs(near.downforce / real.downforce - 1) < 0.01, `${front} ${height}`); }
  assert.equal(sectionAt(model, { front: 7, height: 0.12 }), null);
});

test('time and place are each other\'s opposite', () => { for (const t of [0, 1.234, 35, 69, 75]) assert.ok(Math.abs(timeAt(base, placeAt(base, t)) - t) < 1e-6); });

test('the search finds nothing quicker beside its answer', () => {
  for (const race of [false, true]) {
    const found = quickestSetup(model, track, SETUP, race), time = s => { const a = sectionAt(model, s); return a ? lapOf(model, track, race ? { ...s, fuel: 50 } : s, a, race ? { flap: false, grip: model.race.grip } : {}).lap : Infinity; };
    for (const [k, [low, high, step]] of Object.entries(RANGE)) for (const way of [-1, 1]) { const v = Math.min(high, Math.max(low, found.setup[k] + way * step)); assert.ok(time({ ...found.setup, [k]: v }) >= found.lap - 2e-4, k); }
  }
});

test('the race adds up, and its quick table agrees with driving the lap', () => {
  const time = raceCar(model, track, SETUP, model.usual), plan = quickestPlan(model.day, 2), { laps, total } = runRace(model, time, plan);
  assert.equal(laps.length, 71); assert.equal(laps.filter(l => l.pits).length, 2);
  assert.ok(Math.abs(laps.reduce((s, l) => s + l.seconds, 0) + 2 * model.race.pitLoss - total) < 1e-6);
  for (const i of [0, 30, 70]) assert.ok(Math.abs(lap({ fuel: laps[i].fuel }, { flap: false, grip: laps[i].grip }).lap - laps[i].seconds) < 0.05);
});
test('the car never jolts: its speed along the track is steady from one picture to the next', () => {
  const places = Array.from({ length: 60 * 69 }, (_, i) => placeAt(base, i / 60)), pace = places.slice(1).map((p, i) => p - places[i]);
  pace.slice(1).forEach((v, i) => assert.ok(v > 0 && Math.abs(v / pace[i] - 1) < 0.06, `${i / 60} s: ${v} after ${pace[i]}`));
});
