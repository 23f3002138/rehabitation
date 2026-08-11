/* ============================================================
   play.js — Phaser 3 rehab games, driven by the same engine.
   Games: Balloon Lift (shoulder flexion), Apple Pick (elbow
   flexion), Wing Flight (shoulder abduction).
   Left / Right use the Python engine's validated reps. "Both"
   computes each arm's angle from the joint stream (bilateral).
   ============================================================ */
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const api = {
  get: (p) => fetch(p).then(r => r.json()),
  post: (p, b) => fetch(p, { method: "POST", body: JSON.stringify(b || {}) }).then(r => r.json()),
};

let PKT = {};                 // latest engine packet (also on window for scenes)
window.PKT = PKT;
let GS = null;                // active game state (config, mode, level, target)
window.GS = null;
let GAME = null;              // Phaser.Game instance
let activeScene = null;

/* ---------------- vector / angle math (mirror exercises.py) ---------------- */
const vsub = (a, b) => [a[0]-b[0], a[1]-b[1], a[2]-b[2]];
const vdot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
const vlen = (a) => Math.hypot(a[0], a[1], a[2]);
function angleBetween(u, w) {
  const d = vdot(u, w) / ((vlen(u) * vlen(w)) || 1e-9);
  return Math.acos(clamp(d, -1, 1)) * 180 / Math.PI;
}
// Shoulder elevation (flexion / abduction): upper-arm vs torso-down vector.
function shoulderAngle(J, side) {
  const S = J["Shoulder" + side], E = J["Elbow" + side];
  const sm = J["SpineMid"], ss = J["SpineShoulder"];
  if (!S || !E || !sm || !ss) return null;
  return angleBetween(vsub(E, S), vsub(sm, ss));
}
// Elbow flexion: upper-arm vs forearm.
function elbowAngle(J, side) {
  const S = J["Shoulder" + side], E = J["Elbow" + side], W = J["Wrist" + side];
  if (!S || !E || !W) return null;
  return angleBetween(vsub(S, E), vsub(W, E));
}
function progressFromAngle(angle, cfg, target) {
  if (angle == null) return 0;
  if (cfg.direction === "decrease") return clamp((cfg.start - angle) / (cfg.start - target), 0, 1);
  return clamp((angle - cfg.start) / (target - cfg.start), 0, 1);
}

/* ---------------- game registry ---------------- */
// targetByLevel[level-1] -> engine target angle (deg). Level = difficulty (ROM).
const GAMES = [
  {
    id: "balloon", title: "Balloon Lift", emoji: "🎈",
    blurb: "Raise your arm to float the balloon to the target line and pop stars.",
    exercise: "Shoulder Flexion-Extension", direction: "increase", start: 20,
    targetByLevel: [60, 85, 105, 125, 145], jsAngle: shoulderAngle, scene: "BalloonScene",
  },
  {
    id: "apple", title: "Apple Pick", emoji: "🍎",
    blurb: "Bend your elbow to pick an apple, straighten to drop it in the basket.",
    exercise: "Elbow Flexion-Extension", direction: "decrease", start: 160,
    targetByLevel: [90, 78, 66, 54, 45], jsAngle: elbowAngle, scene: "AppleScene",
  },
  {
    id: "wing", title: "Wing Flight", emoji: "🕊️",
    blurb: "Raise your arm out to the side to flap and fly the bird through rings.",
    exercise: "Shoulder Abduction-Adduction", direction: "increase", start: 20,
    targetByLevel: [55, 80, 100, 120, 140], jsAngle: shoulderAngle, scene: "WingScene",
  },
  {
    id: "reach3d", title: "3D Reach", emoji: "🌐", engine: "three",
    blurb: "A full 3D mirror of you — reach the floating orbs with your hand.",
    exercise: "Free Movement", direction: "increase", start: 0,
    targetByLevel: [1, 2, 3, 4, 5], jsAngle: shoulderAngle, scene: null,
  },
];
const gameById = (id) => GAMES.find(g => g.id === id);

