import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { LINES, biggestLosses, buildCircuit, lost, nearest, placeAt, timeAt } from '../../docs/racing-line/engine.js';

const folder = new URL('../../docs/racing-line/circuits/', import.meta.url);
const read = name => JSON.parse(readFileSync(new URL(name, folder)));

// A round track of 100 points with cars at steady speeds.
function ring() {
  const n = 100, centre = Array.from({ length: n }, (_, i) => [Math.cos(2 * Math.PI * i / n) * 80, Math.sin(2 * Math.PI * i / n) * 80]);
  const line = seconds => ({ offset: Array(n).fill(0), speed: Array(n).fill(100), time: Array.from({ length: n + 1 }, (_, i) => i * seconds) });
  const lines = { Fastest: line(0.1), Smoothest: line(0.12), Shortest: line(0.2) };
  for (let i = 40; i <= n; i++) lines.Smoothest.time[i] += 1; // one second lost at a single place
  return buildCircuit({ name: 'Ring', step: 5, centre, low: Array(n).fill(-4), high: Array(n).fill(4), lines });
}

test('time and place undo each other, also past the finish', () => {
  const line = ring().lines.Smoothest;
  for (const place of [0, 3.25, 39.5, 99.9, 140.5]) assert.ok(Math.abs(placeAt(line, timeAt(line, place)) - place) < 1e-9);
  assert.ok(Math.abs(timeAt(line, 100) - 13) < 1e-9);
});

test('losses are counted between two places and the worst one is found', () => {
  const circuit = ring();
  assert.ok(Math.abs(lost(circuit.lines.Smoothest, circuit.lines.Fastest, 0, 10) - 0.2) < 1e-9);
  const [worst] = biggestLosses(circuit, 'Smoothest', 'Fastest', 1, 50);
  assert.ok(worst.from <= 39 && worst.from + 10 >= 40);
  assert.ok(Math.abs(worst.seconds - 1.2) < 1e-9);
});

test('the inside edge of a left-hand ring is the left one', () => {
  const circuit = ring(), radius = ([x, y]) => Math.hypot(x, y);
  assert.ok(Math.abs(radius(circuit.left[7]) - 76) < 0.01 && Math.abs(radius(circuit.right[7]) - 84) < 0.01);
  assert.equal(nearest(circuit.centre, ...circuit.left[7]), 7);
});

test('every published circuit is complete, and its lines stay on the track', () => {
  const circuits = read('index.json');
  assert.equal(circuits.length, 12);
  for (const { slug, name } of circuits) {
    const data = read(`${slug}.json`), n = data.centre.length;
    assert.equal(data.name, name);
    for (const line of LINES) {
      const { offset, speed, time } = data.lines[line];
      assert.deepEqual([offset.length, speed.length, time.length], [n, n, n + 1]);
      assert.ok(offset.every((o, i) => o > data.low[i] + 0.98 && o < data.high[i] - 0.98), `${slug} ${line}`);
      assert.ok(time.every((t, i) => i === 0 || t > time[i - 1]));
    }
    assert.ok(data.lines.Fastest.time[n] < data.lines.Smoothest.time[n]);
  }
});
