// The air around the front wing, worked out from the speed along its surface. The same flow as docs/aero-setup/engine.js, at any point and not only on the wing.
// Lengths are in chords (the wing is 1 long), speeds in shares of the car's own speed. x runs the way the air goes, y is up, and the road is y = 0.
const GROUP = 6, FAR = 2.2, ORDER = 7, TURN = 1 / (2 * Math.PI), SKIN = 0.001, GAUSS = 0.5 / Math.sqrt(3);

// A solved wing (what theory() or wing() returns) fixes the flow: the air outside moves as if each flat piece of the surface spun it by the piece's own speed
// and fed in the air the slow layer pushes out. The mirror image below the road keeps the road solid.
export function air({ points, surface }, { friction = true } = {}) {
  const n = surface.length, [X, Y, C, S, L, Q, DQ, G, DG] = Array.from({ length: 9 }, () => new Float64Array(n));
  for (let i = 0; i < n; i++) {
    const [a, b] = [points[i], points[i + 1]], long = Math.hypot(b[0] - a[0], b[1] - a[1]);
    X[i] = a[0]; Y[i] = a[1]; L[i] = long; C[i] = (b[0] - a[0]) / long; S[i] = (b[1] - a[1]) / long;
  }
  const side = Math.sign(C[0] * surface[0].ny - S[0] * surface[0].nx);  // +1 when the air is on the left of the way the points run
  const spin = surface.map((q) => -side * (friction ? q.speed : q.free)), fed = surface.map((q) => friction ? q.pushed : 0);
  for (let i = 0; i < n; i++) {  // along each piece the strength changes evenly
    const a = Math.max(i - 1, 0), b = Math.min(i + 1, n - 1), gap = (L[a] + L[b]) / 2 + (b - a - 1) * L[i];
    DG[i] = (spin[b] - spin[a]) / gap; DQ[i] = (fed[b] - fed[a]) / gap;
    G[i] = spin[i] - DG[i] * L[i] / 2; Q[i] = fed[i] - DQ[i] * L[i] / 2;
  }
  // From further off, six pieces at a time act as one short power series around their middle. This makes it about five times faster.
  const groups = Math.ceil(n / GROUP), GX = new Float64Array(groups), GY = new Float64Array(groups), R = new Float64Array(groups), M = new Float64Array(groups * ORDER * 2);
  for (let g = 0; g < groups; g++) {
    const from = g * GROUP, to = Math.min(n, from + GROUP);
    for (let i = from; i < to; i++) { GX[g] += (X[i] + C[i] * L[i] / 2) / (to - from); GY[g] += (Y[i] + S[i] * L[i] / 2) / (to - from); }
    for (let i = from; i <= to; i++) R[g] = Math.max(R[g], Math.hypot(points[i][0] - GX[g], points[i][1] - GY[g]));
    for (let i = from; i < to; i++) for (const k of [0.5 - GAUSS, 0.5 + GAUSS]) {
      const s = L[i] * k, x = X[i] + C[i] * s - GX[g], y = Y[i] + S[i] * s - GY[g];
      let a = (Q[i] + DQ[i] * s) * L[i] / 2 * TURN, b = -(G[i] + DG[i] * s) * L[i] / 2 * TURN;
      for (let o = 2 * g * ORDER, last = o + 2 * ORDER; o < last; o += 2) { M[o] += a; M[o + 1] += b; [a, b] = [a * x - b * y, a * y + b * x]; }
    }
  }
  let u, v, close;
  function add(x, y) {
    u = v = 0; close = Infinity;
    for (let g = 0; g < groups; g++) {
      const gx = x - GX[g], gy = y - GY[g], r = gx * gx + gy * gy, near = FAR * R[g];
      if (r > near * near) {
        const ix = gx / r, iy = -gy / r, first = 2 * g * ORDER;
        let a = 0, b = 0;
        for (let o = first + 2 * ORDER - 2; o >= first; o -= 2) { const p = a + M[o], q = b + M[o + 1]; a = p * ix - q * iy; b = p * iy + q * ix; }
        u += a; v -= b;
        const far = Math.sqrt(r) - R[g];
        if (far < close) close = far;
        continue;
      }
      for (let i = g * GROUP, to = Math.min(n, i + GROUP); i < to; i++) {  // close by: the exact sum over the piece
        const c = C[i], s = S[i], long = L[i], px = x - X[i], py = y - Y[i], along = px * c + py * s, off = py * c - px * s, past = along - long;
        const log = 0.5 * Math.log((along * along + off * off) / (past * past + off * off)), arc = Math.atan2(off, past) - Math.atan2(off, along);
        const log1 = along * log - long + off * arc, arc1 = along * arc - off * log;
        const a = (Q[i] * log + DQ[i] * log1 - G[i] * arc - DG[i] * arc1) * TURN, b = (Q[i] * arc + DQ[i] * arc1 + G[i] * log + DG[i] * log1) * TURN;
        u += a * c - b * s; v += a * s + b * c;
        const miss = Math.hypot(along < 0 ? along : past > 0 ? past : 0, off);
        if (miss < close) close = miss;
      }
    }
  }
  // Writes the speed along x and y, and roughly how far off the wing is.
  function at(x, y, out = [0, 0, 0]) {
    add(x, -y);
    const ru = u, rv = v;
    add(x, y);
    out[0] = 1 + u + ru; out[1] = v - rv; out[2] = close;
    return out;
  }
  // A line that meets the nose head on can cut into it by a hair, because the surface is made of flat pieces. This moves p = [x, y] back out to SKIN.
  at.clear = (p) => {
    for (let i = 0; i < n; i++) {
      const px = p[0] - X[i], py = p[1] - Y[i], along = px * C[i] + py * S[i], off = side * (py * C[i] - px * S[i]);
      if (along >= 0 && along <= L[i] && off < SKIN && off > -4 * SKIN) { p[0] -= side * S[i] * (SKIN - off); p[1] += side * C[i] * (SKIN - off); }
    }
    return p;
  };
  return at;
}

// Follows the air from each start [x, y] until it passes x = end. Each line has its points (x, y in turn), the speed there, and the time the air took to get there.
// Time is in chords travelled by the car. Steps are short near the wing and long away from it.
export function streamlines(field, starts, { end = 3, fine = 0.004, coarse = 0.12, most = 400 } = {}) {
  const k1 = [0, 0, 0], k2 = [0, 0, 0], k3 = [0, 0, 0], k4 = [0, 0, 0], p = [0, 0];
  return starts.map(([x, y]) => {
    const points = [x, y], speed = [], time = [0];
    field(x, y, k1);
    speed.push(Math.hypot(k1[0], k1[1]));
    for (let i = 0; i < most && x < end; i++) {
      const dt = Math.min(coarse, Math.max(fine, 0.3 * k1[2])) / Math.max(speed[i], 0.05), half = dt / 2;
      field(x + half * k1[0], y + half * k1[1], k2);
      field(x + half * k2[0], y + half * k2[1], k3);
      field(x + dt * k3[0], y + dt * k3[1], k4);
      x += dt / 6 * (k1[0] + 2 * (k2[0] + k3[0]) + k4[0]); y += dt / 6 * (k1[1] + 2 * (k2[1] + k3[1]) + k4[1]);
      field(x, y, k1);
      if (k1[2] < 2 * SKIN) { p[0] = x; p[1] = y; [x, y] = field.clear(p); field(x, y, k1); }
      points.push(x, y); speed.push(Math.hypot(k1[0], k1[1])); time.push(time[i] + dt);
    }
    return { points, speed, time };
  });
}
