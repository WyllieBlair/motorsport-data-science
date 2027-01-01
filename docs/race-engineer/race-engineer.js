import { RANGE, SETUP, buildTrack, forces, frontWing, lapOf, pedals, placeAt, quickestPlan, quickestSetup, raceCar, replay, runRace, sectionAt, timeAt, wetCar, wetRoad } from './engine.js';
import { attempt, runs } from './learning.js';
import { PARTS } from './parts.js';
import { groundChart, polar, pressureChart, strip } from './traces.js';

const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg', still = matchMedia('(prefers-reduced-motion:reduce)');
const DIALS = ['front', 'height', 'rear', 'brakes', 'fuel'], PAD = { left: 40, right: 6 };
const clock = s => { const m = Math.floor(s / 60), h = Math.floor(m / 60); return h ? `${h}:${String(m % 60).padStart(2, '0')}:${(s % 60).toFixed(1).padStart(4, '0')}` : `${m}:${(s % 60).toFixed(3).padStart(6, '0')}`; };
const gained = (s, digits = 2) => Math.abs(s) < 0.5 * 10 ** -digits ? 'The same' : `${Math.abs(s).toFixed(digits)} s ${s > 0 ? 'quicker' : 'slower'}`;
const name = tyre => tyre[0] + tyre.slice(1).toLowerCase();
const make = (tag, attributes, text) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, v); if (text !== undefined) e.textContent = text; return e; };
const line = (cls, points) => make('path', { class: cls, d: points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('') });
const redraw = (svg, parts) => { svg.querySelectorAll(':scope>:not(title)').forEach(e => e.remove()); svg.append(...parts); };
const colour = token => getComputedStyle(document.body).getPropertyValue(`--${token}`).trim();

const ROOMS = { garage: 'garage', circuit: 'chase', tunnel: 'wing', strategy: 'chase', learn: 'chase' }, DRIVES = new Set(['circuit', 'strategy', 'learn']), MODEL_ONLY = new Set(['garage', 'forces']), TURNS = new Set(['garage', 'forces', 'whole']);

let circuit, model, wings, track, scene, trace, pole, setup = { ...SETUP }, mine, first, raceLap = null, told = '', room = 'circuit', view = 'chase', camera = 'chase';
let seconds = 0, playing = false, seen = true, then = 0, airDue = 0, restDue = 0, lost = false;

// --- The lap ---------------------------------------------------------------------------------------------------

// On a race lap the fuel, tyres and grip come from the race. Otherwise they come from the sliders.
const extras = () => !raceLap ? {} : { flap: false, grip: raceLap.grip, traction: raceLap.wet && raceLap.tyre === 'INTERMEDIATE' ? rain.traction : 1 };
const road = () => raceLap?.wet ? rain.road : track, loaded = s => raceLap ? { ...s, fuel: raceLap.fuel } : s;
const lapWith = s => { const section = sectionAt(model, s); return section && lapOf(model, road(), loaded(s), section, extras()); };
const withPedals = (run, s) => ({ speed: run.speed, ...pedals(road(), model, run, loaded(s), extras()) });
const begin = run => timeAt(run, track.start); // seconds from the track's first point to the start line
const placeOf = (run, t) => placeAt(run, t + begin(run));
const gapAt = place => (timeAt(first, place) - begin(first)) - (timeAt(mine, place) - begin(mine));

function change(why) {
  for (const id of DIALS) if (id !== 'fuel' || !raceLap) setup[id] = +$(id).value;
  setup.tyre = $('tyre').value;
  told = why ?? '';
  update();
}

function update(fresh = false) {
  $('front-text').textContent = `${setup.front.toFixed(1)}°`;
  $('height-text').textContent = `${Math.round(setup.height * 100)}% of its length`;
  $('rear-text').textContent = `${setup.rear}°`;
  $('brakes-text').textContent = `${Math.round(setup.brakes * 100)}%`;
  $('fuel-text').textContent = raceLap ? `${Math.round(raceLap.fuel)} kg` : `${setup.fuel} kg`;
  $('reset').hidden = DIALS.every(id => setup[id] === SETUP[id]) && setup.tyre === SETUP.tyre;
  $('fuel').disabled = $('tyre').parentElement.hidden = !!raceLap; $('fuel').value = raceLap ? raceLap.fuel : setup.fuel;
  $('session').textContent = raceLap ? `${raceLap.wet ? raceLap.weather : 'Dry'} race, lap ${raceLap.lap}, ${raceLap.tyre.toLowerCase()} tyres ${raceLap.age} ${raceLap.age === 1 ? 'lap' : 'laps'} old` : 'Qualifying lap';
  $('height').ariaValueText = $('height-text').textContent; $('brakes').ariaValueText = $('brakes-text').textContent;
  $('pole-note').hidden = !!raceLap;
  const next = lapWith(setup), place = mine ? placeOf(mine, seconds) : track.start;
  airDue = performance.now() + 90;
  scene?.setWet(!!raceLap?.wet);
  scene?.setWings(raceLap ? { ...setup, tyre: raceLap.tyre } : setup);
  lost = !next;
  $('room').classList.toggle('lost', lost); // the last good lap stays on screen, faded and stopped
  stoppable();
  if (lost) $('drive-lap').disabled = true;
  drawForces();
  restDue = performance.now() + 120;
  if (!next) {
    $('lap').textContent = $('lap-now').textContent = 'No answer'; $('change').textContent = '';
    $('advice').textContent = 'The air is likely to break away from a front wing this low and this steep, so there is no steady downforce to drive with. Raise it or flatten it.';
    $('speed-now').textContent = 'No answer'; $('gap-now').textContent = '';
    if (room === 'strategy') planRace();
    if (MODEL_ONLY.has(view)) scene?.render();
    return;
  }
  mine = next; first = lapWith(SETUP);
  seconds = fresh ? 0 : Math.min(Math.max(timeAt(mine, place) - begin(mine), 0), mine.lap - 1e-3); // keep the car where it was
  $('lap').textContent = clock(mine.lap);
  $('change').textContent = gained(first.lap - mine.lap) === 'The same' ? 'Level with the starting set-up' : `${gained(first.lap - mine.lap)} than the starting set-up`;
  $('lap-now').textContent = `${raceLap ? `Lap ${raceLap.lap}, ` : ''}${clock(mine.lap)}${Math.abs(first.lap - mine.lap) < 0.005 ? '' : `, ${gained(first.lap - mine.lap)}`}`;
  $('change').className = Math.abs(first.lap - mine.lap) < 0.005 ? '' : mine.lap < first.lap ? 'time-gained' : 'time-lost';
  chartLap();
  if (room === 'circuit') { paint(); drawGap(); }
  show();
}
const chartLap = () => { trace.name('Your car', 'Starting set-up'); trace.set({ mine: withPedals(mine, setup), first: withPedals(first, SETUP), real: raceLap ? null : pole }); };
const stoppable = () => { const stuck = lost && room !== 'learn'; $('place').disabled = stuck; $('play').disabled = stuck && view !== 'wing'; }; // the air keeps moving, so it can always be paused

