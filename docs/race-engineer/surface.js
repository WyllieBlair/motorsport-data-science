// What things are made of: the grain of tarmac and concrete, the sky they reflect, and the shade worked out in advance. Every pattern is the same on each visit.
import { BufferAttribute, DataTexture, DataUtils, EquirectangularReflectionMapping, HalfFloatType, LinearFilter } from '../assets/three/three.min.js';

const { PI, abs, sin, cos, max, min, hypot } = Math;
export const mix = (a, b, t) => a + (b - a) * t, ease = (a, b, v) => { const t = min(1, max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
const REPEAT = 1000, SIZES = 1008; // three.js names: repeat for ever, and blend between sizes
const hash = (x, y, s) => { let v = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(s, 1274126177); v = Math.imul(v ^ v >>> 13, 1274126177); return ((v ^ v >>> 16) >>> 0) / 2 ** 32; };
// Smooth noise that repeats after `cells` squares, on a picture n dots wide.
export function patches(n, cells) {
  const at = Float32Array.from({ length: cells * cells }, (_, i) => hash(i % cells, Math.floor(i / cells), cells));
  return (x, y) => { const u = x / n * cells, v = y / n * cells, i = Math.floor(u), j = Math.floor(v), a = ease(0, 1, u - i), b = ease(0, 1, v - j), p = i % cells, q = (i + 1) % cells, r = (j % cells) * cells, s = ((j + 1) % cells) * cells; return mix(mix(at[p + r], at[q + r], a), mix(at[p + s], at[q + s], a), b); };
}
export const speckle = hash;

function picture(data, n) {
  const map = new DataTexture(data, n, n); map.wrapS = map.wrapT = REPEAT;
  map.magFilter = LinearFilter; map.minFilter = SIZES; map.generateMipmaps = true; map.anisotropy = 4; map.needsUpdate = true;
  return map;
}

// A square picture and every smaller copy of it, each half the size of the last. Worked out here because some phones' graphics chips can't be trusted to shrink a colour picture.
export function halves(data, n) {
  const all = [{ data, width: n, height: n }];
  for (let from = data, w = n; w > 1; w /= 2) {
    const half = w / 2, to = new Uint8Array(half * half * 4);
    for (let y = 0, k = 0; y < half; y++) for (let x = 0, a = 8 * y * w; x < half; x++, a += 8) for (let c = 0; c < 4; c++, k++) to[k] = (from[a + c] + from[a + c + 4] + from[a + c + 4 * w] + from[a + c + 4 * w + 4] + 2) >> 2;
    all.push({ data: to, width: half, height: half }); from = to;
  }
  return all;
}
// The ground seen from above. Its colours stay as they are in the file, and the material that uses them turns them into light.
export function fromAbove(data, n) {
  const map = new DataTexture(data, n, n); map.mipmaps = halves(data, n); map.generateMipmaps = false;
  map.magFilter = LinearFilter; map.minFilter = SIZES; map.anisotropy = 4; map.needsUpdate = true;
  return map;
}

// Small stones held in tar. Red and green hold which way the surface leans (a normal map), blue how high it is, which also says how rough it is.
let made;
export const grit = () => made ??= stones();
function stones() {
  const n = 512, high = new Float32Array(n * n), data = new Uint8Array(n * n * 4), layers = [patches(n, 128), patches(n, 73), patches(n, 23), patches(n, 7)];
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) high[y * n + x] = 0.5 * layers[0](x, y) ** 1.5 + 0.28 * layers[1](x, y) + 0.14 * layers[2](x, y) + 0.08 * layers[3](x, y);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const k = 4 * (y * n + x), at = (a, b) => high[((y + b + n) % n) * n + (x + a + n) % n];
    data[k] = 127.5 + 620 * (at(-1, 0) - at(1, 0)) / 2; data[k + 1] = 127.5 + 620 * (at(0, -1) - at(0, 1)) / 2; data[k + 2] = 255 * at(0, 0); data[k + 3] = 255;
  }
  return picture(data, n);
}

