// Draws the circuit, the two cars and the wind tunnel. The page tells it which laps to show and when; it knows nothing about set-ups.
import { BoxGeometry, Color, DirectionalLight, Fog, HemisphereLight, Matrix4, Mesh, MeshBasicMaterial, PCFShadowMap, PerspectiveCamera, Scene, Vector3, WebGLRenderer } from '../assets/three/three.min.js';
import { buildCar } from './car.js';
import { buildTunnel } from './tunnel.js';
import { breathe, buildWorld } from './world.js';

const SKY = '#17191a', BLUE = 0x3d4dff, INK = 0xeef0ec, UP = new Vector3(0, 1, 0), CLOSE = 3; // metres at which the two cars count as side by side
const lights = (scene, strong, soft) => {
  const sun = new DirectionalLight('#fff6e8', strong);
  scene.add(new HemisphereLight('#dfe6ea', '#4a4f50', soft), sun, sun.target);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.015;
  return sun;
};

export async function buildScene(canvas, circuit, track) {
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
    const i = Math.floor(wrap(mine));
    yours.steer(Math.atan(3.6 * track.bend[i]) * 1.6);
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
    camera.near = wide ? 20 : 0.3;
    camera.position.copy(eye); camera.lookAt(look); camera.updateProjectionMatrix();
  }

  function render() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    if (w !== size[0] || h !== size[1]) { size = [w, h]; renderer.setPixelRatio(Math.min(devicePixelRatio, w < 700 ? 1.75 : 2)); renderer.setSize(w, h, false); camera.aspect = w / h; }
    aim();
    renderer.render(view === 'wing' ? air : scene, camera);
  }

  // Dragging sideways turns the model. Up and down is left to the page, so a phone can still scroll past.
  let held = null;
  canvas.addEventListener('pointerdown', e => { if (view === 'whole') { held = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); } });
  canvas.addEventListener('pointermove', e => {
    if (!held) return;
    turn -= (e.clientX - held[0]) * 0.006;
    if (e.pointerType === 'mouse') lift = Math.min(1.45, Math.max(0.15, lift + (e.clientY - held[1]) * 0.005));
    held = [e.clientX, e.clientY]; render();
  });
  for (const over of ['pointerup', 'pointercancel']) canvas.addEventListener(over, () => { held = null; });

  return {
    world, render, setCars,
    setView(name) { view = name; canvas.classList.toggle('turns', name === 'whole'); gone = null; render(); },
    turnBy(way) { turn += way * 0.35; render(); },
    zoomBy(way) { far = Math.min(1.5, Math.max(0.35, far * (way > 0 ? 0.8 : 1.25))); render(); },
    setWings(setup) { yours.setWings(setup); },
    setReference(setup) { other.setWings(setup); },
    setAir(setup, answer) { tunnel.set(setup, answer); },
    stepAir(seconds) { tunnel.step(seconds); },
    paint(colours) { colours ? world.paint(colours) : world.clearPaint(); },
    info: () => renderer.info.render,
  };
}
