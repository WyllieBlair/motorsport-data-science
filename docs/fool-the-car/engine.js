// The three checks from src/racelab/intrusion.py, rebuilt for the browser. A test compares the two.
const GAPS = 10, NEW_SENDER = 3, STRANGE = 3, OUT_OF = 6, TICK = 0.1, WARM_UP = 2, WINDOWS = [10, 40], AGREED = 0.2, QUIET = 60;
export const hex = id => id.toString(16).toUpperCase().padStart(3, '0');

/** Real traffic, as packed by projects/24-car-network-attacks/export.py. */
export function unpack(buffer, senders) {
  const view = new DataView(buffer), last = senders.map(() => new Uint8Array(8)), messages = [];
  let at = 0, clock = 0;
  while (at < view.byteLength) {
    const place = view.getUint8(at), mask = view.getUint8(at + 3), data = last[place].slice();
    clock += view.getUint16(at + 1, true); at += 4;
    for (let i = 0; i < 8; i++) if (mask >> i & 1) data[i] = view.getUint8(at++);
    last[place] = data;
    messages.push({ time: clock / 1e5, id: senders[place], data, fake: false });
  }
  return messages;
}

/** Fakes sent between start and end. `every`: one fake for each so many real messages. `replace`: the real sender is silenced. */
export function attack(messages, { id, change, every = 1, replace = false, random = false }, start, end) {
  const out = [];
  let count = 0, seed = 7;
  const next = () => (seed = Math.imul(seed, 1103515245) + 12345 >>> 0) >>> 16;
  for (const m of messages) {
    const inside = m.time >= start && m.time <= end, target = random || m.id === id;
    if (!inside || !target) { out.push(m); continue; }
    if (random) {
      out.push(m);
      if (count++ % (every * 4) === 0) out.push({ time: m.time + 1e-5, id: next() % 0x7ff, data: Uint8Array.from({ length: 8 }, () => next() & 255), fake: true });
      continue;
    }
    const data = m.data.slice();
    change(data);
    if (replace) out.push({ time: m.time, id, data, fake: true });
    else { out.push(m); if (count++ % every === 0) out.push({ time: m.time + 0.0005, id, data, fake: true }); }
  }
  return out.sort((a, b) => a.time - b.time);
}

/** One entry for each alarm as it starts. One that keeps sounding is not new. */
function starts(alarms) {
  const last = {}, found = [];
  for (const a of alarms.sort((x, y) => x.time - y.time)) {
    const name = `${a.id} ${a.why}`;
    if (!(a.time - last[name] <= QUIET)) found.push(a);
    last[name] = a.time;
  }
  return found;
}

function simple(messages, learned) {
  const place = new Map(learned.senders.map((s, i) => [s, i])), own = new Map(), fresh = [], timing = [], range = [];
  for (const m of messages) {
    if (!place.has(m.id)) {
      fresh.push(m.time);
      if (fresh.length >= NEW_SENDER && m.time - fresh.at(-NEW_SENDER) < 1) timing.push({ time: m.time, id: m.id, why: 'new sender' });
    } else if (own.has(m.id)) own.get(m.id).push(m);
    else own.set(m.id, [m]);
  }
  for (const [id, list] of own) {
    const i = place.get(id), span = learned.span[i], low = learned.low[i].slice(), high = learned.high[i].slice(), odd = [];
    list.forEach((m, n) => {
      if (n && m.time >= WARM_UP) return;
      m.data.forEach((v, b) => { low[b] = Math.min(low[b], v); high[b] = Math.max(high[b], v); });
    });
    list.forEach((m, n) => {
      if (span !== null && n >= GAPS && m.time - list[n - GAPS].time < learned.hurry * span) timing.push({ time: m.time, id, why: 'too often' });
      odd.push(Array.from(m.data, (v, b) => v < low[b] || v > high[b]));
      if (odd.length > OUT_OF) odd.shift();
      for (let b = 0; b < 8; b++) if (odd.filter(o => o[b]).length >= STRANGE) range.push({ time: m.time, id, why: `byte ${b}` });
    });
  }
  return { Timing: starts(timing), Range: starts(range) };
}

function agreement(messages, learned) {
  const n = learned.senders.length, place = new Map(learned.senders.map((s, i) => [s, i])), state = new Uint8Array(n * 8);
  const signal = k => k < n * 8 ? state[k] : bit(k - n * 8), bit = b => state[b >> 3] >> 7 - b % 8 & 1;
  const pairs = learned.pairs.map(p => ({ ...p, sums: [0, 0], past: [], armed: false })), alarms = [];
  const end = messages.at(-1).time;
  let at = 0;
  for (let look = 0; WARM_UP + look * TICK < end; look++) {
    const time = WARM_UP + look * TICK;
    for (; at < messages.length && messages[at].time <= time; at++) if (place.has(messages[at].id)) state.set(messages[at].data, place.get(messages[at].id) * 8);
    for (const p of pairs) {
      let node = p.tree[0];
      while (node.length > 1) node = p.tree[signal(p.from[node[0]]) <= node[1] ? node[2] : node[3]];
      p.past.push(Math.abs(bit(p.bit) - node[0]));
      const means = WINDOWS.map((w, k) => {
        p.sums[k] += p.past.at(-1) - (p.past.length > w ? p.past.at(-1 - w) : 0);
        return p.past.length >= w ? p.sums[k] / w : 0;
      });
      if (p.past.length >= WINDOWS[0] && means[0] < AGREED) p.armed = true;
      if (p.armed && means.some((m, k) => p.level[k] !== null && m > p.level[k])) {
        const b = p.bit % 64;
        alarms.push({ time, id: learned.senders[p.bit >> 6], why: `byte ${b >> 3} bit ${b % 8} against ${hex(learned.senders[p.witness])}` });
      }
    }
  }
  return starts(alarms);
}

export const detect = (messages, learned) => ({ ...simple(messages, learned), Agreement: agreement(messages, learned) });
