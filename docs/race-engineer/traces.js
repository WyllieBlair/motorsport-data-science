// Charts of what the car is doing: a live strip of speed and pedals, and three about the wings. Each works out its own size from the space it is given.
// The strip is a canvas because its cursor moves every frame. The lines are drawn once for each set-up and then only copied.
import { forces, sectionAt } from './engine.js';

const NS = 'http://www.w3.org/2000/svg', PAD = { left: 40, right: 6 }, TEXT = 14; // the same margins as the other charts round the lap, so places line up
const make = (tag, attributes, text) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, v); if (text !== undefined) e.textContent = text; return e; };
const spot = (i, n) => ((i % n) + n) % n;
const clamp = (v, low, high) => Math.min(Math.max(v, low), high);

// --- The strip -------------------------------------------------------------------------------------------------

// strip(root, { turns, start, seek, names }). `turns` and `start` come from circuit.json and seek(share) is called as someone drags, with the share of the lap from the start line.
// name() changes the words for the pale lap.
// set() takes laps as { speed (m/s), throttle, brake (both 0 to 1) }, with a value for each place. `first` and `real` are optional, and so are their pedals.
export function strip(root, { turns = [], start = 0, seek, names = {} } = {}) {
  const canvas = document.createElement('canvas'), key = document.createElement('p'), back = document.createElement('canvas'), lines = document.createElement('canvas'), g = canvas.getContext('2d');
  let laps = {}, n = 0, width = 0, tall = 0, sharp = 1, place = start, drawn = -1, ink = '#fff';
  key.style.cssText = `display:flex;flex-wrap:wrap;gap:0 16px;margin:0;max-width:none;font:500 ${TEXT}px/20px var(--font);color:var(--ink)`;
  canvas.style.cssText = `display:block;width:100%;touch-action:pan-y;cursor:${seek ? 'crosshair' : 'default'}`;
  canvas.setAttribute('role', 'img'); canvas.setAttribute('aria-label', 'Speed, throttle and brake of your car round the lap, by corner number');
  const mark = style => { const i = document.createElement('i'); i.style.cssText = `display:inline-block;width:14px;margin-right:6px;${style}`; return i; };
  const entry = (style, word, room) => { const box = document.createElement('span'), value = document.createElement('b'); value.style.cssText = `display:inline-block;min-width:${room}`; box.append(mark(style), word, ' ', value); key.append(box); return [box, value]; };
  const [, speedText] = entry('height:3px;vertical-align:4px;background:var(--action)', 'Speed', '4.9em');
  const [throttleBox, throttleText] = entry('height:10px;background:var(--mark);border-top:2px solid var(--action)', 'Throttle', '2.9em'), [brakeBox, brakeText] = entry('height:10px;background:var(--action)', 'Brake', '2.9em');
  const [firstBox] = entry('height:2px;vertical-align:4px;background:var(--ink)', names.first ?? 'Starting set-up', '0'), [realBox] = entry('height:0;vertical-align:4px;border-top:2px dashed var(--rule)', names.real ?? 'Real pole lap', '0');
  root.replaceChildren(key, canvas);

  const x = done => PAD.left + done / n * (width - PAD.left - PAD.right), from = Math.round(start);
  const sheet = c => { c.width = canvas.width; c.height = canvas.height; const p = c.getContext('2d'); p.setTransform(sharp, 0, 0, sharp, 0, 0); return p; };

  function draw() {
    if (!laps.mine || !width) return;
    const style = getComputedStyle(root), colour = name => style.getPropertyValue(`--${name}`).trim(), shade = Object.fromEntries(['ink', 'muted', 'raised', 'line', 'rule', 'action', 'mark'].map(k => [k, colour(k)]));
    const wide = width >= 640, top = 4, low = top + (wide ? 72 : 60), half = wide ? 22 : 18, zero = low + 10 + half, floor = zero + half;
    tall = floor + 20; sharp = Math.min(devicePixelRatio || 1, 2); ink = shade.ink;
    canvas.width = Math.round(width * sharp); canvas.height = Math.round(tall * sharp); canvas.style.height = `${tall}px`;
    const p = sheet(back), q = sheet(lines), all = [laps.mine, laps.first, laps.real].filter(Boolean), quick = 3.6 * Math.max(...all.map(l => l.speed.reduce((a, b) => b > a ? b : a))), high = Math.max(350, quick + 5), y = v => low - (v - 50) / (high - 50) * (low - top);
    p.font = `500 ${TEXT}px ${style.fontFamily}`; p.textAlign = 'center'; p.textBaseline = 'alphabetic';
    let last = -99;
    turns.forEach((t, i) => {
      const at = x(spot(t.at - start, n));
      p.fillStyle = shade.raised; p.fillRect(at - 1, top, 2, floor - top);
      if (at - last > 20) { p.fillStyle = shade.muted; p.fillText(i + 1, at, tall - 4); last = at; }
    });
    p.textAlign = 'right';
    for (const v of [100, 200, 300]) { p.fillStyle = shade.line; p.fillRect(PAD.left, Math.round(y(v)), width - PAD.left - PAD.right, 1); if (v !== 200) { p.fillStyle = shade.muted; p.fillText(v, PAD.left - 8, y(v) + 5); } }
    p.fillStyle = shade.rule; p.fillRect(PAD.left, zero - 0.5, width - PAD.left - PAD.right, 1);

    const trace = (read, close) => { q.beginPath(); for (let i = 0; i <= n; i++) if (!Number.isNaN(read(spot(from + i, n)))) q.lineTo(x(i), read(spot(from + i, n))); if (close) { q.lineTo(x(n), zero); q.lineTo(x(0), zero); q.closePath(); } };
    const stroke = (read, name, thick, dash = []) => { trace(read); q.strokeStyle = shade[name]; q.lineWidth = thick; q.setLineDash(dash); q.stroke(); q.setLineDash([]); };
    const fill = (read, name) => { trace(read, true); q.fillStyle = shade[name]; q.fill(); };
    const open = l => i => zero - half * l.throttle[i], shut = l => i => zero + half * l.brake[i];
    q.lineJoin = 'round';
    const { mine, first, real } = laps;
    if (mine.throttle) { fill(open(mine), 'mark'); fill(shut(mine), 'action'); }
    for (const [lap, name, dash] of [[first, 'ink', []], [real, 'rule', [5, 3]]]) if (lap) {
      if (lap.throttle) { stroke(open(lap), name, 1.25, dash); stroke(shut(lap), name, 1.25, dash); }
      stroke(i => y(3.6 * lap.speed[i]), name, 1.5, dash);
    }
    if (mine.throttle) stroke(open(mine), 'action', 1.75);
    stroke(i => y(3.6 * mine.speed[i]), 'action', 2.5);
    drawn = -1; now(place);
  }

  const write = (e, text) => { if (e.textContent !== text) e.textContent = text; };
  function now(at) {
    place = at;
    if (!laps.mine || !width) return;
    const done = spot(at - start, n), edge = Math.round(x(done) * sharp), i = spot(Math.floor(at), n), { speed, throttle, brake } = laps.mine;
    write(speedText, `${Math.round(3.6 * speed[i])} km/h`);
    if (throttle) { write(throttleText, `${Math.round(100 * throttle[i])}%`); write(brakeText, `${Math.round(100 * brake[i])}%`); }
    if (edge === drawn) return;
    drawn = edge;
    g.clearRect(0, 0, canvas.width, canvas.height); g.drawImage(back, 0, 0);
    g.globalAlpha = 0.38; g.drawImage(lines, edge, 0, canvas.width - edge, canvas.height, edge, 0, canvas.width - edge, canvas.height);
    g.globalAlpha = 1; g.drawImage(lines, 0, 0, edge, canvas.height, 0, 0, edge, canvas.height);
    g.fillStyle = ink; g.fillRect(edge - sharp, 0, 2 * sharp, canvas.height - 20 * sharp);
  }

  // Measures the space again and draws for it. It runs by itself when the strip changes size. True if the strip is a wide one.
  function wide() { const room = key.clientWidth; if (room && room !== width) { width = room; draw(); } return width >= 640; }

  if (seek) {
    const jump = e => { const box = canvas.getBoundingClientRect(); seek(clamp((e.clientX - box.left - PAD.left) / (box.width - PAD.left - PAD.right), 0, 0.9999)); };
    canvas.addEventListener('pointerdown', e => { if (e.button) return; canvas.setPointerCapture(e.pointerId); jump(e); });
    canvas.addEventListener('pointermove', e => { if (canvas.hasPointerCapture(e.pointerId)) jump(e); });
  }
  new ResizeObserver(wide).observe(root);
  document.fonts?.ready.then(draw);
  return {
    // With no lap of yours, because the wing has no steady answer, the last one stays.
    set({ mine, first, real }) {
      if (!mine) return;
      laps = { mine, first, real }; n = mine.speed.length;
      throttleBox.hidden = brakeBox.hidden = !mine.throttle; firstBox.hidden = !first; realBox.hidden = !real;
      width = key.clientWidth; draw();
    },
    name(text) { firstBox.childNodes[1].textContent = text; },
    now, wide,
  };
}

