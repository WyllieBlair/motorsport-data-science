// The same sums as src/racelab/aero.py: the air round an upside-down wing near the ground, the slow layer on its surface, and what the model learned.
const PANELS = 60;

export function shape(height, angle, camber, thickness, n = PANELS) {
  const p = 0.4, lower = [], upper = [];
  for (let i = 0; i <= n; i++) {
    const x = 0.5 * (1 - Math.cos(Math.PI * i / n)), front = x < p;
    const half = 5 * thickness * (0.2969 * Math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4);
    const line = front ? camber / p ** 2 * (2 * p * x - x * x) : camber / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x * x);
    const slope = Math.atan(2 * camber / (front ? p ** 2 : (1 - p) ** 2) * (p - x));
    upper.push([x - half * Math.sin(slope), line + half * Math.cos(slope)]);
    lower.push([x + half * Math.sin(slope), line - half * Math.cos(slope)]);
  }
  const a = angle * Math.PI / 180, turn = ([x, y]) => [Math.cos(a) * (x - 0.25) + Math.sin(a) * y + 0.25, Math.sin(a) * (x - 0.25) - Math.cos(a) * y];
  const points = [...lower.reverse(), ...upper.slice(1)].map(turn).reverse();
  const lift = height - Math.min(...points.map((q) => q[1]));
  return points.map(([x, y]) => [x, y + lift]);
}

function source(px, py, [x1, y1], [x2, y2]) {
  const length = Math.hypot(x2 - x1, y2 - y1), c = (x2 - x1) / length, s = (y2 - y1) / length;
  const along = (px - x1) * c + (py - y1) * s, off = -(px - x1) * s + (py - y1) * c;
  const u = Math.log((along ** 2 + off ** 2) / ((along - length) ** 2 + off ** 2)) / (4 * Math.PI);
  const v = (Math.atan2(off, along - length) - Math.atan2(off, along)) / (2 * Math.PI);
  return [u * c - v * s, u * s + v * c];
}

function invert(rows) {
  const n = rows.length, all = rows.map((row, i) => { const wide = new Float64Array(2 * n); wide.set(row); wide[n + i] = 1; return wide; });
  for (let i = 0; i < n; i++) {
    let best = i;
    for (let r = i + 1; r < n; r++) if (Math.abs(all[r][i]) > Math.abs(all[best][i])) best = r;
    [all[i], all[best]] = [all[best], all[i]];
    const top = all[i], first = top[i];
    for (let k = i; k < 2 * n; k++) top[k] /= first;
    for (let r = 0; r < n; r++) {
      const row = all[r], f = row[i];
      if (r !== i && f) for (let k = i; k < 2 * n; k++) row[k] -= f * top[k];
    }
  }
  return all.map((row) => row.subarray(n));
}

// The pieces of the wing, and the speed of the air along each one for a given push of air out of every piece.
function flow(height, angle, camber, thickness) {
  const points = shape(height, angle, camber, thickness), n = points.length - 1;
  let area = 0;
  for (let i = 0; i < n; i++) area += points[i][0] * points[i + 1][1] - points[i + 1][0] * points[i][1];
  const turn = Math.sign(area), parts = [];
  for (let i = 0; i < n; i++) {
    const [a, b] = [points[i], points[i + 1]], length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const tx = (b[0] - a[0]) / length, ty = (b[1] - a[1]) / length;
    parts.push({ a, b, length, tx, ty, nx: ty * turn, ny: -tx * turn, x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 });
  }
  const su = [], sv = [], vu = new Float64Array(n), vv = new Float64Array(n), rows = [];
  parts.forEach((q, i) => {
    su.push(new Float64Array(n)); sv.push(new Float64Array(n));
    parts.forEach((r, j) => {
      const own = i === j ? [q.nx / 2, q.ny / 2] : source(q.x, q.y, r.a, r.b);
      const image = source(q.x, q.y, [r.a[0], -r.a[1]], [r.b[0], -r.b[1]]);
      su[i][j] = own[0] + image[0]; sv[i][j] = own[1] + image[1];
      vu[i] += -own[1] + image[1]; vv[i] += own[0] - image[0];
    });
    const row = new Float64Array(n + 1);
    for (let j = 0; j < n; j++) row[j] = su[i][j] * q.nx + sv[i][j] * q.ny;
    row[n] = vu[i] * q.nx + vv[i] * q.ny;
    rows.push(row);
  });
  const last = new Float64Array(n + 1);  // air leaves the trailing edge smoothly
  for (const i of [0, n - 1]) {
    const q = parts[i];
    for (let j = 0; j < n; j++) last[j] += su[i][j] * q.tx + sv[i][j] * q.ty;
    last[n] += vu[i] * q.tx + vv[i] * q.ty;
  }
  rows.push(last);
  const inverse = invert(rows), still = parts[0].tx + parts[n - 1].tx;
  const answer = parts.map((q, i) => {
    const row = new Float64Array(n + 1);
    for (let k = 0; k <= n; k++) {
      const pull = k < n ? su[i][k] * q.tx + sv[i][k] * q.ty : vu[i] * q.tx + vv[i] * q.ty;
      for (let j = 0; j <= n; j++) row[j] += pull * inverse[k][j];
    }
    return row;
  });
  const speeds = (pushed) => parts.map((q, i) => {
    let sum = q.tx - answer[i][n] * still;
    for (let j = 0; j < n; j++) sum += answer[i][j] * (pushed[j] - parts[j].nx);
    return sum;
  });
  return { parts, points, speeds };
}

