import { drawIn } from '../assets/motion.js';
import { car, wing } from './engine.js';

const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg';
const wingDials = ['height', 'angle', 'camber', 'thickness'], carDials = { ride: 'Vehicle_Ride_Height', pitch: 'Vehicle_Pitch', diffuser: 'Rear_Diffusor_Angle' };
const signed = (v, digits = 3) => `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(digits)}`;
let wings, cars, loaded = null, sweepFor = '', curve = [], waiting;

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

function drawWing(now) {
  const width = $('wing').clientWidth || 600, height = Math.min(360, width * 0.6), scale = width / 1.75, left = width * 0.2, floor = height - 26;
  $('wing').setAttribute('viewBox', `0 0 ${width} ${height}`);
  const at = ([x, y]) => [left + x * scale, floor - y * scale], LONG = 0.055;
  const lines = now.surface.filter((q, i) => q.cp < 0 && i % 2 === 0).map(q => {
    const [a, b] = [at([q.x, q.y]), at([q.x + q.nx * -q.cp * LONG, q.y + q.ny * -q.cp * LONG])];
    return make('line', { class: 'pull', x1: a[0], y1: a[1], x2: b[0], y2: b[1] });
  });
  const parts = [make('rect', { class: 'ground', x: 0, y: floor, width, height: height - floor }), ...lines];
  if (loaded) {
    // The underside runs from the front of the wing to the back. Each stored point falls between two pieces of it.
    const under = now.surface.filter(q => q.ny < 0).sort((a, b) => a.x - b.x), first = under[0].x, long = under.at(-1).x - first;
    parts.push(make('path', { class: 'real', d: path(wings.x_c.map((x, i) => {
      const next = Math.max(1, under.findIndex(r => r.x >= first + x * long)), [a, b] = [under[next - 1], under[next]], part = (first + x * long - a.x) / (b.x - a.x);
      const mix = k => a[k] + part * (b[k] - a[k]), q = { x: mix('x'), y: mix('y'), nx: mix('nx'), ny: mix('ny') }, pull = Math.max(0, -loaded.under[i]) * LONG;
      return at([q.x + q.nx * pull, q.y + q.ny * pull]);
    })) }));
  }
  parts.push(make('path', { class: 'body', d: `${path(now.points.map(at))}Z` }), make('text', { x: 10, y: floor + 19 }, 'Ground'), make('text', { x: width - 10, y: 18, 'text-anchor': 'end' }, 'Air flows this way, left to right'));
  redraw($('wing'), ...parts);
}

// Working out every height is the slow part, so it waits until a slider pauses.
function findCurve(inputs) {
  const [, ...rest] = inputs, key = rest.join();
  if (key === sweepFor) return;
  curve = Array.from({ length: 24 }, (_, i) => { const h = 0.08 * 7.5 ** (i / 23), p = wing(wings, h, ...rest); return { h, cl: p.downforce, ideal: p.cl, settles: p.settles }; });
  sweepFor = key;
}

