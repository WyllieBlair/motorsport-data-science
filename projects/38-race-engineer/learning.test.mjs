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
      assert.ok(Math.abs(now.left - was.left) < 0.01 + 0.5 * 0.02 * Math.max(now.speed, was.speed) && Math.abs(now.turn - was.turn) < 0.13, `a jump at ${s} s`);
      gone += (now.place - was.place) * step; was = now;
    }
    const drove = Array.from({ length: 200 }, (_, k) => t.at((k + 0.5) / 200 * t.seconds).speed).reduce((a, b) => a + b) / 200 * t.seconds;
    assert.ok(Math.abs(gone / drove - 1) < 0.03, `${gone} m along the track, ${drove} m at its speed`);
  }
});
test('after a mistake the car slides on from where it was, brakes to rest or meets a barrier, and never jumps', () => {
  for (const t of tries.filter(t => !t.whole && t.settled > t.seconds)) {
    const end = t.at(t.seconds), i = Math.floor(end.place) % n, j = (i + 1) % n, [a, b] = [road.middle[i], road.middle[j]], part = end.place % 1, long = Math.hypot(b[0] - a[0], b[1] - a[1]);
    let was = t.slide(t.seconds + 1e-6);
    assert.ok(Math.hypot(a[0] + part * (b[0] - a[0]) - end.left * (b[1] - a[1]) / long - was.x, a[1] + part * (b[1] - a[1]) + end.left * (b[0] - a[0]) / long - was.y) < 0.6);
    for (let s = t.seconds + 0.02; s < t.settled; s += 0.02) { const now = t.slide(s); assert.ok(Math.hypot(now.x - was.x, now.y - was.y) < 0.02 * (was.speed + 3) && now.speed < was.speed + 1); was = now; }
    assert.ok(t.wall || was.speed < 3, `${was.speed}`);
  }
});
test('the front wheels never lock on the throttle', () => {
  for (const t of tries) for (let s = 0; s < t.seconds; s += 0.1) { const now = t.at(s); assert.ok(now.front > -1.01 && now.rear > -1.01 && now.rear < 1.01); if (now.speed > 15 && now.pedal > 0.05) assert.ok(now.front > -0.3, `front wheels at ${now.front} on the throttle`); }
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
test('the finished driver holds the wheel still on the straights', () => { // it once sawed at it ten times a second
  const t = tries.at(-1);
  let moved = 0, seconds = 0;
  for (let s = 0.1; s < t.seconds; s += 0.1) {
    const now = t.at(s), place = now.place % n;
    if (place > 805 || place < 40) { moved += Math.abs(now.steer - t.at(s - 0.1).steer) * 180 / Math.PI; seconds += 0.1; }
  }
  assert.ok(seconds > 4 && moved / seconds < 4, `${moved / seconds} degrees of steering a second`);
});
