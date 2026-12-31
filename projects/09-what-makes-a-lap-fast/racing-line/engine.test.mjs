import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { CARS, LINES, biggestLosses, buildCircuit, lost, nearest, placeAt, timeAt } from '../../../docs/racing-line/engine.js';

const folder = new URL('../../../docs/racing-line/circuits/', import.meta.url);
const read = name => JSON.parse(readFileSync(new URL(name, folder)));

// A round track of 100 points with cars at steady speeds.
function ring(car) {
  const n = 100, centre = Array.from({ length: n }, (_, i) => [Math.cos(2 * Math.PI * i / n) * 80, Math.sin(2 * Math.PI * i / n) * 80]);
  const line = seconds => ({ speed: Array(n).fill(100), time: Array.from({ length: n + 1 }, (_, i) => i * seconds) });
  const F1 = { F1: line(0.1), Supercar: line(0.11), Smoothest: line(0.12), Shortest: line(0.2) };
  const Supercar = { ...F1, F1: line(0.31), Supercar: line(0.3) };
  for (let i = 40; i <= n; i++) F1.Smoothest.time[i] += 1; // one second lost at a single place
  const offsets = { F1: Array(n).fill(0), Supercar: Array(n).fill(1), Smoothest: Array(n).fill(2), Shortest: Array(n).fill(3) };
  return buildCircuit({ name: 'Ring', step: 5, centre, low: Array(n).fill(-4), high: Array(n).fill(4), offsets, cars: { F1, Supercar } }, car);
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

test('each car gets its own line as the fastest and borrows the other', () => {
  const radius = line => Math.hypot(...line.points[7]), [formula, supercar] = [ring('F1'), ring('Supercar')];
  assert.ok(Math.abs(radius(formula.lines.Fastest) - 80) < 0.01 && Math.abs(radius(formula.lines.Borrowed) - 79) < 0.01);
  assert.ok(Math.abs(radius(supercar.lines.Fastest) - 79) < 0.01 && Math.abs(radius(supercar.lines.Borrowed) - 80) < 0.01);
  assert.ok(supercar.lines.Fastest.time[50] < supercar.lines.Borrowed.time[50]);
});

test('every published circuit is complete, and its lines stay on the track', () => {
  const circuits = read('index.json');
  assert.equal(circuits.length, 23);
  assert.equal(circuits.filter(c => c.source !== 'tum').length, 11);
  for (const { slug, name, source } of circuits) {
    const data = read(`${slug}.json`), n = data.centre.length;
    assert.deepEqual([data.name, data.source], [name, source]);
    for (const [line, offset] of Object.entries(data.offsets)) {
      assert.ok(offset.length === n && offset.every((o, i) => o > data.low[i] + 0.98 && o < data.high[i] - 0.98), `${slug} ${line}`);
    }
    for (const car of Object.keys(CARS)) {
      const { lines } = buildCircuit(data, car);
      for (const line of LINES) {
        const { speed, time } = lines[line];
        assert.deepEqual([speed.length, time.length], [n, n + 1]);
        assert.ok(time.every((t, i) => i === 0 || t > time[i - 1]));
        assert.ok(lines.Fastest.time[n] <= time[n], `${slug} ${car} ${line}`);
      }
    }
  }
});