const REYNOLDS = 5e5, STALLED = 2.4, ROUNDS = 80, KEPT = 10, EARLY = 50, STEP = 0.07;
const entrainedAt = (shape) => shape <= 1.6 ? 3.3 + 0.8234 * (shape - 1.1) ** -1.287 : 3.3 + 1.5501 * (shape - 0.6778) ** -3.064;
const shapeAt = (e) => e >= 5.3 ? 1.1 + ((e - 3.3) / 0.8234) ** (-1 / 1.287) : Math.min(0.6778 + ((e - 3.3) / 1.5501) ** (-1 / 3.064), STALLED);
const FLOOR = entrainedAt(STALLED);

// How the layer of slow air grows along one side of the wing, from the front to the back.
function slowLayer(s, edge) {
  const speed = edge.map((v) => Math.max(v, 0.05));
  let thick = Math.max(0.036 * s[0] * (speed[0] * s[0] * REYNOLDS) ** -0.2, 1e-5), form = 1.4, entrained = entrainedAt(form);
  const out = [[thick, form]];
  for (let i = 1; i < s.length; i++) {
    const step = (s[i] - s[i - 1]) / 6, rise = (speed[i] - speed[i - 1]) / 6;
    for (let j = 0; j < 6; j++) {
      const u = speed[i - 1] + rise * j, next = u + rise, mid = (u + next) / 2;
      const drag = 0.246 * 10 ** (-0.678 * form) * Math.max(mid * thick * REYNOLDS, 20) ** -0.268;
      const grown = Math.max(thick + step * drag / 2 - (form + 2) * thick / mid * rise, 1e-6);
      entrained = Math.max((u * thick * entrained + step * mid * 0.0306 * (entrained - 3) ** -0.6169) / (next * grown), FLOOR);
      thick = grown; form = shapeAt(entrained);
    }
    out.push([thick, form]);
  }
  return out;
}

// Slope of f along uneven steps, the way NumPy's gradient does it.
function slopes(f, s) {
  const last = f.length - 1;
  return f.map((v, i) => {
    if (i === 0) return (f[1] - v) / (s[1] - s[0]);
    if (i === last) return (v - f[last - 1]) / (s[last] - s[last - 1]);
    const a = s[i] - s[i - 1], b = s[i + 1] - s[i];
    return (a * a * f[i + 1] - b * b * f[i - 1] + (b * b - a * a) * v) / (a * b * (a + b));
  });
}

