// Checks on the two rainy races. Run: node --test projects/38-race-engineer/
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { SETUP, buildTrack, lapOf, replay, wetCar, wetRoad } from '../../docs/race-engineer/engine.js';

const read = name => JSON.parse(readFileSync(new URL(`../../docs/race-engineer/${name}.json`, import.meta.url), 'utf8'));
const model = read('model'), rain = read('rain'), road = wetRoad(buildTrack(read('circuit')), rain.kink), time = wetCar(model, road, SETUP, model.usual, rain.traction);
const plan = { tyres: ['INTERMEDIATE', 'SOFT', 'INTERMEDIATE'], stops: [16, 61] };

test('the table of laps agrees with driving each lap', () => {
  for (const [tyre, fuel, grip] of [['SOFT', 30, 0.78], ['SOFT', 80, 0.93], ['INTERMEDIATE', 95, 0.545], ['INTERMEDIATE', 20, 0.7]]) {
    const whole = lapOf(model, road, { ...SETUP, fuel }, model.usual, { flap: false, grip, traction: tyre === 'SOFT' ? 1 : rain.traction }).lap;
    assert.ok(Math.abs(time(tyre, fuel, grip) - whole) < 0.12, `${tyre} ${grip}: ${time(tyre, fuel, grip)} against ${whole}`);
  }
});
test('the starting car laps the 2024 race in the time the field did', () => {
  const real = JSON.parse(readFileSync(new URL('results/wet.json', import.meta.url), 'utf8')).race2024.laps, run = replay(model, time, rain.races[2024], { tyres: ['INTERMEDIATE'], stops: [] });
  assert.equal(run.laps.length, rain.races[2024].laps.length);
  const miss = run.laps.filter(l => !l.neutral).map(l => l.seconds - real[l.lap].tyres.intermediate.seconds);
  assert.ok(Math.max(...miss.map(Math.abs)) < 0.15, `${Math.max(...miss.map(Math.abs))}`);
});
test('the best 2026 plan beats stopping a lap either side', () => {
  const total = stops => replay(model, time, rain.races[2026], { ...plan, stops }).total;
  for (const stops of [[15, 61], [17, 61], [16, 60], [16, 62]]) assert.ok(total([16, 61]) < total(stops) + 0.5, `${stops}`);
});
test('a plan is refused where nobody drove that tyre', () => assert.equal(replay(model, time, rain.races[2026], { ...plan, stops: [30, 61] }), null));
