// One Formula 1 car round a hilly Interlagos, and a race made of its laps. No page code here, so Node can test and fit it.
//
// The car has two axles. In a corner, under braking and on the throttle, whichever axle runs out of grip first sets the limit,
// so moving downforce or braking from one end to the other can cost time even when the total stays the same.
import { wing } from '../aero-setup/engine.js';
import { bestPlan, tyreLoss } from '../stops/engine.js';

const G = 9.81, TOP = 125, WRAP = (i, n) => ((i % n) + n) % n;

// Fixed by the rules or the size of the car. Marked "assumed" where no source gives it.
export const SIZE = {
  wheelbase: 3.6,      // m, the longest allowed from 2022 to 2025
  front: 0.4525,       // share of the weight on the front axle: the 2022 rules leave it only 0.445 to 0.460
  height: 0.3,         // m, centre of mass above the road (Limebeer, Perantoni and Rao, 2014)
  frontWing: 1.0,      // m ahead of the front axle, and the same for the rear wing behind the rear one, both roughly
  rearWing: 0.55,
  frontShare: 0.25,    // of all the downforce comes from the front wing, assumed
};
export const SETUP = { front: 4, height: 0.25, rear: 10, brakes: 0.56, fuel: 10, tyre: 'SOFT' };
const SECTION = { camber: 0.04, thickness: 0.12 };

// --- The track -------------------------------------------------------------------------------------------------

const bell = (values, width) => { // average round the lap, with a bell-shaped weight `width` points wide
  const n = values.length, reach = Math.ceil(4 * width), w = Array.from({ length: 2 * reach + 1 }, (_, k) => Math.exp(-0.5 * ((k - reach) / width) ** 2)), sum = w.reduce((a, b) => a + b);
  return Float64Array.from({ length: n }, (_, i) => w.reduce((s, v, k) => s + v * values[WRAP(i + k - reach, n)], 0) / sum);
};

// The racing line as the car feels it: how far to the next point, how tight the bend and how steep the hill.
// Crests are left out: the heights are not fine enough, and adding them made the speed on real laps worse (see the project page).
export function buildTrack(circuit, { hills = true } = {}) {
  const { middle, line, height } = circuit, n = middle.length;
  const left = middle.map((_, i) => { const a = middle[WRAP(i - 1, n)], b = middle[WRAP(i + 1, n)], long = Math.hypot(b[0] - a[0], b[1] - a[1]); return [-(b[1] - a[1]) / long, (b[0] - a[0]) / long]; });
  const points = middle.map(([x, y], i) => [x + line[i] * left[i][0], y + line[i] * left[i][1]]);
  const step = Float64Array.from(points, (p, i) => { const q = points[(i + 1) % n]; return Math.hypot(q[0] - p[0], q[1] - p[1]); });
  const bend = Float64Array.from(points, (p, i) => {
    const a = points[WRAP(i - 1, n)], b = points[(i + 1) % n], back = [p[0] - a[0], p[1] - a[1]], out = [b[0] - p[0], b[1] - p[1]];
    return 2 * (back[0] * out[1] - back[1] * out[0]) / (Math.hypot(...back) * Math.hypot(...out) * Math.hypot(b[0] - a[0], b[1] - a[1]));
  });
  const level = bell(height, 4), slope = new Float64Array(n);
  if (hills) for (let i = 0; i < n; i++) slope[i] = (level[(i + 1) % n] - level[i]) / step[i];
  return { n, step, bend: bell(bend, 8 / circuit.step), slope, flap: Uint8Array.from(circuit.flap), density: circuit.density, start: circuit.start, points };
}

// --- The air --------------------------------------------------------------------------------------------------

// The rear wing by standard wing theory, as a flat span with end plates. How hard it works to begin with is set by the drag real cars lose with the flap open.
const REAR = { area: 0.4, aspect: 2.5 * (1 + 1.9 * 0.6), efficiency: 0.9 };
const pull = drag => Math.sqrt(drag / REAR.area * Math.PI * REAR.aspect * REAR.efficiency);

