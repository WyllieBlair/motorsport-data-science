// Plays Formula 1 races on from any lap with the trained race model. The same rules as src/racelab/unfold.py and
// unfold_model.py, written again for the browser. A test checks that both give the same chances.

export const ON = 0, PIT = 1, OUT = 2;
export const CARS = 24;
const PACE_LAPS = 5, WIDTHS = [0.0015, 0.005, 0.02], NOT_KNOWN = 3, NOBODY_AHEAD = 4;
const clip = (x, low, high) => x < low ? low : x > high ? high : x;
const middle = values => {
  const v = values.sort((a, b) => a - b), n = v.length;
  return (v[(n - 1) >> 1] + v[n >> 1]) / 2;
};

export function dice(seed) {
  let a = seed >>> 0;
  return () => {
    a = a + 0x6d2b79f5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

// Weights are kept as 16-bit floats, after a header that names them.
export function readModel(buffer) {
  const size = new DataView(buffer).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, size)));
  const half = new Uint16Array(buffer.slice(4 + size)), weights = {};
  let at = 0;
  for (const [name, shape] of head.tensors) {
    const n = shape.reduce((a, b) => a * b, 1), out = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const h = half[at + i], e = h >> 10 & 31, f = h & 1023;
      out[i] = (h >> 15 ? -1 : 1) * (e ? 2 ** (e - 15) * (1 + f / 1024) : 2 ** -14 * f / 1024);
    }
    weights[name] = out;
    at += n;
  }
  return new Model(head, weights);
}

// out = W x + b for one row, added to what is there if `add` is set. Four rows of W at a time is quickest.
function linear(w, b, x, xAt, n, out, outAt, m, add) {
  let i = 0;
  for (; i + 3 < m; i += 4) {
    let s0 = b[i], s1 = b[i + 1], s2 = b[i + 2], s3 = b[i + 3];
    for (let j = 0, k0 = i * n, k1 = k0 + n, k2 = k1 + n, k3 = k2 + n; j < n; j++) {
      const v = x[xAt + j];
      s0 += w[k0 + j] * v; s1 += w[k1 + j] * v; s2 += w[k2 + j] * v; s3 += w[k3 + j] * v;
    }
    const at = outAt + i;
    if (add) { out[at] += s0; out[at + 1] += s1; out[at + 2] += s2; out[at + 3] += s3; }
    else { out[at] = s0; out[at + 1] = s1; out[at + 2] = s2; out[at + 3] = s3; }
  }
  for (; i < m; i++) {
    let s = b[i];
    for (let j = 0, k = i * n; j < n; j++) s += w[k + j] * x[xAt + j];
    out[outAt + i] = add ? out[outAt + i] + s : s;
  }
}

function exactGelu(x) { // using a close approximation of erf
  const z = Math.abs(x) * Math.SQRT1_2, t = 1 / (1 + 0.5 * z);
  const c = t * Math.exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806
    + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
  return x > 0 ? x * (1 - c / 2) : x * c / 2;
}

// Read from a table, because this runs hundreds of millions of times.
const REACH = 8, STEPS = 256, table = Float64Array.from({ length: 2 * REACH * STEPS + 2 }, (_, i) => exactGelu(i / STEPS - REACH));
function gelu(x) {
  if (x >= REACH) return x;
  if (!(x > -REACH)) return 0;
  const at = (x + REACH) * STEPS, k = at | 0;
  return table[k] + (at - k) * (table[k + 1] - table[k]);
}

class Model {
  constructor(head, weights) {
    Object.assign(this, head, { w: weights });
    const d = this.width;
    this.a = new Float64Array(d); this.b = new Float64Array(4 * d); this.q = new Float64Array(3 * d); this.sum = new Float64Array(d);
    this.score = new Float64Array(Math.max(CARS, 100)); this.shape = new Float64Array(3 * (WIDTHS.length + 1));
    this.ahead = new Float64Array(d + 1); this.part = new Float64Array(d); this.one = new Float64Array(1);
    this.middles = Float64Array.from(this.edges.slice(1), (e, i) => (e + this.edges[i]) / 2);
  }

  norm(name, x, at, out) {
    const d = this.width, w = this.w[`${name}.weight`], b = this.w[`${name}.bias`];
    let mean = 0, spread = 0;
    for (let i = 0; i < d; i++) mean += x[at + i];
    mean /= d;
    for (let i = 0; i < d; i++) spread += (x[at + i] - mean) ** 2;
    const scale = 1 / Math.sqrt(spread / d + 1e-5);
    for (let i = 0; i < d; i++) out[i] = (x[at + i] - mean) * scale * w[i] + b[i];
  }