// --- The wings ------------------------------------------------------------------------------------------------

const paint = (token, thick, dash) => `fill:none;stroke:var(--${token});stroke-width:${thick};stroke-linejoin:round${dash ? `;stroke-dasharray:${dash}` : ''}`;
const path = (points, style) => make('path', { style, d: points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('') });
const rule = (x1, y1, x2, y2, token = 'line', thick = 1) => make('line', { x1, y1, x2, y2, style: `stroke:var(--${token});stroke-width:${thick}` });
// Words have an edge in the colour of the slab behind them, so a line passing under them doesn't spoil them.
const words = (x, y, text, { anchor = 'start', token = 'ink', strong } = {}) => make('text', { x, y, 'text-anchor': anchor, style: `fill:var(--${token});font-weight:${strong ? 700 : 500};paint-order:stroke;stroke:var(--surface);stroke-width:4px;stroke-linejoin:round` }, text);
const dot = (x, y) => make('circle', { cx: x, cy: y, r: 6, style: 'fill:var(--action);stroke:var(--surface);stroke-width:2' });
const ring = (x, y, r = 7) => make('rect', { x: x - r, y: y - r, width: 2 * r, height: 2 * r, style: paint('ink', 2) });
const ticks = (low, high, most) => { const step = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20].find(s => (high - low) / s <= most) ?? 50, list = []; for (let k = Math.ceil(low / step - 1e-9); k * step <= high + 1e-9; k++) list.push(k * step); return { step, list }; };
const places = step => step < 0.1 ? 2 : step < 1 ? 1 : 0;

