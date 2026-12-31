// The same sums as src/racelab/aero.py: ideal flow round an upside-down wing near the ground, and what the model learned.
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

function solve(rows) {
  const n = rows.length;
  for (let i = 0; i < n; i++) {
    let best = i;
    for (let r = i + 1; r < n; r++) if (Math.abs(rows[r][i]) > Math.abs(rows[best][i])) best = r;
    [rows[i], rows[best]] = [rows[best], rows[i]];
    for (let r = i + 1; r < n; r++) {
      const f = rows[r][i] / rows[i][i];
      if (f) for (let k = i; k <= n; k++) rows[r][k] -= f * rows[i][k];
    }
  }
  const x = new Float64Array(n);
  for (let i = n - 1; i >= 0; i--) {
    let sum = rows[i][n];
    for (let k = i + 1; k < n; k++) sum -= rows[i][k] * x[k];
    x[i] = sum / rows[i][i];
  }
  return x;
}

export function ideal(height, angle, camber, thickness) {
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
    const row = new Float64Array(n + 2);
    for (let j = 0; j < n; j++) row[j] = su[i][j] * q.nx + sv[i][j] * q.ny;
    row[n] = vu[i] * q.nx + vv[i] * q.ny; row[n + 1] = -q.nx;
    rows.push(row);
  });
  const last = new Float64Array(n + 2);  // air leaves the trailing edge smoothly
  for (const i of [0, n - 1]) {
    const q = parts[i];
    for (let j = 0; j < n; j++) last[j] += su[i][j] * q.tx + sv[i][j] * q.ty;
    last[n] += vu[i] * q.tx + vv[i] * q.ty; last[n + 1] -= q.tx;
  }
  rows.push(last);
  const strength = solve(rows);
  let cl = 0, suction = -Infinity;
  const surface = parts.map((q, i) => {
    let u = 1 + vu[i] * strength[n], v = vv[i] * strength[n];
    for (let j = 0; j < n; j++) { u += su[i][j] * strength[j]; v += sv[i][j] * strength[j]; }
    const cp = 1 - u * u - v * v;
    cl += cp * q.ny * q.length; suction = Math.max(suction, -cp);
    return { x: q.x, y: q.y, nx: q.nx, ny: q.ny, cp };
  });
  return { cl, suction, surface, points };
}

// A Gaussian process prediction: how alike this case is to each one learned from, times what was learned there.
export function guess(gp, z, inputs) {
  const k = inputs.length, n = gp.weights.length, x = inputs.map((v, i) => (v - gp.mean[i]) / gp.sd[i]);
  let total = 0;
  for (let i = 0; i < n; i++) {
    let far = 0, trend = 1;
    for (let j = 0; j < k; j++) {
      const w = z[i * k + j];
      far += ((x[j] - w) / gp.lengths[j]) ** 2; trend += x[j] * w;
    }
    const d = Math.sqrt(5 * far);
    total += gp.weights[i] * (gp.size * (1 + d + d * d / 3) * Math.exp(-d) + 4 * trend);
  }
  return gp.ymean + gp.ysd * total;
}

export function wing(model, height, angle, camber, thickness) {
  const flow = ideal(height, angle, camber, thickness);
  const inputs = [Math.log(height), angle, camber, thickness, flow.cl, Math.log(flow.suction)];
  return { ...flow, downforce: Math.exp(guess(model.lift, model.z, inputs)) * flow.cl, drag: Math.exp(guess(model.drag, model.z, inputs)), settles: flow.cl < model.cut };
}

export function car(model, inputs) {
  return Object.fromEntries(Object.entries(model.forces).map(([name, gp]) => [name, guess(gp, model.z, inputs)]));
}