/* ---------------- session + stream ---------------- */
function startStream() {
  const es = new EventSource("/stream");
  es.onmessage = (e) => {
    PKT = JSON.parse(e.data); window.PKT = PKT;
    updateSensorPill();
    if (GS && GS.active) handleEngineEvents();
  };
}
function updateSensorPill() {
  const pill = $("sensor-pill");
  const n = PKT.joints ? Object.keys(PKT.joints).length : 0;
  if (n > 0) { pill.textContent = "tracking · " + (PKT.mode || "sensor"); pill.className = "pill on"; }
  else { pill.textContent = "no input — start a sensor"; pill.className = "pill off"; }
}
function handleEngineEvents() {
  if (!PKT.events || !PKT.events.length) return;
  for (const ev of PKT.events) {
    if (ev.type === "rep" && GS.mode !== "both") {
      GS.reps = ev.n; GS.score += ev.valid ? 10 : 4;
      if (activeScene && activeScene.onRep) activeScene.onRep(!!ev.valid);
      feedback(ev.valid ? `Rep ${ev.n} ✔` : `Rep ${ev.n} · check form`, ev.valid ? "good" : "bad");
      maybeLevelUp();
    } else if (ev.type === "discarded" && GS.mode !== "both") {
      feedback("Wrong movement — not counted", "bad");
    }
  }
}
function maybeLevelUp() {
  // celebratory milestone every 6 valid reps (difficulty is set by chosen Level)
  if (GS.reps > 0 && GS.reps % 6 === 0) feedback(`Great! ${GS.reps} reps 🎉`, "info");
}
let fbTimer = null;
function feedback(text, kind) {
  const el = $("feedback");
  el.textContent = text; el.className = kind; el.style.display = "block";
  clearTimeout(fbTimer); fbTimer = setTimeout(() => el.style.display = "none", 1300);
}

async function startGame(cfg, mode, level) {
  const diffLabels = { 1: "Slow", 2: "Medium", 3: "Hard" };
  const diffName = diffLabels[level] || "Medium";
  const isThree = cfg.engine === "three";
  const target = cfg.targetByLevel[level - 1] || cfg.targetByLevel[1];
  const side = mode === "left" ? "Left" : mode === "both" ? "Both" : "Right";
  const patientId = parseInt($("patient").value) || null;
  const r = await api.post("/api/session", {
    action: "start", exercise: cfg.exercise, side, difficulty: diffName.toLowerCase(), target: isThree ? undefined : target, patientId,
  });
  if (r && r.error) { alert(r.error); return; }

  GS = { cfg, mode, level, diffName, target: isThree ? level : target, side, active: true, reps: 0, score: 0,
         gameReps: 0, bilat: { L: "down", R: "down" } };
  window.GS = GS;

  // build UI
  $("menu-wrap").style.display = "none";
  $("stage-wrap").style.display = "block";
  $("hud-name").textContent = cfg.title;
  $("hud-side").textContent = mode[0].toUpperCase() + mode.slice(1);
  $("hud-level").textContent = diffName;
  $("hud-target").textContent = isThree ? diffName : Math.round(target) + "°";

  boot(cfg);
}
async function finishGame(goMenu) {
  if (GS) GS.active = false;
  const sum = await api.post("/api/session", { action: "stop", game: GS ? GS.cfg.title : "",
    score: GS ? GS.score : 0, metrics: { hits: GS ? (GS.mode === "both" ? GS.gameReps : GS.reps) : 0 } });
  destroyGame();
  if (goMenu !== false) {
    $("stage-wrap").style.display = "none";
    $("menu-wrap").style.display = "block";
    if (sum && !sum.error) {
      const reps = (GS && GS.mode === "both") ? GS.gameReps : (sum.reps_count ?? (GS ? GS.reps : 0));
      feedbackMenu(`Saved · ${reps} reps · score ${sum.score ?? (GS ? GS.score : 0)}`);
    }
  }
  GS = null; window.GS = null;
}
function feedbackMenu(t) { const p = $("sensor-pill"); /* reuse a toast-ish */ console.log(t); }