// The advice and the race take longer than a lap, so they wait for a pause in the dragging.
function rest() {
  restDue = 0;
  if (room === 'strategy') planRace();
  if (room === 'tunnel' && !lost) drawWings();
  const now = raceLap && raceLap.weather === weather && !lost && planRace.laps?.find(l => l.lap === raceLap.lap);
  if (now && (now.tyre !== raceLap.tyre || now.age !== raceLap.age)) { raceLap = onLap(now); told = ''; update(); restDue = 0; } // the plan changed under the lap being driven
  if (!lost) $('advice').textContent = told || advice();
  say();
}

// What a screen reader hears, once the dragging stops and only when it has changed.
let said;
function say() {
  const words = lost ? `No answer. ${$('advice').textContent}` : `${$('session').textContent}, ${$('lap').textContent}. ${$('change').textContent}. ${told}${room === 'strategy' ? ` In the race, ${COUNT[plans[chosen].stops.length].toLowerCase()}: ${$('race-change').textContent}.` : ''}`;
  if (said !== undefined && words !== said) $('status').textContent = words;
  said = words;
}

// The one small change that helps this lap most. Every change is driven before it is suggested.
const CHANGES = [['front', 1, 'a little more front wing angle'], ['front', -1, 'a little less front wing angle'], ['height', 1, 'the front wing a little higher'], ['height', -1, 'the front wing a little lower'],
  ['rear', 1, 'a little more rear wing'], ['rear', -1, 'a little less rear wing'], ['brakes', 1, 'a little more braking at the front'], ['brakes', -1, 'a little less braking at the front']];
function advice() {
  const tried = CHANGES.flatMap(([id, way, words]) => {
    const [low, high, step] = RANGE[id], value = +(setup[id] + way * step).toFixed(3), run = value < low || value > high ? null : lapWith({ ...setup, [id]: value });
    return run ? [{ words, saved: mine.lap - run.lap }] : [];
  }).sort((a, b) => b.saved - a.saved)[0];
  return tried?.saved >= 0.005 ? `Of all the small changes, ${tried.words} helps most in this model. It gains ${tried.saved.toFixed(2)} seconds.` : 'No single small change makes this lap quicker in this model.';
}

// --- The wind tunnel ------------------------------------------------------------------------------------------

const wind = () => $('wind').value / 3.6, kn = v => (v / 1000).toFixed(v < 9950 ? 2 : 1);

// The arrows and the numbers follow the sliders at once. The charts wait for a pause.
function drawForces() {
  if (room !== 'tunnel') return;
  const section = sectionAt(model, setup), open = $('flap').checked;
  $('wind-text').textContent = `${$('wind').value} km/h`;
  for (const k of ['front', 'rear', 'drag']) $(`force-${k}`).hidden = !section || view !== 'forces' || !scene;
  if (!section) return;
  const now = forces(model, track, setup, section, wind(), open), was = forces(model, track, SETUP, model.usual, wind(), open);
  scene?.setForces(now);
  $('force-front').textContent = `Front ${kn(now.front)} kN`; $('force-rear').textContent = `Rear ${kn(now.rear)} kN`; $('force-drag').textContent = `Drag ${kn(now.drag)} kN`;
  for (const [id, read, digits, unit] of [['downforce', f => f.total / 1000, 1, ' kN'], ['drag', f => f.drag / 1000, 2, ' kN'], ['efficiency', f => f.efficiency, 2, ''], ['balance', f => 100 * f.balance, 1, '%']]) {
    const d = read(now) - read(was);
    $(id).textContent = `${read(now).toFixed(digits)}${unit}`;
    $(`${id}-note`).textContent = Math.abs(d) < 0.5 * 10 ** -digits ? 'As it started' : `${Math.abs(d).toFixed(digits)}${unit === '%' ? ' points' : unit} ${d > 0 ? 'more' : 'less'}`;
  }
}
function drawWings() {
  groundChart($('ground-chart'), { model, setup });
  polar($('polar'), { model, track, setup, speed: wind(), flap: $('flap').checked, first: SETUP });
}
let solved = null; // the front wing's air now, and with the starting set-up
function drawPressure() { if (!solved || room !== 'tunnel' || view !== 'wing') return; const same = setup.front === SETUP.front && setup.height === SETUP.height; $('pressure-first').hidden = same; pressureChart($('pressure'), { mine: solved, first: same ? null : (drawPressure.usual ??= frontWing(wings, SETUP)) }); }
function placeLabels() { // keeps the words by the arrows inside the picture
  if (view !== 'forces' || lost) return;
  const box = $('scene').getBoundingClientRect();
  const least = $('lap-now').offsetHeight + 4, hold = (v, most, low = 4) => Math.min(Math.max(v, low), most - 4), put = {};
  for (const k of ['rear', 'front', 'drag']) {
    const e = $(`force-${k}`), [x, y] = scene.label(k), wide = e.offsetWidth, spot = put[k] = { x: hold(x - wide / 2, box.width - wide), y: hold(y - (k === 'drag' ? 46 : 32), box.height - 32, least), wide };
    if (k === 'front' && Math.abs(spot.y - put.rear.y) < 30 && spot.x < put.rear.x + put.rear.wide + 4 && put.rear.x < spot.x + wide + 4) spot.y = put.rear.y + 32;
    e.style.transform = `translate(${spot.x}px,${spot.y}px)`;
  }
}

// --- The garage ------------------------------------------------------------------------------------------------

let part = null;
function choosePart(id) {
  part = id === part ? null : id;
  scene?.setPart(part, !still.matches);
  const found = PARTS.find(p => p.id === part);
  $('piece').value = part ?? '';
  if (!found) { const p = document.createElement('p'); p.textContent = scene ? 'Tap a part of the car, or choose one from the list, to see what it does. Drag the picture to turn the car round.' : 'Choose a part to see what it does.'; return $('part').replaceChildren(p); }
  const [head, does, here, from] = ['h3', 'p', 'p', 'p'].map(tag => document.createElement(tag)), link = document.createElement('a');
  head.textContent = found.name; does.textContent = found.does; here.textContent = `In this simulator: ${found.here}`;
  [link.textContent, link.href] = found.source; from.className = 'reading'; from.append('Source: ', link, '.');
  $('part').replaceChildren(head, does, here, from);
}

