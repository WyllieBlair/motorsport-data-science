// Learns the dashboard's inputs from 2023 and 2024, then tests its forecasts on 2025 and 2026.
//
// Usage: python fetch.py && node run.mjs
// Writes docs/pit-wall/model.json and results/.

import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { DRY, UNDERCUT_RANGE, buildRace, dot, logistic, median, pitLoss, rejoin, snapshot, stopFeatures, stopLosses }
  from '../../docs/pit-wall/engine.js';

const ROOT = new URL('../../', import.meta.url);
const read = path => JSON.parse(readFileSync(new URL(path, ROOT)));
const cached = (endpoint, key) => `data/cache/${endpoint}-session_key=${key}.json`;
const mean = values => values.reduce((a, b) => a + b, 0) / values.length;
const round = (value, digits = 3) => Number(value.toFixed(digits));

function season(year) {
  return read(`data/cache/sessions-year=${year}-session_name=Race.json`).filter(s => !s.is_cancelled).map(s => {
    const get = endpoint => read(cached(endpoint, s.session_key));
    const hasPits = existsSync(new URL(cached('pit', s.session_key), ROOT));
    return {
      year, circuit: s.circuit_short_name, hasPits,
      race: buildRace({
        laps: get('laps'), stints: get('stints'), drivers: get('drivers'),
        pits: hasPits ? get('pit') : [], messages: get('race_control'),
      }),
    };
  });
}

const LOSS_SPREAD = 3; // seconds: of 0, 1.5 and 3, gave the best places and 80% ranges on 2023 and 2024

// How likely a rival is to stop on the same lap, by logistic regression on past green flag stops.
function learnStops(races, model) {
  const rows = races.flatMap(({ circuit, race }) => stopLosses(race).filter(s => s.green && s.lap > 2).flatMap(({ car, lap }) => {
    const view = snapshot(race, lap - 1), me = view.rows.find(r => r.name === car.name);
    if (!Number.isFinite(me?.gap)) return [];
    const furthest = me.gap + pitLoss(race, lap - 1, circuit, model);
    return view.rows.filter(r => r !== me && !r.inPit && r.gap > me.gap - UNDERCUT_RANGE && r.gap <= furthest)
      .map(r => ({ x: stopFeatures(r, me, model), stopped: +r.car.pit.includes(lap) }));
  }));
  const weights = [-2, 0, 0, 0];
  for (let step = 0; step < 1500; step++) {
    const slope = weights.map(() => 0);
    for (const { x, stopped } of rows) {
      const miss = logistic(dot(x, weights)) - stopped;
      x.forEach((v, i) => { slope[i] += miss * v; });
    }
    slope.forEach((v, i) => { weights[i] -= 2 * v / rows.length; });
  }
  return weights.map(w => round(w));
}

function learn(races) {
  const losses = races.flatMap(({ circuit, race }) => stopLosses(race).map(s => ({ ...s, circuit })));
  const green = losses.filter(s => s.green), byCircuit = Object.groupBy(green, s => s.circuit);
  const pit_loss = Object.fromEntries(Object.entries(byCircuit)
    .filter(([, stops]) => stops.length >= 5).map(([c, stops]) => [c, round(median(stops.map(s => s.loss)), 1)]));
  // A cautious stop's cost as a share of a normal one at the same circuit.
  const share = kind => round(median(losses.filter(s => s.status === kind && pit_loss[s.circuit])
    .map(s => s.loss / pit_loss[s.circuit])), 2);
  const deployed = races.reduce((n, { race }) => n + race.periods.filter(p => p.kind === 'SC').length, 0);
  const stints = {};
  for (const compound of DRY) {
    const lengths = green.filter(s => s.car.tyre[s.lap] === compound).map(s => s.car.age[s.lap]);
    stints[compound] = median(lengths);
  }
  const model = {
    learned_from: '2023 and 2024', pit_loss, pit_loss_any: round(median(green.map(s => s.loss)), 1),
    sc_share: share('SC'), vsc_share: share('VSC'),
    sc_rate: round(deployed / races.reduce((n, { race }) => n + race.total, 0), 4), stints,
    undercut: read('projects/06-undercut-analysis/results/model.json'), loss_spread: LOSS_SPREAD,
  };
  return { ...model, stop_weights: learnStops(races, model) };
}