  think(name, x, at) {
    const d = this.width, w = this.w;
    this.norm(`${name}.net.0`, x, at, this.a);
    linear(w[`${name}.net.1.weight`], w[`${name}.net.1.bias`], this.a, 0, d, this.b, 0, 4 * d);
    for (let i = 0; i < 4 * d; i++) this.b[i] = gelu(this.b[i]);
    linear(w[`${name}.net.3.weight`], w[`${name}.net.3.bias`], this.b, 0, 4 * d, x, at, d, true);
  }

  // The chance of each lap time, as scores. Bumps and steps sit at the car's own marks: drawing level, its last lap, its pace.
  // Lap times on the wrong side of the car ahead are ruled out once it is known whether this car passes.
  lapTimes(h, wide, out, marks, passed) {
    const d = this.width, w = this.w, { shape, middles } = this, each = WIDTHS.length + 1;
    linear(w['time_head.0.weight'], w['time_head.0.bias'], h, 0, d, wide, 0, 2 * d);
    for (let k = 0; k < 2 * d; k++) wide[k] = gelu(wide[k]);
    linear(w['time_head.2.weight'], w['time_head.2.bias'], wide, 0, 2 * d, out, 0, out.length);
    linear(w['near.weight'], w['near.bias'], h, 0, d, shape, 0, shape.length);
    marks.forEach((mark, m) => {
      if (!Number.isFinite(mark)) return;
      for (let b = 0; b < out.length; b++) {
        const far = middles[b] - mark, size = Math.abs(far);
        let s = size > 0.02 ? (far > 0 ? shape[m * each] : 0) : shape[m * each] / (1 + Math.exp(-far / 0.001));
        for (let i = 0; i < WIDTHS.length; i++) if (size < 4 * WIDTHS[i]) s += shape[m * each + i + 1] * Math.exp(-((far / WIDTHS[i]) ** 2));
        out[b] += s;
      }
    });
    const { edges } = this, level = this.inside(marks[0]);
    for (let b = 0; b < out.length; b++) if (passed === 1 ? edges[b] >= level : passed === 0 && edges[b + 1] <= level) out[b] = -1e9;
  }

  inside(level) { return clip(level, this.edges[0] + 1e-4, this.edges.at(-1) - 1e-4); }

  // The chance of finishing the lap in front of the car that was ahead.
  passing(h, level) {
    const d = this.width, w = this.w, { ahead, part, one } = this;
    ahead.set(h); ahead[d] = clip(level, -0.05, 0.05) * 50;
    linear(w['pass_head.0.weight'], w['pass_head.0.bias'], ahead, 0, d + 1, part, 0, d);
    for (let k = 0; k < d; k++) part[k] = gelu(part[k]);
    linear(w['pass_head.2.weight'], w['pass_head.2.bias'], part, 0, d, one, 0, 1);
    return 1 / (1 + Math.exp(-one[0]));
  }

  // Writes a row's keys and values, and leaves its query in this.q.
  ask(name, x, at, keys, values, to) {
    const d = this.width;
    this.norm(`${name}.norm`, x, at, this.a);
    linear(this.w[`${name}.qkv.weight`], this.w[`${name}.qkv.bias`], this.a, 0, d, this.q, 0, 3 * d);
    keys.set(this.q.subarray(d, 2 * d), to);
    values.set(this.q.subarray(2 * d, 3 * d), to);
  }

  // Reads `n` rows of keys and values, starting at `from`, and adds the answer to x.
  answer(name, q, qAt, keys, values, from, n, x, at) {
    const d = this.width, h = d / this.heads, scale = 1 / Math.sqrt(h), { score, sum } = this;
    sum.fill(0);
    for (let head = 0; head < d; head += h) {
      let top = -Infinity, total = 0;
      for (let r = 0; r < n; r++) {
        let s = 0;
        for (let i = head, k = from + r * d + head; i < head + h; i++, k++) s += q[qAt + i] * keys[k];
        score[r] = s *= scale;
        if (s > top) top = s;
      }
      for (let r = 0; r < n; r++) total += score[r] = Math.exp(score[r] - top);
      for (let r = 0; r < n; r++) {
        const s = score[r] / total;
        for (let i = head, k = from + r * d + head; i < head + h; i++, k++) sum[i] += s * values[k];
      }
    }
    linear(this.w[`${name}.out.weight`], this.w[`${name}.out.bias`], sum, 0, d, x, at, d, true);
  }
}