/* ---------------- Phaser bootstrap ---------------- */
function holderSize() {
  const w = Math.min(1120, $("game-holder").parentElement.clientWidth || 1000);
  return { w, h: Math.round(w * 0.56) };
}
function boot(cfg) {
  const { w, h } = holderSize();
  $("game-holder").style.height = h + "px";
  if (cfg.engine === "three") bootThree(cfg, w, h);
  else bootPhaser(cfg, w, h);
}
function bootPhaser(cfg, w, h) {
  const scenes = { BalloonScene, AppleScene, WingScene };
  GAME = new Phaser.Game({
    type: Phaser.AUTO, parent: "game-holder", width: w, height: h,
    transparent: false, backgroundColor: "#0a1020",
    scale: { mode: Phaser.Scale.NONE }, scene: [scenes[cfg.scene]],
  });
}
let threeApp = null;
function bootThree(cfg, w, h) { threeApp = makeThreeReach(cfg, w, h); threeApp.start(); }
function destroyThree() { if (threeApp) { threeApp.stop(); threeApp = null; } }
function destroyPhaser() { if (GAME) { GAME.destroy(true); GAME = null; activeScene = null; } }
function destroyGame() { destroyPhaser(); destroyThree(); }

/* ---------------- menu ---------------- */
function buildMenu() {
  const diffLabels = { 1: "Slow", 2: "Medium", 3: "Hard" };
  $("cards").innerHTML = GAMES.map(g => `
    <div class="card" data-id="${g.id}">
      <div class="emoji">${g.emoji}</div>
      <h3>${g.title}</h3>
      <p>${g.blurb}</p>
      <div>
        <label>Hand / Side</label>
        <div class="seg side" data-val="right">
          <button data-v="left">Left</button>
          <button data-v="right" class="sel">Right</button>
          <button data-v="both">Both</button>
        </div>
      </div>
      <div>
        <label>Difficulty: <span class="lvl-val" style="font-weight:800;color:var(--accent)">Medium</span></label>
        <div class="seg diff" data-val="2">
          <button data-v="1">Slow</button>
          <button data-v="2" class="sel">Medium</button>
          <button data-v="3">Hard</button>
        </div>
      </div>
      <button class="btn btn-primary play">▶ Play</button>
    </div>`).join("");

  $("cards").querySelectorAll(".card").forEach(card => {
    const g = gameById(card.dataset.id);
    const segSide = card.querySelector(".seg.side");
    segSide.querySelectorAll("button").forEach(b => b.onclick = () => {
      segSide.dataset.val = b.dataset.v;
      segSide.querySelectorAll("button").forEach(x => x.classList.toggle("sel", x === b));
    });
    const segDiff = card.querySelector(".seg.diff");
    segDiff.querySelectorAll("button").forEach(b => b.onclick = () => {
      segDiff.dataset.val = b.dataset.v;
      segDiff.querySelectorAll("button").forEach(x => x.classList.toggle("sel", x === b));
      card.querySelector(".lvl-val").textContent = diffLabels[b.dataset.v];
    });
    card.querySelector(".play").onclick = () =>
      startGame(g, segSide.dataset.val, parseInt(segDiff.dataset.val));
  });
}

async function loadPatients() {
  try {
    const ps = await api.get("/api/patients");
    $("patient").innerHTML = '<option value="">(no patient)</option>' +
      (ps || []).map(p => `<option value="${p.patient_id}">${p.first_name} ${p.last_name}</option>`).join("");
  } catch (e) { $("patient").innerHTML = '<option value="">(no patient)</option>'; }
}

