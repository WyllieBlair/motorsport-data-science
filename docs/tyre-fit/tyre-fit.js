import { CLOSED, canvas, fullName, listRaces, loadRace, make, option } from '../assets/openf1.js';
import { drawIn } from '../assets/motion.js';
import { isDry } from '../control-room/engine.js';
import { FUEL, WEAR, alone, driverLaps, errorMap, everyone, explain } from './engine.js';

const $ = id => document.getElementById(id), COLOUR = { SOFT: 'var(--soft)', MEDIUM: 'var(--medium)', HARD: 'var(--hard)' };
const each = v => (Math.abs(v) < 0.0005 ? 'no change' : `${Math.abs(v).toFixed(3)} s ${v < 0 ? 'quicker' : 'slower'} each lap`);
let model, race, circuit, rows, wanted = 0;

function say(text) { $('room').hidden = true; $('message').hidden = false; $('message').textContent = text; }
function fail(error) {
  say(CLOSED);
  const button = make('button', 'button', 'Try again');
  button.type = 'button';
  button.addEventListener('click', () => ($('race').value ? openRace : setYear)());
  $('message').append(' ', button);
  console.error(error);
}

async function openRace() {
  const ticket = ++wanted, key = $('race').value;
  say('Loading the race from OpenF1…');
  try {
    model ??= await (await fetch('../control-room/model.json')).json();
    const loaded = await loadRace(key);
    if (ticket !== wanted) return;
    race = loaded;
    circuit = (await listRaces($('year').value)).find(s => s.session_key === +key).circuit_short_name;
  } catch (error) { if (ticket === wanted) fail(error); return; }
  if (!isDry(race)) return say('Rain tyres were used in this race, so please pick another one.');
  const cars = race.cars.filter(c => driverLaps(race, c.name).length >= 25).sort((a, b) => a.name.localeCompare(b.name)), held = $('driver').value;
  $('driver').replaceChildren(...cars.map(c => option(c.name, fullName(c))));
  $('driver').value = cars.some(c => c.name === held) ? held : (cars.find(c => c.name === 'LEC') ?? cars[0]).name;
  openDriver();
}
function openDriver() {
  rows = driverLaps(race, $('driver').value);
  $('fuel').value = 0; $('wear').value = 0; // start with neither effect
  $('answer').hidden = true; $('message').hidden = true; $('room').hidden = false;
  draw();
  drawIn($('laps'));
}

function draw() {
  const fuel = +$('fuel').value, wear = +$('wear').value, { base, error } = explain(rows, fuel, wear), best = alone(rows);
  const near = error < best.error * 1.03;
  $('fuel-text').textContent = `Fuel burning off: ${each(fuel)}`;
  $('wear-text').textContent = `Tyres degrading: ${each(wear)}`;
  $('headline').textContent = near ? `Your line is ${error.toFixed(2)} s off a typical dot. No line gets much closer.`
    : `Your line is ${error.toFixed(2)} s off a typical dot. The best possible is ${best.error.toFixed(2)}.`;
  const { width, add } = canvas($('laps'), 342), left = 62, bottom = 282, shift = r => ($('corrected').checked ? -fuel * r.lap : 0), times = rows.map(r => r.time + shift(r));
  for (const key of document.querySelectorAll('[data-tyre]')) key.hidden = !rows.some(r => r.tyre === key.dataset.tyre);
  const low = Math.min(...times) - 0.3, high = Math.max(...times) + 0.3, x = n => left + (width - left - 12) * n / race.total, y = t => bottom - (bottom - 32) * (t - low) / (high - low);
  const step = high - low > 5 ? 2 : high - low > 2.4 ? 1 : 0.5;
  for (let t = Math.ceil(low / step) * step; t < high; t += step) {
    add('line', { x1: left, x2: width - 12, y1: y(t), y2: y(t), stroke: 'var(--line)' });
    add('text', { x: left - 8, y: y(t) + 5, 'text-anchor': 'end', class: 'tick' }, `${Math.floor(t / 60)}:${(t % 60).toFixed(step < 1 ? 1 : 0).padStart(step < 1 ? 4 : 2, '0')}`);
  }
  for (let n = 0; n <= race.total; n += width < 500 ? 20 : 10) add('text', { x: x(n), y: bottom + 22, 'text-anchor': 'middle', class: 'tick' }, n);
  add('text', { x: 0, y: 14, class: 'tick' }, $('corrected').checked ? 'Lap time with a full tank. Lower is quicker.' : 'Lap time. Lower is quicker.');
  add('text', { x: (left + width) / 2, y: bottom + 46, 'text-anchor': 'middle', class: 'tick' }, 'Lap of the race');
  for (const r of rows) add('circle', { cx: x(r.lap), cy: y(r.time + shift(r)), r: 4, fill: COLOUR[r.tyre] });
  let pen = '', last;
  for (const r of rows) {
    pen += `${last && r.tyre === last.tyre && r.age - last.age === r.lap - last.lap ? 'L' : 'M'}${x(r.lap)},${y(base[r.tyre] + fuel * r.lap + wear * r.age + shift(r))}`;
    last = r;
  }
  add('path', { d: pen, fill: 'none', stroke: 'var(--third)', 'stroke-width': 2 });
  $('lapsname').textContent = `${rows.length} clean laps by ${fullName(race.cars.find(c => c.name === $('driver').value))}. Your fit misses by ${error.toFixed(2)} seconds a lap.`;
  if (!$('answer').hidden) answer();
}