// The state of one copy of a race before the next lap. Cars keep their column.
export class Field {
  constructor(race, lastYear) {
    this.race = race; this.lap = 0;
    const n = this.n = race.cars.length, fill = () => new Float64Array(CARS);
    this.running = Array.from({ length: CARS }, (_, c) => c < n);
    this.total = fill().map((_, c) => c * 1e-3);
    this.last = fill(); this.stops = fill(); this.since = fill(); this.pitted = new Array(CARS).fill(false);
    this.recent = Array.from({ length: CARS }, () => []);
    this.usual = this.before = race.pole * 1.08;
    this.fixed = race.cars.map((c, i) => ({
      grid: i / 20, quali: clip(c.quali ?? 0.03, 0, 0.08) * 25, no_quali: +(c.quali == null), driver_form: c.driverForm, team_form: c.teamForm,
      refuelling: +(race.year <= 2009), year: (Math.min(race.year, lastYear) - 2010) / 10, lap_length: Math.log(race.pole / 85) * 3 }));
  }

  copy() {
    const f = Object.assign(Object.create(Field.prototype), this);
    for (const k of ['running', 'total', 'last', 'stops', 'since', 'pitted']) f[k] = this[k].slice();
    f.recent = this.recent.map(r => r.slice());
    return f;
  }

  order() {
    const cars = [];
    for (let c = 0; c < this.n; c++) if (this.running[c]) cars.push(c);
    return cars.sort((a, b) => this.total[a] - this.total[b] || a - b);
  }

  inputs(order, names) {
    const { race, total } = this, laps = race.laps, start = this.lap === 0, rows = [];
    order.forEach((c, i) => {
      const gap = (a, b) => start ? 0 : a === undefined || b === undefined ? 60 : total[b] - total[a];
      const ahead = gap(order[i - 1], c), behind = gap(c, order[i + 1]), recent = this.recent[c];
      const pace = recent.length ? recent.reduce((a, b) => a + b, 0) / recent.length : 0;
      const known = {
        last_lap: clip(this.last[c], -0.5, 0.5) * 10, last_was_pit: +this.pitted[c], pace: clip(pace, -0.05, 0.05) * 50,
        gap_ahead: Math.log1p(ahead), close_ahead: Math.exp(-ahead), gap_behind: Math.log1p(behind), close_behind: Math.exp(-behind),
        gap_leader: Math.log1p(gap(order[0], c)) / 2, place: i / 20, since_stop: this.since[c] / 25, stops: this.stops[c] / 2,
        to_go: (laps - this.lap) / 60, share_done: this.lap / laps, cars_left: order.length / 20, first_lap: +start,
        field_speed: clip(Math.log(this.usual / race.pole), -0.3, 1) * 5, field_change: clip(Math.log(this.usual / this.before), -1, 1) * 5,
        ...this.fixed[c] };
      rows.push(Float64Array.from(names, k => known[k]));
    });
    return rows;
  }

  advance(seconds, event) {
    const clean = [];
    for (let c = 0; c < this.n; c++) if (this.running[c] && Number.isFinite(seconds[c]) && event[c] !== PIT) clean.push(seconds[c]);
    this.before = this.usual;
    if (clean.length) this.usual = middle(clean);
    for (let c = 0; c < this.n; c++) {
      if (!this.running[c]) continue;
      const went = Number.isFinite(seconds[c]), against = went ? Math.log(seconds[c] / this.usual) : 0;
      this.last[c] = against;
      if (went && event[c] !== PIT && !this.pitted[c] && Math.abs(against) < 0.05) {
        this.recent[c].push(against);
        if (this.recent[c].length > PACE_LAPS) this.recent[c].shift();
      }
      this.pitted[c] = went && event[c] === PIT;
      this.stops[c] += +this.pitted[c];
      this.since[c] = this.pitted[c] ? 0 : this.since[c] + 1;
      if (went) this.total[c] = (this.lap ? this.total[c] : 0) + seconds[c];
      this.running[c] = went;
    }
    this.lap++;
  }
}

