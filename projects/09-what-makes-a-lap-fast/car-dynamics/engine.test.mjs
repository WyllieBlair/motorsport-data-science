import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import test from 'node:test';
import { buildLap, highlights, placeAt, shares, stateAt, stretches, timeAt } from '../../../docs/car-dynamics/engine.js';

const folder = new URL('../../../docs/car-dynamics/circuits/', import.meta.url);
const read = name => JSON.parse(readFileSync(new URL(name, folder)));
const files = readdirSync(folder).filter(f => f !== 'index.json');

test('every circuit in the list has a complete lap', () => {
  assert.deepEqual(read('index.json').map(c => `${c.file}.json`).sort(), files.sort());
  for (const file of files) {
    const lap = buildLap(read(file));
    for (const name of ['speed', 'throttle', 'brake', 'side', 'ahead', 'drag', 'downforce', 'limit']) assert.equal(lap[name].length, lap.n, `${file} ${name}`);
    assert.ok(Math.abs(lap.time[lap.n] - lap.seconds) < 0.002, file);
    assert.ok(Math.abs(Object.values(shares(lap)).reduce((a, b) => a + b) - 1) < 1e-9);
    assert.ok(lap.limit[0] === 0 && lap.speed[0] > 200, `${file} should start flat out on the pit straight`);
    assert.ok(lap.ahead.every(v => v > -7 && v < 3) && lap.side.every(v => Math.abs(v) < 8), file);
  }
});

test('time and place undo each other', () => {
  const lap = buildLap(read('monza.json'));
  for (const place of [0, 12.5, 400.25, lap.n - 1]) assert.ok(Math.abs(placeAt(lap, timeAt(lap, place)) - place) < 1e-6);
});

test('forces add up at a place', () => {
  const flat = { line: [[0, 0], [5, 0]], time: [0, 1, 2], grip: 2, speed: [200, 200], throttle: [100, 0], brake: [0, 1],
    side: [1, 1], ahead: [0.5, -3], drag: [0.4, 0.4], downforce: [1.5, 1.5], limit: [0, 1] };
  const lap = buildLap(flat), out = stateAt(lap, 0), into = stateAt(lap, 1);
  assert.equal(out.load, 2.5);
  assert.equal(out.most, 5);
  assert.ok(Math.abs(out.push - 0.9) < 1e-9 && Math.abs(into.push + 2.6) < 1e-9);
  assert.deepEqual([out.limit, into.limit], ['Power', 'Brakes']);
  assert.deepEqual(stretches(lap), [['Power', 0, 1], ['Brakes', 1, 2]]);
  assert.equal(highlights(lap)[0].value, '3.0 g');
});
