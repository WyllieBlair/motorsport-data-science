import { drawIn } from '../assets/motion.js';
import { CARS, LINES, between, biggestLosses, buildCircuit, lost, nearest, other, placeAt, timeAt } from './engine.js';

const ZOOMS = [90, 140, 220, 340, 520]; // metres of track across the shorter side of the close-up
const SCALES = [10, 20, 50, 100];
const MOST = 'Fastest';
const GROUPS = [['Australia', c => c.source !== 'tum'], ['Grand Prix circuits', c => c.source === 'tum']];
const PAD = { left: 40, right: 8, top: 10, bottom: 46 };

const $ = id => document.getElementById(id);
const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const draw = (tag, attributes, parent) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) e.setAttribute(name, value);
  parent?.append(e);
  return e;
};
const path = (points, close = true) => `M${points.map(p => p.map(v => v.toFixed(2)).join(' ')).join('L')}${close ? 'Z' : ''}`;
const km = place => `${((place % circuit.n) * circuit.step / 1000).toFixed(2)} km`;

const shown = new Set(['Fastest', 'Borrowed', 'Smoothest']);
const title = name => name === 'Borrowed' ? `Best for ${other(circuit.car) === 'F1' ? 'an F1 car' : 'a Supercar'}` : name;
const cars = {}, cells = {}, paths = {};
let data, circuit, place = 0, from = 0, zoom = 2, playing = null, view, dot, cursor, plot, asked;

const SOURCES = {
  tum: 'Track shape and width from the TUM racetrack database.',
  laps: 'Track shape and width worked out from my own iRacing laps. In tests the width was right to about 2 metres.',
  osm: 'Track shape from OpenStreetMap, which has no widths, so 10 metres is assumed all the way round. Distances start where the drawing starts, not at the finish line.'
};

const clear = svg => [...svg.children].forEach(e => e.tagName !== 'title' && e.remove());

function drawMaps() {
  const close = $('close'), whole = $('whole');
  clear(close);
  clear(whole);
  view = draw('g', {}, close);
  draw('path', { class: 'tarmac', 'fill-rule': 'evenodd', d: path(circuit.left) + path(circuit.right) }, view);
  const [a, b] = [circuit.left[0], circuit.right[0]];
  draw('line', { class: 'finish', x1: a[0], y1: a[1], x2: b[0], y2: b[1] }, view);
  for (const name of [...LINES].reverse()) paths[name] = [draw('path', { class: `line ${name}`, d: path(circuit.lines[name].points) }, view)];
  for (const name of [...LINES].reverse()) cars[name] = draw('circle', { class: `car ${name}` }, view);

  const xs = circuit.centre.map(p => p[0]), ys = circuit.centre.map(p => p[1]);
  const [x, y] = [Math.min(...xs), Math.min(...ys)], [w, h] = [Math.max(...xs) - x, Math.max(...ys) - y], edge = 0.05 * Math.max(w, h);
  whole.setAttribute('viewBox', [x - edge, y - edge, w + 2 * edge, h + 2 * edge].join(' '));
  draw('path', { class: 'road', d: path(circuit.centre) }, whole);
  dot = draw('circle', { r: 0.028 * Math.max(w, h) }, whole);
}

