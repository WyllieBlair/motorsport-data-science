// Draws the circuit, the two cars and the wind tunnel. The page tells it which laps to show and when; it knows nothing about set-ups.
import { BoxGeometry, BufferGeometry, Color, DirectionalLight, Float32BufferAttribute, Fog, Group, HemisphereLight, Matrix4, Mesh, MeshBasicMaterial, PCFShadowMap, PerspectiveCamera, Scene, Vector3, WebGLRenderer } from '../assets/three/three.min.js';
import { buildCar } from './car.js';
import { buildGarage } from './garage.js';
import { buildTunnel } from './tunnel.js';
import { breathe, buildWorld } from './world.js';

const SKY = '#17191a', BLUE = 0x3d4dff, INK = 0xeef0ec, UP = new Vector3(0, 1, 0), CLOSE = 3; // metres at which the two cars count as side by side
const HALL = new Set(['garage', 'forces']), TURNS = new Set(['garage', 'forces', 'free', 'whole']), AXLE = 1.8, NEWTONS = 6000; // newtons for each metre of arrow
const lights = (scene, strong, soft) => {
  const sun = new DirectionalLight('#fff6e8', strong);
  scene.add(new HemisphereLight('#dfe6ea', '#4a4f50', soft), sun, sun.target);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.015;
  return sun;
};

// An arrow cut from a flat bar. It starts at the group's origin and points along +x.
function arrow() {
  const group = new Group(), look = new MeshBasicMaterial({ color: INK }), shaft = new Mesh(new BoxGeometry(1, 0.11, 0.11).translate(0.5, 0, 0), look), head = new BufferGeometry(), d = 0.055;
  const [a, b, c, e, f, g] = [[0, 0.17, d], [0, -0.17, d], [0.3, 0, d], [0, 0.17, -d], [0, -0.17, -d], [0.3, 0, -d]];
  head.setAttribute('position', new Float32BufferAttribute([a, b, c, e, g, f, a, e, f, a, f, b, a, c, g, a, g, e, b, f, g, b, g, c].flat(), 3));
  const tip = new Mesh(head, look); group.add(shaft, tip);
  return { group, set(long) { group.visible = long > 0.02; shaft.scale.x = Math.max(long - 0.3, 0.001); tip.position.x = Math.max(long - 0.3, 0); tip.scale.x = Math.min(1, long / 0.3); } };
}

