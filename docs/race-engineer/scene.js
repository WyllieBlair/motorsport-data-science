// Draws the circuit, the two cars and the wind tunnel. The page tells it which laps to show and when; it knows nothing about set-ups.
import { BoxGeometry, BufferGeometry, Color, DataTexture, DirectionalLight, Float32BufferAttribute, Fog, Group, HemisphereLight, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, PCFShadowMap, PerspectiveCamera, Scene, SphereGeometry, Vector3, WebGLRenderer } from '../assets/three/three.min.js';
import { FLOOR, buildCar, shaded } from './car.js';
import { buildGarage } from './garage.js';
import { buildTunnel } from './tunnel.js';
import { ABOVE, HORIZON, SUN, shade, skyMap, spread } from './surface.js';
import { breathe, buildWorld } from './world.js';

const SKY = '#17191a', BLUE = 0x3d4dff, INK = 0xeef0ec, UP = new Vector3(0, 1, 0), CLOSE = [2, 5], GLIDE = 800; // the pale car fades away between 5 and 2 metres from yours
const HALL = new Set(['garage', 'forces']), TURNS = new Set(['garage', 'forces', 'whole']), AXLE = 1.8, NEWTONS = 6000; // newtons for each metre of arrow
const SIDES = { corner: [0.75, 0.62], south: [0, 0.62], east: [Math.PI / 2, 0.62], north: [Math.PI, 0.62], west: [-Math.PI / 2, 0.62], top: [0, 1.45] }; // the whole circuit, seen from each side
const lights = (scene, strong, soft) => {
  const sun = new DirectionalLight('#fff6e8', strong);
  scene.add(new HemisphereLight('#dfe6ea', '#4a4f50', soft), sun, sun.target);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.radius = 3; sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.015;
  return sun;
};

// The sky as a dome round the camera. From far above it darkens to the page's own background, so the circuit lies there like a model on a table.
function buildSky() {
  const dark = { value: 0 }, grey = { value: 0 }, look = new MeshBasicMaterial({ side: 1, fog: false, depthWrite: false, toneMapped: false }), list = v => v.map(x => x.toFixed(3)).join();
  look.onBeforeCompile = shader => {
    shader.uniforms.dark = dark; shader.uniforms.grey = grey;
    shader.vertexShader = `varying vec3 vWay;\n${shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvWay = position;')}`;
    shader.fragmentShader = `varying vec3 vWay; uniform float dark; uniform float grey;\n${shader.fragmentShader.replace('#include <color_fragment>', `diffuseColor.rgb = mix(mix(vec3(${list(HORIZON)}), vec3(${list(ABOVE)}), smoothstep(0.0, 0.75, normalize(vWay).y) * (1.0 - 0.7 * grey)) * (1.0 - 0.3 * grey), vec3(0.0086, 0.0097, 0.0103), dark);`)}`;
  };
  const dome = new Mesh(new SphereGeometry(5000, 16, 24), look); dome.frustumCulled = false; dome.renderOrder = -1;
  return { dome, dark, grey };
}

