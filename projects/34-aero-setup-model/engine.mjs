// Runs the page's own sums on the unseen wings and cars, so a test can compare them with Python.
import { readFileSync } from "node:fs";
import { car, wing } from "../../docs/aero-setup/engine.js";

const read = (name) => JSON.parse(readFileSync(new URL(`../../docs/aero-setup/${name}.json`, import.meta.url)));
const wings = read("wing"), cars = read("car");
const half = readFileSync(new URL("../../docs/aero-setup/wing-sure.bin", import.meta.url));
wings.half = new Float64Array(half.buffer.slice(half.byteOffset, half.byteOffset + half.length));
console.log(JSON.stringify({
  wings: wings.tests.map((t) => { const p = wing(wings, ...t.in); return { ideal: p.ideal, theory_cl: p.cl, theory_cd: p.cd, cl: p.downforce, sd: p.sd, cd: p.drag, true_cl: t.cl, true_cd: t.cd }; }),
  cars: cars.tests.map((t) => ({ ...car(cars, t.in), true: [t.cd, t.clf, t.clr] })),
}));
