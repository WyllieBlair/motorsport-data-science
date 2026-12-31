// Learns the dashboard's inputs from 2023 and 2024, then tests its forecasts on 2025 and 2026.
//
// Usage: python fetch.py && node run.mjs
// Writes docs/pit-wall/model.json and results/.

import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { DRY, UNDERCUT_RANGE, buildRace, dot, lapTraffic, logistic, median, pitLoss, rejoin, snapshot, stopFeatures, stopLosses }
  from '../../../docs/pit-wall/engine.js';

const ROOT = new URL('../../../', import.meta.url);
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

// The order when a car finished lap `done`, and its row. Lapped cars finish it after the leader has gone round again.
function viewAt(race, car, done) {
  for (let lap = done; lap <= race.total; lap++) {
    const view = snapshot(race, lap), me = view.rows.find(r => r.name === car.name);
    if (!me || me.done >= done) return me?.done === done ? { view, me } : null;
  }
  return null;
}

// Every measured stop, with the order the lap before.
const stopsWithViews = ({ race }) => stopLosses(race).filter(s => s.lap > 2)
  .flatMap(stop => { const before = viewAt(race, stop.car, stop.lap - 1); return before ? [{ ...stop, ...before }] : []; });

// Cars the stop could cost a place to, and whether each stopped on the same lap.
const inReach = ({ view, me }, cost) => view.rows
  .filter(r => r !== me && !r.inPit && r.behind > me.behind - UNDERCUT_RANGE && r.behind <= me.behind + cost)
  .map(r => ({ rival: r, stopped: +r.car.pit.includes(r.done + 1) }));