export async function buildScene(canvas, circuit, track, { picked } = {}) {
  const renderer = new WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = PCFShadowMap;
  const world = await buildWorld(circuit), scene = new Scene(), air = new Scene(), camera = new PerspectiveCamera(50, 1, 0.3, 6000);
  const sky = new Color(SKY), fog = new Fog(SKY, 300, 1600), n = track.n;
  await breathe();
  const yours = buildCar();
  await breathe();
  const other = buildCar({ body: INK, ghost: true });
  await breathe();
  const tunnel = buildTunnel();
  scene.background = air.background = sky;
  const sun = lights(scene, 2.5, 1.7), lamp = lights(air, 2.4, 1.7), reach = sun.shadow.camera;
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
  let view = 'chase', size = [0, 0], turn = 0.75, lift = 0.62, far = 1, at = 0, gone = null, theirs = 0;

  // The garage is built the first time someone walks in.
  let hall = null, garage = null, spin = 0, high = 0.3, away = 9, ready = null;
  const arrows = { front: arrow(), rear: arrow(), drag: arrow() }, pressed = { front: 0, rear: 0, drag: 0 }, kept = { setup: null, spread: 0, flap: false, part: null };
  function enter() {
    if (garage) return;
    garage = buildGarage(); hall = new Scene(); hall.background = sky; hall.add(garage.group);
    const car = garage.group.children[0].children[0]; // turns with the car, whose origin is midway between the axles
    arrows.front.group.rotation.z = arrows.rear.group.rotation.z = -Math.PI / 2; arrows.drag.group.rotation.z = Math.PI;
    arrows.drag.group.position.set(-2.95, 1.0, 0);
    car.add(...Object.values(arrows).map(x => x.group));
    if (kept.setup) garage.set(kept.setup);
    garage.spread(kept.spread); garage.flap(kept.flap); garage.choose(kept.part);
  }
  function press() { // the tips stay just above the wheels, so a longer arrow reaches higher
    for (const k of ['front', 'rear', 'drag']) { const long = view === 'forces' ? pressed[k] / NEWTONS : 0; arrows[k].set(long); if (k !== 'drag') arrows[k].group.position.set(k === 'front' ? AXLE : -AXLE, 1.15 + long, 0); }
  }

  const wrap = place => ((place % n) + n) % n;
  function put(car, where) { // the car's own axes are forward, up and right
    right.crossVectors(where.forward, where.up);
    frame.makeBasis(where.forward, where.up, right);
    car.group.quaternion.setFromRotationMatrix(frame); car.group.position.copy(where.position);
  }

  // Places are counted from the track's first point and may run past the end of the lap.
  function setCars(mine, pale, flapOpen) {
    at = mine; theirs = pale;
    world.line(mine, a); world.line(pale, b); put(yours, a); put(other, b);
    other.group.visible = a.position.distanceTo(b.position) > CLOSE;
    const i = Math.floor(wrap(mine)), part = wrap(mine) - i;
    yours.steer(Math.atan(3.6 * (track.bend[i] + part * (track.bend[(i + 1) % n] - track.bend[i]))) * 1.6);
    if (gone !== null) { const moved = mine - gone; if (Math.abs(moved) < 30) yours.roll(moved * circuit.step); }
    gone = mine;
    yours.setFlap(flapOpen, true);
    posts[0].position.copy(a.position); posts[1].position.copy(b.position);
    sun.target.position.copy(a.position); sun.position.copy(a.position); sun.position.x -= 14; sun.position.y += 26; sun.position.z += 12;
  }

  const apart = most => Math.min(most, a.position.distanceTo(b.position)); // metres to the pale car, so a camera can keep both in the picture
  const both = most => look.copy(a.position).lerp(b.position, 0.5 * apart(most) / Math.max(a.position.distanceTo(b.position), 0.01)); // half way between the cars, or as near as that allows
  const tall = () => size[1] > size[0] * 1.05;
  function aim() {
    const wide = view === 'whole';
    camera.up.copy(UP);
    scene.fog = wide || view === 'above' ? null : fog;
    for (const p of posts) p.visible = wide;
    if (view === 'chase') {
      world.line(at - 1.6, behind); world.line(at + 2.2, ahead);
      eye.copy(behind.position).addScaledVector(behind.up, 2.2); look.copy(ahead.position).addScaledVector(ahead.up, 0.1);
      camera.fov = tall() ? 62 : 46;
      if (theirs < at - 1e-6 && apart(99) < 14) other.group.visible = false; // it would be inside the camera
    } else if (view === 'front') { // from ahead, looking back, for when the pale car is behind
      world.line(at + 2.2, ahead); world.line(at - 2, behind);
      eye.copy(ahead.position).addScaledVector(ahead.up, 2.6).addScaledVector(right.crossVectors(ahead.forward, ahead.up), 1.6); look.copy(behind.position).addScaledVector(behind.up, 0.5);
      camera.fov = tall() ? 62 : 46;
    } else if (view === 'onboard') { // where the camera pod sits, on top of the airbox
      eye.copy(a.position).addScaledVector(a.up, 1.22).addScaledVector(a.forward, -0.32); look.copy(eye).addScaledVector(a.forward, 20).addScaledVector(a.up, -2.6);
      camera.up.copy(a.up); camera.fov = tall() ? 74 : 58;
    } else if (view === 'free') {
      right.crossVectors(a.forward, UP).normalize();
      look.copy(a.position); look.y += 0.5;
      eye.copy(look).addScaledVector(a.forward, -away * Math.cos(high) * Math.cos(spin)).addScaledVector(right, away * Math.cos(high) * Math.sin(spin)); eye.y += away * Math.sin(high);
      eye.y = Math.max(eye.y, world.ground(eye.x, eye.z) + 0.5); camera.fov = tall() ? 52 : 42;
    } else if (view === 'trackside') {
      const i = wrap(at), s = world.spots.find(p => (i >= p.from && i < p.to) || (i + n >= p.from && i + n < p.to)) ?? world.spots[0];
      eye.fromArray(s.position); both(60); look.y += 0.5;
      camera.fov = Math.min(55, Math.max(7, 2 * Math.atan(Math.max(tall() ? 7 : 4.5, (apart(60) / 2 + 5) / camera.aspect) / eye.distanceTo(look)) * 180 / Math.PI));
    } else if (view === 'above') {
      both(90); eye.copy(look); eye.y += Math.max(62, 30 + apart(90) * 2.2); camera.up.copy(a.forward); camera.up.y = 0; camera.fov = 40;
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
    camera.near = wide ? 20 : view === 'onboard' ? 0.08 : 0.3;
    camera.position.copy(eye); camera.lookAt(look); camera.updateProjectionMatrix();
  }

  function render() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    if (w !== size[0] || h !== size[1]) { size = [w, h]; renderer.setPixelRatio(Math.min(devicePixelRatio, w < 700 ? 1.75 : 2)); renderer.setSize(w, h, false); camera.aspect = w / h; }
    aim();
    renderer.render(view === 'wing' ? air : HALL.has(view) ? hall : scene, camera);
  }

  const turnBy = (dx, dy) => { // pixels
    if (HALL.has(view)) garage.turnBy(dx, dy);
    else if (view === 'free') { spin -= dx * 0.008; high = Math.min(1.4, Math.max(0.02, high + dy * 0.006)); }
    else { turn -= dx * 0.006; lift = Math.min(1.45, Math.max(0.15, lift + dy * 0.005)); }
    render(); ready?.();
  };
  // Dragging sideways turns the model. Up and down is left to the page, so a phone can still scroll past. A tap picks a part of the car.
  let held = null, travel = 0;
  canvas.addEventListener('pointerdown', e => { if (TURNS.has(view) && !e.button) { held = [e.clientX, e.clientY]; travel = 0; canvas.setPointerCapture(e.pointerId); } });
  canvas.addEventListener('pointermove', e => {
    if (!held) return;
    const dx = e.clientX - held[0], dy = e.clientY - held[1];
    travel += Math.abs(dx) + Math.abs(dy); held = [e.clientX, e.clientY];
    turnBy(dx, e.pointerType === 'mouse' ? dy : 0);
  });
  canvas.addEventListener('pointerup', e => {
    if (held && travel < 6 && view === 'garage') { const box = canvas.getBoundingClientRect(); picked?.(garage.pick(2 * (e.clientX - box.left) / box.width - 1, 1 - 2 * (e.clientY - box.top) / box.height, camera)); }
    held = null;
  });
  canvas.addEventListener('pointercancel', () => { held = null; });

  return {
    world, render, setCars,
    setView(name) { view = name; if (HALL.has(name)) { enter(); press(); } canvas.classList.toggle('turns', TURNS.has(name)); gone = null; render(); },
    turnBy(way) { turnBy(way * 45, 0); },
    zoomBy(way) { if (HALL.has(view)) garage.zoomBy(way); else if (view === 'free') away = Math.min(60, Math.max(4, away * (way > 0 ? 0.8 : 1.25))); else far = Math.min(1.5, Math.max(0.35, far * (way > 0 ? 0.8 : 1.25))); render(); ready?.(); },
    setWings(setup) { kept.setup = { ...setup }; yours.setWings(setup); yours.setTyre(setup.tyre); garage?.set(setup); },
    setReference(setup) { other.setWings(setup); },
    setAir(setup, answer) { tunnel.set(setup, answer); },
    stepAir(seconds) { tunnel.step(seconds); },
    setPart(id) { kept.part = id; garage?.choose(id); render(); },
    setSpread(share) { kept.spread = share; garage?.spread(share); render(); },
    setFlap(open) { kept.flap = open; garage?.flap(open); render(); },
    setForces(next) { Object.assign(pressed, next); if (garage) press(); },
    // Where the words for each arrow go, in pixels from the top left of the picture, called again whenever the car is turned.
    labels(then) { ready = then; },
    label(k) { const g = arrows[k].group; g.updateWorldMatrix(true, false); eye.set(0, 0, 0); if (k === 'drag') eye.x = pressed.drag / NEWTONS; g.localToWorld(eye).project(camera); return [(eye.x + 1) / 2 * size[0], (1 - eye.y) / 2 * size[1]]; },
    paint(colours) { colours ? world.paint(colours) : world.clearPaint(); },
    info: () => renderer.info.render,
  };
}
