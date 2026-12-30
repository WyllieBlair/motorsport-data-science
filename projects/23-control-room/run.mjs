// Learns the control room's starting beliefs from 2023 and 2024, then tests its forecasts on 2025 and 2026.
//
// Usage: python ../14-pit-wall-dashboard/fetch.py && node run.mjs [--tune]
// Writes docs/control-room/model.json and results/.

import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { DRY, buildRace, median, snapshot } from '../../docs/pit-wall/engine.js';
import { advise, fitTyres, hindsight, isDry, outlook, simulate, standIn } from '../../docs/control-room/engine.js';

const ROOT = new URL('../../', import.meta.url);
const read = path => JSON.parse(readFileSync(new URL(path, ROOT)));
const mean = v => v.reduce((a, b) => a + b, 0) / v.length;
const sd = v => { const m = mean(v); return Math.sqrt(mean(v.map(x => (x - m) ** 2))); };
const round = (value, digits = 3) => Number(value.toFixed(digits));
const cached = (endpoint, key) => `data/cache/${endpoint}-session_key=${key}.json`;

function season(year) {
  return read(`data/cache/sessions-year=${year}-session_name=Race.json`).filter(s => !s.is_cancelled).flatMap(s => {
    if (['laps', 'stints', 'drivers', 'pit', 'race_control'].some(e => !existsSync(new URL(cached(e, s.session_key), ROOT)))) return [];
    const get = endpoint => read(cached(endpoint, s.session_key));
    const race = buildRace({ laps: get('laps'), stints: get('stints'), drivers: get('drivers'), pits: get('pit'), messages: get('race_control') });
    return isDry(race) ? [{ year, circuit: s.circuit_short_name, race }] : [];
  });
}

// Starting beliefs: how much fuel, tyres and following matter, and how much races differ.
function learn(races) {
  const wall = read('docs/pit-wall/model.json');
  const vague = { circuit_wear: {}, fuel: [-0.055, 0.05], SOFT: [-0.5, 1], MEDIUM: [-0.2, 1], wear: { SOFT: 0.08, MEDIUM: 0.06, HARD: 0.05 },
    wear_sd: 0.1, held: [0.1, 1], place: 0, pace_sd: 3, noise: 0.5, lap_sd: 0.4 };
  const fits = races.map(r => ({ ...r, fit: fitTyres(r.race, r.race.total, r.circuit, { prior: vague }) }));
  const of = f => fits.map(x => f(x.fit) / x.fit.scale), pair = v => [round(median(v), 4), round(sd(v.filter(x => Math.abs(x - median(v)) < 3 * sd(v))), 4)];
  const wear = Object.fromEntries(DRY.map(c => [c, round(median(of(f => f.at[`w${c}`])), 4)]));
  const extra = fits.map(x => ({ circuit: x.circuit, more: mean(DRY.map(c => x.fit.at[`w${c}`] / x.fit.scale - wear[c])) }));
  const by = Object.groupBy(extra, x => x.circuit);
  const circuit_wear = Object.fromEntries(Object.entries(by).map(([c, v]) => [c, round(mean(v.map(x => x.more)) * v.length / (v.length + 1), 4)]));
  const places = fits.flatMap(({ race, fit }) => race.cars.map((c, d) => [c.end[1] ?? Infinity, fit.pace[d] / fit.scale])
    .sort((a, b) => a[0] - b[0]).map(([, p], i) => [i - 9.5, p]));
  const slope = places.reduce((a, [x, y]) => a + x * y, 0) / places.reduce((a, [x]) => a + x * x, 0);
  const residual = fits.flatMap(({ fit }) => fit.rows.map(r => (r.time - fit.at.base - fit.at.fuel * r.lap - (fit.offset[r.tyre] ?? 0)
    - fit.at[`w${r.tyre}`] * r.age - fit.at.held * r.held - fit.pace[r.d]) / fit.scale));
  const longest = {}, any = { SOFT: [], MEDIUM: [], HARD: [] };
  for (const { circuit, race } of races) for (const car of race.cars) car.tyre.forEach((t, n) => {
    if (t === car.tyre[n + 1] && car.age[n + 1] > car.age[n]) return;
    if (!DRY.includes(t)) return;
    any[t].push(car.age[n] / race.total);
    const seen = longest[circuit] ??= {}; seen[t] = Math.max(seen[t] ?? 0, round(car.age[n] / race.total));
  });
  const top = v => { v.sort((a, b) => a - b); return round(v[Math.floor(0.97 * v.length)]); };
  const measured = readFileSync(new URL('projects/07-strategy-simulator/results/measured-2025.csv', ROOT), 'utf8').trim().split('\n').slice(1).map(l => l.split(','));
  const pass = Object.fromEntries(measured.map(m => [m[0], +m[1]]));
  let gone = 0, driven = 0;
  for (const { race } of races) for (const c of race.cars) { const n = c.end.findLastIndex(Number.isFinite); driven += n; gone += +(n < race.total - 4); }
  return {
    learned_from: '2023 and 2024', pit_loss: wall.pit_loss, pit_loss_any: wall.pit_loss_any, caution: wall.caution, sc_rate: wall.sc_rate,
    prior: { fuel: pair(of(f => f.at.fuel)), SOFT: pair(of(f => f.at.SOFT)), MEDIUM: pair(of(f => f.at.MEDIUM)), held: pair(of(f => f.at.held)),
      wear, circuit_wear, wear_sd: round(sd(extra.map(x => x.more - circuit_wear[x.circuit])) , 4), place: round(slope, 4),
      pace_sd: round(sd(places.map(([x, y]) => y - slope * x))), lap_sd: round(sd(residual)), noise: 1 },
    max_stint: { ...longest, any: Object.fromEntries(DRY.map(c => [c, top(any[c])])) },
    pass: { ...pass, any: round(median(Object.values(pass)), 2) }, retire_rate: round(gone / driven, 5),
    rivals: { stop_bias: 0, doubt: 4, lap_sd: 4, pace_drift: 0.15 },
  };
}

