#!/usr/bin/env node
/* check_orientation.js — the avatar must face the action and never mirror the
 * patient's anatomy.
 *
 * Sensor convention (src/kinect_reader.py::_base_skeleton):
 *     +x = the PATIENT'S RIGHT,  +y = up,  patient's FORWARD = -z
 * Every expectation below is derived from that line, not from eyeballing a
 * screenshot, so the tests stay valid if the renderer is rewritten.
 */
"use strict";
const fs = require("fs"), path = require("path");
const WEB = path.join(__dirname, "..", "web");
global.GAME_W = 1280; global.GAME_H = 720;
let T = 0; global.performance = { now: () => (T += 33.3) };
eval(fs.readFileSync(path.join(WEB, "human.js"), "utf8") + "\nglobal.Human = Human;");

const noop = () => {};
const ctx = new Proxy({}, { get: (t, k) =>
  k === "createLinearGradient" || k === "createRadialGradient" ? () => ({ addColorStop: noop })
  : k === "canvas" ? { width: 1280, height: 720 } : noop, set: () => true });

const H = 1.75, B = Human.BODY, CX = 640, GY = 600, SC = 300;

/** Neutral standing pose. dx shifts the whole patient sideways (+ = their right). */
function pose({ dx = 0, raise = null } = {}) {
  const hip = B.hipH * H, sh = B.shoulderH * H, z = 2.5;
  const j = {
    SpineBase: [dx, hip, z], SpineShoulder: [dx, sh, z],
    Head: [dx, B.headTop * H - 0.06, z], Neck: [dx, sh + 0.07, z],
    HipLeft: [dx - 0.09, hip, z], HipRight: [dx + 0.09, hip, z],
    ShoulderLeft: [dx - 0.20, sh, z], ShoulderRight: [dx + 0.20, sh, z],
    ElbowLeft: [dx - 0.24, sh - 0.33, z], ElbowRight: [dx + 0.24, sh - 0.33, z],
    WristLeft: [dx - 0.27, sh - 0.59, z], WristRight: [dx + 0.27, sh - 0.59, z],
    HandLeft: [dx - 0.28, sh - 0.68, z], HandRight: [dx + 0.28, sh - 0.68, z],
    KneeLeft: [dx - 0.10, B.kneeH * H, z], KneeRight: [dx + 0.10, B.kneeH * H, z],
    AnkleLeft: [dx - 0.11, B.ankleH * H, z], AnkleRight: [dx + 0.11, B.ankleH * H, z],
    // toes forward = LOWER z, per the sensor convention
    FootLeft: [dx - 0.11, 0.02, z - 0.08], FootRight: [dx + 0.11, 0.02, z - 0.08],
  };
  if (raise === "Right") { j.ElbowRight = [dx+0.30, sh+0.10, z]; j.WristRight = [dx+0.34, sh+0.42, z]; j.HandRight = [dx+0.35, sh+0.52, z]; }
  if (raise === "Left")  { j.ElbowLeft  = [dx-0.30, sh+0.10, z]; j.WristLeft  = [dx-0.34, sh+0.42, z]; j.HandLeft  = [dx-0.35, sh+0.52, z]; }
  return j;
}
function settle(p, opts, n = 40) {
  Human.reset();
  let r = null;
  for (let i = 0; i < n; i++) r = Human.draw(ctx, p, Object.assign({ key: "t", cx: CX, groundY: GY, scale: SC, showGround: false }, opts));
  return r;
}

/* Calibrate on the FIRST pose, then play the rest without resetting.
   Root position is relative to the calibrated neutral, so a test that resets
   before every pose re-centres the avatar each time and can never observe
   movement — which is the correct product behaviour (the patient may stand
   anywhere in the sensor's view), but useless as a test of it. */
function sequence(poses, opts, n = 40) {
  Human.reset();
  const out = [];
  for (const p of poses) {
    let r = null;
    for (let i = 0; i < n; i++) r = Human.draw(ctx, p, Object.assign({ key: "q", cx: CX, groundY: GY, scale: SC, showGround: false }, opts));
    out.push(r);
  }
  return out;
}

const fails = [];
const check = (ok, msg) => { ok ? console.log("  [ok]  " + msg) : fails.push(msg); };

console.log("FRONT VIEW — mirror mode (player moves right, avatar moves right)\n");
{
  const [mid, right, left, back0] = sequence(
    [pose(), pose({ dx: 0.30 }), pose({ dx: -0.30 }), pose()], { plane: "front" });
  check(right.head[0] > mid.head[0] + 20, `TEST 1  patient moves to THEIR RIGHT -> avatar moves screen RIGHT (${(right.head[0]-mid.head[0]).toFixed(0)} px)`);
  check(left.head[0] < mid.head[0] - 20, `TEST 2  patient moves to THEIR LEFT  -> avatar moves screen LEFT  (${(left.head[0]-mid.head[0]).toFixed(0)} px)`);

  const rr = settle(pose({ raise: "Right" }), { plane: "front" });
  const ll = settle(pose({ raise: "Left" }), { plane: "front" });
  const base = settle(pose(), { plane: "front" });
  check(rr.handR[1] < base.handR[1] - 40 && Math.abs(rr.handL[1] - base.handL[1]) < 15,
        `TEST 3  patient raises RIGHT hand -> avatar's RIGHT hand rises, left unchanged`);
  check(ll.handL[1] < base.handL[1] - 40 && Math.abs(ll.handR[1] - base.handR[1]) < 15,
        `TEST 4  patient raises LEFT hand  -> avatar's LEFT hand rises, right unchanged`);
  check(rr.handR[0] > rr.handL[0], `        anatomical RIGHT hand stays on the screen-right side (not swapped)`);
  check(Math.abs(back0.head[0] - mid.head[0]) < 3,
        `TEST 5  returning to neutral returns the avatar to neutral (${Math.abs(back0.head[0]-mid.head[0]).toFixed(1)} px off)`);
}

console.log("\nSIDE VIEW — the avatar must face the action\n");
{
  // Toe is forward of the ankle; facing right means the toe is further right.
  const r = settle(pose(), { plane: "side", facing: 1 });
  check(r.footR[0] > r.head[0], `avatar faces screen RIGHT by default, toward where games place the action`);
  const l = settle(pose(), { plane: "side", facing: -1 });
  check(l.footR[0] < l.head[0], `facing: -1 turns the whole body to face screen LEFT`);
}

console.log("\nMIRROR SETTING must swap left/right WITHOUT turning the body around\n");
{
  const a = settle(pose(), { plane: "side", facing: 1, mirror: 1 });
  const b = settle(pose(), { plane: "side", facing: 1, mirror: -1 });
  check(Math.sign(a.footR[0] - a.head[0]) === Math.sign(b.footR[0] - b.head[0]),
        `flipping mirror in a SIDE view does not reverse which way the avatar faces`);
  const [, fa] = sequence([pose(), pose({ dx: 0.3 })], { plane: "front", mirror: 1 });
  const [, fb] = sequence([pose(), pose({ dx: 0.3 })], { plane: "front", mirror: -1 });
  check(Math.sign(fa.head[0] - CX) !== Math.sign(fb.head[0] - CX),
        `flipping mirror in a FRONT view does swap left/right, which is its job`);
}

console.log();
if (fails.length) { console.error("  [FAIL]\n" + fails.map(f => "    - " + f).join("\n")); process.exit(1); }
console.log("  [ok]  orientation correct: faces the action, anatomy never swapped.");