// --- Charts ----------------------------------------------------------------------------------------------------

const across = svg => { const width = svg.clientWidth || 800; return { width, x: i => PAD.left + i / track.n * (width - PAD.left - PAD.right) }; };
const order = () => Array.from({ length: track.n + 1 }, (_, i) => i); // from the start line, which is two points after the track's first
const from = i => (i + Math.round(track.start)) % track.n;

function corners(x, top, bottom, label) {
  let last = -99;
  return circuit.turns.flatMap((t, i) => {
    const at = x((t.at - track.start + track.n) % track.n), parts = [make('rect', { class: 'corner', x: at - 1, y: top, width: 2, height: bottom - top })];
    if (label && at - last > 20) { parts.push(make('text', { class: 'tick', x: at, y: bottom + 20, 'text-anchor': 'middle' }, i + 1)); last = at; }
    return parts;
  });
}

function drawGap() {
  const svg = $('gap'), { width, x } = across(svg), tall = 190, bottom = tall - 26, ahead = order().map(i => i === track.n ? first.lap - mine.lap : gapAt(track.start + i)), most = Math.max(0.1, ...ahead.map(Math.abs)) * 1.1;
  const low = Math.min(...ahead) < -0.02 ? -most : -0.1 * most, high = Math.max(...ahead) > 0.02 ? most : 0.1 * most, y = v => bottom - (v - low) / (high - low) * (bottom - 8);
  const step = [0.05, 0.1, 0.2, 0.5, 1, 2].find(s => (high - low) / s < 6) ?? 5, parts = corners(x, 8, bottom, true);
  svg.setAttribute('viewBox', `0 0 ${width} ${tall}`);
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) parts.push(make('line', { class: Math.abs(v) < 1e-9 ? 'zero' : 'grid', x1: PAD.left, x2: width - PAD.right, y1: y(v), y2: y(v) }), make('text', { class: 'tick', x: PAD.left - 6, y: y(v) + 5, 'text-anchor': 'end' }, `${v < -1e-9 ? '−' : ''}${Math.abs(v).toFixed(step < 0.1 ? 2 : 1)}`));
  parts.push(line('mine', ahead.map((v, i) => [x(i), y(v)])), make('line', { class: 'now', y1: 8, y2: bottom }));
  redraw(svg, parts);
}

// The road is coloured where your car gains or loses time against the starting set-up, once there is a difference to show.
function paint() {
  const key = $('paint-key'), even = Math.abs(first.lap - mine.lap) < 1e-6;
  key.hidden = even || !scene; $('even').hidden = !even; $('uneven').hidden = even;
  if (!scene) return;
  if (even) return scene.paint(null);
  const { Color } = paint, shade = Object.fromEntries(['rule', 'gain', 'loss'].map(t => [t, new Color(colour(t))])), out = new Float32Array(track.n * 3), mix = new Color();
  for (let i = 0; i < track.n; i++) {
    const d = 1000 * (1 / first.speed[i] - 1 / mine.speed[i]); // thousandths of a second a metre
    mix.copy(shade.rule).lerp(shade[d > 0 ? 'gain' : 'loss'], Math.abs(d) < 0.02 ? 0 : Math.min(1, 0.35 + Math.abs(d) / 0.5)).toArray(out, i * 3);
  }
  scene.paint(out);
}

// --- The moving car --------------------------------------------------------------------------------------------

function show() {
  if (room === 'learn') return showLesson();
  if (lost || MODEL_ONLY.has(view)) { scene?.render(); if (scene) placeLabels(); return; }
  const place = placeOf(mine, seconds), i = Math.floor(place) % track.n, done = ((place - track.start) % track.n + track.n) % track.n;
  const gap = gapAt(place), turn = circuit.turns.findLastIndex(t => t.at - 12 <= i);
  const write = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
  const near = circuit.turns[turn] && i - circuit.turns[turn].at < 22;
  write('corner', near ? circuit.turns[turn].name : 'Interlagos');
  write('speed-now', `${Math.round(3.6 * mine.speed[i])} km/h`);
  write('gap-now', Math.abs(gap) < 0.005 ? 'Level with the starting set-up.' : `${Math.abs(gap).toFixed(2)} seconds ${gap > 0 ? 'ahead of' : 'behind'} the starting set-up.`);
  $('place').value = 1000 * done / track.n;
  const spoken = `${near ? circuit.turns[turn].name : `${Math.round(100 * done / track.n)}% of the lap`}`; if ($('place').ariaValueText !== spoken) $('place').ariaValueText = spoken;
  trace.now(place);
  if (room === 'circuit') { const now = $('gap').querySelector('.now'), x = across($('gap')).x(done); now?.setAttribute('x1', x); now?.setAttribute('x2', x); }
  if (!scene) return;
  scene.setCars(place, placeOf(first, seconds), !raceLap && !!track.flap[i], playing && !still.matches ? mine.speed[i] : 0);
  scene.render();
}

function seek(share) { if (room === 'learn') return seekLesson(share); if (lost) return; seconds = Math.min(Math.max(timeAt(mine, track.start + share * track.n) - begin(mine), 0), mine.lap - 1e-3); show(); }

// If the pictures come slower than about 45 a second for a second and a half, the scene draws less.
let slow = 0, counted = 0, settled = false;
function pace(passed) {
  slow += passed; counted++;
  if (slow < 1.5) return;
  if (settled && slow / counted > 1 / 45) scene?.slower();
  settled = true; slow = counted = 0; // the first moments are always slow
}

function frame(now) {
  requestAnimationFrame(frame);
  const passed = Math.min((now - then) / 1000, 0.1); then = now;
  if (airDue && now > airDue && view === 'wing') { solveAir(); scene?.render(); }
  if (restDue && now > restDue) rest();
  const moving = seen && scene?.moving();
  if (moving && (MODEL_ONLY.has(view) || !playing || lost)) { scene.render(); placeLabels(); }
  if (!playing || !seen || document.hidden || MODEL_ONLY.has(view)) return;
  if (view === 'wing') { scene?.stepAir(passed); return scene?.render(); }
  if (room === 'learn') { pace(passed); return stepLesson(passed); }
  if (lost) return;
  pace(passed);
  seconds += passed;
  if (seconds >= mine.lap) seconds = 0;
  show();
}

