// The air round the wing as an aerodynamicist would look at it: colour for pressure, lines for the way the air goes, and
// puffs that all set off together, so you can see the air under the wing win the race to the back.
// Every colour and line is worked out from the wing that theory() solved. Nothing here is drawn by hand.
import { air, streamlines } from '../race-engineer/air.js';

const CELL = 5, LINES = 15, EVERY = 0.34, PACE = 0.42, WIDE = 1.75, LEFT = 0.2, ROAD = 26; // EVERY and the clock are in wing lengths travelled
const still = globalThis.matchMedia?.('(prefers-reduced-motion:reduce)') ?? { matches: true };

const inside = (shape, x, y) => {
  let odd = false;
  for (let i = 0, j = shape.length - 1; i < shape.length; j = i++) {
    const [ax, ay] = shape[i], [bx, by] = shape[j];
    if (ay > y !== by > y && x < (bx - ax) * (y - ay) / (by - ay) + ax) odd = !odd;
  }
  return odd;
};
const rgb = colour => { // a CSS colour as [r, g, b]
  const c = document.createElement('canvas').getContext('2d');
  c.fillStyle = colour;
  return [1, 3, 5].map(i => parseInt(c.fillStyle.slice(i, i + 2), 16));
};
// Where a puff is after some time on its line.
export function along({ points, time }, t) {
  if (t <= 0 || t >= time.at(-1)) return null;
  let low = 0, high = time.length - 1;
  while (high - low > 1) { const mid = (low + high) >> 1; if (time[mid] <= t) low = mid; else high = mid; }
  const part = (t - time[low]) / (time[high] - time[low]);
  return [0, 1].map(k => points[2 * low + k] + part * (points[2 * high + k] - points[2 * low + k]));
}

export function airView(canvas) {
  const back = document.createElement('canvas'), ctx = canvas.getContext('2d');
  let drawn = [], at = p => p, clock = 1.2, before = 0, frame = null, seen = true, paused = still.matches, ratio = 1;

  // `quick` while a slider moves: coarser colour, and the lines wait.
  function show(now, quick) {
    const css = getComputedStyle(canvas), colour = n => css.getPropertyValue(n).trim();
    const width = canvas.clientWidth || 600, height = Math.round(Math.min(430, Math.max(230, width * 0.6))), scale = width / WIDE, floor = height - ROAD;
    ratio = Math.min(devicePixelRatio || 1, 2);
    canvas.style.height = `${height}px`;
    for (const c of [canvas, back]) { c.width = width * ratio; c.height = height * ratio; }
    at = ([x, y]) => [LEFT * width + x * scale, floor - y * scale];
    const field = air(now), size = quick ? CELL * 2 : CELL, cols = Math.ceil(width / size) + 1, rows = Math.ceil(floor / size) + 1, v = [0, 0, 0];
    const cp = new Float32Array(cols * rows), nose = Math.min(...now.points.map(p => p[0])), tail = Math.max(...now.points.map(p => p[0]));
    const low = Math.min(...now.points.map(p => p[1])), top = Math.max(...now.points.map(p => p[1]));
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const x = (c * size - LEFT * width) / scale, y = Math.max((floor - r * size) / scale, 0.001);
      if (x > nose && x < tail && y > low && y < top && inside(now.points, x, y)) { cp[r * cols + c] = NaN; continue; }
      field(x, y, v);
      cp[r * cols + c] = 1 - v[0] ** 2 - v[1] ** 2;
    }
    for (let round = 0; round < 3; round++) { // inside the wing there is no air, so its edge borrows the pressure beside it
      const was = cp.slice();
      was.forEach((value, i) => {
        if (!Number.isNaN(value)) return;
        const near = [i - 1, i + 1, i - cols, i + cols].map(j => was[j]).filter(q => !Number.isNaN(q) && q !== undefined);
        if (near.length) cp[i] = near.reduce((a, b) => a + b) / near.length;
      });
    }
    const small = document.createElement('canvas'), picture = new ImageData(cols, rows), [pull, push] = [rgb(colour('--mark')), rgb(colour('--cmp'))];
    small.width = cols; small.height = rows;
    cp.forEach((value, i) => {
      const [r, g, b] = value < 0 ? pull : push, strong = Number.isNaN(value) ? 0 : value < 0 ? Math.min(-value / 2.5, 1) ** 0.7 : Math.min(value, 1) ** 0.9 * 0.85;
      picture.data.set([r, g, b, 255 * strong], 4 * i);
    });
    small.getContext('2d').putImageData(picture, 0, 0);

    const g = back.getContext('2d');
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.clearRect(0, 0, width, height);
    g.imageSmoothingEnabled = true;
    g.save(); g.beginPath(); g.rect(0, 0, width, floor); g.clip();
    g.drawImage(small, -size / 2, -size / 2, cols * size, rows * size);
    if (!quick) {
      const start = -LEFT * WIDE - 0.02, high = floor / scale, starts = Array.from({ length: LINES }, (_, i) => [start, high * ((i + 0.5) / LINES) ** 1.15]);
      drawn = streamlines(field, starts, { end: WIDE * (1 - LEFT) + 0.05 });
      g.strokeStyle = colour('--ink'); g.globalAlpha = 0.4; g.lineWidth = 1;
      for (const line of drawn) {
        g.beginPath();
        for (let i = 0; i < line.points.length; i += 2) g.lineTo(...at([line.points[i], line.points[i + 1]]));
        g.stroke();
      }
      g.globalAlpha = 1;
    } else drawn = [];
    g.restore();
    g.fillStyle = colour('--raised'); g.fillRect(0, floor, width, ROAD);
    g.fillStyle = colour('--ink');
    g.beginPath(); now.points.forEach(p => g.lineTo(...at(p))); g.closePath(); g.fill();
    g.font = `500 13px ${css.fontFamily}`;
    g.fillText('Road', 10, floor + 18);
    paint();
  }

  function paint() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(back, 0, 0);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = getComputedStyle(canvas).getPropertyValue('--ink');
    for (const line of drawn) for (let t = clock % EVERY; t < line.time.at(-1); t += EVERY) {
      const p = along(line, t);
      if (!p) continue;
      const [x, y] = at(p);
      ctx.beginPath(); ctx.arc(x, y, 2.4, 0, 7); ctx.fill();
    }
  }
  function tick(now) {
    frame = null;
    if (paused || !seen) return;
    clock += Math.min(now - before, 60) / 1000 * PACE;
    before = now;
    paint();
    frame = requestAnimationFrame(tick);
  }
  const go = () => { if (!frame && !paused && seen) { before = performance.now(); frame = requestAnimationFrame(tick); } };
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; go(); }).observe(canvas);
  return { show, get paused() { return paused; }, pause(on) { paused = on; go(); } };
}