// The shade under the car, worked out in advance, as a dark sheet just off the ground.
function underCar(bytes) {
  const { cells, long, wide } = FLOOR, dots = new Uint8Array(cells * cells * 4);
  const rim = k => { const t = Math.min(1, 4.5 * Math.min(k + 0.5, cells - k - 0.5) / cells); return t * t * (3 - 2 * t); }; // gone before the sheet ends, so its edge never shows
  bytes.forEach((v, i) => { dots[4 * i + 3] = 0.8 * (255 - v) * rim(i % cells) * rim(Math.floor(i / cells)); });
  const map = new DataTexture(dots, cells, cells); map.magFilter = map.minFilter = 1006; map.needsUpdate = true; // 1006: blended between dots
  const g = new BufferGeometry(), x = long / 2, z = wide / 2;
  g.setAttribute('position', new Float32BufferAttribute([-x, 0, -z, x, 0, -z, x, 0, z, -x, 0, z], 3)); g.setAttribute('uv', new Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2)); g.setIndex([0, 2, 1, 0, 3, 2]);
  const sheet = new Mesh(g, new MeshBasicMaterial({ map, color: 0xffffff, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
  sheet.position.y = 0.012; sheet.renderOrder = 1;
  return sheet;
}

// An arrow cut from a flat bar. It starts at the group's origin and points along +x.
function arrow() {
  const group = new Group(), look = new MeshBasicMaterial({ color: INK }), shaft = new Mesh(new BoxGeometry(1, 0.11, 0.11).translate(0.5, 0, 0), look), head = new BufferGeometry(), d = 0.055;
  const [a, b, c, e, f, g] = [[0, 0.17, d], [0, -0.17, d], [0.3, 0, d], [0, 0.17, -d], [0, -0.17, -d], [0.3, 0, -d]];
  head.setAttribute('position', new Float32BufferAttribute([a, b, c, e, g, f, a, e, f, a, f, b, a, c, g, a, g, e, b, f, g, b, g, c].flat(), 3));
  const tip = new Mesh(head, look); group.add(shaft, tip);
  return { group, set(long) { group.visible = long > 0.02; shaft.scale.x = Math.max(long - 0.3, 0.001); tip.position.x = Math.max(long - 0.3, 0); tip.scale.x = Math.min(1, long / 0.3); } };
}

export async function buildScene(canvas, circuit, track, { picked, turned } = {}) {
  const renderer = new WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = PCFShadowMap;
  const sky = skyMap(), bytes = await fetch(new URL('shade.bin', document.baseURI)).then(a => a.ok ? a.arrayBuffer() : null).then(b => b && new Uint8Array(b)).catch(() => null);
  const world = await buildWorld(circuit, { sky }), scene = new Scene(), air = new Scene(), camera = new PerspectiveCamera(50, 1, 0.3, 6000);
  const dull = new Color(SKY), horizon = new Color().setRGB(...HORIZON), fog = new Fog(SKY, 300, 1600), n = track.n, { dome, dark, grey } = buildSky();
  await breathe();
  const whole = { value: bytes ? 1 : 0 }, one = { value: whole.value };
  const yours = buildCar({ materials: [shade(new MeshStandardMaterial({ color: BLUE, roughness: 0.24, metalness: 0, envMap: sky, envMapIntensity: 0.9 }), one), shade(new MeshStandardMaterial({ vertexColors: true, roughness: 1, metalness: 0, envMap: sky, envMapIntensity: 0.9 }), one, true)] });
  let used = bytes ? spread(shaded(yours.group), bytes, 0) : 0;
  if (bytes) yours.group.add(underCar(bytes.subarray(-FLOOR.cells * FLOOR.cells)));
  await breathe();
  const other = buildCar({ body: INK, ghost: true });
  await breathe();
  const tunnel = buildTunnel();
  air.background = dull; scene.fog = fog; scene.add(dome);
  const sun = lights(scene, 2.9, 1.25), lamp = lights(air, 2.4, 1.7), reach = sun.shadow.camera;
  Object.assign(reach, { left: -7, right: 7, top: 7, bottom: -7, near: 1, far: 60 }); reach.updateProjectionMatrix();
  lamp.position.set(-2, 5, 3);
  Object.assign(lamp.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 0.5, far: 14 }); lamp.shadow.camera.updateProjectionMatrix();
  air.add(tunnel.group);
  // From far off a car is a speck, so a post stands over each one.
  const post = (colour, tall) => { const m = new Mesh(new BoxGeometry(9, tall, 9).translate(0, tall / 2, 0), new MeshBasicMaterial({ color: colour })); m.visible = false; return m; };
  const posts = [post(BLUE, 95), post(INK, 60)];
  scene.add(world.group, yours.group, other.group, ...posts);

  const spot = () => ({ position: new Vector3(), forward: new Vector3(), up: new Vector3() }), a = spot(), b = spot(), behind = spot(), ahead = spot();
  const right = new Vector3(), frame = new Matrix4(), eye = new Vector3(), look = new Vector3();
  let view = 'chase', size = [0, 0], turn = 0.75, lift = 0.62, far = 1, at = 0, gone = null, theirs = 0, loose = null, alone = false;

  // The garage is built the first time someone walks in.
  let hall = null, garage = null, ready = null, rain = 0;
  const arrows = { front: arrow(), rear: arrow(), drag: arrow() }, pressed = { front: 0, rear: 0, drag: 0 }, kept = { setup: null, flap: false, part: null };
  function enter() {
    if (garage) return;
    garage = buildGarage({ whole, shade, bytes: bytes && { car: bytes.subarray(used), under: underCar(bytes.subarray(-FLOOR.cells * FLOOR.cells)) } }); hall = new Scene(); hall.background = dull; hall.add(garage.group);
    const car = garage.group.children[0].children[0]; // turns with the car, whose origin is midway between the axles
    arrows.front.group.rotation.z = arrows.rear.group.rotation.z = -Math.PI / 2; arrows.drag.group.rotation.z = Math.PI;
    arrows.drag.group.position.set(-2.95, 1.0, 0);
    car.add(...Object.values(arrows).map(x => x.group));
    if (kept.setup) garage.set(kept.setup);
    garage.flap(kept.flap); garage.choose(kept.part);
  }
  function press() { // the tips stay just above the wheels, so a longer arrow reaches higher
    for (const k of ['front', 'rear', 'drag']) { const long = view === 'forces' ? pressed[k] / NEWTONS : 0; arrows[k].set(long); if (k !== 'drag') arrows[k].group.position.set(k === 'front' ? AXLE : -AXLE, 1.15 + long, 0); }
  }

  const soft = (v, low, high) => { const t = Math.min(1, Math.max(0, (v - low) / (high - low))); return t * t * (3 - 2 * t); };
  const wrap = place => ((place % n) + n) % n;
  function put(car, where) { // the car's own axes are forward, up and right
    right.crossVectors(where.forward, where.up);
    frame.makeBasis(where.forward, where.up, right);
    car.group.quaternion.setFromRotationMatrix(frame); car.group.position.copy(where.position);
  }

  // Places are counted from the track's first point and may run past the end of the lap. `speed` is in metres a second, and 0 while nothing moves.
  // A car that isn't on the racing line comes with `free`: metres left of the middle, and where that is on the map, which way it points, how far its front wheels are turned, and how fast each axle's wheels go round as a share of the car's speed.
  // Once it slides with nobody in control, `free.slide` says where it is on the map instead. Without a pale car, `pale` is null.
  function setCars(mine, pale, flapOpen, speed = 0, free = null) {
    const [spinA, spinB] = free?.wheels ?? [1, 1];
    yours.blur((speed * spinA - 12) / 30, (speed * spinB - 12) / 30);
    at = mine; theirs = pale ?? mine; loose = free; alone = pale === null;
    if (free?.slide) world.stand(free.slide.x, free.slide.y, free.slide.yaw, a); else if (free) { world.road(mine, free.left, a); a.position.x = free.x; a.position.z = -free.y; a.forward.set(Math.cos(free.yaw), 0, -Math.sin(free.yaw)); a.forward.addScaledVector(a.up, -a.forward.dot(a.up)).normalize(); } else world.line(mine, a);
    if (alone) b.position.copy(a.position); else { world.line(pale, b); put(other, b); }
    put(yours, a);
    other.fade(soft(a.position.distanceTo(b.position), ...CLOSE));
    const i = Math.floor(wrap(mine)), part = wrap(mine) - i;
    yours.steer(free ? free.steer : Math.atan(3.6 * (track.bend[i] + part * (track.bend[(i + 1) % n] - track.bend[i]))) * 1.6);
    if (gone !== null) { const moved = mine - gone; if (Math.abs(moved) < 30) yours.roll(moved * circuit.step * spinA, moved * circuit.step * spinB); }
    gone = mine;
    yours.setFlap(flapOpen, true);
    posts[0].position.copy(a.position); posts[1].position.copy(b.position);
    sun.target.position.copy(a.position); sun.position.copy(a.position); sun.position.x += SUN[0]; sun.position.y += SUN[1]; sun.position.z += SUN[2];
  }

  const apart = most => Math.min(most, a.position.distanceTo(b.position)); // metres to the pale car, so a camera can keep both in the picture
  const both = most => look.copy(a.position).lerp(b.position, 0.5 * apart(most) / Math.max(a.position.distanceTo(b.position), 0.01)); // half way between the cars, or as near as that allows
  const tall = () => size[1] > size[0] * 1.05;
  function aim() {
    const wide = view === 'whole';
    camera.up.copy(UP);
    if (view === 'chase') {
      if (loose) { world.road(at - 1.6, loose.left, behind); world.road(at + 2.2, loose.left, ahead); } else { world.line(at - 1.6, behind); world.line(at + 2.2, ahead); }
      ahead.position.sub(behind.position).normalize(); // the way the road goes. The camera keeps the same distance from the car, or the car would seem to surge in every corner
      eye.copy(a.position).addScaledVector(ahead.position, -8).addScaledVector(a.up, 2.2); look.copy(a.position).addScaledVector(ahead.position, 11).addScaledVector(a.up, 0.1);
      camera.fov = tall() ? 62 : 46;
      if (!alone) other.fade(soft(a.position.distanceTo(b.position), ...CLOSE) * (theirs < at ? soft(eye.distanceTo(b.position), 4, 8) : 1)); // it can't be drawn from inside
    } else if (view === 'onboard') { // where the camera pod sits, on top of the airbox
      eye.copy(a.position).addScaledVector(a.up, 1.22).addScaledVector(a.forward, -0.32); look.copy(eye).addScaledVector(a.forward, 20).addScaledVector(a.up, -2.6);
      camera.up.copy(a.up); camera.fov = tall() ? 74 : 58;
    } else if (view === 'trackside') {
      const i = wrap(at), s = world.spots.find(p => (i >= p.from && i < p.to) || (i + n >= p.from && i + n < p.to)) ?? world.spots[0];
      eye.fromArray(s.position); both(60); look.y += 0.5;
      camera.fov = Math.min(55, Math.max(7, 2 * Math.atan(Math.max(tall() ? 7 : 4.5, (apart(60) / 2 + 5) / camera.aspect) / eye.distanceTo(look)) * 180 / Math.PI));
    } else if (wide) {
      const [x, y, z] = world.size.middle, away = (tall() ? 2900 : 1750) * far;
      look.set(x, y, z); eye.set(x + away * Math.cos(lift) * Math.sin(turn), y + away * Math.sin(lift), z + away * Math.cos(lift) * Math.cos(turn)); camera.fov = 38;
    }
    if (view === 'wing') {
      const c = tunnel.camera(size[0] / size[1]);
      eye.fromArray(c.position); look.fromArray(c.target); camera.fov = c.fov;
    }
    if (HALL.has(view)) {
      const c = garage.view(size[0] / size[1]), back = view === 'forces' ? 1.3 : 1;
      look.fromArray(c.target); eye.fromArray(c.position).sub(look).multiplyScalar(back).add(look); if (back > 1) { eye.y += 0.4; look.y += 0.4; }
      camera.fov = c.fov; camera.up.copy(UP);
    }
    if (glide) ease();
    const out = HALL.has(view) || view === 'wing' ? 0 : eye.distanceTo(a.position); // from high up the land has to stay clear of the haze, and the posts stand in for the cars
    fog.near = 300 + 4 * out; fog.far = 1600 + 8 * out;
    grey.value = rain; dark.value = Math.min(1, Math.max(0, (out - 250) / 700)); fog.color.copy(horizon).multiplyScalar(1 - 0.3 * rain).lerp(dull, dark.value); dome.position.copy(eye);
    posts[0].visible = out > 600; posts[1].visible = out > 600 && !alone;
    camera.near = glide ? Math.min(20, Math.max(0.08, eye.distanceTo(look) * 0.02)) : wide ? 20 : view === 'onboard' ? 0.08 : 0.3;
    if (view !== 'wing') kept.pose = pose();
    camera.position.copy(eye); camera.lookAt(look); camera.updateProjectionMatrix();
  }

  // Moving from one camera to another. Both are measured from the car, so the car holds its place in the picture while the camera swings round it, even into another room.
  const place = () => view === 'wing' ? 'air' : HALL.has(view) ? 'hall' : 'track', home = new Matrix4(), back = new Matrix4(), from = new Vector3(), to = new Vector3();
  let glide = null;
  const axes = () => { if (HALL.has(view)) { const car = garage.group.children[0].children[0]; car.updateWorldMatrix(true, false); return home.copy(car.matrixWorld); } yours.group.updateMatrixWorld(); return home.copy(yours.group.matrixWorld); };
  function pose() { // the point looked at is taken where the gaze passes nearest the car, so that swinging round it keeps the car in the middle
    back.copy(axes()).invert(); const from = eye.clone().applyMatrix4(back), gaze = look.clone().applyMatrix4(back).sub(from).normalize(), long = Math.max(2, -from.dot(gaze));
    return { eye: from, look: gaze.multiplyScalar(long).add(from), up: camera.up.clone().transformDirection(back), fov: camera.fov }; }
  function ease() {
    const now = performance.now(); glide.done += Math.min(now - glide.last, 50) / GLIDE; glide.last = now;
    if (glide.done >= 1) { glide = null; return; }
    const t = glide.done, k = t * t * (3 - 2 * t), a = glide.from, b = pose(), mix = (p, q, s = k) => p + (q - p) * s, far0 = a.eye.length(), far1 = b.eye.length(), far = Math.exp(mix(Math.log(far0), Math.log(far1)));
    const round = v => Math.atan2(v.z, v.x), rise = v => Math.asin(Math.min(1, Math.max(-1, v.y / v.length()))); let swing = round(b.eye) - round(a.eye); swing -= 2 * Math.PI * Math.round(swing / (2 * Math.PI));
    const turned = round(a.eye) + swing * k, tilt = mix(rise(a.eye), rise(b.eye)), near = Math.abs(far1 - far0) > 50 ? (far - far0) / (far1 - far0) : k; // a long way out, the point looked at moves off only as fast as the camera does
    from.set(far * Math.cos(tilt) * Math.cos(turned), far * Math.sin(tilt), far * Math.cos(tilt) * Math.sin(turned)); to.copy(a.look).lerp(b.look, near);
    camera.up.copy(a.up).lerp(b.up, k).normalize().transformDirection(home); eye.copy(from).applyMatrix4(home); look.copy(to).applyMatrix4(home);
    if (place() === 'track') eye.y = Math.max(eye.y, world.ground(eye.x, eye.z) + 0.3);
    camera.fov = Math.exp(mix(Math.log(a.fov), Math.log(b.fov)));
  }

  function render() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    if (w !== size[0] || h !== size[1]) { size = [w, h]; renderer.setPixelRatio(Math.min(devicePixelRatio, w < 700 ? 1.75 : 2, sharp)); renderer.setSize(w, h, false); camera.aspect = w / h; }
    aim();
    if (HALL.has(view)) { if (mirrors) { garage.reflect(renderer, hall, camera, [canvas.width, canvas.height]); renderer.shadowMap.autoUpdate = false; } else garage.plain(); }
    renderer.render(view === 'wing' ? air : HALL.has(view) ? hall : scene, camera);
    renderer.shadowMap.autoUpdate = true;
  }

  // Called when pictures come too slowly. Each step gives up what is missed least. Returns whether there was anything left to give up.
  let sharp = 2, mirrors = true, step = 0;
  const soften = (light, dots) => { light.shadow.mapSize.set(dots, dots); light.shadow.map?.dispose(); light.shadow.map = null; };
  function slower() {
    step++;
    if (step === 1) { sharp = 1.25; mirrors = false; }
    else if (step === 2) { sharp = 1; soften(sun, 1024); }
    else if (step === 3) sharp = 0.75;
    else return false;
    size = [0, 0];
    return true;
  }

  const turnBy = (dx, dy) => { // pixels
    if (HALL.has(view)) garage.turnBy(dx, dy);
    else { turn -= dx * 0.006; lift = Math.min(1.45, Math.max(0.15, lift + dy * 0.005)); }
    render(); ready?.();
  };
  const closer = by => { if (HALL.has(view)) garage.zoomTo(by); else far = Math.min(1.5, Math.max(0.35, far * by)); render(); ready?.(); };
  // Dragging sideways turns the model and two fingers bring it closer. Up and down is left to the page, so a phone can still scroll past. A tap picks a part of the car.
  const fingers = new Map(), span = () => { const [p, q] = [...fingers.values()]; return Math.hypot(p[0] - q[0], p[1] - q[1]); };
  let travel = 0;
  canvas.addEventListener('pointerdown', e => { if (TURNS.has(view) && !e.button && fingers.size < 2) { if (!fingers.size) travel = 0; fingers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId); } });
  canvas.addEventListener('pointermove', e => {
    const held = fingers.get(e.pointerId);
    if (!held) return;
    const dx = e.clientX - held[0], dy = e.clientY - held[1], was = fingers.size > 1 ? span() : 0;
    travel += Math.abs(dx) + Math.abs(dy); fingers.set(e.pointerId, [e.clientX, e.clientY]);
    if (was) { closer(was / Math.max(span(), 1)); return; }
    if (travel < 6) return;
    turnBy(dx, e.pointerType === 'mouse' ? dy : 0); turned?.();
  });
  canvas.addEventListener('pointerup', e => {
    if (fingers.size === 1 && fingers.has(e.pointerId) && travel < 6 && view === 'garage') { const box = canvas.getBoundingClientRect(); picked?.(garage.pick(2 * (e.clientX - box.left) / box.width - 1, 1 - 2 * (e.clientY - box.top) / box.height, camera)); }
    fingers.delete(e.pointerId);
  });
  canvas.addEventListener('pointercancel', e => { fingers.delete(e.pointerId); travel = 99; });
  canvas.addEventListener('wheel', e => { if (e.ctrlKey && TURNS.has(view)) { e.preventDefault(); closer(Math.exp(e.deltaY * 0.01)); } }, { passive: false }); // two fingers on a trackpad

  return {
    world, render, setCars, slower,
    setWet(on) { world.setWet(on); rain = on ? 1 : 0; sun.intensity = on ? 1.3 : 2.9; },
    // With `smooth` the camera swings to its new place. If that is in another room, the last picture is copied onto `before` for the page to fade.
    setView(name, smooth = false, before = null) {
      const was = place(), old = kept.pose;
      if (smooth && before && old) render();
      view = name;
      if (HALL.has(name)) { enter(); press(); }
      const moved = was !== place();
      if (smooth && moved && before && old) { before.width = canvas.width; before.height = canvas.height; before.getContext('2d').drawImage(canvas, 0, 0); }
      glide = smooth && old && was !== 'air' && place() !== 'air' ? { from: old, done: 0, last: performance.now() } : null;
      canvas.classList.toggle('turns', TURNS.has(name)); gone = null; render();
      return moved;
    },
    // Copies the picture as it is now, for the page to fade over a cut.
    keep(before) { render(); before.width = canvas.width; before.height = canvas.height; before.getContext('2d').drawImage(canvas, 0, 0); },
    moving: () => !!glide || (HALL.has(view) && garage.step()),
    face(side, smooth) { if (HALL.has(view)) garage.face(side, smooth); else if (side in SIDES) [turn, lift] = SIDES[side]; render(); ready?.(); },
    setWings(setup) { kept.setup = { ...setup }; yours.setWings(setup); yours.setTyre(setup.tyre); garage?.set(setup); },
    setReference(setup) { other.setWings(setup); },
    setAir(setup, answer) { tunnel.set(setup, answer); },
    stepAir(seconds) { tunnel.step(seconds); },
    setPart(id, smooth) { kept.part = id; garage?.choose(id, smooth); render(); },
    setFlap(open) { kept.flap = open; garage?.flap(open); render(); },
    setForces(next) { Object.assign(pressed, next); if (garage) press(); },
    // Where the words for each arrow go, in pixels from the top left of the picture, called again whenever the car is turned.
    labels(then) { ready = then; },
    label(k) { const g = arrows[k].group; g.updateWorldMatrix(true, false); eye.set(0, 0, 0); if (k === 'drag') eye.x = pressed.drag / NEWTONS; g.localToWorld(eye).project(camera); return [(eye.x + 1) / 2 * size[0], (1 - eye.y) / 2 * size[1]]; },
    paint(colours) { colours ? world.paint(colours) : world.clearPaint(); },
    info: () => renderer.info.render,
  };
}