function finish(svg, width, tall, title, label, parts) {
  let name = svg.querySelector(':scope>title');
  if (!name) svg.prepend(name = make('title', {}));
  name.textContent = title;
  svg.setAttribute('viewBox', `0 0 ${width} ${tall}`); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', `${title}. ${label}`);
  svg.style.font = `500 ${TEXT}px var(--font)`; svg.style.overflow = 'visible';
  svg.querySelectorAll(':scope>:not(title)').forEach(e => e.remove()); svg.append(...parts);
}

// Downforce and drag at every speed, with one speed marked. `first` is another { setup, section } to compare with.
export function forceChart(svg, { model, track, setup, section, speed, flap = false, first }) {
  const width = svg.clientWidth || 800, tall = width < 600 ? 250 : 290, left = 34, right = width - 12, bottom = tall - 44, top = 26, fast = 350, steps = Array.from({ length: 36 }, (_, i) => i * 10);
  const at = (s, v) => forces(model, track, s.setup, s.section, v / 3.6, flap), mine = { setup, section }, here = at(mine, 3.6 * speed), most = Math.max(...[mine, first].filter(Boolean).map(s => at(s, fast).total)) / 1000;
  const x = v => left + v / fast * (right - left), y = kn => bottom - kn / most * (bottom - top), parts = [words(0, 14, flap ? 'kN, with the flap open' : 'kN', { token: 'muted' })];
  for (const v of ticks(0, most, 6).list) parts.push(rule(left, y(v), right, y(v), v ? 'line' : 'rule'), words(left - 8, y(v) + 5, v, { anchor: 'end', token: 'muted' }));
  for (const v of [0, 100, 200, 300]) parts.push(words(x(v), bottom + 19, v, { anchor: 'middle', token: 'muted' }));
  parts.push(words((left + right) / 2, tall - 4, 'Speed in km/h', { anchor: 'middle', token: 'muted' }), rule(x(3.6 * speed), top, x(3.6 * speed), bottom, 'ink', 1.5));
  const curve = (s, k) => steps.map(v => [x(v), y(at(s, v)[k] / 1000)]);
  if (first) parts.push(path(curve(first, 'total'), paint('ink', 1.5)), path(curve(first, 'drag'), paint('ink', 1.5, '7 4')));
  parts.push(path(curve(mine, 'total'), paint('action', 3)), path(curve(mine, 'drag'), paint('action', 3, '7 4')));
  // The words go where the lines leave room: by the dots at high speed, otherwise at the top, with each line named at its end.
  const kmh = 3.6 * speed, tell = k => `${k === 'drag' ? 'Drag' : 'Downforce'} ${(here[k] / 1000).toFixed(1)} kN`, h = { total: y(here.total / 1000), drag: y(here.drag / 1000) }, strong = true;
  if (kmh > 210) {
    const under = kmh < 275;
    parts.push(words(x(kmh) - 12, h.total - 10, tell('total'), { anchor: 'end', strong }), under ? words(x(kmh) + 8, h.drag + 19, tell('drag'), { strong }) : words(x(kmh) - 12, h.drag - 14, tell('drag'), { anchor: 'end', strong }));
  } else parts.push(words(x(kmh) + 10, top + 12, tell('total'), { strong }), words(x(kmh) + 10, top + 32, tell('drag'), { strong }), words(x(305), y(at(mine, 305).total / 1000) - 8, 'Downforce', { anchor: 'end' }), words(right, y(at(mine, fast).drag / 1000) - 12, 'Drag', { anchor: 'end' }));
  parts.push(dot(x(kmh), h.total), dot(x(kmh), h.drag));
  finish(svg, width, tall, 'Downforce and drag at each speed', `At ${Math.round(3.6 * speed)} km/h the car has ${(here.total / 1000).toFixed(1)} kilonewtons of downforce and ${(here.drag / 1000).toFixed(1)} of drag.`, parts);
}