// Every stop in a race: what the screen said the lap before, and what happened.
function forecasts({ year, circuit, race }, model) {
  const rows = [];
  for (const { car, lap, loss, green } of stopLosses(race)) {
    const before = snapshot(race, lap - 1), after = snapshot(race, lap + 1);
    const start = before.rows.find(r => r.name === car.name), end = after.rows.find(r => r.name === car.name);
    if (lap < 3 || !start || !end || !Number.isFinite(start.gap)) continue;
    const kind = green ? 'Green' : before.status === 'SC' || before.status === 'VSC' ? before.status : null;
    if (!kind) continue; // the caution came out after the forecast
    const cost = pitLoss(race, lap - 1, circuit, model, before.status), guess = rejoin(before, car.name, cost, model);
    rows.push({
      Year: year, Circuit: circuit, Driver: car.name, Lap: lap, Track: kind, Before: start.position,
      Forecast: guess.position, Best: guess.best, Worst: guess.worst, Actual: end.position,
      IfNobodyElseStops: 1 + before.rows.filter(r => r !== start && r.gap <= guess.gap).length,
      ForecastLoss: round(cost, 2), ActualLoss: round(loss, 2),
    });
  }
  return rows;
}

const past = [2023, 2024].flatMap(season).filter(r => r.hasPits);
const model = learn(past);
console.log({ ...model, undercut: '(from project 06)' });

const usualDrop = Object.fromEntries(Object.entries(Object.groupBy(
  past.flatMap(r => forecasts(r, model)), r => r.Track)).map(([k, rows]) => [k, median(rows.map(r => r.Actual - r.Before))]));
const rows = [2025, 2026].flatMap(season).filter(r => r.hasPits).flatMap(r => forecasts(r, model));
const table = data => [Object.keys(data[0]).join(','), ...data.map(r => Object.values(r).join(','))].join('\n') + '\n';

const scores = [];
for (const [name, keep] of [['Green, 2025', r => r.Track === 'Green' && r.Year === 2025],
  ['Green, 2026', r => r.Track === 'Green' && r.Year === 2026], ['Green, both', r => r.Track === 'Green'],
  ['Safety car', r => r.Track === 'SC'], ['Virtual safety car', r => r.Track === 'VSC']]) {
  const part = rows.filter(keep);
  if (!part.length) continue;
  const miss = part.map(r => Math.abs(r.Forecast - r.Actual));
  scores.push({
    Stops: name, Count: part.length, PlacesOut: round(mean(miss), 2),
    UsualDropPlacesOut: round(mean(part.map(r => Math.abs(r.Before + usualDrop[r.Track] - r.Actual))), 2),
    NobodyElsePlacesOut: round(mean(part.map(r => Math.abs(r.IfNobodyElseStops - r.Actual))), 2),
    ExactShare: round(mean(miss.map(m => +(m === 0)))), WithinOneShare: round(mean(miss.map(m => +(m <= 1)))),
    InRangeShare: round(mean(part.map(r => +(r.Best <= r.Actual && r.Actual <= r.Worst)))),
    MedianLossErrorSeconds: round(median(part.map(r => Math.abs(r.ForecastLoss - r.ActualLoss))), 2),
  });
}
console.log('Usual places lost', usualDrop);
console.table(scores);
const green = scores.find(s => s.Stops === 'Green, both');
model.trust = `Its settings come from 2023 and 2024. On ${green.Count} green flag stops in 2025 and 2026, `
  + `the forecast place was ${green.PlacesOut.toFixed(1)} places out on average, and within one place ${Math.round(100 * green.WithinOneShare)}% of the time. `
  + `Assuming every stop costs the usual ${usualDrop.Green} places was ${green.UsualDropPlacesOut.toFixed(1)} places out.`;
writeFileSync(new URL('docs/pit-wall/model.json', ROOT), `${JSON.stringify(model)}\n`);
writeFileSync(new URL('results/stops.csv', import.meta.url), table(rows));
writeFileSync(new URL('results/scores.csv', import.meta.url), table(scores));
