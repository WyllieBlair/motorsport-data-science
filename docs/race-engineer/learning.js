// The driver that taught itself. learner.json holds attempts from six points in its practice, and this turns them into something the page can play. No page code here.

const clamp = (v, low, high) => Math.min(Math.max(v, low), high), SIZES = { place: 1000, left: 1000, turn: 10000, speed: 100, steer: 1000, x: 1000, y: 1000, yaw: 10000, pedal: 100, front: 100, rear: 100 }, STRAIGHT = new Set(['pedal', 'front', 'rear']);

// One attempt. at(seconds) says where the car is and what it is doing, smoothly between the moments that were kept. `n` is how many places the track has.
export function attempt(stage, every, n, start) {
  const last = stage.place.length - 1, when = i => Math.min(i * every, stage.seconds), lists = Object.entries(SIZES).map(([k, size]) => [k, stage[k].map(v => v / size)]), { place } = Object.fromEntries(lists);
  const lean = (v, i) => { const a = Math.max(i - 1, 0), b = Math.min(i + 1, last); return (v[b] - v[a]) / (when(b) - when(a)); }; // how fast a value is changing
  const at = seconds => {
    const t = clamp(seconds, 0, stage.seconds), i = Math.min(Math.floor(t / every), last - 1), long = when(i + 1) - when(i), u = clamp((t - when(i)) / long, 0, 1), u2 = u * u, u3 = u2 * u;
    return Object.fromEntries(lists.map(([k, v]) => [k, STRAIGHT.has(k) ? v[i] + u * (v[i + 1] - v[i]) : (2 * u3 - 3 * u2 + 1) * v[i] + (u3 - 2 * u2 + u) * long * lean(v, i) + (3 * u2 - 2 * u3) * v[i + 1] + (u3 - u2) * long * lean(v, i + 1)]));
  };
  // When the car first reaches a place, or null if it never does.
  const reach = where => {
    if (where <= place[0]) return 0;
    const i = place.findIndex(p => p >= where);
    return i < 0 ? null : when(i - 1) + (where - place[i - 1]) / (place[i] - place[i - 1]) * (when(i) - when(i - 1));
  };
  const lap = { speed: new Float64Array(n).fill(NaN), throttle: new Float64Array(n), brake: new Float64Array(n) }; // for the chart under the picture, which goes by place
  for (let i = Math.round(start); i < Math.round(start) + n; i++) {
    const t = reach(i);
    if (t === null) break;
    const { speed, pedal } = at(t);
    lap.speed[i % n] = speed; lap.throttle[i % n] = Math.max(pedal, 0); lap.brake[i % n] = Math.max(-pedal, 0);
  }
  // After a mistake nobody is in control, and the car slides to rest. `settled` is when, and slide(seconds) is where it is on the map.
  const { slide: out } = stage, steps = out ? out.x.length - 1 : 0, settled = stage.seconds + steps * every;
  const slide = seconds => {
    if (!steps || seconds <= stage.seconds) return null;
    const t = Math.min((seconds - stage.seconds) / every, steps), i = Math.min(Math.floor(t), steps - 1), mix = (k, size) => (out[k][i] + (t - i) * (out[k][i + 1] - out[k][i])) / size;
    return { x: mix('x', 100), y: mix('y', 100), yaw: mix('yaw', 1000), speed: mix('speed', 100) };
  };
  return { ...stage, place: undefined, settled, slide, whole: stage.end === 'lap', at, reach, lap };
}

// What the chart of its practice shows: for each driver, runs of saved drivers that managed a flying lap. A break means that one went off.
export const runs = (hours, laps) => laps.reduce((all, lap, i) => { if (lap === null) all.push([]); else all.at(-1).push([hours[i], lap]); return all; }, [[]]).filter(r => r.length);