function drawSweep(inputs, now) {
  const [height] = inputs;
  const good = curve.filter(p => p.settles), first = good[0]?.h ?? 0.6, most = Math.max(1, ...good.map(p => p.ideal)) * 1.05, step = most > 2.5 ? 1 : 0.5;
  const width = $('sweep').clientWidth || 800, tall = 280, x = h => 34 + (h - 0.08) / 0.52 * (width - 50), y = c => 240 - c / most * 225;
  $('sweep').setAttribute('viewBox', `0 0 ${width} ${tall}`);
  const parts = [];
  if (first > 0.081) parts.push(make('rect', { class: 'unsettled', x: x(0.08), y: 15, width: x(first) - x(0.08), height: 225 }));
  for (let c = 0; c <= most; c += step) parts.push(make('line', { class: 'grid', x1: 34, x2: width - 16, y1: y(c), y2: y(c) }), make('text', { class: 'tick', x: 0, y: y(c) + 5 }, c));
  for (const h of [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]) parts.push(make('text', { class: 'tick', x: x(h), y: 260, 'text-anchor': h === 0.6 ? 'end' : 'middle' }, `${Math.round(h * 100)}%`));
  parts.push(make('path', { class: 'theory', d: path(good.map(p => [x(p.h), y(p.ideal)])) }), make('path', { class: 'learned', d: path(good.map(p => [x(p.h), y(p.cl)])) }),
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
  drawWing(now);
  $('real-key').hidden = $('dot-key').hidden = !loaded;
  $('theory').textContent = now.cl.toFixed(2);
  for (const [id, value] of [['downforce', now.downforce.toFixed(3)], ['drag', now.drag.toFixed(4)], ['ratio', (now.downforce / now.drag).toFixed(0)]]) $(id).textContent = now.settles ? value : 'No answer';
  $('theory-note').textContent = now.settles ? `${Math.round(now.downforce / now.cl * 100)}% of it survives friction` : '';
  $('downforce-note').textContent = loaded ? `Full simulation: ${loaded.cl.toFixed(3)}` : '';
  $('drag-note').textContent = loaded ? `Full simulation: ${loaded.cd.toFixed(4)}` : '';
  $('ratio-note').textContent = loaded ? `Full simulation: ${(loaded.cl / loaded.cd).toFixed(0)}` : '';
  clearTimeout(waiting);
  if (quick && inputs.slice(1).join() !== sweepFor) waiting = setTimeout(() => showWing(), 90);
  else describe(inputs, now);
}

// The chart of every height, and the sentence that depends on it.
function describe(inputs, now) {
  const [height] = inputs;
  findCurve(inputs);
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
  drawCar(now, was);
  const front = now.clf - was.clf, rear = now.clr - was.clr;
  $('car-headline').textContent = !moved ? 'The car as it was simulated, beside what the model expected.'
    : Math.max(Math.abs(front), Math.abs(rear)) < 0.006 ? 'Hardly any change in lift at either end.'
    : Math.abs(front) > Math.abs(rear) ? `The front changes most: ${front < 0 ? 'more grip from the air there' : 'the air presses less on the front wheels'}.`
    : `The rear changes most: ${rear < 0 ? 'more grip from the air there' : 'the air presses less on the rear wheels'}.`;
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
  const wide = t => `${Math.round(t.in[0] * 100)}% high, ${t.in[1].toFixed(1)}° angle, ${(t.in[2] * 100).toFixed(1)}% curve`;
  $('unseen').replaceChildren(new Option('None, use the sliders', ''), ...wings.tests.map((t, i) => [t, i]).sort((a, b) => a[0].in[0] - b[0].in[0]).map(([t, i]) => new Option(wide(t), i)));
  $('car').replaceChildren(...cars.tests.map((t, i) => new Option(`Car ${t.run}`, i)));
  // Start on the car with the most ordinary set-up, so there is room to move every slider both ways.
  const odd = t => Object.values(carDials).reduce((sum, name) => sum + (t.in[cars.names.indexOf(name)] / (name === 'Vehicle_Pitch' ? 1 : 50)) ** 2, 0);
  $('car').value = cars.tests.reduce((best, t, i) => odd(t) < odd(cars.tests[best]) ? i : best, 0);
  $('height').value = 0.3; $('angle').value = 4; $('camber').value = 4; $('thickness').value = 12;
  $('message').hidden = true; $('room').hidden = false;
  showWing(); showCar(true); drawIn($('sweep'));
}

for (const id of wingDials) $(id).addEventListener('input', () => { loaded = null; $('unseen').value = ''; showWing(true); });
$('unseen').addEventListener('change', () => {
  loaded = $('unseen').value === '' ? null : wings.tests[$('unseen').value];
  if (loaded) wingDials.forEach((id, i) => { $(id).value = loaded.in[i] * (i > 1 ? 100 : 1); });
  showWing(); drawIn($('sweep'));
});
$('car').addEventListener('change', () => showCar(true));
$('reset').addEventListener('click', () => showCar(true));
for (const id of Object.keys(carDials)) $(id).addEventListener('input', () => showCar(false));
for (const id of ['wing-dials', 'car-dials']) $(id).addEventListener('submit', e => e.preventDefault());
addEventListener('resize', () => { if (cars) { showWing(); showCar(false); } });
start().catch(() => { $('message').textContent = 'The model could not be loaded. Please try again in a moment.'; });
