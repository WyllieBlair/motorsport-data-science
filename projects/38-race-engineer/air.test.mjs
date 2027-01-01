// Is the air in the wind tunnel real? Checks that hold for any true flow, whatever the wing.
// Run: node --test projects/38-race-engineer/air.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { theory } from '../../docs/aero-setup/engine.js';
import { air, streamlines } from '../../docs/race-engineer/air.js';

const cases = [[0.1, 0], [0.1, 4], [0.1, 8], [0.18, 4], [0.45, 0], [0.5, 8]].map(([height, angle]) => {
  const solved = theory(height, angle, 0.04, 0.12);
  return { name: `height ${height}, angle ${angle}`, height, solved, flows: [[true, air(solved)], [false, air(solved, { friction: false })]] };
});
const each = (check) => { for (const c of cases) for (const [friction, at] of c.flows) check(at, c.solved, friction, `${c.name}, ${friction ? 'with' : 'without'} friction`, c); };
const near = (got, want, room, what) => assert.ok(Math.abs(got - want) <= room, `${what}: ${got.toFixed(5)}, wanted ${want.toFixed(5)} within ${room}`);
const sum = (f, a, b, n = 2000) => { let total = 0; for (let i = 0; i < n; i++) total += f(a + (b - a) * (i + 0.5) / n); return total * (b - a) / n; };
const typical = (list) => Math.sqrt(list.reduce((t, v) => t + v * v, 0) / list.length);

function inside({ points }, x, y) {
  let odd = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
    const [[ax, ay], [bx, by]] = [points[i], points[j]];
    if (ay > y !== by > y && x < (bx - ax) * (y - ay) / (by - ay) + ax) odd = !odd;
  }
  return odd;
}

// Adds up f(u, v, nx, ny) once round a box, n pointing out.
function round(at, [x0, x1, y0, y1], f) {
  const side = (place, nx, ny, a, b) => sum((s) => { const [u, v] = at(...place(s)); return f(u, v, nx, ny); }, a, b);
  return side((y) => [x1, y], 1, 0, y0, y1) + side((y) => [x0, y], -1, 0, y0, y1) + side((x) => [x, y1], 0, 1, x0, x1) + side((x) => [x, y0], 0, -1, x0, x1);
}
const box = ({ points }, height) => [-0.3, 1.3, height / 2, Math.max(...points.map((q) => q[1])) + 0.3];

test('far ahead the air is level and at the speed of the car', () => each((at, _, friction, name) => {
  for (const y of [0.05, 0.5, 2]) {
    const [u, v] = at(-60, y);
    near(u, 1, 0.002, name); near(v, 0, 0.002, name);
  }
}));

test('no air goes through the road', () => each((at, _, friction, name) => {
  for (let x = -2; x <= 3; x += 0.05) near(at(x, 0)[1], 0, 1e-12, name);
}));

test('next to the wing the air moves along it at the speed the theory gave, plus the little that is pushed out', () => each((at, { points, surface }, friction, name) => {
  const along = [], out = [];
  surface.forEach((q, i) => {
    const [a, b] = [points[i], points[i + 1]], long = Math.hypot(b[0] - a[0], b[1] - a[1]), [u, v] = at(q.x + q.nx * 1e-5, q.y + q.ny * 1e-5);
    along.push((u * (b[0] - a[0]) + v * (b[1] - a[1])) / long - (friction ? q.speed : q.free));
    out.push(u * q.nx + v * q.ny - (friction ? q.pushed : 0));
  });
  near(typical(along), 0, 0.03, `${name}, along`); near(typical(out), 0, 0.007, `${name}, out`);
  for (const e of along) near(e, 0, 0.12, `${name}, worst along`);  // the worst is round the sharp front of a steep, low wing
  for (const e of out) near(e, 0, 0.03, `${name}, worst out`);
}));

