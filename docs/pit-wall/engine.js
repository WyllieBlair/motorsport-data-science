// Turns OpenF1 race data into what a strategist would know after each lap.
// Used by the dashboard in the browser and by the backtest in Node, so both run the same code.

export const DRY = ['SOFT', 'MEDIUM', 'HARD'];
export const UNDERCUT_RANGE = 3.5; // seconds: the largest gap the undercut model was fitted on
const HALTED = 3; // a lap this many times the usual length means the race was stopped
const MIN_STOPS = 3; // green stops needed before this race's own pit loss replaces the past one

export const median = values => {
  const v = values.filter(Number.isFinite).sort((a, b) => a - b), n = v.length;
  return n ? (v[(n - 1) >> 1] + v[n >> 1]) / 2 : NaN;
};
const seconds = date => Date.parse(date) / 1000;

// Track status as periods: {kind: 'SC' | 'VSC' | 'RED', start, end}.
export function trackPeriods(messages) {
  const periods = [];
  let open = null;
  const close = time => { if (open) { open.end = time; periods.push(open); open = null; } };
  for (const m of [...messages].sort((a, b) => seconds(a.date) - seconds(b.date))) {
    const text = String(m.message).toUpperCase(), time = seconds(m.date);
    let kind = null;
    if (m.flag === 'RED') kind = 'RED';
    else if (text.includes('DEPLOYED') && /VIRTUAL SAFETY CAR|VSC/.test(text)) kind = 'VSC';
    else if (text.includes('DEPLOYED') && text.includes('SAFETY CAR')) kind = 'SC';
    if (kind) {
      if (open?.kind === kind) continue;
      close(time);
      open = { kind, start: time, end: Infinity };
    } else if (open && (/ENDING|IN THIS LAP/.test(text) || (m.scope === 'Track' && /GREEN|CLEAR/.test(m.flag)))) {
      close(time);
    }
  }
  close(Infinity);
  return periods;
}

export function buildRace({ laps, stints, drivers, pits, messages }) {
  const cars = new Map(drivers.map(d => [d.driver_number, {
    number: d.driver_number, name: d.name_acronym, full: d.full_name, team: d.team_name,
    end: [], time: [], tyre: [], age: [], pit: [],
  }]));
  const sorted = [...laps].sort((a, b) => a.lap_number - b.lap_number);
  for (const lap of sorted) {
    const car = cars.get(lap.driver_number), n = lap.lap_number;
    if (!car) continue;
    const start = lap.date_start ? seconds(lap.date_start) : NaN;
    if (lap.lap_duration) {
      car.time[n] = lap.lap_duration;
      car.end[n] = start + lap.lap_duration;
    }
    // A lap without a time still ended when the next one began.
    if (n > 1 && !Number.isFinite(car.end[n - 1]) && Number.isFinite(start)) car.end[n - 1] = start;
  }
  for (const s of stints) {
    const car = cars.get(s.driver_number);
    if (!car) continue;
    for (let n = s.lap_start; n <= s.lap_end; n++) {
      car.tyre[n] = s.compound;
      car.age[n] = s.tyre_age_at_start + n - s.lap_start + 1;
    }
  }
  for (const p of pits) cars.get(p.driver_number)?.pit.push(p.lap_number);
  const list = [...cars.values()].filter(c => c.end.some(Number.isFinite));
  const total = Math.max(...list.map(c => c.end.findLastIndex(Number.isFinite)));
  return { cars: list, total, periods: trackPeriods(messages), usual: median(list.flatMap(c => c.time)) };
}

const statusAt = (race, time) => race.periods.find(p => p.start <= time && time < p.end)?.kind ?? 'GREEN';
const touched = (race, start, end) => race.periods.some(p => p.start < end && p.end > start);

// The order after a lap, from line crossings up to that point only.
export function snapshot(race, lap) {
  const lead = Math.min(...race.cars.map(c => c.end[lap]).filter(Number.isFinite));
  const until = lead + race.usual; // by now every car on the lead lap has finished it
  const rows = [];
  for (const car of race.cars) {
    let done = Math.min(lap, car.end.length - 1);
    while (done > 0 && !(car.end[done] < until)) done--;
    if (!done) continue;
    const quiet = until - car.end[done];
    if (done < lap && quiet > 2.2 * race.usual && statusAt(race, lead) === 'GREEN') continue; // stopped
    rows.push({
      car, name: car.name, done, down: lap - done, end: car.end[done],
      gap: done === lap ? car.end[lap] - lead : NaN,
      last: car.time[done], tyre: car.tyre[done], age: car.age[done],
      stops: car.pit.filter(n => n < done || (n === done && car.end[done] <= until)).length,
      inPit: car.pit.includes(done),
    });
  }
  rows.sort((a, b) => b.done - a.done || a.end - b.end);
  rows.forEach((row, i) => {
    row.position = i + 1;
    const ahead = rows[i - 1];
    row.interval = ahead && ahead.done === row.done ? row.end - ahead.end : NaN;
  });
  return { lap, lead, rows, status: statusAt(race, lead) };
}

