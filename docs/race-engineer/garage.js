// The garage: the car on a concrete floor, to turn round, pull apart and point at. The page draws `group` in a scene of its own and moves the camera to view().
import {
  BufferGeometry, Color, DataTexture, DataUtils, DirectionalLight, EquirectangularReflectionMapping, Float32BufferAttribute, Group, HalfFloatType,
  HemisphereLight, LinearFilter, Matrix4, Mesh, MeshStandardMaterial, PerspectiveCamera, Raycaster, Vector2, Vector3, WebGLRenderTarget,
} from '../assets/three/three.min.js';
import { buildPieces, shaded } from './car.js';
import { grit, spread as hand } from './surface.js';

const BLUE = 0x3d4dff, DARK = [0x17, 0x19, 0x1a].map((v) => ((v / 255 + 0.055) / 1.055) ** 2.4); // the page's own background, which the room fades into
const { PI, abs, sin, cos, tan, max, min, hypot } = Math;
const clamp = (v, a, b) => min(b, max(a, v)), mix = (a, b, t) => a + (b - a) * t, ease = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

// How far each piece moves when the car is fully apart, in metres: forward, up and out to its own side. The floor stays down and the rest rises off it.
const AWAY = {
  'front-wing': [1.15, 0.12, 0], nose: [0.55, 0.42, 0], chassis: [0, 0.42, 0], halo: [0.4, 0.95, 0], sidepods: [0, 0.42, 0.62], 'engine-cover': [-0.35, 1.1, 0], floor: [0, 0, 0],
  'rear-wing': [-1.0, 0.42, 0], flap: [-1.35, 0.85, 0], suspension: [0, 0.3, 0.24], brakes: [0, 0.15, 0.56], wheels: [0, 0, 1.0],
};
// A point on each piece for a label to hold on to.
const HOLD = {
  'front-wing': [2.62, 0.2, 0.55], nose: [2.5, 0.32, 0], chassis: [1.15, 0.63, 0], halo: [0.16, 0.876, 0.272], sidepods: [-0.3, 0.58, 0.62], 'engine-cover': [-1, 0.93, 0], floor: [0.7, 0.185, 0.55],
  'rear-wing': [-2.25, 0.72, 0.5], flap: [-2.42, 0.97, 0], suspension: [1.65, 0.51, 0.378], brakes: [1.8, 0.5, 0.78], wheels: [1.8, 0.7, 0.88],
};
// Which way the car is turned and how high the camera stands, to look from each side.
const FACES = { corner: [-2.42, 0.24], front: [-PI / 2, 0.16], side: [0, 0.14], rear: [PI / 2 + 0.45, 0.28], top: [0, 1.45] };
const MIDDLE = 0.25; // the car turns about the middle of its length, not of its wheelbase

// What the paint reflects: a grey hall with one long window in the roof and a low one behind the camera.
function reflections() {
  const w = 256, h = 128, data = new Uint16Array(w * h * 4), one = DataUtils.toHalfFloat(1);
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
    const up = (j + 0.5) / h * PI - PI / 2, turn = (i + 0.5) / w * 2 * PI - PI, y = sin(up), x = cos(up) * cos(turn), z = cos(up) * sin(turn);
    let v = y < 0 ? mix(0.16, 0.1, -y) : mix(0.16, 0.03, y ** 0.6);
    if (y > 0.05) { const a = x / y, b = z / y; v += 9 * (1 - ease(1.5, 1.9, abs(a))) * (1 - ease(0.16, 0.3, abs(b - 0.45))); }
    v += 0.9 * ease(0.35, 0.75, z) * ease(0.02, 0.12, y) * (1 - ease(0.42, 0.55, y));
    const k = 4 * (j * w + i); data[k] = data[k + 1] = DataUtils.toHalfFloat(v); data[k + 2] = DataUtils.toHalfFloat(v * 1.03); data[k + 3] = one;
  }
  const map = new DataTexture(data, w, h); map.type = HalfFloatType; map.mapping = EquirectangularReflectionMapping; map.minFilter = map.magFilter = LinearFilter; map.needsUpdate = true;
  return map;
}