// The lines of air take longer to work out than a lap, so they wait until a slider pauses and someone is looking.
function solveAir() {
  airDue = 0;
  solved = frontWing(wings, setup);
  scene?.setAir(setup, solved);
  if (!solved.settles) $('air-note').textContent = 'The air is likely to break away from this wing. The lines show what theory says, but there is no steady answer.';
  $('air-note').hidden = solved.settles; $('scale').hidden = !scene || view !== 'wing' || !solved.settles;
  drawPressure();
}

function play(on) { playing = on; $('play').textContent = on ? 'Pause' : 'Play'; }
// The places to look from, for the car and for the whole circuit. Dragging does the same by hand.
const FACES = { car: [['corner', 'Front corner'], ['front', 'Front'], ['side', 'Side'], ['rear', 'Rear'], ['top', 'Above']], land: [['corner', 'South-east'], ['south', 'South'], ['west', 'West'], ['north', 'North'], ['east', 'East'], ['top', 'Above']] };
function offer(kind) {
  const list = $('angle');
  if (list.dataset.kind === kind) return;
  list.dataset.kind = kind;
  const own = new Option('Turned by hand', ''); own.hidden = true;
  list.replaceChildren(own, ...FACES[kind].map(([value, text]) => new Option(text, value))); list.value = 'corner';
}

function fadeOut() { const before = $('before'); before.classList.remove('fading'); void before.offsetWidth; before.classList.add('fading'); }

function look(name, smooth = !still.matches) {
  view = name;
  const moving = !MODEL_ONLY.has(name), before = $('before');
  if (DRIVES.has(room)) camera = $('camera').value = name;
  for (const b of document.querySelectorAll('[data-view]')) b.setAttribute('aria-pressed', b.dataset.view === name);
  if (TURNS.has(name)) offer(name === 'whole' ? 'land' : 'car');
  $('angle').parentElement.hidden = !TURNS.has(name) || !scene; $('where').hidden = !moving || name === 'wing'; $('slip-now').hidden = true; $('air-note').hidden = true; $('scale').hidden = $('pressure-box').hidden = name !== 'wing'; $('flap').parentElement.hidden = $('wind').parentElement.hidden = $('force-note').hidden = name !== 'forces';
  $('play').hidden = !moving; stoppable();
  if (name === 'wing') solveAir();
  drawForces();
  before.classList.remove('fading');
  if (scene?.setView(name, smooth, before) && smooth) fadeOut();
  show();
}

// On a narrow screen the charts wait to be opened, and so does the set-up in the rooms that are about something else.
const narrow = matchMedia('(max-width:1000px)'), folds = [...document.querySelectorAll('.fold:not(#trust,#laps-fold)')];
function arrange() {
  const tune = $('tune'), away = narrow.matches && (room === 'garage' || room === 'strategy');
  tune.toggleAttribute('data-folds', away); tune.open = !away;
}
const unfold = () => { for (const f of folds) f.open = !narrow.matches; };

const traced = () => { if (room === 'strategy') $('traces').hidden = !raceLap; }; // the strategy room is about the race, so the traces wait for a lap to be driven

function enter(next, smooth) {
  const was = room;
  room = next;
  arrange();
  $('room').dataset.at = next;
  for (const b of document.querySelectorAll('[data-room]')) b.setAttribute('aria-pressed', b.dataset.room === next);
  for (const e of document.querySelectorAll('[data-for]')) e.hidden = !e.dataset.for.split(' ').includes(next);
  for (const k of ['front', 'rear', 'drag']) $(`force-${k}`).hidden = true;
  if (next === 'learn') openLesson(); else if (was === 'learn') { chartLap(); update(); }
  $('back').hidden = next === 'learn' || !raceLap; traced();
  look(DRIVES.has(next) ? camera : ROOMS[next], smooth);
  scene?.setPart(next === 'garage' ? part : null);
  if (next === 'circuit' && mine && !lost) { drawGap(); show(); }
  paint();
  rest();
}

// --- The race --------------------------------------------------------------------------------------------------

// Three kinds of race: a dry one, and the two that it really rained in. Each has up to three plans, and one of them is being edited.
const COUNT = ['No stops', 'One stop', 'Two stops', 'Three stops', 'Four stops'];
let rain, weather = 'dry', plans = [], chosen = 0;
const wet = () => weather !== 'dry', onLap = lap => ({ ...lap, wet: wet(), weather });
const finish = () => wet() ? rain.races[weather].laps.at(-1).lap : model.race.laps;
const usual = {}; // the quickest plan with the starting set-up, for each kind of race

function freshPlans() {
  if (weather === '2024') return [{ tyres: ['INTERMEDIATE'], stops: [] }];
  if (wet()) return Object.values(rain.races[weather].plans).map(({ stops }) => ({ stops: [...stops], tyres: ['INTERMEDIATE', ...stops.slice(1).map(() => 'SOFT'), 'INTERMEDIATE'] }));
  return [1, 2, 3].map(n => { const { tyres, stops } = quickestPlan(model.day, n); return { tyres: [...tyres], stops: [...stops] }; });
}
function racer(s, section) { // works out every plan for one car
  if (!wet()) { const time = raceCar(model, track, s, section); return plan => runRace(model, time, plan); }
  const time = wetCar(model, rain.road, s, section, rain.traction);
  return plan => replay(model, time, rain.races[weather], plan);
}

// The laps a stop may move between, given the stops on either side of it.
function between(i) {
  const { stops } = plans[chosen], real = wet() && rain.races[weather].windows, apart = real ? real.shortest : 2, last = stops.length - 1;
  const low = i ? stops[i - 1] + apart : 2, high = i < last ? stops[i + 1] - apart : finish() - 2;
  if (!real) return [low, high];
  const [a, b] = i === 0 ? real.toSlicks : i === last ? real.toIntermediates : real.softs;
  return [Math.max(low, a), Math.min(high, b)];
}

