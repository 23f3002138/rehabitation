#!/usr/bin/env node
/* check_avatar.js — assert the avatar cannot float, jitter or stretch.
 *
 * Three properties the rehab avatar must have, all of which the previous
 * mannequin lacked:
 *   1. FEET ON THE FLOOR. The sole of the lowest foot touches the ground
 *      plane in every pose.
 *   2. STEADY UNDER NOISE. Sensor jitter must not make the figure bob
 *      vertically — but a REAL squat or jump must still show.
 *   3. RIGID BONES. Limb lengths never change, however noisy the input.
 *
 * Runs headless against node-canvas if present, else a stub context — the
 * geometry is what is being checked, not the pixels.
 */
"use strict";
const fs = require("fs"), path = require("path");
const WEB = path.join(__dirname, "..", "web");

global.GAME_W = 1280; global.GAME_H = 720;
let T = 0; global.performance = { now: () => (T += 33.3) };   // deterministic clock
eval(fs.readFileSync(path.join(WEB, "human.js"), "utf8") + "\nglobal.Human = Human;");

// Stub 2D context: we only care about the returned geometry.
const noop = () => {};
const ctx = new Proxy({}, { get: (t, k) =>
  k === "createLinearGradient" || k === "createRadialGradient" ? () => ({ addColorStop: noop })
  : k === "canvas" ? { width: 1280, height: 720 } : noop, set: () => true });

const H = 1.75, B = Human.BODY, GY = 600, SC = 300;

/* Build a KINEMATICALLY VALID pose. Bone lengths are rigid in the renderer, so
   a test squat that just lowers the hip and nudges the knee is geometrically
   impossible and the renderer is right to refuse it. Solve the knee with
   two-bone IK from the fixed ankle to the requested hip height instead, which
   is what a real body (and a real Kinect capture) does. */
function kneeIK(hip, ankle, a, b, fwd) {
  const d = [ankle[0]-hip[0], ankle[1]-hip[1], ankle[2]-hip[2]];
  let L = Math.hypot(...d);
  L = Math.min(L, a + b - 1e-4);
  const u = d.map(v => v / (Math.hypot(...d) || 1));
  const x = (a*a - b*b + L*L) / (2*L);
  const h = Math.sqrt(Math.max(0, a*a - x*x));
  const dot = fwd[0]*u[0] + fwd[1]*u[1] + fwd[2]*u[2];
  let p = [fwd[0]-u[0]*dot, fwd[1]-u[1]*dot, fwd[2]-u[2]*dot];
  const pl = Math.hypot(...p) || 1; p = p.map(v => v/pl);
  return [hip[0]+u[0]*x+p[0]*h, hip[1]+u[1]*x+p[1]*h, hip[2]+u[2]*x+p[2]*h];
}

function pose({ squat = 0, jitter = 0, rng = Math.random } = {}) {
  const n = () => (rng() - 0.5) * 2 * jitter;
  const hip = B.hipH * H - squat, sh = B.shoulderH * H - squat;
  const thigh = B.thigh * H, shank = B.shank * H, aY = B.ankleH * H;
  const j = {
    SpineBase: [0, hip, 2.5], SpineShoulder: [0, sh, 2.5],
    Head: [0, B.headTop * H - squat - 0.06, 2.5], Neck: [0, sh + 0.07, 2.5],
    HipLeft: [-0.09, hip, 2.5], HipRight: [0.09, hip, 2.5],
    ShoulderLeft: [-0.20, sh, 2.5], ShoulderRight: [0.20, sh, 2.5],
    ElbowLeft: [-0.24, sh - 0.33, 2.5], ElbowRight: [0.24, sh - 0.33, 2.5],
    WristLeft: [-0.27, sh - 0.59, 2.5], WristRight: [0.27, sh - 0.59, 2.5],
    HandLeft: [-0.28, sh - 0.68, 2.5], HandRight: [0.28, sh - 0.68, 2.5],
    AnkleLeft: [-0.11, aY, 2.5], AnkleRight: [0.11, aY, 2.5],
    FootLeft: [-0.11, 0.02, 2.42], FootRight: [0.11, 0.02, 2.42],
  };
  j.KneeLeft  = kneeIK(j.HipLeft,  j.AnkleLeft,  thigh, shank, [0, 0, -1]);
  j.KneeRight = kneeIK(j.HipRight, j.AnkleRight, thigh, shank, [0, 0, -1]);
  if (jitter) for (const k in j) j[k] = [j[k][0] + n(), j[k][1] + n(), j[k][2] + n()];
  return j;
}
const draw = (j, key) => Human.draw(ctx, j, { key, cx: 640, groundY: GY, scale: SC, showGround: false });

