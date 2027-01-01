// Checks the attempts of the driver that taught itself. Run: node --test projects/38-race-engineer/*.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { SETUP, buildTrack, lapOf } from '../../docs/race-engineer/engine.js';
import { attempt, runs } from '../../docs/race-engineer/learning.js';
import { surveyed } from '../../docs/race-engineer/world.js';

const read = name => JSON.parse(readFileSync(new URL(`../../docs/race-engineer/${name}.json`, import.meta.url), 'utf8'));
const circuit = read('circuit'), road = surveyed(circuit, read('survey')), model = read('model'), data = read('learner'), n = circuit.middle.length;
const tries = data.stages.map(s => attempt(s, data.every, n, circuit.start));

test('it goes from spinning to a lap close to the computed one, and never beats it', () => {
  const { lap } = lapOf(model, buildTrack(circuit), SETUP, model.usual);
  assert.equal(data.stages.length, 6);
  assert.ok(!tries[0].whole && !tries[1].whole && !tries[2].whole && tries[3].whole && tries[4].whole && tries[5].whole);
  assert.ok(tries[3].seconds > tries[4].seconds && tries[4].seconds > tries[5].seconds);
  assert.ok(tries[5].seconds > lap && tries[5].seconds < lap + 3);
});
test('every attempt stays on the road until it ends, and its speed agrees with how far it goes', () => {
  for (const t of tries) {
    let gone = 0, was = t.at(0);
    for (let s = 0.02; s < t.seconds; s += 0.02) {
      const now = t.at(s), i = Math.floor(now.place) % n, j = (i + 1) % n, step = Math.hypot(road.middle[j][0] - road.middle[i][0], road.middle[j][1] - road.middle[i][1]);
      assert.ok(now.left > road.low[i] - 3.5 && now.left < road.high[i] + 3.5, `${s} s: ${now.left}`); // part of the car may be over a white line
      assert.ok(Math.abs(now.left - was.left) < 0.01 + 0.5 * 0.02 * Math.max(now.speed, was.speed) && Math.abs(now.turn - was.turn) < 0.06, `a jump at ${s} s`);
      gone += (now.place - was.place) * step; was = now;
    }
    const drove = Array.from({ length: 200 }, (_, k) => t.at((k + 0.5) / 200 * t.seconds).speed).reduce((a, b) => a + b) / 200 * t.seconds;
    assert.ok(Math.abs(gone / drove - 1) < 0.03, `${gone} m along the track, ${drove} m at its speed`);
  }
});
test('a flying lap is one whole lap from the start line', () => {
  for (const t of tries.filter(t => t.whole)) {
    const a = t.at(0).place, b = t.at(t.seconds).place;
    assert.ok(Math.abs(a - circuit.start) < 0.05 && Math.abs(b - a - n) < 0.05, `${a} to ${b}`);
    assert.ok(t.lap.speed.every(v => v > 15 && v < 100) && Math.abs(t.reach(a + n / 2) / t.seconds - 0.5) < 0.1);
  }
});
test('a driver that went off leaves a break in its line', () => {
  assert.deepEqual(runs([0, 1, 2, 3, 4], [null, 80, null, 79, 78]), [[[1, 80]], [[3, 79], [4, 78]]]);
});