function drawStints() {
  const plan = plans[chosen];
  $('plan-title').textContent = wet() && !plan.stops.length ? 'The 2024 race' : COUNT[plan.stops.length];
  $('stints').replaceChildren(...plan.tyres.map((tyre, i) => {
    const box = document.createElement('fieldset'), title = document.createElement('legend');
    title.textContent = i ? `After stop ${i}` : 'To start';
    box.append(title);
    if (i) {
      const label = document.createElement('label'), words = document.createElement('span'), lap = document.createElement('b'), dial = document.createElement('input'), [low, high] = between(i - 1);
      lap.textContent = plan.stops[i - 1]; words.append('Stop on lap ', lap);
      Object.assign(dial, { type: 'range', min: wet() ? low : 2, max: wet() ? high : model.race.laps - 2, value: plan.stops[i - 1] });
      dial.addEventListener('input', () => {
        const [least, most] = between(i - 1);
        plan.stops[i - 1] = Math.min(Math.max(+dial.value, least), most);
        dial.value = plan.stops[i - 1]; lap.textContent = plan.stops[i - 1]; rest();
      });
      dial.addEventListener('change', () => { if (wet()) for (const [k, d] of [...$('stints').querySelectorAll('input')].entries()) [d.min, d.max] = between(k); }); // the next stop along has more or less room now
      label.append(words, dial); box.append(label);
    }
    if (wet()) { const p = document.createElement('p'); p.textContent = `${name(tyre)} tyres`; box.append(p); return box; }
    const pick = document.createElement('select');
    pick.append(...['SOFT', 'MEDIUM', 'HARD'].map(t => new Option(`${name(t)} tyres`, t, false, t === tyre))); pick.setAttribute('aria-label', `Tyres ${i ? `after stop ${i}` : 'to start'}`);
    pick.addEventListener('change', () => { plan.tyres[i] = pick.value; rest(); });
    box.append(pick);
    return box;
  }));
}

function setWeather(next) {
  weather = next; plans = freshPlans(); chosen = 0; (freshPlans.first ??= {})[next] = JSON.stringify(plans);
  usual[weather] ??= (() => { const run = racer(SETUP, model.usual), all = plans.map(run), i = all.reduce((b, r, k) => r.total < all[b].total ? k : b, 0); return { ...all[i], i }; })();
  chosen = usual[weather].i;
  const dial = $('race-lap');
  dial.min = wet() ? 2 : 1; dial.max = finish(); if (+dial.value > finish()) dial.value = finish();
  $('first-name').textContent = plans.length < 2 ? 'The starting set-up' : 'Quickest plan with the starting set-up';
  $('compare').hidden = $('plans').hidden = plans.length < 2;
  $('weather-note').textContent = weather === 'dry' ? `A race of ${model.race.laps} laps. The tyre wear and the ${Math.round(model.race.pitLoss)} seconds lost in a pit stop were measured from real dry races here. The car is assumed to start with ${model.race.fuel} kg of fuel.`
    : weather === '2026' ? 'This replays the 2026 race from lap 2, with the grip the real cars had on each lap. It started wet, dried out, and rained again near the end. You can only switch between wet and dry tyres on the laps when real cars were using both. Tested against the stops teams really made, the model was typically 4 seconds out on what a stop gained, so it can’t separate plans closer than that.'
    : 'This replays the 2024 race from lap 2 to lap 69, with the grip the real cars had on each lap. Nobody raced on dry tyres, so there are no plans to compare and only your set-up changes. The red flag on lap 33 is left out.';
  $('plans').replaceChildren(...plans.map((_, i) => { const b = document.createElement('button'); b.type = 'button'; b.addEventListener('click', () => { chosen = i; drawStints(); planRace(); }); return b; }));
  drawStints();
}

function planRace() {
  const section = sectionAt(model, setup), plan = plans[chosen], ends = [...plan.stops, finish()], long = !wet() && plan.tyres.map((t, i) => [t, ends[i] - (ends[i - 1] ?? 0)]).find(([t, n]) => n > model.day.maxStint[t]);
  $('rule').textContent = !wet() && new Set(plan.tyres).size < 2 ? 'This plan breaks the rules: every driver must use two types of tyre in a dry race.'
    : long ? `No ${long[0].toLowerCase()} tyre has lasted ${long[1]} laps here in a race I have data for. The longest was ${model.day.maxStint[long[0]]}.` : '';
  const asked = freshPlans.first[weather]; $('best-plan').hidden = JSON.stringify(plans) === asked;
  $('hard-note').hidden = !plan.tyres.includes('HARD');
  const change = $('race-change'), lap = +$('race-lap').value;
  const cards = (total, note) => [...$('plans').children].forEach((b, i) => {
    const { tyres, stops } = plans[i], edges = [...stops, finish()], bar = document.createElement('span'), put = (tag, text, cls = '') => { const e = document.createElement(tag); e.textContent = text; e.className = cls; return e; };
    bar.className = 'stints wide';
    bar.append(...tyres.map((t, k) => { const e = document.createElement('i'); e.className = t; e.style.flex = `${edges[k] - (edges[k - 1] ?? 0)} 1 0`; return e; }));
    b.setAttribute('aria-pressed', i === chosen);
    b.replaceChildren(put('b', COUNT[stops.length]), put('span', total(i)), bar, put('span', `${tyres.map(name).join(', ')}. ${stops.length > 1 ? 'Stops on laps' : 'Stop on lap'} ${stops.join(', ')}.`, 'wide'), put('span', note(i), 'wide'));
  });
  if (!section) { $('race-lap-text').textContent = lap; $('drive-lap').disabled = true; change.textContent = 'The front wing is set too low and steep to race.'; change.className = ''; cards(() => 'No answer', () => ''); return; }
  const run = racer(setup, section), all = plans.map(run), ran = all[chosen], quickest = all.reduce((b, r) => r.total < b.total ? r : b), saved = usual[weather].total - ran.total, laps = ran.laps;
  planRace.laps = laps;
  const now = laps.find(l => l.lap === lap), blocked = !now || !!now.neutral;
  $('race-lap-text').textContent = !now ? `${lap}, red flag` : now.neutral ? `${lap}, behind the safety car` : `${lap}, ${now.tyre.toLowerCase()} tyres`;
  $('drive-lap').disabled = blocked;
  const than = wet() && plans.length < 2 ? 'the starting set-up' : 'the quickest plan with the starting set-up';
  change.textContent = Math.abs(saved) < 0.05 ? plans.length < 2 ? 'This is the starting set-up' : 'This is the quickest plan, with the starting set-up' : `${gained(saved, 1)} than ${than}`;
  change.className = Math.abs(saved) < 0.05 ? '' : saved > 0 ? 'time-gained' : 'time-lost';
  cards(i => clock(all[i].total), i => all[i].total - quickest.total < 0.05 ? 'Quickest' : `${(all[i].total - quickest.total).toFixed(1)} s slower`);
  drawLaps(laps, lap);
  if (plans.length > 1) drawPlans(all, quickest);
}