// Lap time at each angle of each wing, from sweep(). Both halves share one scale of seconds.
export function wingChart(svg, { front, rear, setup }) {
  const width = svg.clientWidth || 800, small = width < 600, tall = small ? 270 : 290, left = 44, gap = small ? 18 : 40, top = 48, bottom = tall - 44, each = (width - left - gap - 8) / 2;
  const found = [...front, ...rear].flatMap(p => p.lap === null ? [] : [p.lap]), spread = Math.max(Math.max(...found) - Math.min(...found), 0.2), low = Math.min(...found) - 0.24 * spread, high = Math.max(...found) + 0.1 * spread;
  const y = v => bottom - (v - low) / (high - low) * (bottom - top), { step, list } = ticks(low, high, 6), parts = [words(0, 14, 'Lap time in seconds', { token: 'muted' })], said = [];
  let gone = false;
  for (const v of list) parts.push(words(left - 8, y(v) + 5, v.toFixed(places(step)), { anchor: 'end', token: 'muted' }));
  [[front, 'Front wing', setup.front], [rear, 'Rear wing', setup.rear]].forEach(([points, name, now], side) => {
    const x0 = left + side * (each + gap), a = points[0].value, b = points.at(-1).value, x = v => x0 + 8 + (v - a) / (b - a) * (each - 16), good = points.filter(p => p.lap !== null), best = good.reduce((p, q) => q.lap < p.lap ? q : p, good[0]), mine = good.find(p => p.value === now);
    for (const v of list) parts.push(rule(x0, y(v), x0 + each, y(v)));
    parts.push(words(x0, 38, name, { strong: true }), words(x0 + each / 2, tall - 4, small ? 'Angle in degrees' : `${name} angle in degrees`, { anchor: 'middle', token: 'muted' }));
    for (const v of ticks(a, b, small ? 4 : 7).list) parts.push(words(x(v), bottom + 19, v, { anchor: 'middle', token: 'muted' }));
    let run = []; // a gap in the line is an angle the front wing has no steady answer for
    for (const p of [...points, { lap: null }]) if (p.lap !== null) run.push([x(p.value), y(p.lap)]); else { if (run.length) parts.push(path(run, paint('action', 3))); run = []; }
    const lost = points.find(p => p.lap === null);
    gone ||= !!lost;
    if (lost) parts.push(make('rect', { x: x(lost.value), y: top, width: x0 + each - x(lost.value), height: bottom - top, style: 'fill:var(--raised)' }));
    if (!good.length) return;
    const place = (v, text) => { const half = text.length * 3.9; return clamp(x(v), x0 + half, x0 + each - half); }, same = mine && best.value === mine.value;
    parts.push(ring(x(best.value), y(best.lap), same ? 9 : 7));
    const low = same ? `Quickest and now ${now}°` : `Quickest ${best.value}°`;
    parts.push(words(place(best.value, low), y(best.lap) + 24, low, { anchor: 'middle' }));
    if (mine) { parts.push(dot(x(now), y(mine.lap))); if (!same) parts.push(words(place(now, `Now ${now}°`), y(mine.lap) - 13, `Now ${now}°`, { anchor: 'middle', strong: true })); }
    said.push(`${name}: quickest at ${best.value} degrees in ${best.lap.toFixed(2)} seconds${mine ? `, now ${now} degrees in ${mine.lap.toFixed(2)}` : ', with no steady answer at the angle it has now'}.`);
  });
  if (gone) parts.push(words(width - 8, 14, 'Grey: no steady answer', { anchor: 'end', token: 'muted' }));
  finish(svg, width, tall, 'Lap time at each front and rear wing angle', said.join(' '), parts);
}

