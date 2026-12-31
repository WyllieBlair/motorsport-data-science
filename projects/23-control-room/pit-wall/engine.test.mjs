// Checks on a made-up race where every answer is known. Run with: node --test

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buildRace, lapTraffic, pitLoss, recentPace, rejoin, snapshot, stopLosses, trackPeriods, undercutChance }
  from '../../../docs/pit-wall/engine.js';

const START = Date.UTC(2025, 0, 1), at = s => new Date(START + s * 1000).toISOString();
const MODEL = { pit_loss: { Here: 25 }, pit_loss_any: 22, sc_rate: 0.01,
  caution: { SC: { share: 0.5, weights: [99, 0, 0, 0], spread: 0.01 } },
  stints: { MEDIUM: 20 }, stop_weights: [-99, 0, 0, 0], loss_spread: 0.01,
  undercut: { weights_before: [1, -1] } };

// Six cars 4 s apart, all lapping in 90 s. AAA leads. Stops cost 20 s.
function raw({ laps = 20, stops = {}, messages = [], ends = {}, outLap = 15 } = {}) {
  const out = { laps: [], stints: [], drivers: [], pits: [], messages };
  ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF'].forEach((name, i) => {
    let clock = 4 * i;
    const stop = stops[name], last = ends[name] ?? laps;
    out.drivers.push({ driver_number: i, name_acronym: name, full_name: name, team_name: 'T' });
    for (let n = 1; n <= last; n++) {
      const time = 90 + (n === stop ? 5 : 0) + (stop && n === stop + 1 ? outLap : 0);
      out.laps.push({ driver_number: i, lap_number: n, date_start: at(clock), lap_duration: time });
      clock += time;
    }
    out.stints.push({ driver_number: i, lap_start: 1, lap_end: stop ?? last, compound: 'MEDIUM', tyre_age_at_start: 2 });
    if (stop) {
      out.stints.push({ driver_number: i, lap_start: stop + 1, lap_end: last, compound: 'HARD', tyre_age_at_start: 0 });
      out.pits.push({ driver_number: i, lap_number: stop });
    }
  });
  return out;
}
const names = view => view.rows.map(r => r.name).join(' ');

test('a snapshot has the order, gaps and tyres after that lap', () => {
  const view = snapshot(buildRace(raw({ stops: { BBB: 10 } })), 12);
  assert.equal(names(view), 'AAA CCC DDD EEE FFF BBB');
  const b = view.rows.at(-1);
  assert.deepEqual([b.position, b.gap, b.interval, b.tyre, b.age, b.stops], [6, 24, 4, 'HARD', 2, 1]);
  assert.equal(view.rows[1].age, 14);
});

test('nothing after the chosen lap changes what is shown', () => {
  const quiet = raw(), busy = raw({ stops: { BBB: 9, CCC: 12 }, ends: { EEE: 11 },
    messages: [{ date: at(90 * 9), message: 'SAFETY CAR DEPLOYED' }] });
  const show = data => {
    const race = buildRace(data), view = snapshot(race, 8);
    return [view.status, view.rows.map(({ car, ...row }) => row), pitLoss(race, 8, 'Here', MODEL),
      recentPace(race, 'BBB', 8), rejoin(view, 'BBB', 20, MODEL)];
  };
  assert.deepEqual(show(busy), show(quiet));
});

test('a stop is charged what it cost, and past races are used until there are enough', () => {
  const race = buildRace(raw({ stops: { DDD: 5, EEE: 7, FFF: 9 } }));
  assert.deepEqual(stopLosses(race).map(s => Math.round(s.loss)), [20, 20, 20]);
  assert.equal(pitLoss(race, 8, 'Here', MODEL), 25);
  assert.equal(pitLoss(race, 8, 'Elsewhere', MODEL), 22);
  assert.equal(Math.round(pitLoss(race, 10, 'Here', MODEL)), 20);
  assert.equal(pitLoss(race, 8, 'Here', MODEL, 'SC'), 12.5);
});

test('the rejoin forecast matches what then happens', () => {
  const race = buildRace(raw({ stops: { AAA: 10 }, outLap: 13 })); // costs 18 s
  const guess = rejoin(snapshot(race, 9), 'AAA', 18, MODEL);
  assert.equal(guess.position, 5);
  assert.deepEqual([guess.ahead.name, guess.ahead.by, guess.behind.name, guess.behind.by], ['EEE', 2, 'FFF', 2]);
  assert.equal(snapshot(race, 11).rows.find(r => r.name === 'AAA').position, guess.position);
});

test('stopped cars leave the order', () => {
  const race = buildRace(raw({ ends: { CCC: 5 } }));
  assert.equal(snapshot(race, 5).rows.length, 6);
  assert.ok(!names(snapshot(race, 9)).includes('CCC'));
});

