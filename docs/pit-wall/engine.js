// Turns OpenF1 race data into what a strategist would know after each lap.
// Used by the dashboard in the browser and by the backtest in Node, so both run the same code.

export const DRY = ['SOFT', 'MEDIUM', 'HARD'];
export const UNDERCUT_RANGE = 3.5; // seconds: the largest gap the undercut model was fitted on
const HALTED = 3; // a lap this many times the usual length means the race was stopped
const TRAFFIC = 3; // seconds: a car this close in front after a stop is in the way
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
    // From 2026 only the text says that a race is stopped, not the flag.
    if (m.flag === 'RED' || text.startsWith('RED FLAG')) kind = 'RED';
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

// Time penalties as race control announced them: {number, seconds, time}.
export function penalties(messages) {
  return messages.flatMap(m => {
    const text = String(m.message).toUpperCase(), found = /(\d+) SECOND TIME PENALTY FOR CAR (\d+)/.exec(text);
    return found && !text.includes('PENALTY SERVED') ? [{ number: +found[2], seconds: +found[1], time: seconds(m.date) }] : [];
  });
}

// Tells which pit lane trips kept the same tyres. OpenF1 starts a stint on every trip, but tyre age
// carries on. Where the garages are past the finish line, that stint starts a lap before the trip,
// so the usual difference in the race is found first. A trip with no matching stint is a stop.
export function keptTyres(stints, pits) {
  const ends = new Map(), last = new Map();
  for (const s of [...stints].sort((a, b) => a.lap_start - b.lap_start)) {
    const before = last.get(s.driver_number), fitted = s.lap_start - s.tyre_age_at_start;
    if (before) ends.set(`${s.driver_number} ${before.lap_end}`, before.compound === s.compound && before.fitted === fitted);
    last.set(s.driver_number, { ...s, fitted });
  }
  const at = (p, k) => ends.get(`${p.driver_number} ${p.lap_number + k}`);
  const matches = k => pits.filter(p => at(p, k) !== undefined).length;
  const order = [0, -1, 1].sort((a, b) => matches(b) - matches(a));
  return p => order.map(k => at(p, k)).find(v => v !== undefined) ?? false;
}