const raceAcross = (svg, right) => { const width = svg.clientWidth || 700, a = wet() ? 2 : 1, b = finish(); return { width, x: lap => 48 + (lap - a) / (b - a) * (width - 48 - right) }; };
const lapTicks = (x, bottom, tall, middle, words) => [...[2, 20, 40, 60].map(lap => make('text', { class: 'tick', x: x(lap), y: bottom + 20, 'text-anchor': 'middle' }, lap)), make('text', { class: 'tick', x: middle, y: tall - 4, 'text-anchor': 'middle' }, words)];

function drawLaps(laps, at) {
  const svg = $('race'), { width, x } = raceAcross(svg, 6), tall = 250, bottom = tall - 46, both = [usual[weather].laps, laps], all = both.flat().filter(l => !l.neutral).map(l => l.seconds), low = Math.floor(Math.min(...all)), high = Math.ceil(Math.max(...all));
  const y = v => bottom - (v - low) / (high - low) * (bottom - 8), parts = [], step = [1, 2, 5, 10].find(s => (high - low) / s < 7), right = width - 6;
  svg.setAttribute('viewBox', `0 0 ${width} ${tall}`);
  const gaps = []; // laps behind the safety car, where nobody is racing
  for (const l of laps) if (l.neutral) { if (gaps.at(-1)?.[1] >= l.lap - 2) gaps.at(-1)[1] = l.lap; else gaps.push([l.lap, l.lap]); }
  for (const [a, b] of gaps) parts.push(make('rect', { class: 'corner', x: x(a - 0.5), y: 8, width: x(b + 0.5) - x(a - 0.5), height: bottom - 8 }));
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) parts.push(make('line', { class: 'grid', x1: 48, x2: right, y1: y(v), y2: y(v) }), make('text', { class: 'tick', x: 40, y: y(v) + 5, 'text-anchor': 'end' }, `${Math.floor(v / 60)}:${String(v % 60).padStart(2, '0')}`));
  parts.push(...lapTicks(x, bottom, tall, (48 + width) / 2, 'Lap time, by lap of the race'));
  for (const [cls, list] of [['first', both[0]], ['mine', both[1]]]) {
    let stint = []; const end = () => { if (stint.length) parts.push(line(cls, stint)); stint = []; };
    for (const l of list) { if (l.neutral) { end(); continue; } stint.push([x(l.lap), y(l.seconds)]); if (l.pits) end(); }
    end();
  }
  $('grey').hidden = !gaps.length;
  parts.push(make('line', { class: 'now', x1: x(at), x2: x(at), y1: 8, y2: bottom }));
  redraw(svg, parts);
}

// Every plan as seconds ahead of or behind the quickest one, which is the flat line.
function drawPlans(all, quickest) {
  const svg = $('race-gap'), { width, x } = raceAcross(svg, 92), tall = 260, bottom = tall - 46, ahead = all.map(r => r.laps.map((l, k) => [l.lap, quickest.laps[k].total - l.total])), values = ahead.flat().map(p => p[1]);
  const low = Math.min(...values, -5) - 2, high = Math.max(...values, 5) + 2, y = v => bottom - (v - low) / (high - low) * (bottom - 8), step = [5, 10, 20, 50].find(s => (high - low) / s < 7) ?? 100, parts = [], looks = ['b', 'c'];
  svg.setAttribute('viewBox', `0 0 ${width} ${tall}`);
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) parts.push(make('line', { class: v ? 'grid' : 'zero', x1: 48, x2: width - 92, y1: y(v), y2: y(v) }), make('text', { class: 'tick', x: 40, y: y(v) + 5, 'text-anchor': 'end' }, `${v < 0 ? '−' : ''}${Math.abs(v)}`));
  parts.push(...lapTicks(x, bottom, tall, (48 + width - 92) / 2, 'Seconds ahead, by lap of the race'));
  const ends = ahead.map((list, i) => ({ i, y: y(list.at(-1)[1]) + 5 })).sort((a, b) => a.y - b.y);
  for (let k = 1; k < ends.length; k++) ends[k].y = Math.max(ends[k].y, ends[k - 1].y + 18);
  const over = Math.max(0, ends.at(-1).y - bottom - 4);
  const styles = ahead.map((_, i) => i === chosen ? 'a chosen' : looks.shift());
  ahead.map((list, i) => i).sort((a, b) => (a === chosen) - (b === chosen)).forEach(i => parts.push(line(styles[i], ahead[i].map(([lap, v]) => [x(lap), y(v)]))));
  for (const e of ends) parts.push(make('text', { class: e.i === chosen ? 'strong' : 'tick', x: width - 86, y: e.y - over }, COUNT[plans[e.i].stops.length]));
  redraw(svg, parts);
}

// --- The driver that taught itself ------------------------------------------------------------------------------

// Six attempts from its practice. It drives the starting set-up, whatever the sliders say, because that is the car it learned in.
let lessons = null, lesson = 0, computed = null, since = 0;
const SPOILED = { spun: 'Spun', off: 'Went off', stopped: 'Stopped' }, PAUSE = 1.5; // seconds to look at a mistake before it plays again
const practised = h => h ? `${Math.round(h)} hours` : 'No practice';
const cornerAt = place => circuit.turns.findLast(t => t.at - 12 <= place % track.n)?.name ?? 'the start';

