import { drawIn } from '../assets/motion.js';
import { airView } from './air-view.js';
import { aeroMap, car, ends, wing } from './engine.js';

const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg';
const wingDials = ['height', 'angle', 'camber', 'thickness'], carDials = { ride: 'Vehicle_Ride_Height', pitch: 'Vehicle_Pitch', diffuser: 'Rear_Diffusor_Angle' };
const signed = (v, digits = 3) => `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(digits)}`;
let wings, cars, loaded = null, sweepFor = '', curve = [], waiting, mapping, turn = 0;
const picture = airView($('wing'));

function make(tag, attributes, text) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}
const path = points => points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(2)},${y.toFixed(2)}`).join('');
const redraw = (svg, ...parts) => { svg.querySelectorAll(':scope>:not(title)').forEach(e => e.remove()); svg.append(...parts); };

// The exact numbers of a loaded wing, because the sliders move in steps.
const settings = () => loaded ? loaded.in : wingDials.map(id => +$(id).value / (['camber', 'thickness'].includes(id) ? 100 : 1));

// The pressure along the wing, drawn the way aerodynamicists draw it: suction upwards, front of the wing on the left.
function drawPressure(now) {
  const width = $('pressure').clientWidth || 600, tall = 280, left = 34, bottom = 240;
  const nose = Math.min(...now.points.map(p => p[0])), long = Math.max(...now.points.map(p => p[0])) - nose;
  const sides = [q => q.ny < 0, q => q.ny >= 0].map(of => now.surface.filter(of).map(q => [(q.x - nose) / long, -q.cp]).sort((a, b) => a[0] - b[0]));
  const most = Math.ceil(Math.max(1.5, ...sides.flat().map(p => p[1]), ...(loaded ? loaded.under.map(v => -v) : [])) * 2) / 2, step = most > 3 ? 2 : 1;
  const x = v => left + v * (width - left - 16), y = v => bottom - (v + 1) / (most + 1) * 225;
  $('pressure').setAttribute('viewBox', `0 0 ${width} ${tall}`);
  const parts = [];
  for (let v = -1; v <= most; v += v < 0 ? 1 : step) parts.push(make('line', { class: v ? 'grid' : 'zero', x1: left, x2: width - 16, y1: y(v), y2: y(v) }), make('text', { class: 'tick', x: 0, y: y(v) + 5 }, v ? signed(-v, 0) : '0'));
  for (const v of [0, 0.25, 0.5, 0.75, 1]) parts.push(make('text', { class: 'tick', x: x(v), y: 260, 'text-anchor': v === 1 ? 'end' : 'middle' }, v === 0 ? 'Front' : v === 1 ? 'Back' : `${v * 100}%`));
  parts.push(make('path', { class: 'top', d: path(sides[1].map(([a, b]) => [x(a), y(b)])) }), make('path', { class: 'under', d: path(sides[0].map(([a, b]) => [x(a), y(b)])) }));
  if (loaded) parts.push(make('path', { class: 'real', d: path(wings.x_c.map((v, i) => [x(v), y(-loaded.under[i])])) }));
  redraw($('pressure'), ...parts);
}

// Working out every height is the slow part, so it waits until a slider pauses, and lets the page breathe between heights.
async function findCurve(inputs) {
  const [, ...rest] = inputs, key = rest.join(), mine = ++turn, next = [];
  if (key === sweepFor) return true;
  for (let i = 0; i < 24; i++) {
    const h = 0.08 * 7.5 ** (i / 23), p = wing(wings, h, ...rest);
    next.push({ h, cl: p.downforce, sd: p.sd, theory: p.cl, settles: p.settles });
    if (i % 3 === 2) await new Promise(done => setTimeout(done));
    if (mine !== turn) return false;  // a slider has moved since
  }
  curve = next; sweepFor = key;
  return true;
}

function drawSweep(inputs, now) {
  const [height] = inputs;
  const good = curve.filter(p => p.settles), first = good[0]?.h ?? 0.6, most = Math.max(1, ...good.map(p => Math.max(p.theory, p.cl))) * 1.05, step = most > 2.5 ? 1 : 0.5;
  const width = $('sweep').clientWidth || 800, tall = 280, x = h => 34 + (h - 0.08) / 0.52 * (width - 50), y = c => 240 - c / most * 225;
  $('sweep').setAttribute('viewBox', `0 0 ${width} ${tall}`);
  const parts = [];
  if (first > 0.081) parts.push(make('rect', { class: 'unsettled', x: x(0.08), y: 15, width: x(first) - x(0.08), height: 225 }));
  for (let c = 0; c <= most; c += step) parts.push(make('line', { class: 'grid', x1: 34, x2: width - 16, y1: y(c), y2: y(c) }), make('text', { class: 'tick', x: 0, y: y(c) + 5 }, c));
  for (const h of [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]) parts.push(make('text', { class: 'tick', x: x(h), y: 260, 'text-anchor': h === 0.6 ? 'end' : 'middle' }, `${Math.round(h * 100)}%`));
  parts.push(make('path', { class: 'likely', d: `${path([...good.map(p => [x(p.h), y(p.cl + 2 * p.sd)]), ...[...good].reverse().map(p => [x(p.h), y(p.cl - 2 * p.sd)])])}Z` }),
    make('path', { class: 'theory', d: path(good.map(p => [x(p.h), y(p.theory)])) }), make('path', { class: 'learned', d: path(good.map(p => [x(p.h), y(p.cl)])) }),
    make('line', { class: 'cursor', x1: x(height), x2: x(height), y1: 15, y2: 240 }));
  if (loaded) parts.push(make('rect', { class: 'real', x: x(height) - 7, y: y(loaded.cl) - 7, width: 14, height: 14 }));
  if (now.settles) parts.push(make('circle', { class: 'here', cx: x(height), cy: y(now.downforce), r: 5 }));
  redraw($('sweep'), ...parts);
  $('no-answer').hidden = first <= 0.081;
}

function showWing(quick = false) {
  const inputs = settings(), now = wing(wings, ...inputs), [height, angle, camber, thickness] = inputs;
  $('height-text').textContent = `${(height * 100).toFixed(1)}% of its length`;
  $('angle-text').textContent = `${angle.toFixed(1)}°`;
  $('camber-text').textContent = `${(camber * 100).toFixed(1)}%`;
  $('thickness-text').textContent = `${(thickness * 100).toFixed(1)}%`;
  picture.show(now, quick);
  drawPressure(now);
  $('real-key').hidden = $('dot-key').hidden = !loaded;
  $('theory').textContent = now.cl.toFixed(2);
  for (const [id, value] of [['downforce', now.downforce.toFixed(3)], ['drag', now.drag.toFixed(4)], ['ratio', (now.downforce / now.drag).toFixed(0)]]) $(id).textContent = now.settles ? value : 'No answer';
  $('theory-note').textContent = `Without friction: ${now.ideal.toFixed(2)}`;
  $('downforce-note').textContent = loaded ? `Full simulation: ${loaded.cl.toFixed(3)}` : '';
  $('likely').textContent = now.settles ? `Likely between ${(now.downforce - 2 * now.sd).toFixed(3)} and ${(now.downforce + 2 * now.sd).toFixed(3)}` : '';
  $('drag-note').textContent = loaded ? `Full simulation: ${loaded.cd.toFixed(4)}` : '';
  $('ratio-note').textContent = loaded ? `Full simulation: ${(loaded.cl / loaded.cd).toFixed(0)}` : '';
  clearTimeout(waiting);
  if (quick) waiting = setTimeout(() => showWing(), 90);
  else describe(inputs, now);
}

// The chart of every height, and the sentence that depends on it.
async function describe(inputs, now) {
  const [height] = inputs;
  if (!await findCurve(inputs)) return;
  drawSweep(inputs, now);
  const good = curve.filter(p => p.settles), best = good.reduce((a, b) => b.cl > a.cl ? b : a, good[0]);
  if (!now.settles) $('headline').textContent = 'Too much to ask of the air. It is likely to break away from this wing, so there is no steady answer.';
  else if (loaded) $('headline').textContent = `The model never saw this wing. Its downforce is ${(Math.abs(now.downforce - loaded.cl) / loaded.cl * 100).toFixed(1)}% away from the full simulation.`;
  else if (best === good[0]) $('headline').textContent = 'This wing still gains downforce as low as the model can follow it.';
  else if (height < best.h * 0.93) $('headline').textContent = `Too low. This wing works best at about ${Math.round(best.h * 100)}% of its length above the ground.`;
  else if (height > best.h * 1.07) $('headline').textContent = `Lower would give more downforce, down to about ${Math.round(best.h * 100)}% of its length.`;
  else $('headline').textContent = 'About the best height for this wing. Any lower and friction wins.';
}

function showCar(fresh) {
  const chosen = cars.tests[$('car').value], inputs = [...chosen.in];
  if (fresh) for (const [id, name] of Object.entries(carDials)) $(id).value = chosen.in[cars.names.indexOf(name)];
  let moved = false;
  for (const [id, name] of Object.entries(carDials)) {
    const i = cars.names.indexOf(name);
    if (Math.abs($(id).value - chosen.in[i]) > +$(id).step * 0.51) { inputs[i] = +$(id).value; moved = true; }
  }
  const [ride, pitch, diffuser] = Object.values(carDials).map(name => inputs[cars.names.indexOf(name)]);
  $('ride-text').textContent = `${signed(ride, 0)} mm`;
  $('pitch-text').textContent = Math.abs(pitch) < 0.005 ? 'Level' : `${Math.abs(pitch).toFixed(2)}° ${pitch > 0 ? 'up' : 'down'}`;
  $('diffuser-text').textContent = signed(diffuser, 0);
  const now = car(cars, inputs), was = car(cars, chosen.in);
  for (const [id, force] of [['front', 'clf'], ['rear', 'clr'], ['car-drag', 'cd']]) {
    $(id).textContent = signed(now[force]);
    const change = now[force] - was[force];
    $(`${id}-note`).textContent = moved ? `${change < 0 ? 'Down' : 'Up'} ${Math.abs(change).toFixed(3)}` : `Full simulation: ${signed(chosen[force])}`;
  }
  drawCar(now, was); drawMap(inputs, ride, pitch);
  const front = now.clf - was.clf, rear = now.clr - was.clr;
  $('car-headline').textContent = !moved ? 'The car as it was simulated, beside what the model expected.'
    : Math.max(Math.abs(front), Math.abs(rear)) < 0.006 ? 'Hardly any change in lift at either end.'
    : Math.abs(front) > Math.abs(rear) ? `The front changes most: ${front < 0 ? 'more grip from the air there' : 'the air presses less on the front wheels'}.`
    : `The rear changes most: ${rear < 0 ? 'more grip from the air there' : 'the air presses less on the rear wheels'}.`;
}

// What teams call an aero map: one force at every front and rear ride height.
const views = {
  balance: ['Front lift minus rear lift', f => f.clf - f.clr, 'Stronger blue means more of the air’s grip is at the front.'],
  front: ['Front lift', f => f.clf, 'Stronger blue means the air presses harder on the front wheels.'],
  rear: ['Rear lift', f => f.clr, 'Stronger blue means the air presses harder on the rear wheels.'],
  drag: ['Drag', f => f.cd, 'Stronger blue means less drag.'],
};
const SIZE = 13, heights = Array.from({ length: SIZE }, (_, i) => -60 + i * 10);
function drawMap(inputs, ride, pitch) {
  const key = inputs.filter((_, i) => ![carDials.ride, carDials.pitch].includes(cars.names[i])).join();
  if (mapping?.key !== key) mapping = { key, forces: aeroMap(cars, inputs, heights, heights) };
  const [name, read, note] = views[$('map-of').value], values = mapping.forces.map(row => row.map(f => f && read(f))), all = values.flat().filter(v => v !== null), low = Math.min(...all), high = Math.max(...all);
  const width = $('map').clientWidth || 600, tall = Math.min(440, width * 0.9), left = 52, bottom = tall - 50, w = (width - left) / SIZE, h = bottom / SIZE;
  const [front, rear] = ends(ride, pitch), at = (x, y) => [left + (x / 10 + SIZE / 2) * w, bottom - (y / 10 + SIZE / 2) * h], ring = at(front, rear), parts = [];
  $('map').setAttribute('viewBox', `0 0 ${width} ${tall}`);
  values.forEach((row, j) => row.forEach((v, i) => {
    if (v !== null) parts.push(make('rect', { class: 'cell', x: left + i * w, y: bottom - (j + 1) * h, width: w, height: h, 'fill-opacity': (0.06 + 0.6 * (high - v) / (high - low)).toFixed(3) }));
  }));
  for (const j of [0, 2, 4, 6, 8, 10, 12]) for (const i of width < 480 ? [1, 4, 8, 11] : [0, 2, 4, 6, 8, 10, 12]) {
    const [x, y] = at(heights[i], heights[j]);
    if (values[j][i] !== null && Math.hypot(x - ring[0], y - ring[1]) > 30) parts.push(make('text', { x, y: y + 5, 'text-anchor': 'middle' }, signed(values[j][i], 2)));
  }
  for (const v of [-50, 0, 50]) {
    const text = v ? `${v < 0 ? '−' : '+'}50` : '0';
    parts.push(make('text', { class: 'tick', x: at(v, 0)[0], y: bottom + 19, 'text-anchor': 'middle' }, text), make('text', { class: 'tick', x: left - 8, y: at(0, v)[1] + 5, 'text-anchor': 'end' }, text));
  }
  parts.push(make('text', { class: 'tick', x: left + (width - left) / 2, y: bottom + 42, 'text-anchor': 'middle' }, 'Front ride height (mm)'), make('circle', { class: 'here', cx: ring[0], cy: ring[1], r: 8 }));
  redraw($('map'), ...parts);
  $('mapname').textContent = `${name} at every front and rear ride height, from ${signed(low, 2)} to ${signed(high, 2)}`;
  $('map-note').textContent = `${note} The ring is your set-up: front ${signed(front, 0)} mm, rear ${signed(rear, 0)} mm.`;
}

function drawCar(now, was) {
  const width = $('bars').clientWidth || 600, x = v => (Math.min(0.45, Math.max(-0.3, v)) + 0.3) / 0.75 * width;
  $('bars').setAttribute('viewBox', `0 0 ${width} 190`);
  const parts = [];
  [['Front lift', 'clf'], ['Rear lift', 'clr'], ['Drag', 'cd']].forEach(([name, force], i) => {
    const y = 24 + i * 60;
    parts.push(make('text', { x: 0, y: y - 6 }, name), make('rect', { class: 'now', x: Math.min(x(0), x(now[force])), y, width: Math.abs(x(now[force]) - x(0)), height: 24 }),
      make('rect', { class: 'was', x: x(was[force]) - 1.5, y: y - 4, width: 3, height: 32 }));
  });
  parts.push(make('line', { class: 'zero', x1: x(0), x2: x(0), y1: 0, y2: 172 }), make('text', { x: x(0), y: 188, 'text-anchor': 'middle' }, '0'));
  redraw($('bars'), ...parts);
}

async function start() {
  [wings, cars] = await Promise.all(['wing', 'car'].map(async name => (await fetch(`${name}.json`)).json()));
  wings.half = new Float64Array(await (await fetch('wing-sure.bin')).arrayBuffer());
  const wide = t => `${Math.round(t.in[0] * 100)}% high, ${t.in[1].toFixed(1)}° angle, ${(t.in[2] * 100).toFixed(1)}% curve`;
  $('unseen').replaceChildren(new Option('None, use the sliders', ''), ...wings.tests.map((t, i) => [t, i]).sort((a, b) => a[0].in[0] - b[0].in[0]).map(([t, i]) => new Option(wide(t), i)));
  $('car').replaceChildren(...cars.tests.map((t, i) => new Option(`Car ${t.run}`, i)));
  // Start on the car with the most ordinary set-up, so there is room to move every slider both ways.
  const odd = t => Object.values(carDials).reduce((sum, name) => sum + (t.in[cars.names.indexOf(name)] / (name === 'Vehicle_Pitch' ? 1 : 50)) ** 2, 0);
  $('car').value = cars.tests.reduce((best, t, i) => odd(t) < odd(cars.tests[best]) ? i : best, 0);
  $('height').value = 0.3; $('angle').value = 4; $('camber').value = 4; $('thickness').value = 12;
  $('message').hidden = true; $('room').hidden = false;
  showWing(); showCar(true); drawIn($('sweep')); drawIn($('pressure'));
}

$('hold').hidden = picture.paused;
$('hold').addEventListener('click', () => { picture.pause(!picture.paused); $('hold').textContent = picture.paused ? 'Move the air' : 'Pause the air'; });
for (const id of wingDials) $(id).addEventListener('input', () => { loaded = null; $('unseen').value = ''; showWing(true); });
$('unseen').addEventListener('change', () => {
  loaded = $('unseen').value === '' ? null : wings.tests[$('unseen').value];
  if (loaded) wingDials.forEach((id, i) => { $(id).value = loaded.in[i] * (i > 1 ? 100 : 1); });
  showWing(); drawIn($('sweep')); drawIn($('pressure'));
});
$('car').addEventListener('change', () => showCar(true));
$('map-of').addEventListener('change', () => showCar(false));
$('reset').addEventListener('click', () => showCar(true));
for (const id of Object.keys(carDials)) $(id).addEventListener('input', () => showCar(false));
for (const id of ['wing-dials', 'car-dials']) $(id).addEventListener('submit', e => e.preventDefault());
addEventListener('resize', () => { if (cars) { showWing(); showCar(false); } });
start().catch(() => { $('message').textContent = 'The model could not be loaded. Please try again in a moment.'; });
