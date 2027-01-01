// Charts of what the car is doing: a live strip of speed and pedals, and three about the wings. Each works out its own size from the space it is given.
// The strip is a canvas because it moves every frame.
import { forces, sectionAt } from './engine.js';

const NS = 'http://www.w3.org/2000/svg', PAD = { left: 40, right: 6 }, TEXT = 14; // the same margins as the other charts round the lap, so places line up
const make = (tag, attributes, text) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, v); if (text !== undefined) e.textContent = text; return e; };
const spot = (i, n) => ((i % n) + n) % n;
const clamp = (v, low, high) => Math.min(Math.max(v, low), high);

// --- The traces that follow the car ------------------------------------------------------------------------------

// strip(root, { turns, start, seek, names }). `turns` and `start` come from circuit.json and seek(share) is called as someone drags, with the share of the lap from the start line.
// The car stays still at the line and the lap runs past it, so a few hundred metres fill the width. The thin bar underneath is the whole lap, for jumping about.
// name() changes the words for the pale lap.
// set() takes laps as { speed (m/s), throttle, brake (both 0 to 1) }, with a value for each place. `first` and `real` are optional, and so are their pedals.
const HERE = 0.4, SHOWN = [110, 180]; // where the car stands across the width, and how many places fit on a phone and on a wide screen
export function strip(root, { turns = [], start = 0, seek, names = {} } = {}) {
  const canvas = document.createElement('canvas'), bar = document.createElement('canvas'), still = document.createElement('canvas'), key = document.createElement('p'), g = canvas.getContext('2d'), b = bar.getContext('2d');
  let laps = {}, n = 0, width = 0, sharp = 1, place = start, shade = {}, font = '', rows = [], high = 350, foot = 0, shown = 1;
  key.className = 'key';
  for (const c of [canvas, bar]) c.style.cssText = `display:block;width:100%;touch-action:pan-y;cursor:${seek ? c === bar ? 'pointer' : 'grab' : 'default'}`;
  bar.style.marginTop = '6px';
  canvas.setAttribute('role', 'img'); canvas.setAttribute('aria-label', 'Speed, throttle and brake where your car is now, with the track just behind and ahead of it'); bar.setAttribute('aria-hidden', 'true');
  const entry = (style, word) => { const box = document.createElement('span'), i = document.createElement('i'); i.style.cssText = `background:none;height:0;border-top:${style}`; box.append(i, word); key.append(box); return box; };
  const mineBox = entry('3px solid var(--action)', names.mine ?? 'Your car'), firstBox = entry('2px solid var(--ink)', names.first ?? 'Starting set-up'), realBox = entry('2px dashed var(--muted)', names.real ?? 'Real pole lap');
  root.replaceChildren(canvas, bar, key);

  const size = (c, tall) => { c.width = Math.round(width * sharp); c.height = Math.round(tall * sharp); c.style.height = `${tall}px`; c.getContext('2d').setTransform(sharp, 0, 0, sharp, 0, 0); };
  const BAR = 34, barX = done => done / n * width, barY = v => BAR - 2 - (v - 40) / (high - 40) * (BAR - 4);

  function draw() {
    if (!laps.mine || !width) return;
    const style = getComputedStyle(root), wide = width >= 640, tall = wide ? [112, 44, 44] : [84, 34, 34], head = wide ? 0 : 22, left = wide ? 116 : 0;
    shade = Object.fromEntries(['ink', 'muted', 'raised', 'surface', 'line', 'action', 'mark'].map(k => [k, style.getPropertyValue(`--${k}`).trim()])); font = style.fontFamily; sharp = Math.min(devicePixelRatio || 1, 2); shown = SHOWN[+wide];
    high = Math.max(350, 3.6 * Math.max(...[laps.mine, laps.first, laps.real].filter(Boolean).map(l => l.speed.reduce((a, v) => v > a ? v : a, 0))) + 5);
    let y = 22; // the corner names go above
    rows = tall.map((h, i) => { const row = { label: ['Speed', 'Throttle', 'Brake'][i], left, head: y, top: y + head, low: y + head + h }; y = row.low + (wide ? 12 : 6); return row; });
    foot = rows.at(-1).low;
    size(canvas, foot + 2); size(bar, BAR); size(still, BAR);
    const p = still.getContext('2d'), from = Math.round(start), { speed } = laps.mine;
    p.beginPath(); p.moveTo(0, BAR);
    let end = 0;
    for (let i = 0; i <= n; i++) { const v = speed[spot(from + i, n)]; if (Number.isNaN(v)) break; p.lineTo(barX(i), barY(3.6 * v)); end = i; }
    p.lineTo(barX(end), BAR); p.closePath(); p.fillStyle = shade.raised; p.fill();
    now(place);
  }

  function now(at) {
    place = at;
    if (!laps.mine || !width) return;
    const { mine, first, real } = laps, { left } = rows[0], room = width - left, each = room / shown, here = left + HERE * room, x = i => here + (i - at) * each, a = Math.floor(at - HERE * shown) - 1, z = Math.ceil(at + (1 - HERE) * shown) + 1, i = spot(Math.floor(at), n), loose = mine.speed.some(Number.isNaN);
    const inLap = k => !loose || (k >= start - 1 && k < start + n); // an attempt that ended has nothing before its start
    g.clearRect(0, 0, width, foot + 2); g.textBaseline = 'alphabetic';
    g.save(); g.beginPath(); g.rect(left, 0, room, foot + 2); g.clip();
    const [fast, go, stop] = rows, y = v => fast.low - (v - 40) / (high - 40) * (fast.low - fast.top);
    for (const r of rows) { g.fillStyle = shade.line; for (const v of r === fast ? [100, 200, 300].map(y) : [r.top, r.low]) g.fillRect(left, Math.round(v), room, 1); }
    g.font = `600 ${TEXT}px ${font}`; g.textAlign = 'left';
    let taken = 0;
    for (let lap = -1; lap <= 1; lap++) turns.forEach((t, k) => {
      const px = x(t.at + lap * n);
      if (px < left - 200 || px > width) return;
      g.fillStyle = shade.raised; g.fillRect(px - 1, 20, 2, foot - 20); g.fillStyle = shade.muted; const words = turns[k - 1]?.name === t.name ? `${k + 1}` : `${k + 1} ${t.name}`;
      if (px >= Math.max(left, taken)) { g.fillText(words, px + 1, 14); taken = px + g.measureText(words).width + 8; }
    });
    const trace = (read, all) => { g.beginPath(); let on = false; for (let k = a; k <= z; k++) { const v = all || inLap(k) ? read(spot(k, n)) : NaN; if (Number.isNaN(v)) { on = false; continue; } if (on) g.lineTo(x(k), v); else g.moveTo(x(k), v); on = true; } };
    const part = (r, v) => r.low - v * (r.low - r.top);
    const stroke = (read, colour, thick, dash = []) => { trace(read, colour !== 'action'); g.strokeStyle = shade[colour]; g.lineWidth = thick; g.setLineDash(dash); g.stroke(); g.setLineDash([]); };
    g.lineJoin = 'round';
    if (mine.throttle) for (const [r, list] of [[go, mine.throttle], [stop, mine.brake]]) { g.beginPath(); g.moveTo(x(a), r.low); for (let k = a; k <= z; k++) { const i = spot(k, n); g.lineTo(x(k), part(r, inLap(k) && !Number.isNaN(mine.speed[i]) ? list[i] : 0)); } g.lineTo(x(z), r.low); g.closePath(); g.fillStyle = shade.mark; g.fill(); }
    for (const [lap, colour, dash] of [[real, 'muted', [5, 4]], [first, 'ink', []]]) if (lap) {
      if (lap.throttle) for (const [r, list] of [[go, lap.throttle], [stop, lap.brake]]) stroke(k => part(r, list[k]), colour, 1.5, dash);
      stroke(k => y(3.6 * lap.speed[k]), colour, 1.75, dash);
    }
    stroke(k => y(3.6 * mine.speed[k]), 'action', 3.5);
    g.fillStyle = shade.ink; g.fillRect(Math.round(here) - 1, 20, 2, foot - 20);
    g.restore();
    const values = [`${Number.isNaN(mine.speed[i]) ? 0 : Math.round(3.6 * mine.speed[i])}`, ...(mine.throttle ? [mine.throttle[i], mine.brake[i]].map(v => `${Math.round(100 * v)}%`) : ['', ''])];
    rows.forEach((r, k) => {
      const beside = left > 0;
      g.textAlign = 'left'; g.fillStyle = shade.muted; g.font = `500 ${TEXT}px ${font}`; g.fillText(k || beside ? r.label : 'Speed, km/h', 0, beside ? r.top + 13 : r.head + 16);
      g.fillStyle = shade.ink; g.font = `700 ${beside ? k ? 22 : 30 : 17}px ${font}`; g.fillText(values[k], beside ? 0 : 92, beside ? r.top + (k ? 36 : 44) : r.head + 17);
      if (!k) { g.textAlign = 'right'; g.fillStyle = shade.muted; g.font = `500 13px ${font}`; if (beside) { g.textAlign = 'left'; g.fillText('km/h', 0, r.top + 62); g.textAlign = 'right'; } for (const v of [100, 200, 300]) if (beside) g.fillText(v, left - 8, y(v) + 5); else g.fillText(v, width, y(v) - 3); }
    });
    // The whole lap, and the part of it that is shown above.
    const done = spot(at - start, n);
    b.clearRect(0, 0, width, BAR); b.fillStyle = shade.line; b.fillRect(0, BAR - 1, width, 1); b.drawImage(still, 0, 0, width, BAR);
    b.save(); b.beginPath(); for (const shift of [-n, 0, n]) b.rect(barX(done - HERE * shown + shift), 0, barX(shown), BAR); b.clip(); b.globalCompositeOperation = 'source-atop'; b.fillStyle = shade.mark; b.fillRect(0, 0, width, BAR); b.restore();
    b.fillStyle = shade.ink; b.fillRect(Math.round(barX(done)) - 1, 0, 2, BAR);
  }

  // Measures the space again and draws for it. It runs by itself when the strip changes size. True if the strip is a wide one.
  function wide() { const room = root.clientWidth; if (room && room !== width) { width = room; draw(); } return width >= 640; }

  if (seek) {
    const jump = e => { const box = bar.getBoundingClientRect(); seek(clamp((e.clientX - box.left) / box.width, 0, 0.9999)); };
    let held = null;
    bar.addEventListener('pointerdown', e => { if (e.button) return; bar.setPointerCapture(e.pointerId); jump(e); });
    bar.addEventListener('pointermove', e => { if (bar.hasPointerCapture(e.pointerId)) jump(e); });
    canvas.addEventListener('pointerdown', e => { if (e.button) return; canvas.setPointerCapture(e.pointerId); held = [e.clientX, spot(place - start, n)]; canvas.style.cursor = 'grabbing'; });
    canvas.addEventListener('pointermove', e => { if (held && canvas.hasPointerCapture(e.pointerId)) seek(clamp(held[1] - (e.clientX - held[0]) / (width - rows[0].left) * shown, 0, n * 0.9999) / n); });
    for (const k of ['pointerup', 'pointercancel']) canvas.addEventListener(k, () => { held = null; canvas.style.cursor = 'grab'; });
  }
  new ResizeObserver(wide).observe(root);
  document.fonts?.ready.then(draw);
  return {
    // With no lap of yours, because the wing has no steady answer, the last one stays.
    set({ mine, first, real }) {
      if (!mine) return;
      if (first && first.speed.every((v, i) => Math.abs(v - mine.speed[i]) < 1e-6)) first = undefined; // the same lap twice is one line
      laps = { mine, first, real }; n = mine.speed.length;
      firstBox.hidden = !first; realBox.hidden = !real;
      width = root.clientWidth; draw();
    },
    name(mine, first) { mineBox.lastChild.textContent = mine; firstBox.lastChild.textContent = first; },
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

// Pressure along the front wing, top and bottom, as engineers draw it: suction goes up. `mine` and `first` come from frontWing() in engine.js.
export function pressureChart(svg, { mine, first }) {
  const width = svg.clientWidth || 800, tall = width < 600 ? 230 : 210, left = 44, right = width - 12, top = 26, bottom = tall - 42;
  const sides = ({ surface }) => { const sharp = surface.reduce((b, q, i) => q.x < surface[b].x ? i : b, 0), x = [surface[sharp].x, Math.max(...surface.map(q => q.x))], list = surface.map(q => [(q.x - x[0]) / (x[1] - x[0]), q.cp, q.ny]), [a, b] = [list.slice(0, sharp + 1), list.slice(sharp)]; return a.reduce((t, q) => t + q[2], 0) < 0 ? { under: a, over: b } : { under: b, over: a }; };
  const wings = [first, mine].filter(Boolean).map(w => ({ w, ...sides(w) })), peak = Math.min(...wings.flatMap(w => w.under.map(q => q[1]))), low = Math.min(-2, Math.floor(peak * 2) / 2), x = v => left + v * (right - left), y = v => top + (v - low) / (1 - low) * (bottom - top), parts = [words(0, 14, 'Pressure coefficient', { token: 'muted' })];
  for (const v of ticks(low, 1, 6).list) parts.push(rule(left, y(v), right, y(v), Math.abs(v) < 1e-9 ? 'rule' : 'line'), words(left - 8, y(v) + 5, `${v < -1e-9 ? '−' : ''}${Math.abs(v)}`, { anchor: 'end', token: 'muted' }));
  for (const [v, text, anchor] of [[0, 'Front edge', 'start'], [0.5, 'Half way', 'middle'], [1, 'Back edge', 'end']]) parts.push(words(x(v), bottom + 19, text, { anchor, token: 'muted' }));
  for (const { w, under, over } of wings) { const look = w === mine ? ['action', 3] : ['ink', 1.5]; for (const list of [under, over]) parts.push(path(list.map(([a, v]) => [x(a), y(v)]), paint(...look))); }
  const now = wings.at(-1), at = (list, share) => list.reduce((b, q) => Math.abs(q[0] - share) < Math.abs(b[0] - share) ? q : b), strong = true;
  parts.push(words(x(0.62), y(at(now.under, 0.62)[1]) - 10, 'Under the wing', { strong }), words(x(0.34), y(at(now.over, 0.34)[1]) + 20, 'Over the wing', { strong }));
  finish(svg, width, tall, 'Pressure along the front wing', `The strongest suction is a coefficient of ${now.under.reduce((a, q) => Math.min(a, q[1]), 0).toFixed(1)}, under the wing.`, parts);
}

// The front wing's downforce at every height, one line for each angle. A line ends where the air is likely to break away. The numbers are the solved grid in model.json.
export function groundChart(svg, { model, setup }) {
  const { fronts, heights, answers } = model.sections, width = svg.clientWidth || 800, tall = width < 600 ? 270 : 300, left = 44, right = width - 46, top = 28, bottom = tall - 44, all = answers.flat().filter(Boolean).map(a => a[0]), y0 = Math.floor(Math.min(...all) * 5) / 5, y1 = Math.ceil(Math.max(...all) * 10) / 10;
  const x = v => left + (v - heights[0]) / (heights.at(-1) - heights[0]) * (right - left), y = v => bottom - (v - y0) / (y1 - y0) * (bottom - top), parts = [words(0, 14, 'Downforce coefficient', { token: 'muted' })], now = sectionAt(model, setup);
  for (const v of ticks(y0, y1, 6).list) parts.push(rule(left, y(v), right, y(v)), words(left - 8, y(v) + 5, v.toFixed(1), { anchor: 'end', token: 'muted' }));
  for (const v of [0.15, 0.2, 0.3, 0.4]) parts.push(words(x(v), bottom + 19, `${Math.round(100 * v)}%`, { anchor: 'middle', token: 'muted' }));
  parts.push(words((left + right) / 2, tall - 4, 'Height above the road, share of the wing’s length', { anchor: 'middle', token: 'muted' }));
  const at = front => Array.from({ length: 67 }, (_, i) => heights[0] + (heights.at(-1) - heights[0]) * i / 66).flatMap(height => { const s = sectionAt(model, { front, height }); return s ? [[x(height), y(s.downforce)]] : []; });
  for (const front of fronts.filter(a => Number.isInteger(a) && a % 2 && a !== setup.front)) { const list = at(front); parts.push(path(list, paint('muted', 1.25)), words(right + 6, list.at(-1)[1] + 5, `${front}°`, { token: 'muted' })); }
  const mine = at(setup.front);
  parts.push(path(mine, paint('action', 3)));
  if (!fronts.some(a => Number.isInteger(a) && a % 2 && a !== setup.front && Math.abs(a - setup.front) < 0.75)) parts.push(words(right + 6, mine.at(-1)[1] + 5, `${setup.front}°`, { strong: true }));
  if (now) parts.push(dot(x(setup.height), y(now.downforce)));
  finish(svg, width, tall, 'Downforce of the front wing at each height', now ? `At ${Math.round(100 * setup.height)}% height and ${setup.front} degrees the coefficient is ${now.downforce.toFixed(2)}.` : 'There is no steady answer at this setting.', parts);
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
