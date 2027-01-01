import { CLOSED, canvas, fullName, get, listRaces, make, option } from '../assets/openf1.js';
import { FAULTS, LIMIT, learn, manyTrials, moments, telemetry, trial } from './engine.js';

const $ = id => document.getElementById(id);
const SIGNS = { Jump: 'the speed jumped further than a car can', Frozen: 'the reading stayed frozen', Gap: 'speed and engine disagreed for a few seconds',
  Bias: 'speed and engine kept disagreeing by a little', Scatter: 'too many single readings disagreed with the engine' };
const still = matchMedia('(prefers-reduced-motion:reduce)');
const cache = {};
let starts, car, known, free, result, wanted = 0, frame;

const fault = () => document.querySelector('[name=fault]:checked').value;
const size = () => +$('size').value;
const seconds = s => s < 1 ? 'under a second' : s < 10 ? `${s.toFixed(1)} seconds` : `${Math.round(s)} seconds`;

function say(text) { $('room').hidden = true; $('message').hidden = false; $('message').textContent = text; }
function fail(error) {
  say(CLOSED);
  const button = make('button', 'button', 'Try again');
  button.type = 'button';
  button.addEventListener('click', () => ($('race').value ? setRace : setYear)());
  $('message').append(' ', button);
  console.error(error);
}

async function openCar() {
  const ticket = ++wanted, key = $('race').value, number = $('driver').value;
  say("Loading the car's telemetry from OpenF1…");
  try {
    const [samples, laps] = await (cache[`${key} ${number}`] ??= Promise.all([get(`car_data?session_key=${key}&driver_number=${number}`), get(`laps?session_key=${key}&driver_number=${number}`)]));
    if (ticket !== wanted) return;
    car = telemetry(samples, laps);
    const racing = laps.filter(l => l.lap_number >= 2 && l.date_start).map(l => [l.lap_number, Date.parse(l.date_start) / 1000]), zero = Math.min(...racing.map(l => l[1]));
    starts = racing.map(([n, t]) => [n, t - zero]);
  } catch (error) { delete cache[`${key} ${number}`]; if (ticket === wanted) fail(error); return; }
  known = learn(car);
  free = moments(car, known);
  if (free.length < 500) return say('This car did not run for long enough to check. Please pick another driver.');
  $('message').hidden = true; $('room').hidden = false;
  dials(); go();
}

function dials() {
  const s = FAULTS[fault()].size, at = free[Math.floor((free.length - 1) * $('when').value / 1000)].t;
  $('size-label').hidden = !s;
  if (s) $('size-text').textContent = `Fault size: ${size()}${s.unit}`;
  $('when-text').textContent = `Fault starts: on lap ${Math.max(...starts.filter(([, t]) => t <= at).map(([n]) => n))}`;
  return at + 0.01;
}
function pickFault() {
  const s = FAULTS[fault()].size;
  if (s) { Object.assign($('size'), { min: s.min, max: s.max, step: s.step }); $('size').value = s.start; }
  dials(); go();
}

function go() {
  cancelAnimationFrame(frame);
  $('tally').hidden = true;
  const start = dials();
  result = { start, ...trial(car, known, fault(), start, size()) };
  const { found, early } = result, full = found['Both together'], simple = found['Simple limits'];
  const end = Math.min(LIMIT, Math.max(20, (full?.after ?? LIMIT) + 8));
  const done = () => {
    $('headline').textContent = early ? 'The alarm was already close to sounding before the fault. Try another moment.'
      : full ? `Caught after ${seconds(full.after)}.` : `Not caught within ${LIMIT} seconds.`;
    $('why').textContent = `${full ? `The alarm sounded because ${SIGNS[full.sign]}. ` : ''}${simple ? `Simple limits, without the engine, took ${seconds(simple.after)}.` : `Simple limits, without the engine, missed it for ${LIMIT} seconds.`}`;
  };
  if (still.matches) { draw(end, end); return done(); }
  $('headline').textContent = 'The sensor has just broken. Can you tell?'; $('why').textContent = '';
  const from = performance.now(), length = 2500;
  const step = now => {
    const share = Math.min(Math.max((now - from) / length, 0), 1);
    draw(-15 + (end + 15) * share, end);
    if (share < 1) frame = requestAnimationFrame(step); else done();
  };
  frame = requestAnimationFrame(step);
}

