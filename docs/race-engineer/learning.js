// The driver that taught itself. learner.json holds attempts from six points in its practice, and this turns them into something the page can play. No page code here.

const clamp = (v, low, high) => Math.min(Math.max(v, low), high), SIZES = { place: 100, left: 100, turn: 1000, speed: 10, steer: 1000, pedal: 100 };

// One attempt. at(seconds) says where the car is and what it is doing, smoothly between the moments that were kept. `n` is how many places the track has.
export function attempt(stage, every, n, start) {
  const last = stage.place.length - 1, when = i => Math.min(i * every, stage.seconds), lists = Object.entries(SIZES).map(([k, size]) => [k, stage[k].map(v => v / size)]), { place } = Object.fromEntries(lists);
  const lean = (v, i) => { const a = Math.max(i - 1, 0), b = Math.min(i + 1, last); return (v[b] - v[a]) / (when(b) - when(a)); }; // how fast a value is changing
  const at = seconds => {
    const t = clamp(seconds, 0, stage.seconds), i = Math.min(Math.floor(t / every), last - 1), long = when(i + 1) - when(i), u = clamp((t - when(i)) / long, 0, 1), u2 = u * u, u3 = u2 * u;
    return Object.fromEntries(lists.map(([k, v]) => [k, k === 'pedal' ? v[i] + u * (v[i + 1] - v[i]) : (2 * u3 - 3 * u2 + 1) * v[i] + (u3 - 2 * u2 + u) * long * lean(v, i) + (3 * u2 - 2 * u3) * v[i + 1] + (u3 - u2) * long * lean(v, i + 1)]));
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
  return { ...stage, place: undefined, whole: stage.end === 'lap', at, reach, lap };
}

// What the chart of its practice shows: for each driver, runs of saved drivers that managed a flying lap. A break means that one went off.
export const runs = (hours, laps) => laps.reduce((all, lap, i) => { if (lap === null) all.push([]); else all.at(-1).push([hours[i], lap]); return all; }, [[]]).filter(r => r.length);