async function loadLessons() {
  const answer = await fetch('learner.json');
  if (!answer.ok) throw new Error(answer.status);
  const data = await answer.json();
  computed = lapOf(model, track, SETUP, model.usual);
  lessons = { ...data, stages: data.stages.map(s => attempt(s, data.every, track.n, track.start)) };
  for (const s of lessons.stages) s.words = s.whole ? clock(s.seconds) : `${SPOILED[s.end]} ${s.metres < 200 ? `after ${s.metres} m` : `at ${cornerAt(s.at(s.seconds).place)}`}`;
  $('stages').replaceChildren(...lessons.stages.map((s, i) => {
    const b = document.createElement('button'), head = document.createElement('b'), result = document.createElement('span');
    b.type = 'button'; head.textContent = practised(s.hours); result.textContent = s.words; b.append(head, result);
    b.addEventListener('click', () => { chooseLesson(i); if (!still.matches) play(true); });
    return b;
  }));
  $('taught').textContent = lessons.minutes;
  $('steady').textContent = `I also started 100 copies of the finished driver at random places and let each drive for five minutes. At the end ${lessons.steady[0]} were still on the track, and ${lessons.steady[1]} copies of the second driver.`;
  lesson = lessons.stages.length - 1;
}
function openLesson() {
  $('room').classList.remove('lost');
  scene?.setWet(false); scene?.setWings(SETUP);
  trace.name('The computer driver', 'Computed lap');
  chooseLesson(lesson); drawPractice();
}
function chooseLesson(i) {
  lesson = i; since = 0;
  const s = lessons.stages[i], behind = s.seconds - computed.lap;
  [...$('stages').children].forEach((b, k) => b.setAttribute('aria-pressed', k === i));
  $('lesson-title').textContent = s.hours ? `After ${practised(s.hours)} of practice` : 'Before any practice';
  $('lesson-lap').textContent = s.whole ? clock(s.seconds) : s.words.split(' a')[0];
  $('lesson-change').textContent = s.whole ? `${behind.toFixed(2)} s slower than the computed lap` : `${s.metres} metres from the start line`;
  $('lap-now').textContent = `${practised(s.hours)}, ${s.words[0].toLowerCase()}${s.words.slice(1)}`;
  $('lesson-note').textContent = s.whole ? 'This is a flying lap. The pale car drives the computed lap, and both cross the line together.'
    : s.hours ? 'It starts at rest on the start line. The attempt ends when the car spins or is wholly past a white line. Then it brakes until it stops.' : 'It starts at rest on the start line, with its steering and pedals moving at random.';
  trace.set({ mine: s.lap, first: { speed: computed.speed, ...pedals(track, model, computed, SETUP) } });
  drawPractice(); show();
}
function seekLesson(share) { const s = lessons.stages[lesson]; since = Math.min(s.reach(track.start + share * track.n) ?? s.seconds, s.seconds - (s.whole ? 1e-3 : 0)); if (!s.whole && share > 0.995) since = s.settled; show(); }
function stepLesson(passed) { const s = lessons.stages[lesson]; since += passed; if (since >= s.settled + (s.whole ? 0 : PAUSE)) { since = 0; if (scene) { scene.keep($('before')); fadeOut(); } } show(); } // the lap ends a little to one side of where it began, so the picture fades across

function showLesson() {
  const s = lessons.stages[lesson], now = s.at(since), i = Math.floor(now.place) % track.n, over = !s.whole && since >= s.seconds, slide = s.slide(since), rested = over && since >= s.settled, done = Math.min(now.place - track.start, track.n - 1e-3), pale = s.whole ? placeOf(computed, since) : null;
  const write = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; }, turn = circuit.turns.findLast(t => t.at - 12 <= i), near = turn && i - turn.at < 22;
  write('corner', over ? SPOILED[s.end] : near ? turn.name : 'Interlagos'); write('speed-now', `${Math.round(rested && !s.wall ? 0 : 3.6 * (slide?.speed ?? now.speed))} km/h`);
  const grip = over ? rested ? s.wall ? 'At the barrier' : '' : 'Wheels locked' : now.speed < 4 && now.rear < 0.5 ? '' : now.front < -0.4 ? 'Front wheels locked' : now.rear < -0.4 ? 'Rear wheels locked' : now.rear > 0.3 ? 'Rear wheels spinning' : '';
  write('slip-now', grip); $('slip-now').hidden = !grip;
  const gap = s.whole ? since - (timeAt(computed, track.start + done) - begin(computed)) : 0;
  write('gap-now', s.whole ? `${Math.abs(gap).toFixed(2)} seconds ${gap < 0 ? 'ahead of' : 'behind'} the computed lap.` : `${since > s.seconds ? s.seconds.toFixed(1) : since.toFixed(1)} seconds from rest.`);
  $('place').value = 1000 * done / track.n;
  const spoken = near ? turn.name : `${Math.round(100 * done / track.n)}% of the lap`; if ($('place').ariaValueText !== spoken) $('place').ariaValueText = spoken;
  trace.now(track.start + done);
  if (!scene) return;
  scene.setCars(now.place, pale, !!track.flap[i] && now.pedal >= 0, playing && !over && !still.matches ? now.speed : 0, { ...now, steer: over ? 0 : now.steer, wheels: over ? [0, 0] : [1 + now.front, 1 + now.rear], slide });
  scene.render();
}

function drawPractice() {
  const svg = $('practice'), width = svg.clientWidth || 800, tall = 260, bottom = tall - 46, { hours, laps, stages } = lessons, all = laps.map(l => runs(hours, l)), times = all.flat(2).map(p => p[1]), end = hours.at(-1);
  const low = Math.floor(computed.lap) - 1, high = Math.ceil(Math.max(...times)), x = h => 48 + h / end * (width - 54), y = v => bottom - (v - low) / (high - low) * (bottom - 8), parts = [], step = high - low > 12 ? 4 : 2, apart = [50, 100, 200, 500].find(s => end / s * 90 < width - 54);
  svg.setAttribute('viewBox', `0 0 ${width} ${tall}`);
  parts.push(make('rect', { class: 'corner', x: x(0), y: 8, width: x(all[0][0][0][0]) - x(0), height: bottom - 8 }));
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) parts.push(make('line', { class: 'grid', x1: 48, x2: width - 6, y1: y(v), y2: y(v) }), make('text', { class: 'tick', x: 40, y: y(v) + 5, 'text-anchor': 'end' }, `${Math.floor(v / 60)}:${String(v % 60).padStart(2, '0')}`));
  for (let h = 0; h <= end; h += apart) parts.push(make('text', { class: 'tick', x: x(h), y: bottom + 20, 'text-anchor': h ? 'middle' : 'start' }, h));
  parts.push(make('text', { class: 'tick', x: (48 + width) / 2, y: tall - 4, 'text-anchor': 'middle' }, 'Hours of practice'), make('line', { class: 'zero', x1: 48, x2: width - 6, y1: y(computed.lap), y2: y(computed.lap) }), make('text', { class: 'tick', x: 56, y: y(computed.lap) + 16 }, 'Computed lap'));
  for (const [cls, list] of [['first', all[1]], ['mine', all[0]]]) for (const r of list) parts.push(line(cls, (r.length > 1 ? r : [r[0], r[0]]).map(([h, v]) => [x(h), y(v)])));
  const at = x(stages[lesson].hours);
  parts.push(make('line', { class: 'now', x1: at, x2: at, y1: 8, y2: bottom }));
  redraw(svg, parts);
}

// --- Starting up ----------------------------------------------------------------------------------------------