// Downforce and drag for a set-up: m2 pressing on each axle, and m2 of drag with the flap shut and open.
// `section` is wing()'s answer for the front wing and `usual` the same for the starting set-up.
export function aero(car, setup, section, usual) {
  const { wheelbase: L, frontWing, rearWing, front, frontShare } = SIZE;
  const shed = car.drag * (1 - car.openDrag), rearWas = pull(shed), gain = 2 * Math.PI / (1 + 2 / REAR.aspect) * Math.PI / 180;
  const rearNow = rearWas + gain * (setup.rear - SETUP.rear), rearMore = REAR.area * (rearNow - rearWas);
  const wingWas = frontShare * car.downforce, size = wingWas / usual.downforce, wingMore = size * (section.downforce - usual.downforce);
  const drop = REAR.area * (rearNow ** 2 - rearWas ** 2) / (Math.PI * REAR.aspect * REAR.efficiency);
  const drag = car.drag + drop + size * (section.drag - usual.drag);
  // A wing ahead of the front axle lifts the rear a little as it presses the front, and the other way round.
  const nose = front * car.downforce + wingMore * (1 + frontWing / L) - rearMore * rearWing / L;
  const tail = (1 - front) * car.downforce - wingMore * frontWing / L + rearMore * (1 + rearWing / L);
  return { nose, tail, total: nose + tail, share: nose / (nose + tail), drag, open: drag - shed - drop };
}

// --- One lap --------------------------------------------------------------------------------------------------

export const LIMITS = ['Engine power', 'Front grip', 'Rear grip', 'Brakes', 'Rear grip, on the throttle'];

// Drives the lap as fast as the car allows. Returns speed (m/s) and what held the car back at each point, and the time at each point from the start line.
export function drive(track, car, air, { mass, brakes, grip = 1, traction = 1, flap = true }) {
  const { n, step, bend, slope, density } = track, { wheelbase: L, front: f, height: h } = SIZE;
  const mu = car.grip * grip, r = 1 - f, q = density / 2, lift = h / L, square = new Float64Array(n), limit = new Uint8Array(n), held = new Uint8Array(n);
  for (let i = 0; i < n; i++) { // the fastest each axle could go round this bend
    const k = Math.abs(bend[i]), flat = G / Math.hypot(1, slope[i]);
    const most = (share, press) => { const spare = share * mass * k - mu * q * press; return spare > 0 ? mu * share * mass * flat / spare : TOP ** 2; };
    const a = most(f, air.nose), b = most(r, air.tail);
    square[i] = Math.min(a, b, TOP ** 2); held[i] = a < b ? 1 : 2; limit[i] = held[i];
  }
  const axles = (v2, i) => { // weight on each axle before the car pitches, and the sideways force each must give
    const down = mass * G, side = mass * v2 * Math.abs(bend[i]);
    return [f * down + q * air.nose * v2, r * down + q * air.tail * v2, f * side, r * side];
  };
  const spare = (load, side) => Math.sqrt(Math.max((mu * load) ** 2 - side * side, 0));
  const pulls = (v2, i) => q * (flap && track.flap[i] ? air.open : air.drag) * v2 + mass * G * slope[i];
  let start = 0;
  for (let i = 1; i < n; i++) if (square[i] < square[start]) start = i;
  for (let turn = 0; turn < 3; turn++) {
    const before = square[start];
    for (let j = start; j < start + n; j++) {
      const a = j % n, b = (j + 1) % n, v2 = square[a], [, rear, , side] = axles(v2, a), engine = car.power / Math.sqrt(v2);
      let push = 0;
      for (let k = 0; k < 3; k++) push = car.traction * traction * spare(rear + Math.max(push - pulls(v2, a), 0) * lift, side); // squatting loads the driven wheels
      const next = v2 + 2 * step[a] * (Math.min(engine, push) - pulls(v2, a)) / mass;
      if (next < square[b]) { square[b] = Math.max(next, 1); limit[b] = engine < push ? 0 : 4; }
    }
    for (let j = start + n; j > start; j--) {
      const a = j % n, b = (j - 1) % n, v2 = square[a], [front, rear, sf, sr] = axles(v2, a);
      let stop = 0, locks = 1;
      for (let k = 0; k < 4; k++) { // braking tips weight on to the front, which changes what each end can take
        const shift = stop * lift, one = spare(front + shift, sf) / brakes, two = spare(Math.max(rear - shift, 0), sr) / (1 - brakes);
        locks = one < two ? 1 : 2; stop = car.braking * Math.min(one, two);
      }
      const next = v2 + 2 * step[b] * (stop + pulls(v2, b)) / mass;
      if (next < square[b]) { square[b] = next; limit[b] = 3; held[b] = locks; }
    }
    if (before === square[start]) break;
  }
  const speed = Float64Array.from(square, Math.sqrt), time = new Float64Array(n + 1);
  for (let i = 0; i < n; i++) time[i + 1] = time[i] + 2 * step[i] / (speed[i] + speed[(i + 1) % n]);
  return { speed, time, limit, held, lap: time[n] };
}