// Time each stop cost: the in lap and out lap against cars that stayed out on the same laps.
export function stopLosses(race, upTo = race.total) {
  const losses = [];
  for (const car of race.cars) {
    for (const lap of car.pit) {
      const two = c => c.time[lap] + c.time[lap + 1];
      if (lap < 2 || lap + 1 > upTo || !Number.isFinite(two(car))) continue;
      const others = race.cars.filter(c => c !== car && !c.pit.some(n => Math.abs(n - lap) <= 1)).map(two);
      if (others.filter(Number.isFinite).length < 3) continue;
      const loss = two(car) - median(others), start = car.end[lap] - car.time[lap];
      if (loss > HALTED * race.usual || race.periods.some(p => p.kind === 'RED' && p.start < car.end[lap + 1] && p.end > start)) continue;
      losses.push({ car, lap, loss, status: statusAt(race, car.end[lap]), green: !touched(race, start, car.end[lap + 1]) });
    }
  }
  return losses;
}

// Expected cost of a stop now: past races at first, then this race's own stops.
export function pitLoss(race, lap, circuit, model, status = 'GREEN') {
  const seen = stopLosses(race, lap).filter(s => s.green).map(s => s.loss);
  const green = seen.length >= MIN_STOPS ? median(seen) : model.pit_loss[circuit] ?? model.pit_loss_any;
  return green * (status === 'SC' ? model.sc_share : status === 'VSC' ? model.vsc_share : 1);
}

// What the chance that a rival stops on the same lap is based on.
export const stopFeatures = (rival, me, model) => [1, Math.min(1.25, (rival.age || 0) / (model.stints[rival.tyre] ?? 20)),
  rival.stops === 0 ? 1 : 0, Math.abs(rival.gap - me.gap) < 4 ? 1 : 0];
export const logistic = z => 1 / (1 + Math.exp(-z));
export const dot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);

// Where a car would come out if it stopped on the next lap. `ahead` and `behind` take the
// order as it stands. `position` and the 80% range also allow for rivals stopping on the
// same lap, and for the stop costing more or less than expected.
export function rejoin(view, name, loss, model) {
  const me = view.rows.find(r => r.name === name);
  if (!me || !Number.isFinite(me.gap)) return null;
  const gap = me.gap + loss;
  const others = view.rows.filter(r => r !== me && Number.isFinite(r.gap));
  const ahead = others.filter(r => r.gap <= gap).at(-1), behind = others.find(r => r.gap > gap);
  let mean = 1, places = [1]; // places[n]: chance that n cars are in front
  for (const r of others) {
    const canStop = view.status === 'GREEN' && !r.inPit && r.gap > me.gap - UNDERCUT_RANGE;
    const stays = canStop ? 1 - logistic(dot(stopFeatures(r, me, model), model.stop_weights)) : 1;
    const inFront = stays * logistic(1.7 * (gap - r.gap) / model.loss_spread);
    mean += inFront;
    places = [...places, 0].map((p, n) => p * (1 - inFront) + (places[n - 1] ?? 0) * inFront);
  }
  const at = share => { let sum = 0; return 1 + places.findIndex(p => (sum += p) >= share); };
  return {
    gap, position: Math.round(mean), best: at(0.1), worst: at(0.9),
    ahead: ahead && { name: ahead.name, by: gap - ahead.gap },
    behind: behind && { name: behind.name, by: behind.gap - gap },
  };
}

// Chance that a car `gap` seconds behind gets ahead by stopping `wait` laps earlier.
export function undercutChance(gap, model, wait = 1) {
  if (!(gap >= 0 && gap <= UNDERCUT_RANGE)) return null;
  return logistic(dot([1, gap, wait], model.undercut.weights));
}

export const safetyCarChance = (model, laps) => 1 - (1 - model.sc_rate) ** laps;

// Average of a car's last few laps, leaving out pit laps and any lap that was not green.
export function recentPace(race, name, lap, count = 3) {
  const car = race.cars.find(c => c.name === name), times = [];
  for (let n = lap; n > 1 && n > lap - 8 && times.length < count; n--) {
    if (!Number.isFinite(car.time[n]) || car.pit.includes(n) || car.pit.includes(n - 1)) continue;
    if (!touched(race, car.end[n] - car.time[n], car.end[n])) times.push(car.time[n]);
  }
  return times.length === count ? times.reduce((a, b) => a + b) / count : NaN;
}