// The grain of cast concrete: soft patches and small pits, the same every time and repeating every 3.6 m.
function grain() {
  const n = 512, data = new Uint8Array(n * n * 4), hash = (x, y, s) => { let v = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(s, 1274126177); v = Math.imul(v ^ v >>> 13, 1274126177); return ((v ^ v >>> 16) >>> 0) / 2 ** 32; };
  const patch = (x, y, cells) => { const u = x / n * cells, v = y / n * cells, i = Math.floor(u), j = Math.floor(v), a = ease(0, 1, u - i), b = ease(0, 1, v - j), at = (p, q) => hash((i + p) % cells, (j + q) % cells, cells); return mix(mix(at(0, 0), at(1, 0), a), mix(at(0, 1), at(1, 1), a), b); };
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const soft = 0.5 * patch(x, y, 5) + 0.3 * patch(x, y, 13) + 0.2 * patch(x, y, 41), fine = hash(x, y, 7), pit = ease(0.9, 0.97, patch(x, y, 171)) * ease(0.5, 0.7, patch(x, y, 11));
    const k = 4 * (y * n + x), v = 255 * (0.84 + 0.13 * soft + 0.03 * fine - 0.1 * pit);
    data[k] = v; data[k + 1] = v; data[k + 2] = v * 0.995; data[k + 3] = 255;
  }
  const map = new DataTexture(data, n, n); map.wrapS = map.wrapT = 1000; map.magFilter = LinearFilter; map.minFilter = 1008; map.generateMipmaps = true; map.anisotropy = 4; map.colorSpace = 'srgb'; map.needsUpdate = true; // repeat, and blend between sizes
  return map;
}