// --- The set-up ------------------------------------------------------------------------------------------------

export const frontWing = (wings, setup) => wing(wings, setup.height, setup.front, SECTION.camber, SECTION.thickness);

// A lap with a set-up. `section` can be passed in when the front wing has not moved.
export function lapOf(model, track, setup, section, extra = {}) {
  const air = aero(model.car, setup, section, model.usual);
  return { ...drive(track, model.car, air, { mass: model.car.dry + setup.fuel, brakes: setup.brakes, grip: 1 + (model.tyres[setup.tyre] ?? 0), ...extra }), air };
}

// The front wing between the solved settings, or null where the air finds no steady answer.
export function sectionAt(model, { front, height }) {
  const { fronts, heights, answers } = model.sections, cell = (list, v) => { const i = Math.min(Math.max(list.findLastIndex(x => x <= v), 0), list.length - 2); return [i, (v - list[i]) / (list[i + 1] - list[i])]; };
  const [i, a] = cell(heights, height), [j, b] = cell(fronts, front), corners = [[i, j, (1 - a) * (1 - b)], [i, j + 1, (1 - a) * b], [i + 1, j, a * (1 - b)], [i + 1, j + 1, a * b]].filter(c => c[2] > 1e-9);
  if (corners.some(([y, x]) => !answers[y][x])) return null;
  const mix = k => corners.reduce((s, [y, x, w]) => s + w * answers[y][x][k], 0);
  return { downforce: mix(0), drag: mix(1) };
}

// The pedals the lap needs: throttle as a share of the engine's force at that speed, brake as a share of the most the car could brake in a straight line.
// These undo the two passes in drive(), at the same speeds, so flat out on the engine gives exactly 1. `options` takes what lapOf's `extra` takes.
export function pedals(track, model, run, setup, options = {}) {
  const { car } = model, { nose, tail, drag, open } = run.air, { speed } = run, { n, step, slope, density } = track;
  const { mass = car.dry + setup.fuel, brakes = setup.brakes, grip = 1 + (model.tyres[setup.tyre] ?? 0), flap = true } = options;
  const mu = car.grip * grip, q = density / 2, f = SIZE.front, lift = SIZE.height / SIZE.wheelbase, throttle = new Float64Array(n), brake = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const v2 = speed[i] ** 2, after = speed[(i + 1) % n] ** 2, gain = mass * (after - v2) / (2 * step[i]), air = q * (flap && track.flap[i] ? open : drag), hill = mass * G * slope[i];
    const push = gain + air * v2 + hill, stop = -(gain + air * after + hill);
    if (push > 0) throttle[i] = Math.min(push * speed[i] / car.power, 1);
    else if (stop > 0) {
      const front = f * mass * G + q * nose * after, rear = (1 - f) * mass * G + q * tail * after;
      let most = 0;
      for (let k = 0; k < 4; k++) most = car.braking * mu * Math.min((front + most * lift) / brakes, Math.max(rear - most * lift, 0) / (1 - brakes));
      brake[i] = Math.min(stop / most, 1);
    }
  }
  return { throttle, brake };
}

// What the air does at any speed (m/s), in newtons: downforce on each axle and in all, drag, the front's share and downforce for each newton of drag.
export function forces(model, track, setup, section, speed, flap = false) {
  const air = aero(model.car, setup, section, model.usual), press = track.density / 2 * speed ** 2, drag = press * (flap ? air.open : air.drag);
  return { front: press * air.nose, rear: press * air.tail, drag, total: press * air.total, balance: air.share, efficiency: air.total / (flap ? air.open : air.drag) };
}

