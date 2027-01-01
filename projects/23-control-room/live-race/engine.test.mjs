// Checks on made-up races where every answer is known. Run with: node --test

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buildRace, snapshot } from '../../../docs/pit-wall/engine.js';
import { advise, bestPlan, fitTyres, hindsight, isDry, legal, outlook, simulate, standIn } from '../../../docs/control-room/engine.js';
import { rps } from './races.mjs';

const START = Date.UTC(2025, 0, 1), at = s => new Date(START + s * 1000).toISOString();
const model = {
  pit_loss: {}, pit_loss_any: 20, sc_rate: 0, retire_rate: 0, pass: { any: 1.2 },
  caution: { SC: { share: 0.5 }, VSC: { share: 0.6 } },
  prior: { fuel: [-0.05, 0.01], SOFT: [-0.3, 0.2], MEDIUM: [-0.1, 0.2], held: [0, 0.01], wear: { SOFT: 0.05, MEDIUM: 0.05, HARD: 0.05 },
    circuit_wear: {}, wear_sd: 0.05, place: 0, pace_sd: 1, lap_sd: 0.2, noise: 0.5 },
  max_stint: { any: { SOFT: 0.7, MEDIUM: 0.9, HARD: 0.9 } }, rivals: { stop_bias: 0, doubt: 2, lap_sd: 2, pace_drift: 0.1 },
};

// Ten cars 5 s apart in a 40-lap race. Every stop costs 20 s and a tyre loses `wear` seconds a lap.
function race({ wear = 0.1, stops = {}, laps = 40, messages = [] } = {}) {
  const raw = { laps: [], stints: [], drivers: [], pits: [], messages };
  for (let i = 0; i < 10; i++) {
    const name = 'ABCDEFGHIJ'[i].repeat(3), stop = stops[name] ?? 15 + i;
    let clock = 5 * i;
    raw.drivers.push({ driver_number: i, name_acronym: name, full_name: name, team_name: 'T' });
    for (let n = 1; n <= laps; n++) {
      const age = n > stop ? n - stop : n;
      const time = 90 - 0.05 * n + wear * age + 0.1 * i + (n === stop ? 3 : 0) + (n === stop + 1 ? 17 : 0);
      raw.laps.push({ driver_number: i, lap_number: n, date_start: at(clock), lap_duration: time });
      clock += time;
    }
    raw.stints.push({ driver_number: i, lap_start: 1, lap_end: stop, compound: 'MEDIUM', tyre_age_at_start: 0 },
      { driver_number: i, lap_start: stop + 1, lap_end: laps, compound: 'HARD', tyre_age_at_start: 0 });
    raw.pits.push({ driver_number: i, lap_number: stop });
  }
  return buildRace(raw);
}

test('the tyre model moves from its starting belief to the real wear', () => {
  const r = race({ wear: 0.12 }), early = fitTyres(r, 4, 'Here', model), late = fitTyres(r, 40, 'Here', model);
  assert.ok(Math.abs(late.wear.MEDIUM - 0.12) < 0.01, `${late.wear.MEDIUM}`);
  assert.ok(Math.abs(late.wear.HARD - 0.12) < 0.01);
  assert.ok(Math.abs(late.wear.MEDIUM - 0.12) < Math.abs(early.wear.MEDIUM - 0.12));
  assert.ok(late.spread.HARD < early.spread.HARD);
});

test('advice uses nothing that happens later', () => {
  const now = advise(race(), 12, 'CCC', 'Here', model, { runs: 40 });
  // The same first 12 laps, then a different race.
  const other = advise(race({ stops: Object.fromEntries('ABCDEFGHIJ'.split('').map((c, i) => [c.repeat(3), 30 - i])) }), 12, 'CCC', 'Here', model, { runs: 40 });
  assert.deepEqual(now.plans, other.plans);
});

test('every plan uses two types of tyre', () => {
  for (const lap of [5, 12, 30]) {
    const r = race(), a = advise(r, lap, 'AAA', 'Here', model, { runs: 20 });
    const used = new Set(r.cars[0].tyre.slice(1, lap + 1));
    assert.ok(a.plans.length);
    for (const p of a.plans) assert.ok(new Set([...used, ...p.tyres]).size > 1);
  }
});