function draw(upTo, end) {
  const { start, near, found, close } = result, height = 446, left = 48, bottom = 236, foot = 380, high = 2, { width, add } = canvas($('trace'), height);
  const x = t => left + (width - left - 12) * (t + 15) / (end + 15), top = 380, y = v => bottom - (bottom - 24) * v / top, z = v => foot - 86 * Math.min(v, high) / high;
  for (const v of [0, 100, 200, 300]) {
    add('line', { x1: left, x2: width - 12, y1: y(v), y2: y(v), stroke: 'var(--line)' });
    add('text', { x: left - 8, y: y(v) + 5, 'text-anchor': 'end', class: 'tick' }, v);
  }
  add('text', { x: 0, y: 14, class: 'tick' }, 'km/h');
  const step = end > 60 ? 30 : 10;
  for (let t = 0; t <= end; t += step) add('text', { x: x(t), y: foot + 22, 'text-anchor': 'middle', class: 'tick' }, t);
  add('text', { x: (left + width) / 2, y: foot + 46, 'text-anchor': 'middle', class: 'tick' }, 'Seconds after the sensor breaks');
  const seen = near.filter(s => s.t >= start - 15 && s.t <= start + upTo);
  const path = f => { let pen = 'M', last; return seen.map(s => { const v = f(s); if (!Number.isFinite(v)) { pen = 'M'; return ''; } if (s.t - last > 1.2) pen = 'M'; last = s.t; const p = `${pen}${x(s.t - start).toFixed(1)},${y(Math.min(v, top)).toFixed(1)}`; pen = 'L'; return p; }).join(''); };
  add('path', { d: path(s => s.rpm * known.ratios[s.gear]) || 'M0,0', fill: 'none', stroke: 'var(--ink)', 'stroke-width': 1.75 });
  add('path', { d: path(s => s.speed) || 'M0,0', fill: 'none', stroke: 'var(--cmp)', 'stroke-width': 1.75 });
  // What the checks make of it: how far the worst sign is from its limit.
  add('text', { x: 0, y: bottom + 34, class: 'tick' }, 'Strongest warning sign, against its alarm limit');
  for (const [v, name] of [[0, '0'], [1, 'Limit']]) {
    add('line', { x1: left, x2: width - 12, y1: z(v), y2: z(v), stroke: v ? 'var(--loss)' : 'var(--line)', ...(v && { 'stroke-dasharray': '2 4' }) });
    add('text', { x: left - 8, y: z(v) + 5, 'text-anchor': 'end', class: 'tick' }, name);
  }
  const signs = close.filter(s => s.t >= start - 15 && s.t <= start + upTo);
  add('path', { d: signs.map((s, i) => `${i ? 'L' : 'M'}${x(s.t - start).toFixed(1)},${z(s.share).toFixed(1)}`).join('') || 'M0,0', fill: 'none', stroke: 'var(--ink)', 'stroke-width': 1.75 });
  for (const [y1, y2] of [[20, bottom], [bottom + 44, foot]]) add('line', { x1: x(0), x2: x(0), y1, y2, stroke: 'var(--muted)', 'stroke-width': 2, 'stroke-dasharray': '5 5' });
  const alarm = found['Both together'];
  if (alarm && alarm.after <= upTo) {
    const at = x(alarm.after), side = at > width - 90 ? 'end' : 'start';
    for (const [y1, y2] of [[20, bottom], [bottom + 44, foot]]) add('line', { x1: at, x2: at, y1, y2, stroke: 'var(--loss)', 'stroke-width': 2 });
    add('text', { x: at + (side === 'end' ? -8 : 8), y: 34, 'text-anchor': side, 'font-weight': 800 }, 'Alarm');
  }
}

async function setRace() {
  say('Loading the drivers…');
  try {
    const key = $('race').value, held = $('driver').value;
    const [all, laps] = await Promise.all([get(`drivers?session_key=${key}`), get(`laps?session_key=${key}&lap_number=30`)]);
    if (key !== $('race').value) return;
    const ran = all.filter(d => (!all.saved || d.driver_number === 16) && laps.some(l => l.driver_number === d.driver_number)), drivers = ran.length ? ran : all; // skip early retirements, and cars whose telemetry is not saved
    $('driver').replaceChildren(...drivers.map(d => ({ n: d.driver_number, name: fullName({ full: d.full_name }) })).sort((a, b) => a.name.localeCompare(b.name)).map(d => option(d.n, d.name)));
    if (drivers.some(d => d.driver_number === +held)) $('driver').value = held;
    else if (drivers.some(d => d.driver_number === 16)) $('driver').value = 16;
    await openCar();
  } catch (error) { fail(error); }
}
async function setYear() {
  say('Loading the races…');
  try {
    const list = await listRaces($('year').value);
    $('year').value = list.at(-1).year; // a saved race may be from another season
    $('race').replaceChildren(...list.map(s => option(s.session_key, `${s.circuit_short_name}, ${s.country_name}`)));
    $('race').value = (list.find(s => s.circuit_short_name === 'Monza') ?? list.at(-1)).session_key;
    await setRace();
  } catch (error) { fail(error); }
}

for (const [id, f] of Object.entries(FAULTS)) {
  const label = make('label'), input = make('input');
  Object.assign(input, { type: 'radio', name: 'fault', value: id, checked: id === 'low' });
  label.append(input, f.name);
  input.addEventListener('change', pickFault);
  $('faults').append(label);
}
Object.assign($('size'), FAULTS.low.size); $('size').value = 5;
$('year').replaceChildren(option('2026', '2026'), option('2025', '2025'));
for (const id of ['pick', 'dials']) $(id).addEventListener('submit', e => e.preventDefault());
$('year').addEventListener('change', setYear);
$('race').addEventListener('change', setRace);
$('driver').addEventListener('change', openCar);
$('size').addEventListener('input', dials);
$('when').addEventListener('input', dials);
$('break').addEventListener('click', go);
$('many').addEventListener('click', () => {
  const r = manyTrials(car, known, fault(), size()), say = m => `caught ${Math.round(100 * r[m].minute)}% within a minute`;
  $('tally').hidden = false;
  $('tally').textContent = `Over 40 random moments in this race, the full set of checks ${say('Both together')}${Number.isFinite(r['Both together'].typical) ? `, typically after ${seconds(r['Both together'].typical)}` : ''}. Simple limits ${say('Simple limits')}.`;
});
addEventListener('resize', () => { if (result && !$('room').hidden) { const e = result.found['Both together']?.after ?? LIMIT, end = Math.min(LIMIT, Math.max(20, e + 8)); cancelAnimationFrame(frame); draw(end, end); } });
setYear();