// What a race adds: half a tank on average, no open flap and a pace that looks after the tyres.
export const raceTrim = model => ({ flap: false, grip: model.race.grip });
export const RANGE = { front: [1, 7, 0.5], height: [0.12, 0.45, 0.01], rear: [4, 16, 1], brakes: [0.5, 0.7, 0.01] };

// `race` is true for a dry race, or what one wet lap passes to lapOf.
// Tries small moves of each slider, and of both wings together, and keeps whatever is quicker until nothing is.
export function quickestSetup(model, track, from, race) {
  const half = race === true, extra = half ? raceTrim(model) : race || {};
  const time = s => { const section = sectionAt(model, s); return section ? lapOf(model, track, half ? { ...s, fuel: model.race.fuel / 2 } : s, section, extra).lap : Infinity; };
  const moves = [...Object.keys(RANGE).map(k => ({ [k]: 1 })), { front: 1, rear: 1 }, { front: 1, rear: 2 }, { front: 1, height: 2 }, { front: 1, height: -2 }, { height: 2, brakes: 1 }, { rear: 1, brakes: 1 }];
  const start = time(from); let setup = { ...from }, best = start;
  for (const size of [4, 2, 1]) for (let found = true; found;) {
    found = false;
    for (const move of moves) for (const way of [1, -1]) {
      const next = { ...setup };
      for (const [k, v] of Object.entries(move)) { const [low, high, step] = RANGE[k]; next[k] = +Math.min(Math.max(setup[k] + way * size * v * step, low), high).toFixed(3); }
      const t = time(next);
      if (t < best - 1e-4) { setup = next; best = t; found = true; }
    }
  }
  return { setup, lap: best, saved: start - best };
}

// Where a car is after some seconds of this lap, as a place on the track counted from the track's first point, and the other way round.
// Places are not quite evenly spaced, so each car's speed in places a second is taken at both ends of a piece and eased between them. Otherwise it would jolt at every place.
function piece(run, i) {
  const { time, speed } = run, n = time.length - 1, long = k => (time[k + 1] - time[k]) * (speed[k] + speed[(k + 1) % n]) / 2, a = long(i), took = time[i + 1] - time[i];
  const first = 2 * speed[i] / (long((i + n - 1) % n) + a) * took, last = 2 * speed[(i + 1) % n] / (a + long((i + 1) % n)) * took;
  return { took, share: u => u * (first + u * (3 - 2 * first - last + u * (first + last - 2))), pace: u => first + u * (2 * (3 - 2 * first - last) + 3 * u * (first + last - 2)) };
}
export function placeAt(run, seconds) {
  const { time } = run, n = time.length - 1, laps = Math.floor(seconds / run.lap), left = seconds - laps * run.lap;
  let low = 0, high = n;
  while (high - low > 1) { const middle = (low + high) >> 1; if (time[middle] <= left) low = middle; else high = middle; }
  const { took, share } = piece(run, low);
  return laps * n + low + share((left - time[low]) / took);
}
export function timeAt(run, place) {
  const n = run.time.length - 1, laps = Math.floor(place / n), at = place - laps * n, i = Math.floor(at), part = at - i;
  let u = part;
  if (part) { const { share, pace } = piece(run, i); for (let k = 0; k < 4; k++) u -= (share(u) - part) / pace(u); }
  return laps * run.lap + run.time[i] + u * (run.time[i + 1] - run.time[i]);
}

// --- The race --------------------------------------------------------------------------------------------------

// Lap times for any fuel and any loss of grip, from a small grid of whole laps, because a race is 71 of them.
export function raceCar(model, track, setup, section) {
  const fuels = [0, 55, 110], grips = [-0.09, -0.045, 0, 0.02], r = model.race;
  const table = fuels.map(fuel => grips.map(g => lapOf(model, track, { ...setup, fuel }, section, { flap: false, grip: r.grip * (1 + g) }).lap));
  const spot = (list, v) => { const i = Math.min(Math.max(list.findIndex(x => x > v) - 1, 0), list.length - 2), k = v >= list.at(-1) ? list.length - 2 : i; return [k, (v - list[k]) / (list[k + 1] - list[k])]; };
  return (fuel, g) => { const [i, a] = spot(fuels, fuel), [j, b] = spot(grips, g); return (1 - a) * ((1 - b) * table[i][j] + b * table[i][j + 1]) + a * ((1 - b) * table[i + 1][j] + b * table[i + 1][j + 1]); };
}