// Forecasts for every car a quarter, half and three quarters of the way through a race.
function forecasts(races, model, runs = 200) {
  return races.flatMap(({ year, circuit, race }) => {
    const end = snapshot(race, race.total).rows, final = Object.fromEntries(end.map(r => [r.name, r.position]));
    return [0.25, 0.5, 0.75].flatMap(share => {
      const lap = Math.round(share * race.total), o = outlook(race, lap, null, circuit, model);
      const owed = o.cars.map(c => [c.name, c.clock + (c.state.free ? 0 : o.cost)]).sort((a, b) => a[1] - b[1]).map(([name]) => name);
      return simulate(o, null, model, { runs }).flatMap(f => {
        const car = o.cars.find(c => c.name === f.name), real = race.cars[car.d];
        return final[f.name] ? [{ Year: year, Circuit: circuit, Through: share, Lap: lap, Driver: f.name, Now: car.position, Owed: owed.indexOf(f.name) + 1, Forecast: round(f.mean, 2),
          Low: f.low, High: f.high, Actual: final[f.name], Podium: round(f.podium), StopsForecast: round(f.stops, 2), StopsMade: real.pit.filter(n => n > lap).length }] : [];
      });
    });
  });
}
const score = rows => ({
  Forecasts: rows.length, PlacesOut: round(mean(rows.map(r => Math.abs(r.Forecast - r.Actual))), 2), RunningOrder: round(mean(rows.map(r => Math.abs(r.Now - r.Actual))), 2),
  StopsOwed: round(mean(rows.map(r => Math.abs(r.Owed - r.Actual))), 2),
  InRange: round(mean(rows.map(r => +(r.Low <= r.Actual && r.Actual <= r.High)))), RangeWidth: round(mean(rows.map(r => r.High - r.Low)), 1),
  StopsForecast: round(mean(rows.map(r => r.StopsForecast)), 2), StopsMade: round(mean(rows.map(r => r.StopsMade)), 2),
});

// Hand the team's own calls to the stand-in car from two laps before the first stop, and compare with what happened.
function standIns(races, model) {
  return races.flatMap(({ year, circuit, race }) => {
    const know = hindsight(race, circuit, model), end = snapshot(race, race.total).rows;
    return end.filter(r => !r.down && r.car.pit.length && r.car.pit[0] > 4).flatMap(r => {
      const stops = r.car.pit.map(lap => ({ lap, tyre: r.car.tyre[lap + 1] }));
      const made = standIn(race, r.name, stops, know, model, race.total, stops[0].lap - 1);
      const place = snapshot(made.race, race.total).rows.find(x => x.name === r.name)?.position;
      const out = made.car.end[race.total] - r.car.end[race.total];
      return place && Number.isFinite(out) ? [{ Year: year, Circuit: circuit, Driver: r.name, Stops: stops.length, Real: r.position, StandIn: place, SecondsOut: round(out, 1),
        Caution: +race.periods.some(p => p.end > r.car.end[stops[0].lap - 2]) }] : [];
    });
  });
}
// What the advice said just before each real green flag stop.
function teamCalls(races, model) {
  return races.flatMap(({ year, circuit, race }) => snapshot(race, race.total).rows.filter(r => !r.down).flatMap(({ car }) => car.pit
    .filter(n => n > 5 && n < race.total - 3 && DRY.includes(car.tyre[n + 1])).flatMap(n => {
      const a = advise(race, n - 1, car.name, circuit, model, { runs: 200 }), team = a?.plans.find(p => p.box && p.tyre === car.tyre[n + 1]);
      if (!team || a.status !== 'GREEN' || race.periods.some(p => p.start < car.end[n] && p.end > car.end[n - 1])) return [];
      const stay = a.plans.filter(p => !p.box)[0];
      return [{ Year: year, Circuit: circuit, Driver: car.name, Lap: n, Tyre: team.tyre, Team: round(team.mean, 2), Best: round(a.plans[0].mean, 2),
        BestCall: a.plans[0].box ? `Stop for ${a.plans[0].tyre}` : 'Stay out', GivenUp: round(team.mean - a.plans[0].mean, 2), StayOut: stay ? round(stay.mean, 2) : '' }];
    })));
}