export function buildRace({ laps, stints, drivers, pits, messages }) {
  const cars = new Map(drivers.map(d => [d.driver_number, {
    number: d.driver_number, name: d.name_acronym, full: d.full_name, team: d.team_name,
    end: [], time: [], tyre: [], age: [], pit: [], visits: [], penalties: [],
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
  const periods = trackPeriods(messages);
  const kept = keptTyres(stints, pits);
  for (const p of pits) {
    const car = cars.get(p.driver_number), n = p.lap_number;
    if (!car) continue;
    // Behind a safety car the whole field can be sent through the pit lane. That is not a stop.
    // `visits` also has pit lane trips under green without new tyres, such as for a penalty.
    const slow = periods.some(q => q.start <= car.end[n] && car.end[n] < q.end);
    if (!kept(p)) car.pit.push(n);
    if (!kept(p) || !slow) car.visits.push(n);
  }
  for (const p of penalties(messages)) cars.get(p.number)?.penalties.push(p);
  const list = [...cars.values()].filter(c => c.end.some(Number.isFinite));
  const total = Math.max(...list.map(c => c.end.findLastIndex(Number.isFinite)));
  // When each lap was first completed, by whoever was leading.
  const first = Array.from({ length: total + 1 }, (_, n) => Math.min(...list.map(c => c.end[n]).filter(Number.isFinite)));
  return { cars: list, total, first, periods, usual: median(list.flatMap(c => c.time)) };
}

const statusAt = (race, time) => race.periods.find(p => p.start <= time && time < p.end)?.kind ?? 'GREEN';
const touched = (race, start, end) => race.periods.some(p => p.start < end && p.end > start);

// Seconds of time penalty announced by then and not yet served. They are served at the next stop.
const owed = (car, done, time) => car.penalties
  .filter(p => p.time <= time && !car.visits.some(n => n <= done && car.end[n] > p.time))
  .reduce((sum, p) => sum + p.seconds, 0);

// The order after a lap, from line crossings up to that point only.
export function snapshot(race, lap) {
  const lead = race.first[lap];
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
      // The same for lapped cars, over the laps they have done. One that is overdue is at least this late.
      behind: done === lap ? car.end[lap] - lead : Math.max(car.end[done] - race.first[done], until - race.first[done + 1]),
      penalty: owed(car, done, lead),
      last: car.time[done], tyre: car.tyre[done], age: car.age[done],
      stops: car.pit.filter(n => n < done || (n === done && car.end[done] <= until)).length,
      inPit: car.visits.includes(done),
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
      const others = race.cars.filter(c => c !== car && !c.visits.some(n => Math.abs(n - lap) <= 1)).map(two);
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
  return green * (model.caution[status]?.share ?? 1);
}

// What the chance that a rival stops on the same lap is based on.
export const stopFeatures = (rival, me, model) => [1, Math.min(1.25, (rival.age || 0) / (model.stints[rival.tyre] ?? 20)),
  rival.stops === 0 ? 1 : 0, Math.abs(rival.behind - me.behind) < 4 ? 1 : 0];
export const logistic = z => 1 / (1 + Math.exp(-z));
export const dot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);

// Where a car would come out if it stopped on the next lap. `ahead` and `behind` take the
// order as it stands. `position` and the 80% range also allow for rivals stopping on the
// same lap, and for the stop costing more or less than expected. Rivals stop far more often
// under a safety car, so `status` can also ask what happens if one comes out now.
export function rejoin(view, name, loss, model, status = view.status) {
  const me = view.rows.find(r => r.name === name);
  if (!me || !Number.isFinite(me.behind)) return null;
  const { weights, spread } = model.caution[status] ?? { weights: model.stop_weights, spread: model.loss_spread };
  const gap = me.behind + loss;
  const others = view.rows.filter(r => r !== me && Number.isFinite(r.behind)).sort((a, b) => a.behind - b.behind);
  const ahead = others.filter(r => r.behind <= gap).at(-1), behind = others.find(r => r.behind > gap);
  let mean = 1, places = [1]; // places[n]: chance that n cars are in front
  for (const r of others) {
    const canStop = !r.inPit && r.behind > me.behind - UNDERCUT_RANGE;
    const stays = canStop ? 1 - logistic(dot(stopFeatures(r, me, model), weights)) : 1;
    const inFront = stays * logistic(1.7 * (gap - r.behind) / spread);
    mean += inFront;
    places = [...places, 0].map((p, n) => p * (1 - inFront) + (places[n - 1] ?? 0) * inFront);
  }
  const at = share => { let sum = 0; return 1 + places.findIndex(p => (sum += p) >= share); };
  return {
    gap, position: Math.round(mean), best: at(0.1), worst: at(0.9),
    ahead: ahead && { name: ahead.name, by: gap - ahead.behind },
    behind: behind && { name: behind.name, by: behind.behind - gap },
  };
}

// The car just in front on the road after a stop, if it is on a different lap.
export function lapTraffic(view, name, gap, usual) {
  const near = view.rows.filter(r => r.name !== name && Number.isFinite(r.behind) && Math.abs(gap - r.behind) > usual / 2)
    .map(r => ({ name: r.name, by: (((gap - r.behind) % usual) + usual) % usual }))
    .sort((a, b) => a.by - b.by)[0];
  return near && near.by <= TRAFFIC ? near : null;
}

// Chance that a car `gap` seconds behind gets ahead by stopping first, if the rival answers within
// a few laps. `penalty` is any time penalty the car has to serve, less the rival's.
export function undercutChance(gap, model, penalty = 0) {
  if (!(gap >= 0 && gap <= UNDERCUT_RANGE)) return null;
  return logistic(dot([1, gap + penalty], model.undercut.weights_before));
}

// Chance of a safety car or virtual safety car in the next laps, after lap 1.
export const cautionChance = (rate, laps) => 1 - (1 - rate) ** laps;

// Average of a car's last few laps, leaving out pit laps and any lap that was not green.
export function recentPace(race, name, lap, count = 3) {
  const car = race.cars.find(c => c.name === name), times = [];
  for (let n = lap; n > 1 && n > lap - 8 && times.length < count; n--) {
    if (!Number.isFinite(car.time[n]) || car.visits.includes(n) || car.visits.includes(n - 1)) continue;
    if (!touched(race, car.end[n] - car.time[n], car.end[n])) times.push(car.time[n]);
  }
  return times.length === count ? times.reduce((a, b) => a + b) / count : NaN;
}
