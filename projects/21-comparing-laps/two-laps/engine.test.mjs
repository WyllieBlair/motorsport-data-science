import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { compare, gridOf, interp } from '../../../docs/lap-comparison/engine.js';
import { lineUp, readLap } from '../../../docs/lap-comparison/garage61.js';
import { readFeed, rebuild, shared } from '../../../docs/lap-comparison/openf1.js';

const near = (a, b, within, what) => assert.ok(Math.abs(a - b) <= within, `${what ?? ''} ${a} is not within ${within} of ${b}`);

// A lap round a ring of `length` metres with three corners, each given as [place, slowest speed, metres of braking].
const LENGTH = 3000, PLACES = [700, 1500, 2300];
function drive(corners) {
  const s = Array.from({ length: LENGTH + 1 }, (_, i) => i), speed = s.map(() => 70), brake = s.map(() => 0), throttle = s.map(() => 1);
  for (const [at, low, zone] of corners) {
    for (const i of s) {
      const x = i - at;
      if (x < -zone || x > 300) continue;
      speed[i] = x < 0 ? Math.sqrt(low ** 2 + (4900 - low ** 2) * -x / zone) : Math.sqrt(low ** 2 + (4900 - low ** 2) * x / 300);
      if (x < 0) { brake[i] = 0.8; throttle[i] = 0; } else if (x < 40) throttle[i] = x / 40;
    }
  }
  const time = [0];
  for (let i = 1; i <= LENGTH; i++) time.push(time[i - 1] + 2 / (speed[i] + speed[i - 1]));
  return { s, speed, brake, throttle, time, seconds: time.at(-1) };
}
const good = drive(PLACES.map(p => [p, 30, 120]));
// Slower through the second corner, earlier braking for the third, and a little quicker through the first.
const poor = drive([[700, 31, 120], [1500, 24, 120], [2300, 30, 150]]);
const between = (lap, a, b) => lap.time[b] - lap.time[a];

function csv(lap, { extra = [], place = 3, scale = 1, first = 0.0007 } = {}) {
  const rows = ['Speed,LapDistPct,Lat,Lon,Brake,Throttle,SteeringWheelAngle,ABSActive,PositionType'];
  for (let t = first; t < lap.seconds; t += 1 / 60) {
    const [d] = interp([t], lap.time, lap.s), at = channel => interp([d], lap.s, lap[channel])[0], angle = 2 * Math.PI * d / LENGTH;
    const radius = LENGTH / 2 / Math.PI / 6371000 * 180 / Math.PI;
    rows.push([at('speed'), d / LENGTH, radius * Math.sin(angle), radius * Math.cos(angle), at('brake') * scale, at('throttle') * scale, 0, 'false', place].join(','));
  }
  return [...rows, ...extra].join('\n');
}

test('simulator laps give back the true lap time and the time lost at each corner', () => {
  const laps = [readLap(csv(poor), 'poor'), readLap(csv(good, { first: 0.013 }), 'good')];
  near(laps[0].seconds, poor.seconds, 0.002);
  near(laps[1].seconds, good.seconds, 0.002);
  const { grid, laps: both, shape } = lineUp(...laps), result = compare(...both, grid);
  assert.equal(result.fast.name, 'good');
  assert.equal(shape.length, grid.length);
  assert.deepEqual(result.corners.map(c => c.number), [1, 2, 3]);
  assert.deepEqual(result.worst.map(c => c.number), [2, 3]); // the first corner was a gain
  for (const c of result.corners) {
    const [a, b] = [c.start, c.end].map(i => Math.round(grid[i]));
    near(c.lost, between(poor, a, b) - between(good, a, b), 0.004, `corner ${c.number}`);
    near(grid[c.slowest], PLACES[c.number - 1], 4);
  }
  near(result.corners.reduce((s, c) => s + c.lost, 0), result.gap, 1e-9);
  const third = result.corners[2];
  near(third.slow.brakePoint - third.fast.brakePoint, 30, 2.5);
  near(third.slow.brakePeak, 80, 0.5);
  near(third.fast.fullThrottle, 38, 4);
  near(result.corners[1].slow.lowest, 24 * 3.6, 1.5);
});

test('pedals in percent, stray samples and swapped laps make no difference', () => {
  const plain = lineUp(readLap(csv(good), 'a'), readLap(csv(poor), 'b'));
  const odd = lineUp(readLap(csv(poor, { scale: 100 }), 'b'), readLap(csv(good, { extra: ['70,0.0001,0,0,0,1,0,false,3'] }), 'a'));
  const [one, two] = [plain, odd].map(({ grid, laps }) => compare(...laps, grid));
  assert.equal(two.fast.name, 'a');
  one.corners.forEach((c, i) => near(c.lost, two.corners[i].lost, 0.001));
});

test('the same lap twice shows no loss', () => {
  const lap = readLap(csv(good), 'a'), { grid, laps } = lineUp(lap, lap), result = compare(...laps, grid);
  assert.equal(result.gap, 0);
  assert.deepEqual(result.worst, []);
});