test('inside the wing there is no flow left over', () => each((at, { points }, friction, name) => {
  for (const [low, high] of [[90, 30], [84, 36]]) {  // halfway between the two sides, near the middle of the wing
    const [u, v] = at((points[low][0] + points[high][0]) / 2, (points[low][1] + points[high][1]) / 2);
    near(Math.hypot(u, v), 0, 0.015, name);
  }
}));

test('all the air that comes in passes under or over the wing', () => each((at, { points, surface }, friction, name) => {
  const cut = 0.4, top = 2, hit = [];
  for (let i = 0; i < surface.length; i++) {
    const [[ax, ay], [bx, by]] = [points[i], points[i + 1]];
    if ((ax - cut) * (bx - cut) < 0) hit.push(ay + (by - ay) * (cut - ax) / (bx - ax));
  }
  const [under, over] = hit.sort((a, b) => a - b), u = (x) => (y) => at(x, y)[0];
  const came = sum(u(-4), 0, top), lid = sum((x) => at(x, top)[1], -4, cut);
  const pushed = friction ? surface.reduce((t, q, i) => t + (q.x < cut ? q.pushed * Math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]) : 0), 0) : 0;
  near(sum(u(cut), 0, under) + sum(u(cut), over, top) + lid, came + pushed, 0.004, name);
}));

// Kutta-Joukowski (lift = speed x circulation) is for a wing far from any wall. Near a wall the mirror image pulls too, so there the full balance of pressure and momentum is used.
test('away from the road, the swirl round the wing gives its downforce', () => {
  for (const angle of [0, 4, 8]) {
    const solved = theory(40, angle, 0.04, 0.12), at = air(solved, { friction: false });
    near(2 * round(at, [-0.5, 1.5, 39.7, 40.7], (u, v, nx, ny) => v * nx - u * ny) / solved.ideal, 1, 0.01, `angle ${angle}`);
  }
});

test('near the road, the push and pull on a box of air round the wing gives its downforce', () => {
  for (const { name, height, solved, flows } of cases) {
    const force = round(flows[1][1], box(solved, height), (u, v, nx, ny) => (1 - u * u - v * v) * ny + 2 * v * (u * nx + v * ny));
    near(force / solved.ideal, 1, 0.015, name);
  }
});

test('the lines stay out of the wing and the road, and time and speed agree with the distance', () => each((at, solved, friction, name) => {
  const lines = streamlines(at, Array.from({ length: 30 }, (_, i) => [-1.6, 0.01 + i * 0.045]));
  for (const { points, speed, time } of lines) {
    assert.ok(points.at(-2) >= 3, `${name}: a line stopped at ${points.at(-2)}`);
    let far = 0, going = 0;
    for (let i = 0; i < speed.length; i++) {
      const x = points[2 * i], y = points[2 * i + 1];
      assert.ok(y > 0 && !inside(solved, x, y), `${name}: ${x}, ${y}`);
      if (!i) continue;
      assert.ok(time[i] > time[i - 1]);
      far += Math.hypot(x - points[2 * i - 2], y - points[2 * i - 1]); going += (time[i] - time[i - 1]) * (speed[i] + speed[i - 1]) / 2;
    }
    near(going / far, 1, 0.01, `${name}, distance`);
  }
}));

test('much shorter steps give the same lines', () => each((at, _, friction, name) => {
  const starts = Array.from({ length: 12 }, (_, i) => [-1.6, 0.03 + i * 0.1]), rough = streamlines(at, starts), exact = streamlines(at, starts, { fine: 0.001, coarse: 0.03, most: 3000 });
  const height = ({ points }) => { let i = 2; while (points[i] < 2) i += 2; return points[i - 1] + (points[i + 1] - points[i - 1]) * (2 - points[i - 2]) / (points[i] - points[i - 2]); };
  rough.forEach((line, i) => near(height(line), height(exact[i]), 0.004, `${name}, line ${i}`));
}));