function drawSpeed() {
  const svg = $('speed'), width = svg.clientWidth || 800, height = svg.clientHeight || 260;
  clear(svg);
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  const all = LINES.flatMap(n => circuit.lines[n].speed);
  const low = Math.floor(Math.min(...all) / 50) * 50, high = Math.ceil(Math.max(...all) / 50) * 50;
  plot = { x: i => PAD.left + i / circuit.n * (width - PAD.left - PAD.right),
    y: v => height - PAD.bottom - (v - low) / (high - low) * (height - PAD.top - PAD.bottom), width, height };
  for (let v = low; v <= high; v += high - low > 200 ? 100 : 50) {
    draw('line', { class: 'grid', x1: PAD.left, x2: width - PAD.right, y1: plot.y(v), y2: plot.y(v) }, svg);
    draw('text', { x: PAD.left - 6, y: plot.y(v) + 5, 'text-anchor': 'end' }, svg).textContent = v;
  }
  for (let d = 0; d * 1000 < circuit.n * circuit.step; d++) {
    draw('text', { x: plot.x(d * 1000 / circuit.step), y: height - PAD.bottom + 20, 'text-anchor': 'middle' }, svg).textContent = d;
  }
  draw('text', { x: (width + PAD.left) / 2, y: height - 4, 'text-anchor': 'middle' }, svg).textContent = width < 400 ? 'km/h, by km from the start' : 'Speed in km/h, by km from the start';
  for (const name of [...LINES].reverse()) {
    paths[name][1] = draw('path', { class: `line ${name}`, d: path(circuit.lines[name].speed.map((v, i) => [plot.x(i), plot.y(v)]), false) }, svg);
  }
  cursor = draw('line', { class: 'now', y1: PAD.top, y2: height - PAD.bottom }, svg);
}

function drawTable() {
  $('lines').replaceChildren(...LINES.map(name => {
    const row = make('tr'), first = make('td'), label = make('label'), box = make('input');
    box.type = 'checkbox';
    box.checked = shown.has(name);
    box.addEventListener('change', () => { box.checked ? shown.add(name) : shown.delete(name); update(); });
    const key = draw('svg', { viewBox: '0 0 30 8', 'aria-hidden': 'true' });
    draw('path', { class: `line ${name}`, d: 'M0 4H30' }, key);
    label.append(box, key, title(name));
    first.append(label);
    cells[name] = [make('td'), make('td')];
    row.append(first, ...cells[name]);
    return row;
  }));
}

function drawJumps(id, rival) {
  $(id).replaceChildren(...biggestLosses(circuit, rival, MOST).map(stretch => {
    const button = make('button', '', `${km(stretch.middle)} into the lap`);
    button.type = 'button';
    button.prepend(make('b', '', `${stretch.seconds.toFixed(2)} s lost`));
    button.addEventListener('click', () => {
      stop();
      go(stretch.middle);
      $('close').scrollIntoView({ block: 'center' });
    });
    return button;
  }));
}

function update() {
  // While playing, every car has been driving for the same time. Otherwise they are side by side.
  const best = circuit.lines[MOST], after = playing ? timeAt(best, place) - timeAt(best, from) : 0;
  const box = $('close').getBoundingClientRect(), metre = Math.min(box.width, box.height) / ZOOMS[zoom];
  const [x, y] = between(circuit.centre, place);
  view.setAttribute('transform', `translate(${box.width / 2} ${box.height / 2}) scale(${metre}) translate(${-x} ${-y})`);
  for (const name of LINES) {
    const line = circuit.lines[name], at = playing ? placeAt(line, timeAt(line, from) + after) : place;
    const [cx, cy] = between(line.points, at), gap = lost(line, best, from, place), hidden = !shown.has(name);
    cars[name].setAttribute('cx', cx);
    cars[name].setAttribute('cy', cy);
    cars[name].setAttribute('r', 7 / metre);
    for (const e of [cars[name], ...paths[name]]) e.toggleAttribute('hidden', hidden);
    cells[name][0].textContent = `${Math.round(between(line.speed, at))} km/h`;
    cells[name][1].textContent = name === MOST ? '–' : `${gap < -0.005 ? '−' : ''}${Math.abs(gap).toFixed(2)} s`;
  }
  $('behind').textContent = from ? `Behind since ${km(from)}` : 'Behind so far';
  const [dx, dy] = between(circuit.centre, place);
  dot.setAttribute('cx', dx);
  dot.setAttribute('cy', dy);
  const here = plot.x(place % circuit.n);
  cursor.setAttribute('x1', here);
  cursor.setAttribute('x2', here);
  $('place').value = Math.floor(place % circuit.n);
  $('place').setAttribute('aria-valuetext', km(place));
  $('where').textContent = km(place);
  const length = SCALES.findLast(s => s * metre < 120) ?? SCALES[0];
  document.querySelector('.scale i').style.width = `${length * metre}px`;
  document.querySelector('.scale span').textContent = `${length} m`;
}