test('files that cannot be compared are refused, with the reason', () => {
  assert.throws(() => readLap('', 'x'), /no column/);
  assert.throws(() => readLap('Speed,Time\n1,2', 'x'), /LapDistPct/);
  assert.throws(() => readLap(csv(good).split('\n').slice(0, 900).join('\n'), 'x'), /not a full lap/);
  assert.throws(() => readLap(csv(good, { place: 1 }), 'x'), /pits/);
  assert.throws(() => readLap(`${csv(good)}\n${csv(good).split('\n').slice(1).join('\n')}`, 'x'), /more than one/);
  const far = csv(good).split('\n').map((r, i) => { const v = r.split(','); if (i) v[2] = +v[2] + 1; return v.join(','); }).join('\n');
  assert.throws(() => lineUp(readLap(csv(good), 'a'), readLap(far, 'b')), /different circuits/);
});

// The same laps as OpenF1 would send them: about four samples a second, a clock that is out, and rounded speeds.
const ring = Array.from({ length: 600 }, (_, i) => {
  const angle = 2 * Math.PI * i / 600, radius = LENGTH / 2 / Math.PI;
  return [radius * Math.cos(angle), radius * Math.sin(angle), 0];
});
const reference = { length: LENGTH, points: ring, lines: [0, 1000, 2000, 3000] };
function feed(lap, late, number) {
  const start = Date.parse('2026-05-02T10:00:00Z') / 1000, date = t => new Date((start + t) * 1000).toISOString();
  const when = [0, 1000, 2000].map((d, i, all) => lap.time[all[i + 1] ?? LENGTH] - lap.time[d]);
  const row = { driver_number: number, date_start: date(0), lap_duration: lap.seconds,
    duration_sector_1: when[0], duration_sector_2: when[1], duration_sector_3: when[2] };
  const at = t => { const u = t - late; return u < 0 ? u * 70 : u > lap.seconds ? LENGTH + (u - lap.seconds) * 70 : interp([u], lap.time, lap.s)[0]; };
  const car = [], place = [];
  for (let t = -5; t < lap.seconds + 5; t += 0.27) {
    const d = ((at(t) % LENGTH) + LENGTH) % LENGTH, angle = 2 * Math.PI * d / LENGTH, radius = LENGTH / 2 / Math.PI;
    // One km/h of flicker, as a feed that holds still counts as frozen.
    car.push({ date: date(t), speed: Math.round(3.6 * interp([d], lap.s, lap.speed)[0]) + car.length % 2, throttle: 100 * interp([d], lap.s, lap.throttle)[0], brake: interp([d], lap.s, lap.brake)[0] > 0.4 ? 100 : 0 });
    place.push({ date: date(t), x: 10 * radius * Math.cos(angle), y: 10 * radius * Math.sin(angle), z: 0 });
  }
  return { row, car, place };
}

test('F1 laps are rebuilt from a sparse feed whose clock is out', () => {
  const feeds = [feed(good, 0.3, 1), feed(poor, -0.2, 2)];
  const results = [{ driver_number: 1, duration: [good.seconds, null, null] }, { driver_number: 2, duration: [poor.seconds, 99, null] }];
  const parts = shared(results, feeds.map(f => f.row), 1, 2);
  assert.deepEqual(parts.map(p => p.part), ['Q1']);
  const built = parts[0].pair.map((lap, i) => rebuild(readFeed(lap, feeds[i].car, feeds[i].place), reference));
  near(built[0].clock, -0.3, 0.05);
  const truth = [good, poor].map(l => interp(built[0].grid, l.s, l.time));
  built.forEach((lap, k) => near(Math.max(...lap.time.map((t, i) => Math.abs(t - truth[k][i]))), 0, 0.1));
  const result = compare(...built, built[0].grid);
  assert.equal(result.worst[0].number, 2);
  near(result.corners[1].lost, between(poor, 1300, 2100) - between(good, 1300, 2100), 0.06);
  assert.equal(result.corners[0].fast.brakePoint, undefined); // too coarse to say
});

test('a speed feed that froze is refused', () => {
  const { row, car, place } = feed(good, 0, 1);
  const [{ pair: [lap] }] = shared([{ driver_number: 1, duration: [good.seconds] }], [row], 1, 1);
  car.forEach((c, i) => { if (i > 40 && i < 70) c.speed = 200; });
  assert.equal(readFeed(lap, car, place), null);
});

test('every published circuit is complete', () => {
  const folder = new URL('../../../docs/lap-comparison/circuits/', import.meta.url);
  const read = name => JSON.parse(readFileSync(new URL(name, folder)));
  const index = read('index.json');
  assert.equal(new Set(index.map(s => s.key)).size, index.length);
  for (const { key, year, name, error } of index) {
    const { points, length, lines } = read(`${key}.json`);
    assert.ok(year && name && error > 0 && error < 0.1, name);
    near(lines[3] - lines[0], length, 0.02, name);
    assert.ok(lines.every((l, i) => !i || l > lines[i - 1]));
    points.forEach((p, i) => { const q = points[(i + 1) % points.length]; near(Math.hypot(...p.map((v, k) => v - q[k])), length / points.length, 3.5, name); });
  }
  assert.equal(gridOf(1001).at(-1), 1001);
});
