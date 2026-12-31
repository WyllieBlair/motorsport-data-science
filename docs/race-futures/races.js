// Turns a race loaded from OpenF1 into the table that the race model reads: laps of cars, in grid order.
import { ON, PIT, OUT } from './engine.js';

const HALF_LAP = 0.5;

// `built` comes from buildRace in the pit wall engine, `before` from races.json.
export function toRace(built, before) {
  const cars = before.cars.map(([number, quali, driverForm, teamForm]) => {
    const car = built.cars.find(c => c.number === number);
    return { number, quali, driverForm, teamForm, car, name: car?.name ?? `Car ${number}`, full: car?.full, team: car?.team };
  });
  const laps = before.laps, start = cars.map(({ car }) => car?.end[1] - car?.time[1]).filter(Number.isFinite).sort((a, b) => a - b);
  // Lap 1 often has no time, only the moment it ended. The start is the same for everyone.
  const green = start.length ? start[start.length >> 1] : lightsOut(cars, before);
  const seconds = Array.from({ length: laps }, () => new Array(cars.length).fill(NaN)), event = seconds.map(row => row.map(() => -1));
  cars.forEach(({ car }, c) => {
    if (!car) { event[0][c] = OUT; return; }
    let last = green, t = 0;
    for (; t < laps; t++) {
      const end = car.end[t + 1], lap = Number.isFinite(end) ? end - last : car.time[t + 1];
      if (!(lap > before.pole * HALF_LAP)) break;
      seconds[t][c] = lap;
      event[t][c] = car.visits.includes(t + 1) ? PIT : ON;
      last += lap;
    }
    car.stoppedAt = t;
  });
  // A car that stops while others race on has retired, unless it was only lapped and the flag was out.
  const flag = Math.min(...cars.map(({ car }) => car?.end[laps]).filter(Number.isFinite));
  cars.forEach(({ car }, c) => {
    if (car && car.stoppedAt < laps && !(car.end[car.stoppedAt] >= flag - 1)) event[car.stoppedAt][c] = OUT;
  });
  return { year: before.year, name: before.name, laps, circuit: before.circuit, pole: before.pole, cars, seconds, event };
}

// Without a lap 1 time for anyone, the quickest first lap is taken as a typical one from the grid.
function lightsOut(cars, before) {
  return Math.min(...cars.map(({ car }) => car?.end[1]).filter(Number.isFinite)) - before.pole * 1.1;
}
