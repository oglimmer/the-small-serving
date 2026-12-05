import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const stage = document.getElementById('stage');
const cvs = document.getElementById('c');
const ctx = cvs.getContext('2d');
const W = cvs.width, H = cvs.height;

// Tune to the art: where the robot's wheel touches the floor, and its drawn height (pixels).
const FLOOR_Y = H * 0.88;
const BOT_H = H * 0.42;
const ACCEL = 2600, MAX_SPEED = 520, FRICTION = 7;
const FACE_YAW = 0.85;   // radians: 3/4 view toward the driving direction
const TURN_RATE = 9;    // how fast the robot spins to its new direction
const WALL_Y = H * 0.75;  // where wall meets floor in the tile; stations stand here

// Station art (assets/stations/<id>.png). s = pixels per art pixel; one value per ChatGPT sheet
// so units from the same sheet keep their relative size (counter tops end up ~300 px high).
const SHEET1 = 300 / 385, SHEET2 = 300 / 433, SHEET3 = 300 / 390; // 300 / counter height measured in each sheet
const STATIONS = {
  pantry: { name: 'Pantry', s: SHEET1 },
  fridge: { name: 'Fridge', s: SHEET1 },
  sink:   { name: 'Sink', s: SHEET1 },
  prep:   { name: 'Prep counter', s: SHEET1 },
  trash:  { name: 'Trash', s: SHEET2 },
  fryer:  { name: 'Fryer', s: SHEET2 },
  stove:  { name: 'Stove', s: SHEET2 },
  oven:   { name: 'Oven', s: SHEET2 },
  grill:  { name: 'Grill', s: SHEET3 },
  sauces: { name: 'Sauces', s: SHEET3 },
  drinks: { name: 'Drinks', s: SHEET3 },
  pass:   { name: 'Serving belt', s: SHEET3 },
};
// Left to right. Bigger levels repeat the cooking line.
const LEVEL = ['pantry', 'fridge', 'sink', 'prep', 'trash', 'fryer', 'stove', 'oven', 'grill',
               'stove', 'grill', 'fryer', 'sauces', 'drinks', 'pass'];
const MARGIN = 120;

const keys = new Set();
addEventListener('keydown', e => keys.add(e.key.toLowerCase()));
addEventListener('keyup', e => keys.delete(e.key.toLowerCase()));
addEventListener('blur', () => keys.clear());
let touchDir = 0;
const setTouch = e => {
  const t = e.touches[0];
  if (!t) return touchDir = 0;
  const r = stage.getBoundingClientRect();
  touchDir = t.clientX < r.left + r.width / 2 ? -1 : 1;
};
['touchstart', 'touchmove', 'touchend', 'touchcancel'].forEach(n => stage.addEventListener(n, e => { e.preventDefault(); setTouch(e); }));

const bot = { x: W / 2, v: 0, face: 1, t: 0, yaw: FACE_YAW };
let camX = 0;
const dust = [];

function step(b, dir, dt, halfW, worldW) {
  if (dir) { b.v += dir * ACCEL * dt; b.face = dir; }
  else b.v -= b.v * Math.min(1, FRICTION * dt);
  b.v = Math.max(-MAX_SPEED, Math.min(MAX_SPEED, b.v));
  b.x += b.v * dt;
  if (b.x < halfW) { b.x = halfW; b.v = 0; }
  if (b.x > worldW - halfW) { b.x = worldW - halfW; b.v = 0; }
  b.yaw += (b.face * FACE_YAW - b.yaw) * Math.min(1, TURN_RATE * dt); // swings through 0 = facing the camera
  b.t += dt;
}

// self-check: the robot never leaves the room, and turning ends facing the new way
{ const b = { x: 10, v: -999, face: 1, t: 0, yaw: FACE_YAW }; step(b, -1, 0.01, 50, 1000);
  console.assert(b.x === 50 && b.v === 0, 'clamp left');
  for (let i = 0; i < 100; i++) step(b, -1, 0.016, 50, 1000);
  console.assert(Math.abs(b.yaw + FACE_YAW) < 1e-3, 'turned left');
  b.x = 990; b.v = 999; step(b, 1, 0.01, 50, 1000); console.assert(b.x === 950, 'clamp right'); }