/* ---------------- HUD helper (called by scenes) ---------------- */
function setHud() {
  if (!GS) return;
  const three = GS.cfg.engine === "three";
  const reps = (three || GS.mode === "both") ? GS.gameReps : (PKT.reps ?? GS.reps);
  $("hud-reps").textContent = reps;
  $("hud-score").textContent = GS.score;
  $("hud-angle").textContent = three ? "3D" : (GS.mode === "both" ? "—" : (PKT.angle != null ? Math.round(PKT.angle) + "°" : "–"));
}
window.setHud = setHud;

/* ---------------- boot ---------------- */
window.addEventListener("DOMContentLoaded", () => {
  buildMenu();
  loadPatients();
  startStream();
  $("back-btn").onclick = () => finishGame(true);
  $("finish-btn").onclick = () => finishGame(true);
});

/* ============================================================
   Phaser scenes (2D games). All read window.PKT / window.GS.
   ============================================================ */
function makeSpark(scene) {
  if (scene.textures.exists("spark")) return;
  const g = scene.make.graphics({ x: 0, y: 0, add: false });
  g.fillStyle(0xffffff, 1); g.fillCircle(6, 6, 6);
  g.generateTexture("spark", 12, 12); g.destroy();
}
function drawSky(scene, top, bottom) {
  const g = scene.add.graphics();
  g.fillGradientStyle(top, top, bottom, bottom, 1);
  g.fillRect(0, 0, scene.scale.width, scene.scale.height);
}
function detectBilateral(scene, pl, pr) {
  const b = window.GS.bilat;
  if (pl > 0.85) b.L = "up";
  if (pr > 0.85) b.R = "up";
  if (b.L === "up" && b.R === "up" && pl < 0.3 && pr < 0.3) {
    b.L = "down"; b.R = "down";
    window.GS.gameReps++; window.GS.score += 10;
    if (scene.onRep) scene.onRep(true);
    feedback("Both arms ✔ " + window.GS.gameReps, "good");
  }
}
function tickScene(scene, t) {
  activeScene = scene;
  const gs = window.GS, p = window.PKT || {};
  if (!gs) return;
  let pl = 0, pr = 0;
  if (gs.mode === "both") {
    const J = p.joints || {};
    pl = progressFromAngle(gs.cfg.jsAngle(J, "Left"), gs.cfg, gs.target);
    pr = progressFromAngle(gs.cfg.jsAngle(J, "Right"), gs.cfg, gs.target);
    detectBilateral(scene, pl, pr);
  } else {
    pr = progressFromAngle(p.angle != null ? p.angle : null, gs.cfg, gs.target);
  }
  scene.render(pl, pr, t);
  setHud(Math.max(pl, pr));
}

