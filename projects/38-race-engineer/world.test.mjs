// Checks that the surveyed road gives the cars a smooth path. Run: node --test projects/38-race-engineer/*.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { surveyed } from '../../docs/race-engineer/world.js';

const read = name => JSON.parse(readFileSync(new URL(`../../docs/race-engineer/${name}.json`, import.meta.url), 'utf8'));
const road = surveyed(read('circuit'), read('survey')), n = road.path.length, at = i => ((i % n) + n) % n;

test('the cars never twitch from one point of the track to the next', () => {
  const heading = road.path.map((p, i) => { const q = road.path[at(i + 1)]; return Math.atan2(q[1] - p[1], q[0] - p[0]); });
  const turn = heading.map((h, i) => { const d = h - heading[at(i - 1)]; return Math.atan2(Math.sin(d), Math.cos(d)) * 180 / Math.PI; }); // degrees in each 5 m
  const twitch = turn.map((t, i) => Math.abs(t - (turn[at(i - 1)] + turn[at(i + 1)]) / 2));
  assert.ok(Math.max(...twitch) < 1, `${Math.max(...twitch)} degrees`); // it was 20 when the cars followed each surveyed point
});
test('the cars stay on the surveyed road', () => assert.ok(Math.min(...road.line.map((v, i) => Math.min(v - road.low[i], road.high[i] - v))) > 0.9));
