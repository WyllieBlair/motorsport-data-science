// Reads {car, start} as JSON from standard input and prints what the page's checks find, for tests/test_interactive.py.
import { readFileSync } from 'node:fs';
import { FAULTS, LEVELS, learn, trial } from '../../docs/sensor-check/engine.js';

const { car, start } = JSON.parse(readFileSync(0)), known = learn(car);
const sizes = { low: 5, drift: 0.5 };
console.log(JSON.stringify({ ratios: known.ratios, usual: known.usual, levels: LEVELS,
  found: Object.fromEntries(Object.keys(FAULTS).filter(f => f !== 'spikes').map(f => {
    const { found } = trial(car, known, f, start, sizes[f]);
    return [f, Object.fromEntries(Object.entries(found).map(([m, a]) => [m, a?.after ?? null]))];
  })) }));