class BalloonScene extends Phaser.Scene {
  constructor() { super("BalloonScene"); }
  create() {
    activeScene = this; this.W = this.scale.width; this.H = this.scale.height;
    makeSpark(this); drawSky(this, 0x0a1020, 0x14284d);
    this.targetY = this.H * 0.16;
    const gtl = this.add.graphics(); gtl.lineStyle(3, 0xffd24d, 0.9); gtl.beginPath();
    for (let x = 0; x < this.W; x += 18) { gtl.moveTo(x, this.targetY); gtl.lineTo(x + 9, this.targetY); }
    gtl.strokePath();
    this.add.text(12, this.targetY - 22, "TARGET", { fontFamily: "Segoe UI", fontSize: "14px", color: "#ffd24d", fontStyle: "bold" });
    this.add.rectangle(this.W / 2, this.H - 14, this.W, 28, 0x123b1f);
    const both = window.GS.mode === "both";
    this.bL = both ? this.makeBalloon(this.W * 0.33) : null;
    this.bR = this.makeBalloon(both ? this.W * 0.66 : this.W * 0.5);
    this.stars = this.add.particles(0, 0, "spark", { speed: { min: -220, max: 220 }, lifespan: 700,
      scale: { start: 0.9, end: 0 }, quantity: 0, emitting: false, tint: [0xffd24d, 0xff6b8a, 0x7CFC00] });
  }
  makeBalloon(x) {
    const c = this.add.container(x, this.H - 60);
    const face = this.add.text(0, 0, "🎈", { fontSize: "58px" }).setOrigin(0.5);
    c.add([face]); c.baseX = x; return c;
  }
  moveBalloon(c, p, t) {
    if (!c) return;
    c.y = Phaser.Math.Linear(this.H - 60, this.targetY, p);
    c.x = c.baseX + Math.sin(t / 500) * 10 * (1 - p * 0.5);
    c.setScale(1 + p * 0.08);
  }
  render(pl, pr, t) { this.moveBalloon(this.bL, pl, t); this.moveBalloon(this.bR, pr, t); }
  onRep() {
    const c = this.bR || this.bL; if (!c) return;
    this.stars.explode(26, c.x, c.y);
    const s = this.add.text(c.x, c.y, "⭐", { fontSize: "34px" }).setOrigin(0.5);
    this.tweens.add({ targets: s, y: c.y - 90, alpha: 0, duration: 900, onComplete: () => s.destroy() });
  }
  update(t) { tickScene(this, t); }
}

class AppleScene extends Phaser.Scene {
  constructor() { super("AppleScene"); }
  create() {
    activeScene = this; this.W = this.scale.width; this.H = this.scale.height;
    makeSpark(this); drawSky(this, 0x0a1020, 0x123b2a);
    this.add.rectangle(this.W / 2, this.H - 14, this.W, 28, 0x123b1f);
    this.basket = this.add.text(this.W * 0.5, this.H - 48, "🧺", { fontSize: "50px" }).setOrigin(0.5);
    const both = window.GS.mode === "both";
    this.arms = both
      ? [this.makeArm(this.W * 0.34), this.makeArm(this.W * 0.66)]
      : [this.makeArm(this.W * 0.5)];
    this.pops = this.add.particles(0, 0, "spark", { speed: { min: -150, max: 150 }, lifespan: 600,
      scale: { start: 0.7, end: 0 }, quantity: 0, emitting: false, tint: [0xff5b6e, 0x7CFC00] });
  }
  makeArm(x) {
    const shoulderY = this.H * 0.30;
    this.add.text(x, shoulderY - 30, "🧍", { fontSize: "40px" }).setOrigin(0.5);
    const hand = this.add.text(x, shoulderY + 150, "✋", { fontSize: "34px" }).setOrigin(0.5);
    const apple = this.add.text(x, shoulderY + 10, "🍎", { fontSize: "30px" }).setOrigin(0.5);
    return { x, shoulderY, hand, apple, picked: false };
  }
  moveArm(a, p) {
    a.hand.y = a.shoulderY + Phaser.Math.Linear(150, 46, p);
    if (p > 0.85) a.picked = true;
    if (a.picked && a.apple) { a.apple.x = a.hand.x; a.apple.y = a.hand.y - 24; }
  }
  render(pl, pr) {
    if (this.arms.length === 2) { this.moveArm(this.arms[0], pl); this.moveArm(this.arms[1], pr); }
    else this.moveArm(this.arms[0], pr);
  }
  onRep() {
    for (const a of this.arms) {
      if (a.picked && a.apple) {
        const ap = a.apple; a.picked = false;
        a.apple = this.add.text(a.x, a.shoulderY + 10, "🍎", { fontSize: "30px" }).setOrigin(0.5);
        this.tweens.add({ targets: ap, x: this.basket.x, y: this.basket.y - 12, duration: 620, ease: "Quad.easeIn",
          onComplete: () => { this.pops.explode(16, this.basket.x, this.basket.y - 12); ap.destroy(); } });
      }
    }
  }
  update(t) { tickScene(this, t); }
}