// A bright, lightly clouded sky, for the car and a wet road to reflect. `HORIZON` and `ABOVE` also colour the sky in the picture.
export const HORIZON = [0.62, 0.69, 0.73], ABOVE = [0.2, 0.29, 0.38], SUN = [-14, 26, 12];
export function skyMap() {
  const w = 128, h = 64, data = new Uint16Array(w * h * 4), long = hypot(...SUN), sun = SUN.map((v) => v / long);
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
    const up = (j + 0.5) / h * PI - PI / 2, turn = (i + 0.5) / w * 2 * PI - PI, y = sin(up), x = cos(up) * cos(turn), z = cos(up) * sin(turn), k = 4 * (j * w + i);
    const near = max(0, x * sun[0] + y * sun[1] + z * sun[2]), glow = 5 * near ** 90 + 0.35 * near ** 6, rise = ease(0, 0.75, y);
    for (let c = 0; c < 3; c++) data[k + c] = DataUtils.toHalfFloat(y < 0 ? mix([0.17, 0.18, 0.15][c], 0.08, -y) : mix(HORIZON[c], ABOVE[c], rise) + glow * [1, 0.95, 0.86][c]);
    data[k + 3] = DataUtils.toHalfFloat(1);
  }
  const map = new DataTexture(data, w, h); map.type = HalfFloatType; map.mapping = EquirectangularReflectionMapping; map.minFilter = map.magFilter = LinearFilter; map.needsUpdate = true;
  return map;
}

// Lets a material use the shade stored in each vertex, and how rough each tint is. `whole` is 1 while the car is in one piece: a part that has moved away is no longer shaded by its neighbours.
export function shade(material, whole, tinted = false) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.whole = whole;
    shader.vertexShader = `attribute float shade;\nvarying float vShade;\n${tinted ? 'attribute float rough;\nvarying float vRough;\nvarying vec3 vSpot;\n' : ''}${shader.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>\nvShade = shade;${tinted ? '\nvRough = rough; vSpot = position;' : ''}`)}`;
    shader.fragmentShader = `varying float vShade;\nuniform float whole;\n${tinted ? 'varying float vRough;\nvarying vec3 vSpot;\n' : ''}${shader.fragmentShader
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>${tinted ? `
roughnessFactor *= vRough;
if (vRough > 0.35 && vRough < 0.43) { // carbon cloth: two threads over, two under, 3 mm wide, gone before it is too fine to draw
  vec2 cloth = vec2(vSpot.x + 0.4 * vSpot.y, vSpot.z + 0.6 * vSpot.y) * 330.0, thick = fwidth(cloth);
  float over = step(2.0, mod(floor(cloth.x) + floor(cloth.y), 4.0)) - 0.5, clear = 1.0 - smoothstep(0.2, 0.8, max(thick.x, thick.y));
  roughnessFactor += 0.16 * over * clear; diffuseColor.rgb *= 1.0 + 0.5 * over * clear;
}` : ''}`)
      .replace('#include <aomap_fragment>', 'float seen = mix(1.0, vShade, whole);\nreflectedLight.indirectDiffuse *= seen; reflectedLight.indirectSpecular *= seen * seen; reflectedLight.directDiffuse *= mix(1.0, seen, 0.35);')}`;
  };
  material.customProgramCacheKey = () => `shade${tinted}`;
  return material;
}
// Hands out the bytes of shade.bin to the meshes of a car, in the order they were worked out in. Returns how many were used.
export function spread(meshes, bytes, from) {
  for (const { geometry } of meshes) { const n = geometry.attributes.position.count; if (!geometry.attributes.shade) geometry.setAttribute('shade', new BufferAttribute(Float32Array.from(bytes.subarray(from, from + n), v => v / 255), 1)); from += n; }
  return from;
}