// deterministic PRNG so the test cannot flake
let seed = 12345;
const rng = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;

const fails = [];
const check = (ok, msg) => { if (!ok) fails.push(msg); else console.log("  [ok]  " + msg); };

// ---- 1. feet on the floor, every pose --------------------------------
Human.reset();
let worst = 0;
for (const sq of [0, 0.05, 0.15, 0.30]) {
  for (let i = 0; i < 40; i++) { const r = draw(pose({ squat: sq }), "g"); if (i === 39)
    worst = Math.max(worst, Math.abs(r.footL[1] - GY), Math.abs(r.footR[1] - GY)); }
}
check(worst < 1.0, `feet touch the ground plane in every pose (worst gap ${worst.toFixed(2)} px)`);

// ---- 2. jitter must not move the figure vertically --------------------
Human.reset();
let ys = [];
for (let i = 0; i < 200; i++) {
  const r = draw(pose({ jitter: 0.02, rng }), "j");   // +/-2 cm sensor noise
  if (i > 80) ys.push(r.head[1]);
}
const bob = Math.max(...ys) - Math.min(...ys);
check(bob < 12, `+/-2 cm of sensor noise moves the figure only ${bob.toFixed(1)} px vertically`);

// ---- 3. but a REAL squat must still show ------------------------------
Human.reset();
for (let i = 0; i < 60; i++) draw(pose({}), "s");
const standing = draw(pose({}), "s").head[1];
for (let i = 0; i < 60; i++) draw(pose({ squat: 0.25 }), "s");
const squatted = draw(pose({ squat: 0.25 }), "s").head[1];
const drop = squatted - standing;
check(drop > 40, `a real 25 cm squat still lowers the head ${drop.toFixed(0)} px (movement is not suppressed)`);

// ---- 4. bones stay rigid under noise ----------------------------------
Human.reset();
const spans = [];
for (let i = 0; i < 150; i++) {
  const r = draw(pose({ jitter: 0.03, rng }), "r");
  spans.push(Math.hypot(r.handL[0] - r.handR[0], r.handL[1] - r.handR[1]));
}
const settled = spans.slice(50);
const spread = Math.max(...settled) - Math.min(...settled);
check(spread < 10, `arm span varies only ${spread.toFixed(1)} px under +/-3 cm noise (bones are rigid)`);

// ---- 5. missing feet must not drop or float the figure ----------------
Human.reset();
for (let i = 0; i < 60; i++) draw(pose({}), "m");
const before = draw(pose({}), "m").head[1];
const noFeet = pose({});
delete noFeet.AnkleLeft; delete noFeet.AnkleRight;
delete noFeet.FootLeft; delete noFeet.FootRight;
let after = before;
for (let i = 0; i < 30; i++) { const r = draw(noFeet, "m"); if (r) after = r.head[1]; }
check(Math.abs(after - before) < 40,
      `losing both feet from tracking shifts the figure only ${Math.abs(after - before).toFixed(0)} px`);

console.log();
if (fails.length) { console.error("  [FAIL]\n" + fails.map(f => "    - " + f).join("\n")); process.exit(1); }
console.log("  [ok]  avatar geometry sound: grounded, steady, rigid.");