test('safety cars are read from race control', () => {
  const flag = (s, message, extra) => ({ date: at(s), message, flag: null, scope: null, ...extra });
  const periods = trackPeriods([
    flag(100, 'VSC DEPLOYED'), flag(200, 'VSC ENDING'), flag(300, 'SAFETY CAR DEPLOYED'),
    flag(350, 'RED FLAG', { flag: 'RED' }), flag(900, 'GREEN LIGHT - PIT EXIT OPEN', { flag: 'GREEN', scope: 'Track' }),
  ]);
  assert.deepEqual(periods.map(p => [p.kind, p.end - p.start]), [['VSC', 100], ['SC', 50], ['RED', 550]]);
});

test('from 2026 a red flag is only in the text', () => {
  const periods = trackPeriods([
    { date: at(10), message: 'RED FLAG - RACE SUSPENDED', flag: null, scope: null },
    { date: at(60), message: 'GREEN LIGHT - PIT EXIT OPEN', flag: 'GREEN', scope: 'Track' }]);
  assert.deepEqual(periods.map(p => [p.kind, p.end - p.start]), [['RED', 50]]);
});

test('going through the pit lane behind a safety car on the same tyres is not a stop', () => {
  const race = extra => {
    const data = raw(extra), first = data.stints.find(s => s.driver_number === 1);
    first.lap_end = 10;
    data.stints.push({ ...first, lap_start: 11, lap_end: 20, tyre_age_at_start: 12 });
    data.pits.push({ driver_number: 1, lap_number: 10 });
    return snapshot(buildRace(data), 10).rows.find(r => r.name === 'BBB');
  };
  const caution = race({ messages: [{ date: at(700), message: 'SAFETY CAR DEPLOYED' }] });
  assert.deepEqual([caution.stops, caution.inPit], [0, false]);
  const green = race(); // a lone car, as for a penalty
  assert.deepEqual([green.stops, green.inPit], [0, true]);
});

test('undercut chances fall with the gap and stop at the model range', () => {
  assert.equal(undercutChance(1, MODEL), 0.5);
  assert.ok(undercutChance(0.2, MODEL) > undercutChance(2.5, MODEL));
  assert.ok(undercutChance(1, MODEL, 5) < 0.01); // a penalty to serve
  assert.equal(undercutChance(5, MODEL), null);
  assert.equal(undercutChance(NaN, MODEL), null);
});

test('rivals who may stop too, and an uncertain stop, change the place and widen the range', () => {
  const view = snapshot(buildRace(raw()), 9), guess = model => rejoin(view, 'AAA', 18, { ...MODEL, ...model });
  const place = ({ best, position, worst }) => [best, position, worst];
  assert.deepEqual(place(guess({})), [5, 5, 5]);
  assert.deepEqual(place(guess({ stop_weights: [99, 0, 0, 0] })), [1, 1, 1]);
  const half = guess({ stop_weights: [0, 0, 0, 0] }); // each of the four cars passed stops half the time
  assert.deepEqual(place(half), [2, 3, 4]);
  const unsure = guess({ loss_spread: 5 });
  assert.ok(unsure.best < 5 && unsure.worst > 5);
});

test('a penalty counts from when it is announced until the next stop', () => {
  const race = buildRace(raw({ stops: { BBB: 10 }, messages: [
    { date: at(90 * 5 + 1), message: 'FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 1 (BBB) - TRACK LIMITS' },
    { date: at(90 * 12), message: 'FIA STEWARDS: PENALTY SERVED - 5 SECOND TIME PENALTY FOR CAR 1 (BBB) - TRACK LIMITS' }] }));
  const penalty = lap => snapshot(race, lap).rows.find(r => r.name === 'BBB').penalty;
  assert.deepEqual([5, 6, 9, 10, 15].map(penalty), [0, 5, 5, 0, 0]);
});

test('lapped cars get a forecast, and can be in the way', () => {
  const data = raw({ stops: { FFF: 5 }, outLap: 75 }); // FFF loses 80 s, so it runs 100 s behind
  const race = buildRace(data), view = snapshot(race, 12), last = view.rows.at(-1);
  assert.deepEqual([last.name, last.down, last.behind], ['FFF', 1, 100]);
  assert.equal(rejoin(view, 'FFF', 20, MODEL).position, 6);
  assert.deepEqual(lapTraffic(view, 'AAA', 12, race.usual), { name: 'FFF', by: 2 });
  assert.equal(lapTraffic(view, 'AAA', 20, race.usual), null);
});

test('under a safety car the stop is cheaper and rivals stop too', () => {
  const view = snapshot(buildRace(raw()), 9);
  assert.equal(rejoin(view, 'AAA', 18, MODEL).position, 5);
  assert.equal(rejoin(view, 'AAA', 18, MODEL, 'SC').position, 1);
});
