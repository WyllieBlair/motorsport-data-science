// Reads the lap files Garage 61 exports. They have no clock, only samples at a fixed rate.

import { gridOf, interp } from './engine.js';

const RATE = 60; // samples a second in iRacing's own telemetry
const EARTH = 6371000;
const NEEDED = ['Speed', 'LapDistPct', 'Brake', 'Throttle', 'SteeringWheelAngle'];
const PIT = [1, 2], OFF_TRACK = 4; // Garage 61's PositionType
const STRAYS = 5; // samples from a neighbouring lap that a file may hold

function columns(text) {
  const rows = text.replace(/^\uFEFF/, '').split(/\r?\n/).filter(r => r.trim()).map(r => r.split(','));
  const names = rows.shift()?.map(n => n.trim().replace(/^"|"$/g, '')) ?? [];
  const missing = NEEDED.filter(n => !names.includes(n));
  if (missing.length) throw new Error(`it has no column for ${missing.join(', ')}. Export the lap from Garage 61 as a CSV file`);
  const table = {};
  names.forEach((name, i) => { table[name] = rows.map(r => r[i]?.trim() === 'true' ? 1 : r[i]?.trim() === 'false' ? 0 : r[i]?.trim() ? +r[i] : NaN); });
  const good = rows.map((_, i) => NEEDED.every(n => Number.isFinite(table[n][i])));
  for (const name of names) table[name] = table[name].filter((_, i) => good[i]);
  return table;
}

const sum = v => v.reduce((a, b) => a + b, 0);

function sampleRate(t) {
  if (!t.Lat || !t.Lon) return RATE;
  let moved = 0;
  for (let i = 1; i < t.Lat.length; i++) moved += apart(t.Lat[i], t.Lon[i], t.Lat[i - 1], t.Lon[i - 1]);
  const rate = sum(t.Speed) / moved;
  return !Number.isFinite(rate) || Math.abs(rate / RATE - 1) < 0.03 ? RATE : rate;
}

function apart(lat, lon, lat0, lon0) {
  const r = Math.PI / 180;
  return EARTH * r * Math.hypot(lat - lat0, (lon - lon0) * Math.cos(lat0 * r));
}

export function readLap(text, name) {
  let table = columns(text);
  let share = table.LapDistPct;
  if (share.some(s => s > 1.5)) share = share.map(s => s / 100);
  // Keep the longest run between crossings of the start line.
  const runs = [[0, 0]];
  for (let i = 1; i <= share.length; i++) {
    if (i < share.length && share[i] - share[i - 1] < -0.5) runs.push([i, i]);
    runs.at(-1)[1] = i;
  }
  const [from, to] = runs.reduce((a, b) => b[1] - b[0] > a[1] - a[0] ? b : a);
  if (share.length - (to - from) > STRAYS) throw new Error('it holds more than one lap');
  table = Object.fromEntries(Object.entries(table).map(([k, v]) => [k, v.slice(from, to)]));
  share = share.slice(from, to);
  const jump = share.some((s, i) => i && Math.abs(s - share[i - 1]) > 0.02);
  if (share.length < 100 || share[0] > 0.01 || share.at(-1) < 0.99 || jump) throw new Error('it is not a full lap');
  if (table.PositionType?.some(p => PIT.includes(p))) throw new Error('the lap includes a visit to the pits');

  const rate = sampleRate(table), speed = table.Speed, n = share.length;
  const covered = (sum(speed) - (speed[0] + speed[n - 1]) / 2) / rate;
  const length = covered / (share[n - 1] - share[0]);
  // The first and last samples fall just inside the line, so add the time to reach it.
  const lead = share[0] * length / speed[0], tail = (1 - share[n - 1]) * length / speed[n - 1];
  let far = -1;
  const place = share.map(s => far = Math.max(s, far + 1e-9));
  const pedal = v => { const scale = v.some(p => p > 1.5) ? 100 : 1; return v.map(p => Math.min(Math.max(p / scale, 0), 1)); };
  return { name, length, seconds: lead + (n - 1) / rate + tail, place, clock: share.map((_, i) => lead + i / rate), speed,
    throttle: pedal(table.Throttle), brake: pedal(table.Brake), steering: table.SteeringWheelAngle,
    abs: table.ABSActive, off: table.PositionType?.map(p => +(p === OFF_TRACK)), lat: table.Lat, lon: table.Lon };
}

// Both laps on one distance scale, with the circuit's shape if the files hold positions.
export function lineUp(one, two) {
  if (Math.abs(one.length / two.length - 1) > 0.03) throw new Error('These laps are from different circuits or layouts.');
  const length = (one.length + two.length) / 2, grid = gridOf(length), shares = grid.map(d => d / length);
  const put = lap => {
    const at = channel => channel && interp(shares, lap.place, channel);
    return { name: lap.name, time: interp(shares, [0, ...lap.place.map(p => p + 1e-9), 1 + 2e-6], [0, ...lap.clock, lap.seconds]),
      speed: at(lap.speed), throttle: at(lap.throttle), brake: at(lap.brake), steering: at(lap.steering), abs: at(lap.abs),
      off: at(lap.off), lat: at(lap.lat), lon: at(lap.lon) };
  };
  const laps = [put(one), put(two)];
  for (const lap of laps) { lap.time[0] = 0; }
  laps[0].time[grid.length - 1] = one.seconds;
  laps[1].time[grid.length - 1] = two.seconds;
  let shape = null;
  if (laps.every(l => l.lat?.every(Number.isFinite) && l.lon?.every(Number.isFinite))) {
    const [a, b] = laps, off = grid.map((_, i) => apart(a.lat[i], a.lon[i], b.lat[i], b.lon[i])).sort((x, y) => x - y);
    if (off[off.length >> 1] > 100) throw new Error('These laps are from different circuits or layouts.');
    const flat = Math.cos(a.lat[0] * Math.PI / 180);
    shape = a.lat.map((lat, i) => [(a.lon[i] - a.lon[0]) * flat * 111195, -(lat - a.lat[0]) * 111195]);
  }
  return { grid, laps, shape };
}
