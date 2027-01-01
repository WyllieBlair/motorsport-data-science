import { drawIn } from '../assets/motion.js';
import { LIMITS, SETUP, buildTrack, frontWing, lapOf, placeAt, quickestPlan, quickestSetup, raceCar, raceTrim, runRace, sectionAt, timeAt } from './engine.js';

const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg', still = matchMedia('(prefers-reduced-motion:reduce)');
const DIALS = ['front', 'height', 'rear', 'brakes', 'fuel'], FAST = 250 / 3.6, PAD = { left: 40, right: 6 };
const clock = s => { const m = Math.floor(s / 60), h = Math.floor(m / 60); return h ? `${h}:${String(m % 60).padStart(2, '0')}:${(s % 60).toFixed(1).padStart(4, '0')}` : `${m}:${(s % 60).toFixed(3).padStart(6, '0')}`; };
const gained = (s, digits = 2) => Math.abs(s) < 0.5 * 10 ** -digits ? 'The same' : `${Math.abs(s).toFixed(digits)} s ${s > 0 ? 'quicker' : 'slower'}`;
const name = tyre => tyre[0] + tyre.slice(1).toLowerCase();
const make = (tag, attributes, text) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, v); if (text !== undefined) e.textContent = text; return e; };
const line = (cls, points) => make('path', { class: cls, d: points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('') });
const redraw = (svg, parts) => { svg.querySelectorAll(':scope>:not(title)').forEach(e => e.remove()); svg.append(...parts); };
const colour = token => getComputedStyle(document.body).getPropertyValue(`--${token}`).trim();

let circuit, model, wings, track, scene, setup = { ...SETUP }, mine, first, raceLap = null, plan, best, told = '', view = 'chase';
let seconds = 0, playing = false, seen = true, then = 0, airDue = 0;

// --- The lap ---------------------------------------------------------------------------------------------------

// On a race lap the fuel, tyres and grip come from the race. Otherwise they come from the sliders.
const lapWith = s => {
  const section = sectionAt(model, s);
  if (!section) return null;
  return raceLap ? lapOf(model, track, { ...s, fuel: raceLap.fuel }, section, { flap: false, grip: raceLap.grip }) : lapOf(model, track, s, section);
};
const begin = run => timeAt(run, track.start); // seconds from the track's first point to the start line
const placeOf = (run, t) => placeAt(run, t + begin(run));
const gapAt = place => (timeAt(first, place) - begin(first)) - (timeAt(mine, place) - begin(mine));

function change(why) {
  for (const id of DIALS) setup[id] = +$(id).value;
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
  $('fuel').disabled = $('tyre').disabled = !!raceLap;
  const next = lapWith(setup), place = mine ? placeOf(mine, seconds) : track.start;
  airDue = performance.now() + 90;
  scene?.setWings(setup);
  if (!next) {
    $('lap').textContent = $('lap-now').textContent = 'No answer'; $('change').textContent = '';
    $('advice').textContent = 'The air is likely to break away from a front wing this low and this steep, so there is no steady downforce to drive with. Raise it or flatten it.';
    $('find').disabled = false;
    return;
  }
  mine = next; first = lapWith(SETUP);
  seconds = fresh ? 0 : Math.min(Math.max(timeAt(mine, place) - begin(mine), 0), mine.lap - 1e-3); // keep the car where it was
  $('session').textContent = raceLap ? `Race lap ${raceLap.lap}, ${raceLap.tyre.toLowerCase()} tyres ${raceLap.age} ${raceLap.age === 1 ? 'lap' : 'laps'} old` : 'Qualifying lap';
  $('lap').textContent = clock(mine.lap);
  $('change').textContent = gained(first.lap - mine.lap) === 'The same' ? 'Level with the starting set-up' : `${gained(first.lap - mine.lap)} than the starting set-up`;
  $('lap-now').textContent = `${clock(mine.lap)}${Math.abs(first.lap - mine.lap) < 0.005 ? '' : `, ${gained(first.lap - mine.lap)}`}`;
  $('change').className = Math.abs(first.lap - mine.lap) < 0.005 ? '' : mine.lap < first.lap ? 'time-gained' : 'time-lost';
  $('advice').textContent = told || advice();
  facts(); drawSpeed(); drawGap(); paint(); planRace(); show();
}