const WALL = -7.2, TONES = [1, 0.96, 1.03, 0.98, 1.01, 0.95, 1.02]; // neighbouring pours never match exactly
// One mesh for the whole room: slabs with open joints, the wall's with the six holes that casting leaves, all darkening away from the car.
function room(mirror) {
  const p = [], n = [], c = [], uv = [], index = [];
  const light = (x, y, z, tone) => {
    const far = z === WALL ? ease(15, 3, abs(x)) * mix(0.62, 1.15, ease(0, 6.5, y)) * ease(0, 0.5, y + 0.28) : ease(15, 3.5, hypot(x * 0.9, z - 0.5)) * mix(0.72, 1, ease(WALL, WALL + 2.5, z));
    return DARK.map((d, i) => mix(d * 0.8, [0.45, 0.458, 0.455][i] * tone, far * 0.96));
  };
  const quad = (at, normal, w, h, cells, tone, shade = 1) => { // at(s, t) gives the point
    const from = p.length / 3;
    for (let j = 0; j <= cells; j++) for (let i = 0; i <= cells; i++) { const q = at(i / cells, j / cells); p.push(...q); n.push(...normal); c.push(...light(...q, tone).map((v) => v * shade)); uv.push((normal[1] ? q[0] : q[0] + 1.3) / 3.6, (normal[1] ? q[2] : q[1]) / 3.6); }
    for (let j = 0; j < cells; j++) for (let i = 0; i < cells; i++) { const a = from + j * (cells + 1) + i; index.push(a, a + cells + 1, a + 1, a + 1, a + cells + 1, a + cells + 2); }
  };
  const gap = 0.006, S = 2.4, H = 1.2;
  for (let i = -8; i < 8; i++) for (let j = 0; j < 9; j++) { const x = i * S, z = WALL + j * S; quad((s, t) => [x + mix(gap, S - gap, s), 0, z + mix(gap, S - gap, t)], [0, 1, 0], S, S, 4, TONES[(i * 3 + j * 5 + 70) % 7]); }
  quad((s, t) => [mix(-19.2, 19.2, s), -0.012, mix(WALL, WALL + 9 * S, t)], [0, 1, 0], 1, 1, 12, 1, 0.3);
  for (let i = -8; i < 8; i++) for (let j = 0; j < 7; j++) {
    const x = i * S, y = j * H; quad((s, t) => [x + mix(gap, S - gap, s), y + mix(H - gap, gap, t), WALL], [0, 0, 1], S, H, 3, TONES[(i * 5 + j * 3 + 70) % 7]);
    if (abs(x + S / 2) < 12) for (const a of [0.3, 1.2, 2.1]) for (const b of [0.28, 0.92]) { // a hole is an eight-sided dark disc just off the wall
      const from = p.length / 3, r = 0.017, tint = light(x + a, y + b, WALL, 1).map((v) => v * 0.3);
      for (let k = 0; k < 8; k++) { p.push(x + a + r * cos(k * PI / 4), y + b + r * sin(k * PI / 4), WALL + 0.004); n.push(0, 0, 1); c.push(...tint); uv.push(0, 0); if (k > 1) index.push(from, from + k - 1, from + k); }
    }
  }
  quad((s, t) => [mix(-19.2, 19.2, s), mix(7 * H, 0, t), WALL - 0.012], [0, 0, 1], 1, 1, 2, 0.1, 0.2);
  const g = new BufferGeometry();
  for (const [name, list, size] of [['position', p, 3], ['normal', n, 3], ['color', c, 3], ['uv', uv, 2]]) g.setAttribute(name, new Float32BufferAttribute(list, size));
  g.setIndex(index);
  const look = new MeshStandardMaterial({ vertexColors: true, roughness: 0.95, metalness: 0, map: grain() });
  // The floor is ground and sealed, so it mirrors the car a little, more so at a low angle. The pits break the picture up.
  look.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, mirror, { grit: { value: grit() } });
    shader.vertexShader = `uniform mat4 mirrored;\nvarying vec4 vMirror;\nvarying vec3 vPlace;\n${shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvPlace = position; vMirror = mirrored * vec4(position, 1.0);')}`;
    shader.fragmentShader = `uniform sampler2D reflection; uniform sampler2D grit; uniform float mirrors;\nvarying vec4 vMirror;\nvarying vec3 vPlace;\n${shader.fragmentShader
      .replace('#include <normal_fragment_maps>', 'bool flat1 = vPlace.y > -0.005 && vPlace.y < 0.005;\nvec2 face = flat1 ? vPlace.xz : vPlace.xy;\nvec3 stone = 0.6 * texture2D(grit, face / 1.1).rgb + 0.4 * texture2D(grit, face.yx / 4.3).rgb - 0.5;\nnormal = normalize(normal + mat3(viewMatrix) * (flat1 ? vec3(stone.x, 0.0, stone.y) : vec3(stone.x, stone.y, 0.0)) * 0.5);')
      .replace('#include <opaque_fragment>', `if (flat1 && mirrors > 0.0) {
  vec2 at = vMirror.xy / vMirror.w * 0.5 + 0.5 + stone.xy * 0.02;
  vec3 back = vec3(0.0);
  for (int i = 0; i < 4; i++) back += 0.25 * texture2D(reflection, at + vec2(i < 2 ? -1.0 : 1.0, i % 2 == 0 ? -1.0 : 1.0) * 0.0028, 1.3).rgb;
  float flatness = 1.0 - clamp(dot(normalize(vViewPosition), normalize((viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz)), 0.0, 1.0);
  outgoingLight = mix(outgoingLight, back, mirrors * (0.07 + 0.55 * pow(flatness, 3.0)) * smoothstep(-0.35, 0.1, stone.z));
}
#include <opaque_fragment>`)}`;
  };
  const mesh = new Mesh(g, look); mesh.receiveShadow = true;
  return mesh;
}