// Downforce against drag as the rear wing turns through its angles, at one speed. Up and to the left is better.
export function polar(svg, { model, track, setup, speed, flap = false, first, angles = [4, 6, 8, 10, 12, 14, 16] }) {
  const width = svg.clientWidth || 800, tall = width < 600 ? 270 : 300, left = 44, right = width - 12, top = 28, bottom = tall - 44, section = sectionAt(model, setup), other = first && sectionAt(model, first);
  if (!section) return finish(svg, width, tall, 'Downforce against drag for each rear wing angle', 'The front wing has no steady answer at this setting.', [words(0, 40, 'No steady answer for this front wing')]);
  const at = (s, part, rear) => { const f = forces(model, track, { ...s, rear }, part, speed, flap); return [f.drag / 1000, f.total / 1000]; };
  const list = angles.map(a => [a, ...at(setup, section, a)]), now = at(setup, section, setup.rear), was = other && at(first, other, first.rear), xs = [...list.map(p => p[1]), ...(was ? [was[0]] : [])], ys = [...list.map(p => p[2]), ...(was ? [was[1]] : [])];
  const room = (values, share) => { const a = Math.min(...values), b = Math.max(...values), d = share * (b - a); return [a - d, b + d]; }, [x0, x1] = room(xs, 0.1), [y0, y1] = room(ys, 0.14);
  const x = v => left + (v - x0) / (x1 - x0) * (right - left), y = v => bottom - (v - y0) / (y1 - y0) * (bottom - top), across = ticks(x0, x1, width < 600 ? 5 : 8), up = ticks(y0, y1, 5), parts = [words(0, 14, 'Downforce in kN', { token: 'muted' })];
  for (const v of up.list) parts.push(rule(left, y(v), right, y(v)), words(left - 8, y(v) + 5, v.toFixed(places(up.step)), { anchor: 'end', token: 'muted' }));
  for (const v of across.list) parts.push(words(x(v), bottom + 19, v.toFixed(places(across.step)), { anchor: 'middle', token: 'muted' }));
  parts.push(words((left + right) / 2, tall - 4, 'Drag in kN', { anchor: 'middle', token: 'muted' }), path(list.map(([, a, b]) => [x(a), y(b)]), paint('action', 2)));
  for (const [angle, a, b] of list) { parts.push(make('circle', { cx: x(a), cy: y(b), r: 3.5, style: 'fill:var(--surface);stroke:var(--action);stroke-width:2' })); if (Math.abs(x(a) - x(now[0])) > 24 && !(was && Math.hypot(x(a) - x(was[0]), y(b) - y(was[1])) < 60)) parts.push(words(x(a) + 8, y(b) + 18, `${angle}°`, { token: 'muted' })); }
  const moved = was && Math.hypot(x(was[0]) - x(now[0]), y(was[1]) - y(now[1])) > 3, late = x(now[0]) > 150;
  if (moved) { const end = x(was[0]) > width * 0.6; parts.push(ring(x(was[0]), y(was[1]), 6), words(x(was[0]) + (end ? -12 : 12), y(was[1]) + (was[1] < now[1] ? 22 : -14), 'Starting set-up', { anchor: end ? 'end' : 'start' })); }
  parts.push(dot(x(now[0]), y(now[1])), words(x(now[0]) + (late ? -8 : 0), y(now[1]) - 13, `Rear wing ${setup.rear}°`, { anchor: late ? 'end' : 'middle', strong: true }));
  finish(svg, width, tall, `Downforce against drag for each rear wing angle, at ${Math.round(3.6 * speed)} km/h`, `At ${setup.rear} degrees the car has ${now[1].toFixed(1)} kilonewtons of downforce for ${now[0].toFixed(2)} of drag.`, parts);
}