// What the theory says: downforce without friction, then downforce, drag and the slow layer with it.
export function theory(height, angle, camber, thickness) {
  const { parts, points, speeds } = flow(height, angle, camber, thickness), n = parts.length;
  let pushed = new Float64Array(n), ideal = 0, surface, free, cl = 0, cd = 0, layer = 0;
  const nose = Math.min(...parts.map((q) => q.x));
  for (let turn = 0; turn < ROUNDS; turn++) {
    const speed = speeds(pushed), push = new Float64Array(n);
    if (!turn) parts.forEach((q, i) => { ideal += (1 - speed[i] ** 2) * q.ny * q.length; });
    let front = -1, drag = 0, under = 0;  // where the air divides
    for (let i = 0; i < n - 1; i++) if (Math.sign(speed[i]) !== Math.sign(speed[i + 1]) && (front < 0 || parts[i].x - nose < parts[front].x - nose)) front = i;
    for (const side of [Array.from({ length: n - front - 1 }, (_, i) => front + 1 + i), Array.from({ length: front + 1 }, (_, i) => front - i)]) {
      let far = 0;
      const s = side.map((i) => { far += parts[i].length; return far - parts[i].length / 2; }), edge = side.map((i) => Math.abs(speed[i])), slow = slowLayer(s, edge);
      slopes(slow.map(([thick, form], i) => edge[i] * thick * form), s).forEach((v, i) => { push[side[i]] = v; });
      const [thick, form] = slow.at(-1);
      drag += 2 * thick * edge.at(-1) ** ((form + 5) / 2); under = thick;
    }
    if (turn >= ROUNDS - KEPT) {
      parts.forEach((q, i) => { cl += (1 - speed[i] ** 2 - pushed[i] ** 2) * q.ny * q.length / KEPT; });
      cd += drag / KEPT; layer += under / KEPT;
    }
    if (!turn) free = speed;
    surface = parts.map((q, i) => ({ x: q.x, y: q.y, nx: q.nx, ny: q.ny, cp: 1 - speed[i] ** 2 - pushed[i] ** 2, speed: speed[i], pushed: pushed[i], free: free[i] }));  // free: the speed without friction
    const move = STEP * Math.min(1, (EARLY / Math.max(turn, 1)) ** 2);  // smaller moves late on, or the two never settle
    pushed = pushed.map((v, i) => (1 - move) * v + move * Math.min(0.3, Math.max(-0.3, push[i])));
  }
  return { ideal, cl, cd, layer, surface, points };
}

// A Gaussian process prediction: how alike this case is to each one learned from, times what was learned there.
function compare(gp, z, inputs) {
  const k = inputs.length, n = gp.weights.length, x = inputs.map((v, i) => (v - gp.mean[i]) / gp.sd[i]), alike = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let far = 0, trend = 1;
    for (let j = 0; j < k; j++) {
      const w = z[i * k + j];
      far += ((x[j] - w) / gp.lengths[j]) ** 2; trend += x[j] * w;
    }
    const d = Math.sqrt(5 * far);
    alike[i] = gp.size * (1 + d + d * d / 3) * Math.exp(-d) + 4 * trend;
  }
  return { x, alike };
}
const answer = (gp, alike) => gp.ymean + gp.ysd * alike.reduce((sum, v, i) => sum + gp.weights[i] * v, 0);

export const guess = (gp, z, inputs) => answer(gp, compare(gp, z, inputs).alike);

// One standard deviation. `half` is the inverse of the lower triangle the model was solved with, row by row.
function unsure(gp, noise, half, { x, alike }) {
  let left = gp.size + noise + 4 * (1 + x.reduce((sum, v) => sum + v * v, 0)), at = 0;
  for (let i = 0; i < alike.length; i++) {
    let sum = 0;
    for (let j = 0; j <= i; j++) sum += half[at++] * alike[j];
    left -= sum * sum;
  }
  return gp.ysd * Math.sqrt(Math.max(left, 1e-12));
}

export function wing(model, height, angle, camber, thickness) {
  const said = theory(height, angle, camber, thickness);
  const inputs = [Math.log(height), angle, camber, thickness, Math.log(said.cl), Math.log(said.layer)], near = compare(model.lift, model.z, inputs);
  const downforce = Math.exp(answer(model.lift, near.alike)) * said.cl;
  return { ...said, downforce, sd: downforce * unsure(model.lift, model.noise, model.half, near), drag: Math.exp(guess(model.drag, model.drag_z, [...inputs, Math.log(said.cd)])), settles: said.ideal < model.cut };
}

export function car(model, inputs) {
  return Object.fromEntries(Object.entries(model.forces).map(([name, gp]) => [name, guess(gp, model.z, inputs)]));
}

// The data gives one ride height and a nose angle. Teams use the height of each end, in mm, so the angle is taken to turn the car about the middle of its wheelbase.
const WHEELBASE = 2786, DEGREE = Math.PI / 180;
export const ends = (ride, pitch) => [1, -1].map((side) => ride + side * WHEELBASE / 2 * Math.tan(pitch * DEGREE));

// The car's forces at every front and rear ride height, with everything else left as it is. Empty where the data has no cars tilted or raised that far.
export function aeroMap(model, inputs, fronts, rears) {
  const [ride, pitch] = ["Vehicle_Ride_Height", "Vehicle_Pitch"].map((name) => model.names.indexOf(name));
  return rears.map((rear) => fronts.map((front) => {
    const x = [...inputs], tilt = Math.atan((front - rear) / WHEELBASE) / DEGREE;
    x[ride] = (front + rear) / 2; x[pitch] = tilt;
    return Math.abs(tilt) <= 1 && Math.abs(x[ride]) <= 50 ? car(model, x) : null;
  }));
}