// Places stations side by side; returns them with world x and size, plus the world width.
function layout(imgs) {
  let x = MARGIN;
  const placed = LEVEL.map(id => {
    const img = imgs[id], h = img.height * STATIONS[id].s, w = img.width * STATIONS[id].s;
    const s = { id, name: STATIONS[id].name, img, x, w, h };
    x += w;
    return s;
  });
  return { placed, worldW: x + MARGIN };
}
{ const fake = Object.fromEntries(Object.keys(STATIONS).map(k => [k, { width: 100, height: 100 }]));
  const { placed, worldW } = layout(fake);
  console.assert(placed.length === LEVEL.length && worldW === MARGIN * 2 + placed.reduce((a, s) => a + s.w, 0), 'layout'); }


// --- 3D layer: orthographic camera in game pixels, origin at the canvas centre ---
const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById('gl'), alpha: true, antialias: true });
renderer.setPixelRatio(Math.min(2, devicePixelRatio));
renderer.setSize(W, H, false);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment()).texture;
scene.environmentIntensity = 0.35;
const camera = new THREE.OrthographicCamera(-W / 2, W / 2, H / 2, -H / 2, -5000, 5000);
camera.position.z = 2000;

// lights matched to the painting: warm window on the right, stove lamps on the left
scene.add(new THREE.HemisphereLight(0xffd6a8, 0x6a3010, 0.7));
const sun = new THREE.DirectionalLight(0xffa860, 2.4); sun.position.set(900, 500, 700); scene.add(sun);
const lamp = new THREE.DirectionalLight(0xffd09a, 0.8); lamp.position.set(-900, 400, 500); scene.add(lamp);
const rim = new THREE.DirectionalLight(0xff9a5a, 1.5); rim.position.set(0, 300, -900); scene.add(rim);

const holder = new THREE.Group(); // position, lean, slight downward look
scene.add(holder);

const load = src => new Promise((ok, fail) => { const i = new Image(); i.onload = () => ok(i); i.onerror = fail; i.src = src; });

