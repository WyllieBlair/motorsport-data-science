import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import * as engine from '../../../docs/stops/engine.js';

const model = JSON.parse(readFileSync(new URL('../../../docs/stops/model.json', import.meta.url)));
const circuit = {
  laps: 50, base: 90, fuel: -0.05, offset: { MEDIUM: -0.3, HARD: 0 }, wear: { MEDIUM: 0.08, HARD: 0.05 },
  maxStint: { MEDIUM: 40, HARD: 50 }, pitLoss: 22, pitSd: 1, lapSd: 0.3, passAdvantage: 1.5, passSpread: 0.5,
};
const start = { lap: 0, tyre: null, age: 0, free: false };
const alone = plan => [{ gap: 0, pace: 0, age: 0, plan }];

test('clear air loss matches the sum of every lap', () => {
  const plan = { tyres: ['MEDIUM', 'HARD'], stops: [20] };
  let sum = circuit.pitLoss;
  for (let age = 1; age <= 20; age++) sum += -0.3 + 0.08 * age;
  for (let age = 1; age <= 30; age++) sum += 0.05 * age;
  assert.ok(Math.abs(engine.clearAirLoss(circuit, start, plan) - sum) < 1e-9);
});

test('a plan reports the loss it is ranked on and uses two compounds', () => {
  for (const c of Object.values(model.circuits)) for (const stops of [1, 2]) {
    const plan = engine.bestPlan(c, start, stops);
    assert.equal(plan.stops.length, stops);
    assert.ok(new Set(plan.tyres).size > 1);
    assert.ok(Math.abs(engine.clearAirLoss(c, start, plan) - plan.loss) < 1e-6);
  }
});

test('with one compound already used, staying out is allowed once the rule is met', () => {
  const state = { lap: 30, tyre: 'HARD', age: 5 };
  assert.equal(engine.bestPlan(circuit, { ...state, free: false }, 0), null);
  assert.deepEqual(engine.bestPlan(circuit, { ...state, free: true }, 0).stops, []);
});

test('no plan when there is no room left', () => {
  assert.equal(engine.bestPlan(circuit, { lap: 46, tyre: 'HARD', age: 20, free: true }, 2), null);
});

test('more wear favours the extra stop, and the tipping point is where they tie', () => {
  assert.ok(engine.saving(circuit, start, 1, 0.02) < 0);
  assert.ok(engine.saving(circuit, start, 1, 0.2) > 0);
  const wear = engine.tippingPoint(circuit, start);
  assert.ok(Math.abs(engine.saving(circuit, start, 1, wear)) < 0.5);
});

test('the lap trace ends at the difference between the plans', () => {
  const one = engine.bestPlan(circuit, start, 1), two = engine.bestPlan(circuit, start, 2);
  const trace = engine.raceTrace(circuit, start, one, two);
  assert.equal(trace.length, 50);
  assert.ok(Math.abs(trace.at(-1).ahead - (one.loss - two.loss)) < 1e-6);
});

test('a safety car makes stopping now cheaper', () => {
  const state = { lap: 20, tyre: 'MEDIUM', age: 20, free: false };
  const usual = engine.bestPlan(circuit, state, 1), cheap = engine.bestPlan(circuit, { ...state, safetyCar: true }, 1);
  assert.ok(cheap.stops[0] <= 24 && cheap.loss < usual.loss);
});

test('the simulated time agrees with the sum when nothing goes wrong', () => {
  const plan = engine.bestPlan(circuit, start, 1), calm = { ...circuit, lapSd: 0, pitSd: 0 };
  const { times } = engine.simulate(calm, 0, alone(plan), { runs: 2 });
  const expected = 50 * 90 - 0.05 * 50 * 51 / 2 + plan.loss;
  assert.ok(Math.abs(times[0] - expected) < 1e-6);
});

test('the same seed repeats the same races', () => {
  const plan = engine.bestPlan(circuit, start, 1), options = { runs: 20, seed: 4, wearSd: 0.02, safetyCar: 0.01 };
  assert.deepEqual(engine.simulate(circuit, 0, alone(plan), options), engine.simulate(circuit, 0, alone(plan), options));
});

test('a slower car just ahead holds you up, and clears you more often where passing is easy', () => {
  const plan = engine.bestPlan(circuit, start, 1);
  const cars = [{ gap: 0, pace: 0, age: 0, plan }, { gap: -1, pace: 0.5, age: 0, plan }];
  const hard = engine.simulate(circuit, 0, cars, { runs: 300 });
  const easy = engine.simulate({ ...circuit, passAdvantage: 0 }, 0, cars, { runs: 300 });
  const free = engine.simulate(circuit, 0, alone(plan), { runs: 300 });
  assert.ok(engine.quantile(hard.times, .5) > engine.quantile(free.times, .5));
  assert.ok(easy.beaten[1] > hard.beaten[1]);
});