// Draws one outcome. With `keep` under 1, only the likeliest outcomes that together hold that share are in the draw.
function draw(scores, n, next, keep = 1) {
  let top = -Infinity, total = 0;
  for (let i = 0; i < n; i++) if (scores[i] > top) top = scores[i];
  for (let i = 0; i < n; i++) total += scores[i] = Math.exp(scores[i] - top);
  if (keep < 1) {
    const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => scores[b] - scores[a]);
    let held = 0, i = 0;
    while (i < n && held < keep * total) held += scores[order[i++]];
    for (; i < n; i++) scores[order[i]] = 0;
    total = held;
  }
  let left = next() * total, k = 0;
  while (k < n - 1 && (left -= scores[k]) > 0) k++;
  while (k && !scores[k]) k--;
  return k;
}
const chanceOf = (scores, n, k) => {
  let top = -Infinity, total = 0;
  for (let i = 0; i < n; i++) if (scores[i] > top) top = scores[i];
  for (let i = 0; i < n; i++) total += Math.exp(scores[i] - top);
  return scores[k] - top - Math.log(total);
};

// Plays one race. `race`: {year, laps, circuit, pole, cars: [{quali, driverForm, teamForm}], seconds, event}, with
// `seconds` and `event` as laps of cars in grid order. The real laps are read up to `start` and no further.
export class Player {
  constructor(model, race, start) {
    Object.assign(this, { model, race, start });
    const d = model.width, size = CARS * race.laps * d;
    this.caches = Array.from({ length: model.blocks }, () => [new Float64Array(size), new Float64Array(size)]);
    this.circuit = model.circuits[race.circuit] ?? 0;
    this.view = new Float64Array(CARS * d); this.query = new Float64Array(CARS * d);
    this.keys = new Float64Array(CARS * d); this.values = new Float64Array(CARS * d);
    this.h = new Float64Array(d); this.end = new Float64Array(d); this.wide = new Float64Array(2 * d);
    this.events = new Float64Array(3); this.times = new Float64Array(model.edges.length - 1);
    this.written = Array.from({ length: model.write_blocks }, () => [new Float64Array(CARS * d), new Float64Array(CARS * d)]);
    this.field = new Field(race, model.last_year);
    for (let t = 0; t < start; t++) {
      this.look(this.field);
      this.field.advance(race.seconds[t], race.event[t]);
    }
  }

  // Each car looks back over its own race, then across at the others. Gives the running order.
  look(field) {
    const { model: m, view } = this, { width: d, w } = m, order = field.order(), t = field.lap, rows = field.inputs(order, m.inputs);
    order.forEach((c, i) => {
      linear(w['read.weight'], w['read.bias'], rows[i], 0, rows[i].length, view, i * d, d);
      const place = this.circuit * d, lap = Math.min(t, m.most_laps - 1) * d;
      for (let k = 0; k < d; k++) view[i * d + k] += w['circuit.weight'][place + k] + w['lap.weight'][lap + k];
    });
    for (let b = 0; b < m.blocks; b++) {
      const [keys, values] = this.caches[b], long = this.race.laps * d;
      order.forEach((c, i) => {
        m.ask(`over_time.${b}`, view, i * d, keys, values, c * long + t * d);
        m.answer(`over_time.${b}`, m.q, 0, keys, values, c * long, t + 1, view, i * d);
      });
      order.forEach((c, i) => {
        m.ask(`over_cars.${b}`, view, i * d, this.keys, this.values, i * d);
        this.query.set(m.q.subarray(0, d), i * d);
      });
      order.forEach((c, i) => {
        m.answer(`over_cars.${b}`, this.query, i * d, this.keys, this.values, 0, order.length, view, i * d);
        m.think(`think.${b}`, view, i * d);
      });
    }
    return order;
  }