export function buildGarage({ whole = { value: 0 }, shade = (m) => m, bytes } = {}) {
  const group = new Group(), turning = new Group(), envMap = reflections();
  const surface = (roughness, metalness, envMapIntensity, more) => new MeshStandardMaterial({ roughness, metalness, envMap, envMapIntensity, ...more });
  const usual = [shade(surface(0.2, 0, 1, { color: BLUE }), whole), ...[[0, 1], [0, 0.7], [0.85, 1.3]].map(([metal, bright]) => shade(surface(1, metal, bright, { vertexColors: true }), whole, true))];
  const clay = shade(surface(0.9, 0, 0.6, { color: 0x8b8f8f }), whole), lit = new Map(usual.map((m, i) => { const copy = shade(m.clone(), whole, i > 0); if (i) { copy.emissive = new Color(BLUE); copy.emissiveIntensity = 0.42; } return [m, copy]; }));
  // What the floor mirrors is the same room seen from under the floor, drawn first at half size.
  const mirror = { reflection: { value: null }, mirrored: { value: new Matrix4() }, mirrors: { value: 0 } }, under = new PerspectiveCamera(), flip = new Matrix4().makeScale(1, -1, 1), target = new WebGLRenderTarget(4, 4, { type: HalfFloatType, generateMipmaps: true, minFilter: 1008 });
  under.matrixAutoUpdate = false;
  function reflect(renderer, scene, camera, [w, h]) {
    camera.updateMatrixWorld(); target.setSize(max(2, w >> 1), max(2, h >> 1));
    under.matrix.multiplyMatrices(flip, camera.matrixWorld).multiply(flip); under.matrixWorld.copy(under.matrix); under.matrixWorldInverse.copy(under.matrix).invert();
    under.projectionMatrix.copy(camera.projectionMatrix); under.projectionMatrixInverse.copy(camera.projectionMatrixInverse);
    mirror.mirrored.value.multiplyMatrices(under.projectionMatrix, under.matrixWorldInverse);
    mirror.reflection.value = null; mirror.mirrors.value = 0; renderer.setRenderTarget(target); renderer.render(scene, under); renderer.setRenderTarget(null);
    mirror.reflection.value = target.texture; mirror.mirrors.value = 1;
  }
  const car = buildPieces(usual), pieces = car.pieces, ids = Object.keys(pieces);
  car.group.position.x = -MIDDLE; turning.add(car.group); group.add(turning, room(mirror));
  if (bytes) { hand(shaded(car.group), bytes.car, 0); turning.add(bytes.under); bytes.under.position.x = -MIDDLE; }

  const sun = new DirectionalLight('#fff8ef', 1.95), fill = new DirectionalLight('#dbe6f0', 0.3);
  sun.position.set(-3.2, 8.5, 4.2); fill.position.set(6, 3.5, 7); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0003; sun.shadow.normalBias = 0.012; sun.shadow.radius = 4;
  Object.assign(sun.shadow.camera, { left: -5.2, right: 5.2, top: 5.2, bottom: -5.2, near: 2, far: 17 }); sun.shadow.camera.updateProjectionMatrix();
  group.add(new HemisphereLight('#e3e9ec', '#4a4e50', 0.75), sun, sun.target, fill);

  let share = 0, chosen = null, yaw = -2.42, lift = 0.24, far = 1, moved = false;
  const ray = new Raycaster(), at = new Vector2(), v = new Vector3(), meshes = [];
  for (const id of ids) for (const mesh of pieces[id].meshes) { mesh.userData.id = id; meshes.push(mesh); }

  function place() {
    for (const id of ids) {
      const [x, y, z] = AWAY[id], s = chosen === 'brakes' && id === 'wheels' ? max(share, 0.5) : share; // the wheel has to come off before its brake can be seen
      for (const half of pieces[id].halves) half.position.set(x * s, y * s, z * s);
    }
    if (bytes) { whole.value = 1 - ease(0, 0.35, chosen === 'brakes' ? 1 : share); bytes.under.material.opacity = 1 - ease(0, 0.5, share); }
    turning.rotation.y = yaw; group.updateMatrixWorld(true);
  }
  function choose(id) {
    chosen = pieces[id] ? id : null;
    for (const mesh of meshes) mesh.material = !chosen ? mesh.userData.usual : mesh.userData.id !== chosen ? clay : chosen === 'wheels' ? mesh.userData.usual : lit.get(mesh.userData.usual); // the tyre keeps its true marking
    place();
  }
  // Where a label should point, on whichever side of the car is nearer the camera.
  function hold(id, camera, out) {
    const [x, y, z] = HOLD[id], halves = pieces[id].halves;
    if (halves.length === 1 && !z) return halves[0].localToWorld(out.set(x, y, 0));
    const side = camera && turning.worldToLocal(out.copy(camera.position)).z < 0 ? -1 : 1;
    return halves.length > 1 ? halves[side > 0 ? 0 : 1].localToWorld(out.set(x, y, z)) : halves[0].localToWorld(out.set(x, y, z * side));
  }

  // The camera looks straight at the wall and the car turns under fixed light. It stands just far enough back for the car, however apart it is, to fit.
  const corner = [0, 0, 0];
  function view(aspect) {
    if (!moved) { const start = aspect < 1.1 ? -2.1 : -2.42; if (yaw !== start) { yaw = start; place(); } } // a narrow picture starts nearer the front, which fills it better
    const fov = aspect < 1.1 ? 34 : 27, t = tan(fov * PI / 360), reach = 1 + 0.9 * share, c = cos(yaw), s = sin(yaw), up = sin(lift), flat = cos(lift), high = 0.45 + 0.3 * share;
    let away = 0;
    for (const x of [-2.74 - 1.3 * share, 2.74 + 1.15 * share]) for (const y of [0, 0.98 + 0.95 * share]) for (const z of [-reach, reach]) {
      const wide = (x * c + z * s), deep = -x * s + z * c, rise = y - high;
      away = max(away, deep * flat + rise * up + max(abs(wide) / (t * aspect), abs(rise * flat - deep * up) / t));
    }
    away *= 1.02 * far;
    corner[0] = 0; corner[1] = high; corner[2] = 0;
    if (chosen && far < 1) { const k = ease(1, 0.5, far); hold(chosen, null, v); corner[0] = v.x * k; corner[1] = mix(high, v.y, k); corner[2] = v.z * k; }
    return { position: [corner[0], max(0.12, corner[1] + away * up), corner[2] + away * flat], target: [...corner], fov };
  }

  // Choosing a side to look from, or a part, moves there over about half a second.
  let aim = null;
  const near = (angle) => angle - 2 * PI * Math.round(angle / (2 * PI));
  function drift(to, smooth) { if (!smooth) { aim = null; ({ yaw = yaw, lift = lift, far = far } = to); place(); } else aim = { to, from: { yaw, lift, far }, done: 0, last: performance.now() }; }
  function step() {
    if (!aim) return false;
    const now = performance.now(), { to, from } = aim; aim.done = min(1, aim.done + min(now - aim.last, 50) / 500); aim.last = now;
    const k = ease(0, 1, aim.done);
    yaw = mix(from.yaw, to.yaw ?? from.yaw, k); lift = mix(from.lift, to.lift ?? from.lift, k); far = mix(from.far, to.far ?? from.far, k); place();
    if (aim.done === 1) aim = null;
    return true;
  }

  const triangles = (list) => list.reduce((sum, m) => sum + m.geometry.index.count / 3, 0);
  choose(null);
  return {
    group, parts: ids, view, reflect, plain() { mirror.mirrors.value = 0; },
    choose(id, smooth) { choose(id); drift({ far: chosen ? 0.85 : 1 }, smooth); }, // a chosen part comes a little closer
    set(setup) { car.setWings(setup); if (setup.tyre) car.setTyre(setup.tyre); },
    flap(open) { car.setFlap(open); }, // true or false, or a share of the way for a smooth movement
    spread(to) { share = clamp(to, 0, 1); place(); },
    pick(x, y, camera) { // x and y from -1 to 1, y up, as three.js counts them
      camera.updateMatrixWorld(); ray.setFromCamera(at.set(x, y), camera);
      return ray.intersectObjects(meshes, false)[0]?.object.userData.id ?? null;
    },
    spot(id, camera) {
      camera.updateMatrixWorld(); hold(id, camera, v).project(camera);
      const covered = share < 0.25 && id === 'brakes' && chosen !== 'brakes';
      return { x: v.x, y: v.y, hidden: covered || abs(v.x) > 1 || abs(v.y) > 1 || v.z > 1 };
    },
    turnBy(dx, dy = 0) { if (dx || dy) { moved = true; aim = null; } yaw = (yaw + dx * 0.008) % (2 * PI); lift = clamp(lift + dy * 0.006, 0.03, 1.45); place(); }, // pixels dragged
    zoomTo(by) { aim = null; far = clamp(far * by, 0.3, 1.25); }, // less than 1 comes closer
    face(side, smooth) { const to = FACES[side]; if (!to) return; moved = true; drift({ yaw: yaw + near(to[0] - yaw), lift: to[1], far: 1 }, smooth); },
    step, // moves on by one frame, and says whether there is more to come
    info: { triangles: triangles(meshes) + triangles([group.children[1]]), meshes: meshes.length + 1 },
  };
}