const cell = value => String(value).includes(',') ? `"${value}"` : value;
const table = data => [Object.keys(data[0]).join(','), ...data.map(r => Object.values(r).map(cell).join(','))].join('\n') + '\n';

const past = [2023, 2024].flatMap(season), model = learn(past);
if (process.argv.includes('--tune')) {
  console.log(past.length, 'races'); console.log(JSON.stringify(model.prior), model.max_stint.any, model.retire_rate);
  const tests = JSON.parse(process.argv.at(-1).startsWith('[') ? process.argv.at(-1) : '[{}]');
  for (const t of tests) {
    const m = { ...model, prior: { ...model.prior, ...t.prior }, rivals: { ...model.rivals, ...t.rivals } };
    const rows = forecasts(past, m, 60);
    console.log(JSON.stringify(t), JSON.stringify(score(rows)), [0.25, 0.5, 0.75].map(s => { const x = score(rows.filter(r => r.Through === s)); return `${x.PlacesOut}/${x.RunningOrder}/${x.StopsOwed} ${x.InRange}`; }).join(' | '));
  }
  const s = standIns(past, model); console.log('stand-in', s.length, 'places', mean(s.map(r => Math.abs(r.Real - r.StandIn))), 'sec', median(s.map(r => Math.abs(r.SecondsOut))), 'bias', median(s.map(r => r.SecondsOut)));
  process.exit();
}

const now = [2025, 2026].flatMap(season), rows = forecasts(now, model);
// The same forecasts if the model ignored this race's laps and kept its starting beliefs.
const still = forecasts(now, { ...model, prior: { ...model.prior, noise: 1e3 } });
const groups = [['All', () => true], ...[2025, 2026].map(y => [String(y), r => r.Year === y]),
  ...[[0.25, 'A quarter through'], [0.5, 'Half way'], [0.75, 'Three quarters through']].map(([s, name]) => [name, r => r.Through === s])];
const scores = groups.map(([Group, keep]) => ({ Group, ...score(rows.filter(keep)), NoLearning: score(still.filter(keep)).PlacesOut }));
console.log(past.length, 'races learned from,', now.length, 'tested');
console.table(scores);

// How sure the gain is: resample whole races, because cars in one race are not independent.
const gains = now.map((r, i) => { const v = rows.filter(x => x.Year === r.year && x.Circuit === r.circuit); return mean(v.map(x => Math.abs(x.Now - x.Actual) - Math.abs(x.Forecast - x.Actual))); });
let state = 7; const pick = n => { state = (state * 48271) % 2147483647; return state % n; };
const boot = Array.from({ length: 2000 }, () => mean(gains.map(() => gains[pick(gains.length)]))).sort((a, b) => a - b);
console.log('Gain on the running order, places', round(mean(gains)), 'interval', round(boot[50]), round(boot[1950]), 'races better', gains.filter(g => g > 0).length, 'of', gains.length);

const podium = [[0, 0.1], [0.1, 0.3], [0.3, 0.5], [0.5, 0.7], [0.7, 0.9], [0.9, 1.01]].map(([a, b]) => {
  const v = rows.filter(r => r.Podium >= a && r.Podium < b);
  return { From: a, To: Math.min(b, 1), Forecasts: v.length, Forecast: round(mean(v.map(r => r.Podium))), Happened: round(mean(v.map(r => +(r.Actual <= 3)))) };
});
console.table(podium);
const cars = standIns(now, model), away = cars.map(r => Math.abs(r.Real - r.StandIn));
const stand = { Races: cars.length, PlacesOut: round(mean(away), 2), Same: round(mean(away.map(a => +(a === 0)))), WithinOne: round(mean(away.map(a => +(a <= 1)))),
  MedianSecondsOut: round(median(cars.map(r => Math.abs(r.SecondsOut))), 1), MedianBias: round(median(cars.map(r => r.SecondsOut)), 1) };
console.log('Stand-in', stand);
const team = teamCalls(now, model), near = v => round(mean(v.map(r => +(r.GivenUp <= 0.25))));
console.log('Team calls', team.length, 'within a quarter of a place of the best option', near(team), 'median given up', median(team.map(r => r.GivenUp)),
  'advice was stop', round(mean(team.map(r => +(r.BestCall !== 'Stay out')))));

const all = scores[0];
model.trust = `It learned from ${past.length} dry races in 2023 and 2024. In ${now.length} dry races from 2025 and 2026, its forecast of each car's finish was ${all.PlacesOut.toFixed(1)} places out on average, `
  + `against ${all.RunningOrder.toFixed(1)} for assuming the running order stays the same. Its 80% ranges held the real result ${Math.round(100 * all.InRange)}% of the time.`;
model.stand_in = `Given the team's own stops, the stand-in's finish time was typically ${Math.round(stand.MedianSecondsOut)} seconds out, so treat anything smaller as a draw.`;
writeFileSync(new URL('docs/control-room/model.json', ROOT), `${JSON.stringify(model)}\n`);
for (const [name, data] of Object.entries({ scores, podium, forecasts: rows, 'stand-in': cars, 'team-calls': team })) {
  writeFileSync(new URL(`results/${name}.csv`, import.meta.url), table(data));
}