class WingScene extends Phaser.Scene {
  constructor() { super("WingScene"); }
  create() {
    activeScene = this; this.W = this.scale.width; this.H = this.scale.height;
    makeSpark(this); drawSky(this, 0x0a1428, 0x1b3a6b);
    this.rings = [];
    this.bird = this.add.text(this.W * 0.28, this.H * 0.5, "🕊️", { fontSize: "48px" }).setOrigin(0.5);
    this.pops = this.add.particles(0, 0, "spark", { speed: { min: -180, max: 180 }, lifespan: 700,
      scale: { start: 0.8, end: 0 }, quantity: 0, emitting: false, tint: [0x4f7cff, 0xffffff] });
    this.spawnRing();
  }
  spawnRing() {
    const y = Phaser.Math.Between(this.H * 0.25, this.H * 0.72);
    this.rings.push(this.add.text(this.W + 40, y, "⭕", { fontSize: "58px" }).setOrigin(0.5));
  }
  render(pl, pr, t) {
    const p = Math.max(pl, pr);
    this.bird.y = Phaser.Math.Linear(this.H * 0.64, this.H * 0.28, p) + Math.sin(t / 120) * 4;
    this.bird.setScale(1 + p * 0.14);
    const warn = (window.PKT.warning || "") + (window.PKT.feedback || "");
    this.bird.x = /hik|shrug|comp/i.test(warn) ? this.W * 0.28 + Math.sin(t / 40) * 8 : this.W * 0.28;
    const spd = 1.4 + (window.GS ? window.GS.level : 1) * 0.5;
    for (const r of this.rings) r.x -= spd;
    if (this.rings.length && this.rings[0].x < -50) this.rings.shift().destroy();
    if (this.rings.length === 0 || this.rings[this.rings.length - 1].x < this.W * 0.6) this.spawnRing();
  }
  onRep() {
    if (this.rings.length) { const r = this.rings[0]; this.pops.explode(18, r.x, r.y); }
    const puff = this.add.text(this.bird.x, this.bird.y, "💨", { fontSize: "28px" }).setOrigin(0.5);
    this.tweens.add({ targets: puff, x: puff.x - 60, alpha: 0, duration: 500, onComplete: () => puff.destroy() });
  }
  update(t) { tickScene(this, t); }
}

/* ============================================================
   Three.js — "3D Reach": a live 3D mirror of the patient's
   skeleton (from the joint stream) with floating orbs to reach.
   A Free-Movement session; hits are scored client-side.
   ============================================================ */