const ids = Object.keys(STATIONS);
Promise.all([load('assets/wall_tile.png'), new GLTFLoader().loadAsync('assets/robot.glb'),
  ...ids.map(id => load(`assets/stations/${id}.png`))]).then(([tile, gltf, ...stationImgs]) => {
  const { placed, worldW } = layout(Object.fromEntries(ids.map((id, i) => [id, stationImgs[i]])));
  const tileW = tile.width * H / tile.height;
  const status = document.getElementById('status');
  let here = null;
  const model = gltf.scene;
  const size = new THREE.Box3().setFromObject(model).getSize(new THREE.Vector3());
  const scale = BOT_H / size.y;
  model.scale.setScalar(scale);
  holder.add(model);
  holder.rotation.x = 0.18; // we look down at the floor a little
  const wheel = model.getObjectByName('Wheel');
  const wheelR = wheel.position.y * scale; // the Wheel node sits at axle height = wheel radius
  const halfW = size.x * scale * 0.5;

  let last = performance.now();
  const loop = now => {
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    const dir = (keys.has('arrowright') || keys.has('d') ? 1 : 0) - (keys.has('arrowleft') || keys.has('a') ? 1 : 0) || touchDir;
    step(bot, dir, dt, halfW, worldW);
    const speed = Math.abs(bot.v) / MAX_SPEED;
    // camera trails the robot, a bit ahead in the driving direction
    const camTarget = Math.max(0, Math.min(worldW - W, bot.x - W / 2 + bot.face * W * 0.12));
    camX += (camTarget - camX) * Math.min(1, 4 * dt);

    // 2D layer, world coordinates
    ctx.save();
    ctx.translate(-Math.round(camX), 0);
    for (let x = Math.floor(camX / tileW) * tileW; x < camX + W; x += tileW) ctx.drawImage(tile, x, 0, tileW, H);
    // warm pools of light on the wall, like ceiling spots
    ctx.globalCompositeOperation = 'lighter';
    for (let x = Math.floor(camX / 640) * 640 + 320; x < camX + W + 640; x += 640) {
      const l = ctx.createRadialGradient(x, H * 0.18, 0, x, H * 0.18, 520);
      l.addColorStop(0, 'rgba(255,170,90,.22)'); l.addColorStop(1, 'rgba(255,170,90,0)');
      ctx.fillStyle = l; ctx.fillRect(x - 520, 0, 1040, H);
    }
    ctx.globalCompositeOperation = 'source-over';
    for (const s of placed) {
      if (s.x + s.w < camX || s.x > camX + W) continue;
      const ao = ctx.createLinearGradient(0, WALL_Y - 6, 0, WALL_Y + 26); // contact shadow on the floor
      ao.addColorStop(0, 'rgba(30,12,4,.55)'); ao.addColorStop(1, 'rgba(30,12,4,0)');
      ctx.fillStyle = ao; ctx.fillRect(s.x - 10, WALL_Y - 6, s.w + 20, 32);
      ctx.drawImage(s.img, s.x, WALL_Y - s.h + 4, s.w, s.h);
    }

    const sw = halfW * 1.1;
    const g = ctx.createRadialGradient(bot.x, FLOOR_Y, 0, bot.x, FLOOR_Y, sw);
    g.addColorStop(0, 'rgba(20,10,5,.6)'); g.addColorStop(1, 'rgba(20,10,5,0)');
    ctx.save(); ctx.translate(bot.x, FLOOR_Y); ctx.scale(1, 0.2); ctx.translate(-bot.x, -FLOOR_Y);
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(bot.x, FLOOR_Y, sw, 0, 7); ctx.fill(); ctx.restore();

    if (speed > 0.3 && Math.random() < speed) dust.push({ x: bot.x - Math.sign(bot.v) * wheelR, y: FLOOR_Y, vx: -bot.v * 0.15 + (Math.random() - .5) * 40, vy: -20 - Math.random() * 40, life: 1 });
    for (let i = dust.length - 1; i >= 0; i--) {
      const p = dust[i]; p.life -= dt * 1.6; if (p.life <= 0) { dust.splice(i, 1); continue; }
      p.x += p.vx * dt; p.y += p.vy * dt;
      ctx.fillStyle = `rgba(235,215,185,${p.life * 0.35})`;
      ctx.beginPath(); ctx.arc(p.x, p.y, 6 + (1 - p.life) * 14, 0, 7); ctx.fill();
    }

    // name tag of the station the robot stands at
    const at = placed.find(s => bot.x >= s.x && bot.x < s.x + s.w);
    if (at) {
      ctx.font = '600 30px system-ui, sans-serif';
      const tw = ctx.measureText(at.name).width + 36, tx = at.x + at.w / 2 - tw / 2, ty = WALL_Y - at.h - 58;
      ctx.fillStyle = 'rgba(40,20,8,.72)'; ctx.beginPath(); ctx.roundRect(tx, ty, tw, 46, 23); ctx.fill();
      ctx.fillStyle = '#ffe6c2'; ctx.textBaseline = 'middle'; ctx.fillText(at.name, tx + 18, ty + 24);
    }
    if (at !== here) { here = at; status.textContent = at ? at.name : ''; }
    ctx.restore();

    // 3D layer: robot
    const bob = Math.sin(bot.t * 3) * 4 * (1 - speed) + Math.sin(bot.t * 40) * 1.5 * speed;
    holder.position.set(bot.x - camX - W / 2, H / 2 - FLOOR_Y + bob, 0);
    holder.rotation.z = -bot.v / MAX_SPEED * 0.1;
    model.rotation.y = bot.yaw;
    wheel.rotation.x += bot.v * bot.face * dt / wheelR;
    renderer.render(scene, camera);

    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
}).catch(err => {
  console.error(err);
  ctx.fillStyle = '#f3e2c7'; ctx.font = '32px system-ui';
  ctx.fillText('Could not load assets (run "npm install" and serve this folder)', 60, 80);
});
