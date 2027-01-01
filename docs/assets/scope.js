// Traces that travel with the car. A whole lap squeezed into one chart is too fine to read, so the tracks show a
// few hundred metres around the car and slide past it. The strip underneath is the whole lap, and moves the car.
const PAD = { left: 52, right: 10, top: 10, bottom: 8 }, AXIS = 20, CAR = 0.42, STRIP = 46, THUMB = 14;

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
const line = points => points.length ? `M${points.map(p => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('L')}` : '';

// Stretches of a lap where a switch such as an on-or-off brake is on, as [first, last] points.
export function pressed(values, level = 0.5) {
  const found = [];
  values.forEach((v, i) => {
    if (v < level) return;
    if (found.length && found.at(-1)[1] === i - 1) found.at(-1)[1] = i; else found.push([i, i]);
  });
  return found;
}

// Steps of 1, 2 or 5 that put a label at least every `room` pixels.
export function spacing(metres, pixels, room = 90) {
  return [10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find(s => s / metres * pixels >= room) ?? 10000;
}

/* `options`:
   step      metres between points          closed  the lap joins up, so the track runs on past the finish line
   span      metres shown around the car; a phone shows two thirds of it
   channels  [{ name, low, high, ticks: [[value, text]], height, words: v => text, series: [{ cls, values, parts }], fill, onoff }]
             `parts` colours a line in pieces, [[cls, first, last]]. `fill` shades to zero. `onoff` draws a bar per series.
   strip     { series, low, high } for the whole lap           marks  [{ at, text }]           bands  [[first, last]]
   range     the page's own slider, which is laid over the strip, so keys and screen readers keep working
   seek      called with a point when the visitor moves the car */
export function scope(box, options) {
  const { step, channels, strip, range, seek } = options, marks = options.marks ?? [], bands = options.bands ?? [];
  const n = channels[0].series[0].values.length, end = options.closed ? n : n - 1;
  let place = 0, whole = false, width, scale, tracks = [], view, stripX, drag;

  const inner = () => width - PAD.left - PAD.right;
  const left = () => whole ? PAD.left : PAD.left + CAR * inner() - place * scale;

  function track(channel, last) {
    const wrap = make('div', 'scope-track'), head = make('header'), out = make('output');
    head.append(make('span', '', channel.name), out);
    const height = channel.height + (last ? AXIS : 0), floor = channel.height;
    const svg = draw('svg', { 'aria-hidden': 'true', viewBox: `0 0 ${width} ${height}` });
    svg.style.height = `${height}px`;
    wrap.append(head, svg);
    const y = v => floor - PAD.bottom - (v - channel.low) / (channel.high - channel.low) * (floor - PAD.top - PAD.bottom);
    const window = draw('svg', { x: PAD.left, y: 0, width: inner(), height }, svg); // hides what runs past the scale
    const tape = draw('g', {}, window), x = i => i * scale;
    const ruler = last ? draw('g', {}, draw('svg', { x: 0, y: floor, width, height: AXIS }, svg)) : null; // wider, so a distance is never cut in half
    for (const [v, text] of channel.ticks ?? []) {
      draw('line', { class: v === 0 && channel.fill ? 'zero' : 'level', x1: PAD.left, x2: width - PAD.right, y1: y(v), y2: y(v) }, svg);
      draw('text', { x: PAD.left - 8, y: y(v) + 4, 'text-anchor': 'end' }, svg).textContent = text;
    }
    svg.append(window);
    for (const lap of options.closed && !whole ? [-1, 0, 1] : [0]) {
      const g = draw('g', { transform: `translate(${lap * n * scale} 0)` }, tape);
      for (const [a, b] of bands) draw('rect', { class: 'band', x: x(a), y: 0, width: x(b - a), height: floor }, g);
      channel.series.forEach((s, k) => {
        if (channel.onoff) {
          const each = (floor - 8) / channel.series.length;
          for (const [a, b] of pressed(s.values)) draw('rect', { class: `held ${s.cls}`, x: x(a), y: 4 + k * each, width: Math.max(x(b - a + 1), 2), height: each - 3 }, g);
          return;
        }
        const points = s.values.map((v, i) => [x(i), y(v)]);
        if (options.closed && !channel.fill && !channel.resets) points.push([x(n), y(s.values[0])]);
        if (channel.fill) {
          for (const [keep, cls] of [[Math.max, 'lost'], [Math.min, 'won']]) {
            draw('path', { class: cls, d: `${line(s.values.map((v, i) => [x(i), y(keep(v, 0))]))}L${x(n - 1)} ${y(0)}L0 ${y(0)}Z` }, g);
          }
        }
        for (const [cls, a, b] of s.parts ?? [[s.cls, 0, points.length - 1]]) draw('path', { class: `trace ${cls}`, d: line(points.slice(a, b + 1)) }, g);
      });
      if (last) {
        const every = spacing(inner() / scale * step, inner());
        for (let d = 0; d < end * step - (options.closed ? every / 3 : 0); d += every) {
          draw('text', { x: PAD.left + x(d / step + lap * n), y: AXIS - 4, 'text-anchor': whole && !d ? 'start' : 'middle' }, ruler).textContent = every < 1000 && !whole ? `${d} m` : `${+(d / 1000).toFixed(1)} km`;
        }
      }
      if (channel === channels[0]) for (const m of marks) draw('text', { class: 'mark', x: x(m.at), y: floor - 12 }, g).textContent = m.text;
    }
    const now = draw('line', { class: 'now', y1: 0, y2: floor }, svg);
    return { channel, svg, tape, ruler, out, now, wrap };
  }

  function grab(svg) {
    svg.addEventListener('pointerdown', e => {
      drag = { from: e.clientX, place, moved: false };
      svg.setPointerCapture(e.pointerId);
      if (whole) move(e);
    });
    svg.addEventListener('pointermove', e => { if (drag) move(e); });
    svg.addEventListener('pointerup', e => {
      if (drag && !drag.moved) seek(limit((e.clientX - svg.getBoundingClientRect().left - left()) / scale));
      drag = null;
    });
    svg.addEventListener('pointercancel', () => { drag = null; });
  }
  function move(e) {
    const by = e.clientX - drag.from;
    if (Math.abs(by) > 4) drag.moved = true;
    if (whole) seek(limit((e.clientX - tracks[0].svg.getBoundingClientRect().left - PAD.left) / scale));
    else if (drag.moved) seek(limit(drag.place - by / scale));
  }
  const limit = p => options.closed ? ((p % n) + n) % n : Math.min(Math.max(p, 0), end);

  function lay() {
    width = box.clientWidth || 700;
    const metres = whole ? end * step : options.span * (width < 560 ? 2 / 3 : 1);
    scale = inner() / metres * step;
    range.remove(); // kept, with its listeners, while everything round it is drawn again
    box.replaceChildren();
    box.classList.add('scope-box');
    tracks = channels.map((c, i) => track(c, i === channels.length - 1));
    tracks.forEach(t => { grab(t.svg); box.append(t.wrap); });
    if (strip) {
      const holder = make('div', 'scope-strip'), svg = draw('svg', { 'aria-hidden': 'true', viewBox: `0 0 ${width} ${STRIP}`, preserveAspectRatio: 'none' });
      const x = i => THUMB / 2 + i / end * (width - THUMB), y = v => STRIP - 5 - (v - strip.low) / (strip.high - strip.low) * (STRIP - 10);
      svg.style.height = `${STRIP}px`;
      for (const [a, b] of bands) draw('rect', { class: 'band', x: x(a), y: 0, width: x(b) - x(a), height: STRIP }, svg);
      view = draw('rect', { class: 'seen', y: 0, height: STRIP }, svg);
      for (const s of strip.series) {
        const points = s.values.map((v, i) => [x(i), y(v)]);
        for (const [cls, a, b] of s.parts ?? [[s.cls, 0, points.length - 1]]) draw('path', { class: `trace ${cls}`, d: line(points.slice(a, b + 1)) }, svg);
      }
      range.classList.remove('lights'); // the blocks of site.js would cover the trace
      holder.append(svg, range);
      stripX = x;
      box.append(holder);
    } else box.append(range);
    show();
  }

  function show() {
    const at = whole ? PAD.left + place * scale : PAD.left + CAR * inner();
    for (const t of tracks) {
      t.tape.setAttribute('transform', `translate(${(left() - PAD.left).toFixed(2)} 0)`);
      t.ruler?.setAttribute('transform', t.tape.getAttribute('transform'));
      t.now.setAttribute('x1', at);
      t.now.setAttribute('x2', at);
      const i = Math.min(Math.floor(place), n - 1);
      t.out.replaceChildren(...t.channel.series.filter(s => !s.silent).map(s => make('span', s.cls, t.channel.words(s.values[i], i))));
    }
    if (view) {
      const first = whole ? 0 : Math.max(place - CAR * inner() / scale, 0), final = whole ? end : Math.min(place + (1 - CAR) * inner() / scale, end);
      view.setAttribute('x', stripX(first));
      view.setAttribute('width', Math.max(stripX(final) - stripX(first), 1));
    }
  }

  lay();
  return {
    at(to) { place = to; show(); },
    wide(on) { whole = on; lay(); },
    lay,
    get dragging() { return Boolean(drag); },
  };
}
