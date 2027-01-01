// node --test projects/38-race-engineer/traces.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { RANGE, SETUP, SIZE, buildTrack, forces, lapOf, pedals, raceTrim, sectionAt, sweep } from '../../docs/race-engineer/engine.js';

const read = path => JSON.parse(readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8'));
const model = read('docs/race-engineer/model.json'), circuit = read('docs/race-engineer/circuit.json'), track = buildTrack(circuit), n = track.n;
const CASES = [[{}, {}], [{ rear: 16, fuel: 110 }, {}], [{ rear: 4, brakes: 0.7 }, {}], [{ front: 7, height: 0.3, tyre: 'MEDIUM' }, {}], [{ fuel: 50 }, raceTrim(model)]];
const each = act => { for (const [change, extra] of CASES) { const s = { ...SETUP, ...change }, section = sectionAt(model, s), run = lapOf(model, track, s, section, extra); act(s, section, run, pedals(track, model, run, s, extra), extra); } };

test('pedals stay between 0 and 1 and are never both pressed', () => each((s, section, run, { throttle, brake }) => {
  assert.equal(throttle.length, n); assert.equal(brake.length, n);
  for (let i = 0; i < n; i++) { assert.ok(throttle[i] >= 0 && throttle[i] <= 1 && brake[i] >= 0 && brake[i] <= 1, `${i}`); assert.ok(!(throttle[i] && brake[i]), `${i}`); }
}));

test('the throttle is fully open wherever the engine sets the speed of the next place', () => each((s, section, run, { throttle }) => {
  let seen = 0;
  for (let i = 0; i < n; i++) if (run.limit[(i + 1) % n] === 0) { seen++; assert.ok(throttle[i] > 0.999, `${i} ${throttle[i]}`); }
  assert.ok(seen > n / 4);
}));

test('the brake is on wherever braking sets the speed, and close to all of it on a straight', () => each((s, section, run, { throttle, brake }) => {
  let straight = 0;
  for (let i = 0; i < n; i++) if (run.limit[i] === 3) {
    assert.ok(throttle[i] < 0.01); // where drag does all the slowing, the two ends of a step can differ by a trace of throttle
    if (Math.abs(track.bend[(i + 1) % n]) < 2e-4) { straight++; assert.ok(brake[i] > 0.99, `${i} ${brake[i]}`); }
  }
  assert.ok(straight > 0);
}));

test('driving the pedals forward gives the speeds of the lap back', () => each((s, section, run, { throttle, brake }, extra) => {
  const mass = model.car.dry + s.fuel, mu = model.car.grip * (extra.grip ?? 1 + model.tyres[s.tyre]), flap = extra.flap ?? true;
  for (let i = 0; i < n; i++) {
    const now = run.speed[i], next = run.speed[(i + 1) % n], at = brake[i] ? next : now, air = forces(model, track, s, section, at, flap && !!track.flap[i]);
    const load = [SIZE.front * mass * 9.81 + air.front, (1 - SIZE.front) * mass * 9.81 + air.rear];
    let most = 0;
    for (let k = 0; k < 60; k++) most = model.car.braking * mu * Math.min((load[0] + most * SIZE.height / SIZE.wheelbase) / s.brakes, (load[1] - most * SIZE.height / SIZE.wheelbase) / (1 - s.brakes));
    const push = throttle[i] * model.car.power / now - brake[i] * most - air.drag - mass * 9.81 * track.slope[i], got = now * now + 2 * track.step[i] * push / mass;
    // With both pedals up the car may slow by a hair more or less than drag at one end of the step says.
    assert.ok(Math.abs(Math.sqrt(got) - next) < 0.15, `${i}: ${Math.sqrt(got)} ${next}`);
  }
}));

test('forces agree with the sums inside the lap', () => each((s, section, run) => {
  for (const speed of [20, 250 / 3.6, 95]) for (const flap of [false, true]) {
    const f = forces(model, track, s, section, speed, flap), q = 0.5 * track.density * speed * speed;
    for (const [a, b] of [[f.front, q * run.air.nose], [f.rear, q * run.air.tail], [f.drag, q * (flap ? run.air.open : run.air.drag)], [f.total, f.front + f.rear], [f.balance, f.front / f.total], [f.efficiency, f.total / f.drag]]) assert.ok(Math.abs(a / b - 1) < 1e-12);
  }
}));

test('a sweep passes through the lap of the setting it has now, and has gaps where the front wing has no answer', () => {
  each((s, section, run, _, extra) => { for (const key of [...Object.keys(RANGE), 'fuel']) assert.equal(sweep(model, track, s, key, extra).find(p => p.value === s[key]).lap, run.lap, key); });
  const low = sweep(model, track, { ...SETUP, height: 0.12 }, 'front');
  assert.equal(low.at(-1).lap, null); assert.ok(low[0].lap > 60);
});

test('the real pedals on the page cover the lap', () => {
  const real = read('docs/race-engineer/pedals.json');
  assert.equal(real.throttle.length, n); assert.equal(real.brake.length, n); assert.equal(real.seconds, model.pole.seconds);
  assert.ok(real.throttle.every(v => v >= 0 && v <= 100) && real.brake.every(v => v === 0 || v === 1));
});