// One thing worth knowing about this set-up, from what limits the car in the corners and under braking.
function advice() {
  const spent = mine.limit.reduce((sum, v, i) => { sum[v === 3 ? `brake${mine.held[i]}` : v] += mine.time[i + 1] - mine.time[i]; return sum; }, { 0: 0, 1: 0, 2: 0, 4: 0, brake1: 0, brake2: 0 });
  const front = spent[1], rear = spent[2], braking = spent.brake1 + spent.brake2;
  const bends = front > 1.6 * rear ? 'In most corners the front tyres run out of grip first, which drivers call understeer. More front wing would help, or less at the rear.'
    : rear > 1.6 * front ? 'In most corners the rear tyres run out of grip first, which drivers call oversteer. More rear wing would help, or less at the front.'
    : 'The two ends of the car run out of grip at about the same time in the corners.';
  const stops = spent.brake2 > 0.85 * braking ? 'The rear brakes reach their limit first, so try moving some braking to the front.'
    : spent.brake1 > 0.6 * braking ? 'The front brakes reach their limit first, so try moving some braking to the rear.' : 'The brakes are shared well.';
  return `${bends} ${stops}`;
}

function facts() {
  const press = q => 0.5 * track.density * FAST ** 2 * q / 1000, top = run => 3.6 * Math.max(...run.speed);
  const note = (id, now, was, digits, unit) => { const d = now - was; $(`${id}-note`).textContent = Math.abs(d) < 0.5 * 10 ** -digits ? 'As it started' : `${Math.abs(d).toFixed(digits)}${unit} ${d > 0 ? 'more' : 'less'}`; };
  for (const [id, read, digits, unit] of [['top', top, 0, ' km/h'], ['downforce', r => press(r.air.total), 1, ' kN'], ['drag', r => press(r.air.drag), 2, ' kN'], ['balance', r => 100 * r.air.share, 1, '%']]) {
    $(id).textContent = `${read(mine).toFixed(digits)}${unit}`; note(id, read(mine), read(first), digits, unit);
  }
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

function drawSpeed() {
  const svg = $('speed'), { width, x } = across(svg), tall = width < 600 ? 230 : 280, bottom = tall - 46, y = v => bottom - (v - 50) / 300 * (bottom - 8), parts = corners(x, 8, bottom, true);
  svg.setAttribute('viewBox', `0 0 ${width} ${tall}`);
  for (const v of [100, 200, 300]) parts.push(make('line', { class: 'grid', x1: PAD.left, x2: width - PAD.right, y1: y(v), y2: y(v) }), make('text', { class: 'tick', x: PAD.left - 8, y: y(v) + 5, 'text-anchor': 'end' }, v));
  if (!raceLap) parts.push(line('real', order().map(i => [x(i), y(model.pole.speed[from(i)])])));
  parts.push(line('first', order().map(i => [x(i), y(3.6 * first.speed[from(i)])])), line('mine', order().map(i => [x(i), y(3.6 * mine.speed[from(i)])])),
    make('text', { class: 'tick', x: (PAD.left + width) / 2, y: tall - 4, 'text-anchor': 'middle' }, 'Speed in km/h, by corner number'), make('line', { class: 'now', y1: 8, y2: bottom }));
  redraw(svg, parts);
  $('pole-name').parentElement.hidden = !!raceLap;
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

const HOLDS = [[0, 'rule'], [1, 'cmp'], [2, 'third'], [4, 'third'], [3, 'medium']];
function paint() {
  const how = $('paint').value, key = $('paint-key'), list = how === 'limit' ? [['Engine power', 'rule'], ['Front grip', 'cmp'], ['Rear grip', 'third'], ['Brakes', 'medium']] : how ? [['Gaining time', 'gain'], ['Losing time', 'loss'], ['No change', 'rule']] : [];
  key.replaceChildren(...list.map(([text, token]) => { const s = document.createElement('span'), i = document.createElement('i'); i.className = 'swatch'; i.style.background = `var(--${token})`; s.append(i, text); return s; }));
  key.hidden = !how || !scene;
  if (!scene) return;
  if (!how || (how === 'gain' && Math.abs(first.lap - mine.lap) < 1e-6)) return scene.paint(null);
  const { Color } = paint, shade = Object.fromEntries(['rule', 'cmp', 'third', 'medium', 'gain', 'loss'].map(t => [t, new Color(colour(t))])), holds = new Map(HOLDS), out = new Float32Array(track.n * 3), mix = new Color();
  for (let i = 0; i < track.n; i++) {
    if (how === 'limit') mix.copy(shade[holds.get(mine.limit[i])]);
    else { const d = 1000 * (1 / first.speed[i] - 1 / mine.speed[i]); mix.copy(shade.rule).lerp(shade[d > 0 ? 'gain' : 'loss'], Math.abs(d) < 0.02 ? 0 : Math.min(1, 0.35 + Math.abs(d) / 0.5)); } // thousandths of a second a metre
    mix.toArray(out, i * 3);
  }
  scene.paint(out);
}

// --- The moving car --------------------------------------------------------------------------------------------

function show() {
  const place = placeOf(mine, seconds), i = Math.floor(place) % track.n, done = ((place - track.start) % track.n + track.n) % track.n;
  const gap = gapAt(place), turn = circuit.turns.findLastIndex(t => t.at - 12 <= i);
  const write = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
  const near = circuit.turns[turn] && i - circuit.turns[turn].at < 22;
  write('corner', near ? circuit.turns[turn].name : 'Interlagos');
  write('speed-now', `${Math.round(3.6 * mine.speed[i])} km/h`);
  write('gap-now', Math.abs(gap) < 0.005 ? 'Level' : `${Math.abs(gap).toFixed(2)} s ${gap > 0 ? 'ahead' : 'behind'}`);
  write('limit-now', LIMITS[mine.limit[i]]);
  $('place').value = 1000 * done / track.n;
  for (const id of ['speed', 'gap']) { const now = $(id).querySelector('.now'), x = across($(id)).x(done); now?.setAttribute('x1', x); now?.setAttribute('x2', x); }
  if (!scene) return;
  scene.setCars(place, placeOf(first, seconds), !raceLap && !!track.flap[i]);
  scene.render();
}

function seek(share) { seconds = Math.min(Math.max(timeAt(mine, track.start + share * track.n) - begin(mine), 0), mine.lap - 1e-3); show(); }

function frame(now) {
  requestAnimationFrame(frame);
  const passed = Math.min((now - then) / 1000, 0.1); then = now;
  if (airDue && now > airDue && view === 'wing') { solveAir(); scene.render(); }
  if (!playing || !seen || document.hidden) return;
  seconds += passed;
  if (seconds >= mine.lap) seconds = 0;
  if (view === 'wing') scene?.stepAir(passed);
  show();
}

// The lines of air take longer to work out than a lap, so they wait until a slider pauses and someone is looking.
function solveAir() {
  airDue = 0;
  const answer = frontWing(wings, setup);
  scene.setAir(setup, answer);
  $('air-note').textContent = answer.settles ? 'A slice of the front wing. Blue air is moving faster than the car, and faster air under the wing pulls it down.'
    : 'The air is likely to break away from this wing. The lines show what theory says, but there is no steady answer.';
}

function play(on) { playing = on; $('play').textContent = on ? 'Pause' : 'Play'; }
function look(name) {
  view = name;
  for (const b of document.querySelectorAll('[data-view]')) b.setAttribute('aria-pressed', b.dataset.view === name);
  $('turners').hidden = name !== 'whole'; $('where').hidden = name === 'wing';
  $('air-note').hidden = name !== 'wing';
  if (name === 'wing' && airDue) solveAir();
  scene?.setView(name);
}

// --- The race --------------------------------------------------------------------------------------------------

function drawStints() {
  const edges = [0, ...plan.stops, model.race.laps];
  $('stints').replaceChildren(...plan.tyres.map((tyre, i) => {
    const box = document.createElement('fieldset'), title = document.createElement('legend'), pick = document.createElement('select');
    title.textContent = i ? `After stop ${i}` : 'To start';
    pick.append(...['SOFT', 'MEDIUM'].map(t => new Option(`${name(t)} tyres`, t, false, t === tyre))); pick.setAttribute('aria-label', `Tyres ${i ? `after stop ${i}` : 'to start'}`);
    pick.addEventListener('change', () => { plan.tyres[i] = pick.value; planRace(); });
    box.append(title);
    if (i) {
      const label = document.createElement('label'), words = document.createElement('span'), lap = document.createElement('b'), dial = document.createElement('input');
      lap.textContent = plan.stops[i - 1]; words.append('Stop on lap ', lap);
      Object.assign(dial, { type: 'range', min: 2, max: model.race.laps - 2, value: plan.stops[i - 1] });
      dial.addEventListener('input', () => { // stops stay in order, at least two laps apart
        const before = edges[i - 1] + 2, after = (plan.stops[i] ?? model.race.laps) - 2;
        plan.stops[i - 1] = Math.min(Math.max(+dial.value, before), after); edges[i] = plan.stops[i - 1];
        dial.value = plan.stops[i - 1]; lap.textContent = plan.stops[i - 1]; planRace();
      });
      label.append(words, dial); box.append(label);
    }
    box.append(pick);
    return box;
  }));
}

let usualRace;
function planRace() {
  const section = sectionAt(model, setup);
  if (!section) return;
  usualRace ??= runRace(model, raceCar(model, track, SETUP, model.usual), best);
  const ran = runRace(model, raceCar(model, track, setup, section), plan), saved = usualRace.total - ran.total;
  planRace.laps = ran.laps;
  $('race-time').textContent = clock(ran.total);
  $('race-change').textContent = Math.abs(saved) < 0.05 ? 'The quickest plan, with the starting set-up' : `${gained(saved, 1)} than the quickest plan with the starting set-up`;
  $('race-change').className = Math.abs(saved) < 0.05 ? '' : saved > 0 ? 'time-gained' : 'time-lost';
  const edges = [0, ...plan.stops, model.race.laps], long = plan.tyres.map((t, i) => [t, edges[i + 1] - edges[i]]).find(([t, n]) => n > model.day.maxStint[t]);
  $('rule').textContent = new Set(plan.tyres).size < 2 ? 'This plan breaks the rules: every driver must use two types of tyre in a dry race.'
    : long ? `No ${long[0].toLowerCase()} tyre has lasted ${long[1]} laps here in a race I have data for. The longest was ${model.day.maxStint[long[0]]}.` : '';
  $('bar').replaceChildren(...plan.tyres.map((t, i) => { const d = document.createElement('div'); d.className = `stint ${t}`; d.style.flex = `${edges[i + 1] - edges[i]} 1 0`; d.textContent = `${name(t)}, ${edges[i + 1] - edges[i]}`; return d; }));
  const svg = $('race'), width = svg.clientWidth || 700, tall = 250, bottom = tall - 46, all = [...ran.laps, ...usualRace.laps].map(l => l.seconds), low = Math.floor(Math.min(...all)), high = Math.ceil(Math.max(...all));
  const left = 48, x = lap => left + (lap - 1) / (model.race.laps - 1) * (width - left - 6), y = v => bottom - (v - low) / (high - low) * (bottom - 8), parts = [];
  svg.setAttribute('viewBox', `0 0 ${width} ${tall}`);
  for (let v = low; v <= high; v += high - low > 6 ? 2 : 1) parts.push(make('line', { class: 'grid', x1: left, x2: width - 6, y1: y(v), y2: y(v) }), make('text', { class: 'tick', x: left - 8, y: y(v) + 5, 'text-anchor': 'end' }, `${Math.floor(v / 60)}:${String(v % 60).padStart(2, '0')}`));
  for (const lap of [1, 20, 40, 60]) parts.push(make('text', { class: 'tick', x: x(lap), y: bottom + 20, 'text-anchor': 'middle' }, lap));
  parts.push(make('text', { class: 'tick', x: (left + width) / 2, y: tall - 4, 'text-anchor': 'middle' }, 'Lap time, by lap of the race'));
  for (const [cls, laps] of [['first', usualRace.laps], ['mine', ran.laps]]) { let stint = []; for (const l of laps) { stint.push([x(l.lap), y(l.seconds)]); if (l.pits || l === laps.at(-1)) { parts.push(line(cls, stint)); stint = []; } } }
  parts.push(make('line', { class: 'now', x1: x(+$('race-lap').value), x2: x(+$('race-lap').value), y1: 8, y2: bottom }));
  redraw(svg, parts);
  $('race-lap-text').textContent = $('race-lap').value;
}

function setPlan(stops) { const { tyres, stops: laps } = quickestPlan(model.day, stops); plan = { tyres: [...tyres], stops: [...laps] }; $('stops').value = stops; drawStints(); }

// --- Starting up ----------------------------------------------------------------------------------------------

const sliders = s => { for (const id of DIALS) $(id).value = s[id]; $('tyre').value = s.tyre; };
const jump = e => { const svg = e.currentTarget, box = svg.getBoundingClientRect(); seek(Math.min(0.9999, Math.max(0, (e.clientX - box.left - PAD.left) / (box.width - PAD.left - PAD.right)))); };

function listen() {
  for (const id of DIALS) $(id).addEventListener('input', () => change());
  $('tyre').addEventListener('change', () => change());
  for (const id of ['dials', 'plan']) $(id).addEventListener('submit', e => e.preventDefault());
  $('reset').addEventListener('click', () => { sliders(SETUP); change(); });
  $('find').addEventListener('click', () => {
    const from = lapWith(setup) ? setup : SETUP, { setup: found, saved } = quickestSetup(model, track, { ...from, brakes: from.brakes }, !!raceLap), edge = found.rear === 16;
    const words = saved < 0.005 ? 'This is already the quickest set-up the search can find.' : `The search moved the wings and brakes and found ${saved.toFixed(2)} seconds.`;
    sliders({ ...found, fuel: setup.fuel, tyre: setup.tyre });
    change(`${words}${edge ? ' It wants as much rear wing as it can get, because this model never lets the wing stall. A real team would stop sooner.' : ''}`);
  });
  for (const b of document.querySelectorAll('[data-view]')) b.addEventListener('click', () => look(b.dataset.view));
  for (const [id, act] of [['turn-left', () => scene.turnBy(-1)], ['turn-right', () => scene.turnBy(1)], ['closer', () => scene.zoomBy(1)], ['further', () => scene.zoomBy(-1)]]) $(id).addEventListener('click', act);
  $('play').addEventListener('click', () => play(!playing));
  $('place').addEventListener('input', () => seek(Math.min($('place').value / 1000, 0.9999)));
  for (const id of ['speed', 'gap']) { $(id).addEventListener('pointerdown', jump); $(id).addEventListener('pointermove', e => e.buttons && jump(e)); }
  $('paint').addEventListener('change', () => { paint(); show(); });
  $('stops').addEventListener('change', () => { setPlan(+$('stops').value); planRace(); });
  $('best-plan').addEventListener('click', () => { setPlan(best.stops.length); planRace(); });
  $('race-lap').addEventListener('input', planRace);
  $('drive-lap').addEventListener('click', () => { raceLap = planRace.laps[$('race-lap').value - 1]; $('back').hidden = false; told = ''; update(true); if (view === 'wing') look('chase'); document.querySelector('.garage').scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth' }); if (!still.matches) play(true); });
  $('back').addEventListener('click', () => { raceLap = null; $('back').hidden = true; told = ''; update(true); });
  addEventListener('resize', () => { drawSpeed(); drawGap(); planRace(); show(); });
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(document.querySelector('.screen3d'));
}

async function start() {
  [circuit, model, wings] = await Promise.all(['circuit.json', 'model.json', '../aero-setup/wing.json'].map(async path => (await fetch(path)).json()));
  wings.half = new Float64Array(await (await fetch('../aero-setup/wing-sure.bin')).arrayBuffer());
  track = buildTrack(circuit);
  best = [1, 2, 3].map(n => quickestPlan(model.day, n)).reduce((a, b) => b.loss < a.loss ? b : a);
  $('pole-name').textContent = 'Lando Norris’s real pole lap, 2025';
  try {
    const [{ buildScene }, { Color }] = await Promise.all([import('./scene.js'), import('../assets/three/three.min.js')]);
    paint.Color = Color;
    scene = await buildScene($('scene'), circuit, track);
    scene.setReference(SETUP);
  } catch (error) { // no 3D here, so the page goes on without the picture
    console.warn(error);
    scene = null; $('flat').hidden = false; $('scene').hidden = true; document.querySelector('.views').hidden = true;
  }
  $('message').hidden = true; $('room').hidden = false;
  sliders(SETUP); setPlan(best.stops.length); listen(); update(true);
  play(!still.matches);
  drawIn($('speed'));
  requestAnimationFrame(t => { then = t; frame(t); });
}
start().catch(error => { console.error(error); $('message').classList.remove('busy'); $('message').textContent = 'The circuit could not be loaded. Please try again in a moment.'; });
