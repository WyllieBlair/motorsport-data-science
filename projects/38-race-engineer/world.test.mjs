// Checks that the surveyed road gives the cars a smooth path. Run: node --test projects/38-race-engineer/*.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { surveyed } from '../../docs/race-engineer/world.js';

const read = name => JSON.parse(readFileSync(new URL(`../../docs/race-engineer/${name}.json`, import.meta.url), 'utf8'));
const road = surveyed(read('circuit'), read('survey')), n = road.path.length, at = i => ((i % n) + n) % n;

// How much the direction of a line changes from one 5 m step to the next, beyond a steady bend, in degrees.
const twitch = points => {
  const heading = points.map((p, i) => { const q = points[at(i + 1)]; return Math.atan2(q[1] - p[1], q[0] - p[0]); });
  const turn = heading.map((h, i) => { const d = h - heading[at(i - 1)]; return Math.atan2(Math.sin(d), Math.cos(d)) * 180 / Math.PI; });
  return Math.max(...turn.map((t, i) => Math.abs(t - (turn[at(i - 1)] + turn[at(i + 1)]) / 2)));
};
const beside = (middle, left) => middle.map((p, i) => { const a = middle[at(i - 1)], b = middle[at(i + 1)], long = Math.hypot(b[0] - a[0], b[1] - a[1]); return [p[0] - (b[1] - a[1]) / long * left[i], p[1] + (b[0] - a[0]) / long * left[i]]; });

test('the cars never twitch', () => assert.ok(twitch(road.path) < 1.5, `${twitch(road.path)} degrees`)); // it was 20 when they followed each surveyed point
test('the edges of the road are smooth', () => { for (const side of ['low', 'high']) assert.ok(twitch(beside(road.middle, road[side])) < 2.5, side); }); // 28 in the survey itself
test('the edges are where the survey saw them', () => {
  const { shift, left, right } = read('survey'), seen = read('circuit').middle.map(([x, y], i) => [x + shift[2 * i] / 100, y + shift[2 * i + 1] / 100]);
  for (const [drawn, real] of [[road.low, right], [road.high, left]]) {
    const line = beside(road.middle, drawn), gap = beside(seen, real.map(v => v / 10)).map(p => Math.min(...line.map((a, i) => {
      const b = line[at(i + 1)], u = [b[0] - a[0], b[1] - a[1]], t = Math.min(1, Math.max(0, ((p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]) / (u[0] ** 2 + u[1] ** 2)));
      return Math.hypot(a[0] + t * u[0] - p[0], a[1] + t * u[1] - p[1]);
    }))).sort((a, b) => a - b);
    assert.ok(gap[n >> 1] < 0.07 && gap[Math.floor(0.95 * n)] < 0.3, `${gap[n >> 1]} ${gap[Math.floor(0.95 * n)]}`);
  }
});
test('the cars stay on the surveyed road', () => assert.ok(Math.min(...road.line.map((v, i) => Math.min(v - road.low[i], road.high[i] - v))) > 0.9));