const sliders = s => { for (const id of DIALS) $(id).value = s[id]; $('tyre').value = s.tyre; };
const jump = e => { const svg = e.currentTarget, box = svg.getBoundingClientRect(); seek(Math.min(0.9999, Math.max(0, (e.clientX - box.left - PAD.left) / (box.width - PAD.left - PAD.right)))); };

function listen() {
  for (const id of DIALS) $(id).addEventListener('input', () => change());
  $('tyre').addEventListener('change', () => change());
  for (const id of ['dials', 'plan']) $(id).addEventListener('submit', e => e.preventDefault());
  $('reset').addEventListener('click', () => { sliders(SETUP); change(); $('find').focus({ preventScroll: true }); });
  $('find').addEventListener('click', () => {
    const stuck = lost, from = stuck ? { ...SETUP, fuel: setup.fuel, tyre: setup.tyre } : setup, { setup: found, saved } = quickestSetup(model, road(), loaded(from), !raceLap ? false : raceLap.wet ? extras() : true), edge = found.rear === 16;
    const words = stuck ? 'There was no lap to improve on, so the search began from the starting wings and brakes.' : saved < 0.005 ? 'This is already the quickest set-up the search can find.' : `The search moved the wings and brakes and found ${saved.toFixed(2)} seconds${raceLap && !raceLap.wet ? ' on a lap with half a tank of fuel' : ''}.`;
    sliders({ ...found, fuel: setup.fuel, tyre: setup.tyre });
    change(`${words}${edge ? ' It wants as much rear wing as it can get, because this model never lets the wing stall. A real team would stop sooner.' : ''}`);
  });
  for (const b of document.querySelectorAll('[data-room]')) b.addEventListener('click', async () => {
    if (b.dataset.room === 'learn' && !lessons) try { await loadLessons(); } catch (error) { console.warn(error); $('message').classList.remove('busy'); $('message').textContent = 'The attempts could not be loaded. Please try again in a moment.'; $('message').hidden = false; return; }
    $('message').hidden = true;
    enter(b.dataset.room);
  });
  for (const b of document.querySelectorAll('[data-view]')) b.addEventListener('click', () => look(b.dataset.view));
  $('camera').addEventListener('change', () => look($('camera').value));
  $('angle').addEventListener('change', () => scene?.face($('angle').value, !still.matches));
  $('piece').append(...PARTS.map(p => new Option(p.name, p.id))); $('piece').addEventListener('change', () => { part = null; choosePart($('piece').value || null); });
  for (const f of folds) f.addEventListener('toggle', () => { if (!f.open) return; if (room === 'learn') drawPractice(); if (room === 'circuit' && !lost) { drawGap(); show(); } rest(); });
  $('play').addEventListener('click', () => play(!playing));
  $('place').addEventListener('input', () => seek(Math.min($('place').value / 1000, 0.9999)));
  $('gap').addEventListener('pointerdown', jump); $('gap').addEventListener('pointermove', e => e.buttons && jump(e));
  $('wind').addEventListener('input', () => { drawForces(); show(); restDue = performance.now() + 120; });
  $('flap').addEventListener('change', () => { scene?.setFlap($('flap').checked); drawForces(); show(); rest(); });
  $('weather').addEventListener('change', () => { setWeather($('weather').value); rest(); });
  $('best-plan').addEventListener('click', () => { plans = freshPlans(); drawStints(); rest(); $('drive-lap').focus({ preventScroll: true }); });
  $('race-lap').addEventListener('input', planRace);
  $('drive-lap').addEventListener('click', () => { const lap = planRace.laps.find(l => l.lap === +$('race-lap').value); if (!lap || lap.neutral) return; raceLap = onLap(lap); $('back').hidden = false; traced(); $('back').focus({ preventScroll: true }); told = ''; update(true); document.querySelector('.garage').scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth' }); if (!still.matches) play(true); });
  $('back').addEventListener('click', () => { raceLap = null; (room === 'strategy' ? $('drive-lap') : document.querySelector(`[data-room=${room}]`)).focus({ preventScroll: true }); $('back').hidden = true; traced(); told = ''; update(true); });
  narrow.addEventListener('change', () => { arrange(); unfold(); show(); });
  addEventListener('resize', () => { drawPressure(); if (room === 'learn') drawPractice(); if (room === 'circuit' && !lost) drawGap(); rest(); show(); });
  $('scene').addEventListener('webglcontextlost', () => { $('flat').hidden = false; });
  $('scene').addEventListener('webglcontextrestored', () => { $('flat').hidden = true; show(); });
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(document.querySelector('.screen3d'));
}

async function start() {
  let feet;
  [circuit, model, wings, rain, feet] = await Promise.all(['circuit.json', 'model.json', '../aero-setup/wing.json', 'rain.json', 'pedals.json'].map(async path => (await fetch(path)).json()));
  wings.half = new Float64Array(await (await fetch('../aero-setup/wing-sure.bin')).arrayBuffer());
  track = buildTrack(circuit);
  rain.road = wetRoad(track, rain.kink);
  pole = { speed: model.pole.speed.map(v => v / 3.6), throttle: feet.throttle.map(v => v / 100), brake: feet.brake };
  // The hard tyre can be picked by hand, but the search for the quickest plan leaves it out because so few laps were driven on it.
  model.race.offset.HARD = rain.hard.offset; model.race.wear.HARD = rain.hard.wear; model.day.maxStint.HARD = rain.hard.longest;
  trace = strip($('strip'), { turns: circuit.turns, start: track.start, seek, names: { first: 'Starting set-up', real: 'Norris’s real pole lap' } });
  try {
    const [{ buildScene }, { Color }] = await Promise.all([import('./scene.js'), import('../assets/three/three.min.js')]);
    paint.Color = Color;
    scene = await buildScene($('scene'), circuit, track, { picked: id => id ? choosePart(id) : part && choosePart(part), turned: () => { $('angle').value = ''; } });
    scene.setReference(SETUP); scene.labels(placeLabels);
  } catch (error) { // no 3D here, so the page goes on without the picture
    console.warn(error);
    scene = null; $('flat').hidden = false; $('scene').hidden = true; $('room').classList.add('flat');
  }
  $('message').hidden = true; $('room').hidden = false;
  sliders(SETUP); setWeather('dry'); listen(); unfold(); choosePart(null); update(true); enter('circuit', false);
  play(!still.matches);
  requestAnimationFrame(t => { then = t; frame(t); });
}
start().catch(error => { console.error(error); $('message').classList.remove('busy'); $('message').textContent = 'The circuit could not be loaded. Please try again in a moment.'; });