test('heavier wear asks for more stops', () => {
  const state = { lap: 1, laps: 60, tyre: 'MEDIUM', age: 1, free: false }, limits = { SOFT: 60, MEDIUM: 60, HARD: 60 };
  const quickest = wear => [1, 2].map(k => bestPlan({ offset: { SOFT: 0, MEDIUM: 0, HARD: 0 }, wear: { SOFT: wear, MEDIUM: wear, HARD: wear } }, state, k, 20, limits))
    .sort((a, b) => a.loss - b.loss)[0].stops.length;
  assert.equal(quickest(0.02), 1);
  assert.equal(quickest(0.2), 2);
});

test('the leader of a spread-out field is expected to win', () => {
  const r = race(), field = simulate(outlook(r, 30, null, 'Here', model), null, model, { runs: 50 });
  assert.equal(field.length, 10);
  assert.ok(field.find(f => f.name === 'AAA').mean < 1.5);
  assert.ok(field.find(f => f.name === 'JJJ').mean > 9);
});

test('the same calls as the team give the real race', () => {
  const r = race(), know = hindsight(r, 'Here', model), made = standIn(r, 'CCC', [{ lap: 17, tyre: 'HARD' }], know, model);
  assert.equal(made.split, null);
  assert.equal(made.car, r.cars[2]);
});

test('a stand-in given the real stops lands close to the real race', () => {
  const r = race(), know = hindsight(r, 'Here', model), made = standIn(r, 'CCC', [{ lap: 17, tyre: 'HARD' }], know, model, r.total, 16);
  assert.ok(Math.abs(made.car.end[40] - r.cars[2].end[40]) < 2.5, `${made.car.end[40] - r.cars[2].end[40]}`);
});

test('a second stop that is not needed costs time and places', () => {
  const r = race({ wear: 0.03 }), know = hindsight(r, 'Here', model);
  const made = standIn(r, 'CCC', [{ lap: 17, tyre: 'HARD' }, { lap: 30, tyre: 'MEDIUM' }], know, model);
  assert.equal(made.split, 30);
  assert.ok(made.car.end[40] - r.cars[2].end[40] > 15);
  assert.ok(snapshot(made.race, 40).rows.find(x => x.name === 'CCC').position > 3);
});

test('never changing tyres breaks the rules, and rain is spotted', () => {
  const r = race(), made = standIn(r, 'CCC', [], hindsight(r, 'Here', model), model);
  assert.equal(legal(made.car), false);
  assert.equal(legal(r.cars[2]), true);
  assert.equal(isDry(r), true);
  r.cars[0].tyre[20] = 'INTERMEDIATE';
  assert.equal(isDry(r), false);
  assert.equal(isDry(r, 19), true);
});

// The share of simulated races in which each car stops within three laps.
const soon = (r, lap, extra) => Object.fromEntries(simulate(outlook(r, lap, null, 'Here', model, extra), null, model, { runs: 1000, ...extra }).map(f => [f.name, f.soon]));

test('a car stops soon as often as the pit stop model says', () => {
  const r = race(), found = soon(r, 10, { chances: { AAA: 0, BBB: 0.3, CCC: 1 } }), plain = soon(r, 10);
  assert.equal(found.AAA, 0);
  assert.ok(Math.abs(found.BBB - 0.3) < 0.05, `${found.BBB}`);
  assert.ok(found.CCC > 0.999);
  assert.equal(found.DDD, plain.DDD); // a car without a chance keeps its usual plans
});

test('a rival that always answers stops on the next lap, and only if it is close', () => {
  const close = race();
  for (const [i, car] of close.cars.entries()) car.end = car.end.map(t => t - (i === 1 ? 3 : 0)); // BBB is 2 s behind AAA, CCC 8 s behind BBB
  const o = outlook(close, 12, 'BBB', 'Here', model), plans = [{ box: true, stops: [13], tyres: ['HARD'] }];
  const at = answer => simulate(o, plans, model, { runs: 400, answer })[0].mean;
  assert.ok(at({ ahead: 1, behind: 0 }) > at({ ahead: 0, behind: 0 })); // the undercut is worth less
  assert.equal(at({ ahead: 0, behind: 0 }), at(null));
  const apart = outlook(race(), 12, 'BBB', 'Here', model), far = answer => simulate(apart, plans, model, { runs: 400, answer })[0].mean;
  assert.ok(Math.abs(far({ ahead: 1, behind: 1 }) - far(null)) < 0.2);
});

test('the rank probability score is the places out for a certain guess, and less for an honest spread', () => {
  assert.equal(rps([3, 3], 3, 20), 0);
  assert.equal(rps([5, 5], 3, 20), 2);
  assert.equal(rps([20], 1, 20), 19);
  assert.equal(rps([3, 5], 3, 20), 0.5); // half the chance is two places out, so two places each miss by a half
});