function answer() {
  const fuel = +$('fuel').value, wear = +$('wear').value, all = everyone(race, circuit, model, rows), best = alone(rows), inside = wear >= all.low && wear <= all.high;
  $('a-title').textContent = `Tyre degradation was about ${all.wear.toFixed(3)} s a lap. You said ${wear.toFixed(3)}.`;
  $('a-text').textContent = `${inside ? 'That is inside' : 'That is outside'} the 80% range of ${all.low.toFixed(3)} to ${all.high.toFixed(3)}, from ${all.laps} clean laps by every car. ${
    best.spread < 0.012 ? 'This driver used the same type of tyre more than once, which separates fuel from tyres fairly well, so the bright area is small.'
      : 'Look at the bright band: many pairs of dials fit this one car almost equally well, because more degradation can be hidden by more fuel burning off. Comparing cars that stopped on different laps is what separates the two.'}`;
  const { width, add } = canvas($('map'), 340), left = 62, bottom = 290, grid = errorMap(rows), cells = grid.flat(), least = Math.min(...cells.map(c => c.error));
  const x = f => left + (width - left - 12) * (f - FUEL[0]) / (FUEL[1] - FUEL[0]), y = w => bottom - (bottom - 12) * (w - WEAR[0]) / (WEAR[1] - WEAR[0]);
  const w = (width - left - 12) / grid[0].length, h = (bottom - 12) / grid.length;
  for (const c of cells) add('rect', { x: x(c.fuel) - w / 2, y: y(c.wear) - h / 2, width: w + 0.5, height: h + 0.5, fill: 'var(--ink)', 'fill-opacity': Math.max(0.03, Math.exp(-(c.error / least - 1) * 9)).toFixed(3) });
  for (const f of [-0.12, -0.08, -0.04, 0]) add('text', { x: x(f), y: bottom + 20, 'text-anchor': f === -0.12 ? 'start' : 'middle', class: 'tick' }, f.toFixed(2).replace('-', '−'));
  for (const v of [0, 0.05, 0.1, 0.15, 0.2]) add('text', { x: left - 8, y: y(v) + 5, 'text-anchor': 'end', class: 'tick' }, v.toFixed(2));
  add('text', { x: (left + width) / 2, y: bottom + 42, 'text-anchor': 'middle', class: 'tick' }, 'Fuel, seconds a lap');
  add('text', { x: left + 8, y: 30, 'font-weight': 600 }, 'Tyre degradation, seconds a lap');
  add('line', { x1: x(all.fuel), x2: x(all.fuel), y1: y(all.low), y2: y(all.high), stroke: 'var(--cmp)', 'stroke-width': 3 });
  add('circle', { cx: x(all.fuel), cy: y(all.wear), r: 8, fill: 'var(--cmp)', stroke: 'var(--bg)', 'stroke-width': 3 });
  add('circle', { cx: x(fuel), cy: y(wear), r: 8, fill: 'var(--third)', stroke: 'var(--bg)', 'stroke-width': 3 });
}

async function setYear() {
  say('Loading the races…');
  try {
    const list = await listRaces($('year').value);
    $('year').value = list.at(-1).year; // a saved race may be from another season
    $('race').replaceChildren(...list.map(s => option(s.session_key, `${s.circuit_short_name}, ${s.country_name}`)));
    $('race').value = (list.find(s => s.circuit_short_name === 'Sakhir') ?? list.at(-1)).session_key;
    await openRace();
  } catch (error) { fail(error); }
}
$('year').replaceChildren(option('2025', '2025'), option('2026', '2026'));
for (const id of ['pick', 'dials']) $(id).addEventListener('submit', e => e.preventDefault());
$('year').addEventListener('change', setYear);
$('race').addEventListener('change', openRace);
$('driver').addEventListener('change', openDriver);
for (const id of ['fuel', 'wear', 'corrected']) $(id).addEventListener('input', draw);
$('show').addEventListener('click', () => { $('answer').hidden = false; answer(); drawIn($('map')); $('a-title').focus(); });
addEventListener('resize', () => { if (rows && !$('room').hidden) draw(); });
setYear();