export const fuelOn = (race, lap) => race.fuel * (1 - (lap - 0.5) / race.laps); // kg half way round a lap
export const wornGrip = (race, tyre, age) => race.offset[tyre] - race.wear[tyre] * age;

// Every lap of a race with this plan: {tyres, stops}, where a stop is made at the end of that lap.
export function runRace(model, time, plan) {
  const { race } = model, laps = [];
  let age = 0, stint = 0, total = 0;
  for (let lap = 1; lap <= race.laps; lap++) {
    const tyre = plan.tyres[stint], grip = wornGrip(race, tyre, ++age), fuel = fuelOn(race, lap), seconds = time(fuel, grip), pits = plan.stops[stint] === lap;
    total += seconds + (pits ? race.pitLoss : 0);
    laps.push({ lap, tyre, age, fuel, grip: race.grip * (1 + grip), seconds, total, pits });
    if (pits) { stint++; age = 0; }
  }
  return { laps, total };
}

// A race that really happened in the rain, lap by lap. `real` is one of the races in rain.json: the grip that the real cars' lap times show on each lap, for
// each tyre. It is replayed from lap 2, because the first lap can't be measured, and laps behind a safety car take the time they really took.
export const wetRoad = (track, { from, bend }) => { const own = Float64Array.from(track.bend); own.set(bend, from); return { ...track, bend: own }; };
export function wetCar(model, road, setup, section, traction) {
  const fuels = [0, 55, 110], grips = { SOFT: [0.66, 0.71, 0.77, 0.83, 0.89, 0.96], INTERMEDIATE: [0.52, 0.56, 0.6, 0.65, 0.7, 0.76] };
  const tables = Object.fromEntries(Object.entries(grips).map(([tyre, list]) => [tyre, fuels.map(fuel => list.map(grip => lapOf(model, road, { ...setup, fuel }, section, { flap: false, grip, traction: tyre === 'SOFT' ? 1 : traction }).lap))]));
  const spot = (list, v) => { const i = Math.min(Math.max(list.findLastIndex(x => x <= v), 0), list.length - 2); return [i, (v - list[i]) / (list[i + 1] - list[i])]; };
  return (tyre, fuel, grip) => { const t = tables[tyre], [i, a] = spot(fuels, fuel), [j, b] = spot(grips[tyre], grip), row = k => (1 - b) * t[k][j] + b * t[k][j + 1]; return (1 - a) * row(i) + a * row(i + 1); };
}
export function replay(model, time, real, plan) {
  const laps = [];
  let age = 0, stint = 0, total = 0;
  for (const { lap, neutral, seconds: taken, SOFT, INTERMEDIATE } of real.laps) {
    const tyre = plan.tyres[stint], fuel = fuelOn(model.race, lap), pits = plan.stops[stint] === lap, fresh = { SOFT, INTERMEDIATE }[tyre];
    age++;
    if (!neutral && !fresh) return null; // nobody drove this tyre on this lap, so there is nothing to go on
    let grip = null, seconds = taken;
    if (!neutral) {
      const wear = tyre === 'SOFT' ? real.wear * age : 0, slope = (time(tyre, fuel, fresh - 0.02) - time(tyre, fuel, fresh + 0.02)) / 0.04;
      grip = fresh - wear / slope; seconds = time(tyre, fuel, grip);
    }
    total += seconds + (pits ? real.stop : 0);
    laps.push({ lap, tyre, age, fuel, grip, seconds, total, pits, neutral });
    if (pits) { stint++; age = 0; }
  }
  return { laps, total };
}

export const quickestPlan = (circuit, stops) => bestPlan(circuit, { lap: 0, tyre: null, age: 0, free: false, safetyCar: false }, stops);
export { tyreLoss };