function makeThreeReach(cfg, W, H) {
  const holder = $("game-holder");
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0a1020);
  const cam = new THREE.PerspectiveCamera(55, W / H, 0.1, 100);
  cam.position.set(0, 0.25, 3.0); cam.lookAt(0, 0.1, 0);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(window.devicePixelRatio || 1);
  renderer.setSize(W, H);
  holder.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xffffff, 0.75));
  const dl = new THREE.DirectionalLight(0xffffff, 0.6); dl.position.set(1, 2, 3); scene.add(dl);
  const grid = new THREE.GridHelper(6, 12, 0x2a4a80, 0x162743); grid.position.y = -1.0; scene.add(grid);

  const BONE = [
    ["SpineBase","SpineMid"],["SpineMid","SpineShoulder"],["SpineShoulder","Neck"],["Neck","Head"],
    ["SpineShoulder","ShoulderLeft"],["ShoulderLeft","ElbowLeft"],["ElbowLeft","WristLeft"],
    ["SpineShoulder","ShoulderRight"],["ShoulderRight","ElbowRight"],["ElbowRight","WristRight"],
    ["SpineBase","HipLeft"],["HipLeft","KneeLeft"],["KneeLeft","AnkleLeft"],
    ["SpineBase","HipRight"],["HipRight","KneeRight"],["KneeRight","AnkleRight"],
  ];
  const linePos = new Float32Array(BONE.length * 2 * 3);
  const lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute("position", new THREE.BufferAttribute(linePos, 3));
  const lines = new THREE.LineSegments(lineGeo, new THREE.LineBasicMaterial({ color: 0x8fb6ff }));
  scene.add(lines);

  const handGeo = new THREE.SphereGeometry(0.08, 16, 16);
  const handR = new THREE.Mesh(handGeo, new THREE.MeshStandardMaterial({ color: 0x4f7cff, emissive: 0x14306e }));
  const handL = new THREE.Mesh(handGeo, new THREE.MeshStandardMaterial({ color: 0xff6b8a, emissive: 0x6e1f30 }));
  scene.add(handR, handL);

  const orbGeo = new THREE.SphereGeometry(0.13, 20, 20);
  const orbs = [];
  function spawnOrb() {
    const m = new THREE.Mesh(orbGeo, new THREE.MeshStandardMaterial({ color: 0xffd24d, emissive: 0x8a6a10 }));
    const level = window.GS ? window.GS.level : 1;
    const spread = 0.35 + level * 0.07;
    m.position.set((Math.random() * 2 - 1) * spread, 0.05 + Math.random() * 0.65, 0.55 + Math.random() * 0.4);
    scene.add(m); orbs.push(m);
  }

  const SCALE = 1.5;
  let base = null, raf = null, running = false, last = 0, spawnT = 0;
  const jvec = (J, name) => {
    const p = J[name]; if (!p || !base) return null;
    return new THREE.Vector3((p[0]-base[0])*SCALE, (p[1]-base[1])*SCALE, (p[2]-base[2])*SCALE);
  };

  function frame(ts) {
    if (!running) return;
    const J = (window.PKT && window.PKT.joints) || {};
    if (J.SpineBase) base = J.SpineBase;

    let i = 0;
    for (const [a, b] of BONE) {
      const va = jvec(J, a), vb = jvec(J, b);
      if (va && vb) linePos.set([va.x, va.y, va.z, vb.x, vb.y, vb.z], i * 6);
      else linePos.set([0, 0, 0, 0, 0, 0], i * 6);
      i++;
    }
    lineGeo.attributes.position.needsUpdate = true;

    const vr = jvec(J, "WristRight"), vl = jvec(J, "WristLeft");
    handR.visible = !!vr; if (vr) handR.position.copy(vr);
    handL.visible = !!vl; if (vl) handL.position.copy(vl);

    const mode = window.GS ? window.GS.mode : "right";
    const hands = [];
    if (mode !== "left" && vr) hands.push(vr);
    if (mode !== "right" && vl) hands.push(vl);

    spawnT += ts - last; last = ts;
    const interval = Math.max(700, 1800 - (window.GS ? window.GS.level : 1) * 220);
    if (spawnT > interval && orbs.length < 6) { spawnT = 0; spawnOrb(); }

    for (let k = orbs.length - 1; k >= 0; k--) {
      const o = orbs[k];
      o.rotation.y += 0.03;
      o.position.y += Math.sin(ts / 500 + k) * 0.0006;
      for (const h of hands) {
        if (h.distanceTo(o.position) < 0.19) {
          scene.remove(o); orbs.splice(k, 1);
          if (window.GS) { window.GS.gameReps++; window.GS.score += 5; }
          feedback("Orb reached! " + (window.GS ? window.GS.gameReps : ""), "good");
          break;
        }
      }
    }
    if (window.GS) setHud();
    renderer.render(scene, cam);
    raf = requestAnimationFrame(frame);
  }

  return {
    start() { running = true; last = performance.now(); raf = requestAnimationFrame(frame); },
    stop() {
      running = false; if (raf) cancelAnimationFrame(raf);
      orbs.forEach(o => scene.remove(o));
      renderer.dispose();
      if (renderer.domElement.parentNode) renderer.domElement.parentNode.removeChild(renderer.domElement);
    },
  };
}