// How likely a rival is to stop on the same lap, by logistic regression on past green flag stops.
function learnStops(races, model) {
  const rows = races.flatMap(({ circuit, race }) => stopsWithViews({ race }).filter(s => s.green && !s.me.down)
    .flatMap(s => inReach(s, pitLoss(race, s.lap - 1, circuit, model))
      .map(({ rival, stopped }) => ({ x: stopFeatures(rival, s.me, model), stopped }))));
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

// Under a safety car or virtual safety car: what a stop costs against the cars close behind that
// stayed out, as a share of a normal stop, and how often a rival in reach stops on the same lap.
// Tyre age and stops made were tried too, but predicted unseen races worse than one average.
function learnCaution(races, model, kind) {
  const shares = [], stopped = [];
  for (const { circuit, race } of races) {
    for (const s of stopsWithViews({ race }).filter(x => !x.green && x.status === kind)) {
      const usual = pitLoss(race, s.lap - 1, circuit, model), two = (car, done) => car.end[done + 2] - car.end[done];
      const stayed = s.view.rows.filter(r => r !== s.me && Math.abs(r.behind - s.me.behind - 11) < 14
        && !r.car.pit.some(n => n >= r.done && n <= r.done + 3));
      const cost = median(stayed.map(r => two(s.car, s.lap - 1) - two(r.car, r.done)));
      if (Number.isFinite(cost)) shares.push(cost / usual);
      stopped.push(...inReach(s, usual).map(r => r.stopped));
    }
  }
  const chance = mean(stopped);
  return { share: round(median(shares), 2), weights: [round(Math.log(chance / (1 - chance))), 0, 0, 0], spread: LOSS_SPREAD };
}

// Deployments per lap after lap 1, which is far riskier and is over before a stop is worth planning.
const rate = (races, kinds) => round(races.reduce((n, { race }) => n
  + race.periods.filter(p => kinds.includes(p.kind) && p.start > race.first[1]).length, 0)
  / races.reduce((n, { race }) => n + race.total - 1, 0), 4);

function learn(races) {
  const losses = races.flatMap(({ circuit, race }) => stopLosses(race).map(s => ({ ...s, circuit })));
  const green = losses.filter(s => s.green), byCircuit = Object.groupBy(green, s => s.circuit);
  const pit_loss = Object.fromEntries(Object.entries(byCircuit)
    .filter(([, stops]) => stops.length >= 5).map(([c, stops]) => [c, round(median(stops.map(s => s.loss)), 1)]));
  const stints = {};
  for (const compound of DRY) {
    const lengths = green.filter(s => s.car.tyre[s.lap] === compound).map(s => s.car.age[s.lap]);
    stints[compound] = median(lengths);
  }
  const model = {
    learned_from: '2023 and 2024', pit_loss, pit_loss_any: round(median(green.map(s => s.loss)), 1),
    caution: {}, sc_rate: rate(races, ['SC']), either_rate: rate(races, ['SC', 'VSC']), stints,
    undercut: read('projects/23-control-room/undercut/results/model.json'), loss_spread: LOSS_SPREAD,
  };
  model.stop_weights = learnStops(races, model);
  model.caution = { SC: learnCaution(races, model, 'SC'), VSC: learnCaution(races, model, 'VSC') };
  // How much longer a stop takes when a car on another lap is just in front afterwards.
  const over = { true: [], false: [] };
  for (const { circuit, race } of races) {
    for (const { me, view, lap, loss, car } of stopsWithViews({ race }).filter(s => s.green && !s.me.down)) {
      const cost = pitLoss(race, lap - 1, circuit, model) + me.penalty;
      over[Boolean(lapTraffic(view, car.name, me.behind + cost, race.usual))].push(loss - cost);
    }
  }
  model.traffic_cost = round(median(over.true) - median(over.false), 1);
  return model;
}

// Every stop in a race: what the screen said the lap before, and what happened.
function forecasts({ year, circuit, race }, model) {
  const rows = [];
  for (const { car, lap, loss, green, status, view, me } of stopsWithViews({ race })) {
    const end = viewAt(race, car, lap + 1)?.me; // once its out lap is done, even if the leader has lapped it
    if (!end || !(green || status === 'SC' || status === 'VSC')) continue; // a caution ended or began on the out lap
    // For a caution that came out on the stop lap, the forecast is told so, as a strategist would be.
    const track = green ? 'GREEN' : status, known = green || view.status === status;
    const cost = pitLoss(race, lap - 1, circuit, model, track) + me.penalty, guess = rejoin(view, car.name, cost, model, track);
    const nobody = view.rows.filter(r => r !== me && r.behind <= guess.gap).length;
    rows.push({
      Year: year, Circuit: circuit, Driver: car.name, Lap: lap,
      Track: `${green ? 'Green' : status}${known ? '' : ', new'}`, LapsDown: me.down, Penalty: me.penalty, Before: me.position,
      Forecast: guess.position, Best: guess.best, Worst: guess.worst, Actual: end.position, IfNobodyElseStops: 1 + nobody,
      LappedTraffic: +Boolean(green && lapTraffic(view, car.name, guess.gap, race.usual)),
      ForecastLoss: round(cost, 2), ActualLoss: round(loss, 2),
    });
  }
  return rows;
}

const past = [2023, 2024].flatMap(season).filter(r => r.hasPits);
const model = learn(past);
console.log({ ...model, undercut: '(from project 06)' });

const group = r => `${r.Track.split(',')[0]}${r.LapsDown ? ', lapped' : ''}`;
const usualDrop = Object.fromEntries(Object.entries(Object.groupBy(
  past.flatMap(r => forecasts(r, model)), group)).map(([k, rows]) => [k, median(rows.map(r => r.Actual - r.Before))]));
const rows = [2025, 2026].flatMap(season).filter(r => r.hasPits).flatMap(r => forecasts(r, model));
const cell = value => String(value).includes(',') ? `"${value}"` : value;
const table = data => [Object.keys(data[0]).join(','), ...data.map(r => Object.values(r).map(cell).join(','))].join('\n') + '\n';

const scores = [];
const lead = r => !r.LapsDown, onGreen = r => lead(r) && r.Track === 'Green';
for (const [name, keep] of [['Green, 2025', r => onGreen(r) && r.Year === 2025], ['Green, 2026', r => onGreen(r) && r.Year === 2026],
  ['Green, both', onGreen], ['Green, penalty to serve', r => onGreen(r) && r.Penalty],
  ['Green, a lap or more down', r => !lead(r) && r.Track === 'Green'],
  ['Safety car', r => lead(r) && r.Track.startsWith('SC')], ['Virtual safety car', r => lead(r) && r.Track.startsWith('VSC')]]) {
  const part = rows.filter(keep);
  if (!part.length) continue;
  const miss = part.map(r => Math.abs(r.Forecast - r.Actual));
  scores.push({
    Stops: name, Count: part.length, PlacesOut: round(mean(miss), 2),
    UsualDropPlacesOut: round(mean(part.map(r => Math.abs(r.Before + usualDrop[group(r)] - r.Actual))), 2),
    NobodyElsePlacesOut: round(mean(part.map(r => Math.abs(r.IfNobodyElseStops - r.Actual))), 2),
    ExactShare: round(mean(miss.map(m => +(m === 0)))), WithinOneShare: round(mean(miss.map(m => +(m <= 1)))),
    InRangeShare: round(mean(part.map(r => +(r.Best <= r.Actual && r.Actual <= r.Worst)))),
    MedianLossErrorSeconds: round(median(part.map(r => Math.abs(r.ForecastLoss - r.ActualLoss))), 2),
  });
}
console.log('Usual places lost', usualDrop);
console.table(scores);
for (const [name, data] of [['2023 and 2024', past.flatMap(r => forecasts(r, model))], ['2025 and 2026', rows]]) {
  const extra = flag => median(data.filter(r => onGreen(r) && r.LappedTraffic === flag).map(r => r.ActualLoss - r.ForecastLoss));
  console.log(name, 'extra seconds with a car on another lap in front:', round(extra(1) - extra(0), 2),
    'stops:', data.filter(r => onGreen(r) && r.LappedTraffic).length);
}
const green = scores.find(s => s.Stops === 'Green, both');
model.trust = `Its settings come from 2023 and 2024. On ${green.Count} green flag stops in 2025 and 2026, `
  + `the forecast place was ${green.PlacesOut.toFixed(1)} places out on average, and within one place ${Math.round(100 * green.WithinOneShare)}% of the time. `
  + `Assuming every stop costs the usual ${usualDrop.Green} places was ${green.UsualDropPlacesOut.toFixed(1)} places out.`;
writeFileSync(new URL('docs/pit-wall/model.json', ROOT), `${JSON.stringify(model)}\n`);
writeFileSync(new URL('results/stops.csv', import.meta.url), table(rows));
writeFileSync(new URL('results/scores.csv', import.meta.url), table(scores));