  // Plays to the flag. `calls`: {column: lap of its next stop}, after which the model decides again. `follow` replays given laps instead of
  // drawing them, and adds up how likely the model thought they were.
  play(seed, { calls = {}, follow = null } = {}) {
    const { model: m, race } = this, { width: d, w, edges } = m, next = dice(seed), field = this.field.copy();
    const seconds = race.seconds.slice(0, this.start), event = race.event.slice(0, this.start), likely = [];
    for (let t = this.start; t < race.laps; t++) {
      const order = this.look(field), lapSeconds = new Float64Array(field.n).fill(NaN), lapEvent = new Array(field.n).fill(-1), recent = [];
      let front = NaN, ratio = 0, against = 0, before = NOBODY_AHEAD, over = Infinity;
      order.forEach((c, i) => {
        const h = this.h, done = t ? field.total[c] : 0;
        const usual = recent.length ? middle(recent.slice(-5)) : field.usual;
        const none = !Number.isFinite(front), level = none ? 0 : (front - field.total[c]) / usual - 1;
        const late = [clip(level, -0.5, 0.5) * 4, clip(level, -0.03, 0.03) * 50, +none], did = [ratio, against];
        for (let k = 0; k < d; k++) h[k] = this.view[i * d + k] + w['did_event.weight'][before * d + k] + w['place.weight'][i * d + k];
        linear(w['did.weight'], w['did.bias'], did, 0, 2, h, 0, d, true);
        linear(w['late.weight'], w['late.bias'], late, 0, 3, h, 0, d, true);
        this.written.forEach(([keys, values], b) => {
          m.ask(`write.${b}`, h, 0, keys, values, i * d);
          m.answer(`write.${b}`, m.q, 0, keys, values, 0, i + 1, h, 0);
          m.think(`write_think.${b}`, h, 0);
        });
        m.norm('end', h, 0, this.end);
        linear(w['event_head.weight'], w['event_head.bias'], this.end, 0, d, this.events, 0, 3);
        const racing = follow ? follow.event[t][c] >= 0 : field.total[c] < over;
        let what;
        if (follow) {
          what = follow.event[t][c];
          if (racing) likely.push(chanceOf(this.events, 3, what));
        } else if (calls[c] >= t + 1) {
          const stop = calls[c] === t + 1;
          const out = Math.exp(chanceOf(this.events, 3, OUT));
          what = stop ? PIT : next() < out / (out + Math.exp(chanceOf(this.events, 3, ON))) ? OUT : ON;
        } else what = draw(this.events, 3, next);
        let lap = NaN;
        if (racing && what !== OUT) {
          for (let k = 0; k < d; k++) this.end[k] += w['event_in.weight'][what * d + k];
          const needed = (front - field.total[c]) / usual, own = field.recent[c];
          const level = needed > 0.05 ? Math.log(needed) : NaN, chased = Number.isFinite(level), edge = m.inside(level);
          let passed = -1;
          if (chased) {
            const chance = m.passing(this.end, level);
            passed = +(follow ? Math.log(follow.seconds[t][c] / usual) < edge : next() < chance);
            if (follow) likely.push(Math.log(passed ? chance : 1 - chance));
          }
          m.lapTimes(this.end, this.wide, this.times, [level, field.last[c], own.length ? own.reduce((a, b) => a + b, 0) / own.length : 0], passed);
          if (follow) {
            lap = follow.seconds[t][c];
            const r = Math.log(lap / usual);
            let k = 0;
            while (k < this.times.length - 1 && edges[k + 1] <= r) k++;
            likely.push(chanceOf(this.times, this.times.length, k));
          } else {
            const k = draw(this.times, this.times.length, next, m.keep[i ? 0 : 1]);
            const low = passed === 0 ? Math.max(edges[k], edge) : edges[k], high = passed === 1 ? Math.min(edges[k + 1], edge) : edges[k + 1];
            lap = usual * Math.exp(low + next() * (high - low));
          }
        }
        if (Number.isFinite(lap)) {
          front = done + lap;
          ratio = clip(Math.log(lap / usual), -0.5, 1) * 10;
          against = clip(Math.log(lap / field.usual), -0.5, 1) * 5;
          if (what !== PIT) recent.push(lap);
          if (t === race.laps - 1) over = Math.min(over, front);
        } else ratio = against = 0;
        before = racing ? what : NOT_KNOWN;
        lapSeconds[c] = lap;
        lapEvent[c] = racing ? what : -1;
      });
      seconds.push(lapSeconds); event.push(lapEvent);
      field.advance(lapSeconds, lapEvent);
    }
    return { ...finish(seconds, event, field.n), likely };
  }
}

// Finishing places from lap times. A lapped car stops the first time it crosses the line after the winner.
export function finish(seconds, event, n) {
  const laps = seconds.length, cars = Array.from({ length: n }, (_, c) => {
    const end = [];
    let total = 0;
    for (let t = 0; t < laps && Number.isFinite(seconds[t][c]); t++) end.push(total += seconds[t][c]);
    return { c, end };
  });
  const flag = Math.min(...cars.filter(x => x.end.length === laps).map(x => x.end.at(-1)));
  for (const x of cars) {
    const last = x.end.findIndex(e => e >= flag);
    const stopped = event.findIndex(row => row[x.c] === OUT);
    x.out = stopped >= 0 && (stopped ? x.end[stopped - 1] : 0) < flag;
    if (last >= 0) x.end.length = last + 1;
  }
  const rank = [...cars].sort((a, b) => a.out - b.out || b.end.length - a.end.length || a.end.at(-1) - b.end.at(-1) || a.c - b.c);
  const place = [];
  rank.forEach((x, i) => { place[x.c] = i + 1; });
  return { seconds, event, end: cars.map(x => x.end), out: cars.map(x => x.out), place };
}