function go(to) {
  place = ((to % circuit.n) + circuit.n) % circuit.n;
  from = 0;
  update();
}

function stop() {
  if (playing) cancelAnimationFrame(playing.frame);
  playing = null;
  $('play').textContent = 'Play';
}

function play() {
  const best = circuit.lines[MOST];
  from = place = place % circuit.n;
  playing = { last: performance.now() };
  $('play').textContent = 'Pause';
  const tick = now => {
    const passed = Math.min(now - playing.last, 100) / 1000 * ($('slow').checked ? 0.25 : 1);
    playing.last = now;
    place = placeAt(best, timeAt(best, place) + passed);
    if (place >= from + circuit.n) { // one full lap
      place = from + circuit.n - 1e-6;
      update();
      return stop();
    }
    update();
    playing.frame = requestAnimationFrame(tick);
  };
  playing.frame = requestAnimationFrame(tick);
}

// Redraw every line as the chosen car drives it.
function drive(car) {
  stop();
  circuit = buildCircuit(data, car);
  $('car').value = car;
  $('source').textContent = SOURCES[circuit.source];
  $('borrowed').textContent = `Where the line for ${other(car) === 'F1' ? 'an F1 car' : 'a Supercar'} costs this ${CARS[car]} most`;
  drawMaps();
  drawSpeed();
  drawIn($('speed'));
  drawTable();
  drawJumps('swaps', 'Borrowed');
  drawJumps('jumps', 'Smoothest');
}

async function choose(slug) {
  stop();
  asked = slug;
  try {
    const response = await fetch(`circuits/${slug}.json`);
    if (!response.ok) throw new Error(response.status);
    const found = await response.json();
    if (asked !== slug) return; // another circuit was picked meanwhile
    data = found;
  } catch {
    $('map').hidden = true;
    $('message').hidden = false;
    $('message').textContent = 'The circuit could not be loaded. Check your connection and choose it again.';
    return;
  }
  $('message').hidden = true;
  $('map').hidden = false;
  drive($('car').value);
  $('place').max = circuit.n - 1;
  $('circuit').value = slug;
  history.replaceState(null, '', `#${slug}`);
  const most = biggestLosses(circuit, 'Borrowed', MOST, 1)[0];
  go(most.middle); // open on the most interesting place
}

$('circuit').addEventListener('change', e => choose(e.target.value));
$('car').addEventListener('change', e => { drive(e.target.value); go(place); });
$('place').addEventListener('input', e => { stop(); go(+e.target.value); });
$('play').addEventListener('click', () => playing ? stop() : play());
$('in').addEventListener('click', () => { zoom = Math.max(zoom - 1, 0); update(); });
$('out').addEventListener('click', () => { zoom = Math.min(zoom + 1, ZOOMS.length - 1); update(); });
$('whole').addEventListener('click', e => {
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform($('whole').getScreenCTM().inverse());
  stop();
  go(nearest(circuit.centre, p.x, p.y));
});
$('speed').addEventListener('click', e => {
  const x = e.clientX - $('speed').getBoundingClientRect().left;
  stop();
  go(Math.min(Math.max((x - PAD.left) / (plot.width - PAD.left - PAD.right), 0), 0.9999) * circuit.n);
});
addEventListener('resize', () => { if (circuit && !$('map').hidden) { drawSpeed(); update(); } });

try {
  const response = await fetch('circuits/index.json');
  if (!response.ok) throw new Error(response.status);
  const circuits = await response.json();
  $('circuit').replaceChildren(...GROUPS.map(([label, belongs]) => {
    const group = make('optgroup');
    group.label = label;
    group.append(...circuits.filter(belongs).map(c => { const o = make('option', '', c.name); o.value = c.slug; return o; }));
    return group;
  }));
  const linked = location.hash.slice(1);
  await choose(circuits.some(c => c.slug === linked) ? linked : 'bathurst');
} catch {
  $('message').textContent = 'The list of circuits could not be loaded. Check your connection and reload the page.';
}
