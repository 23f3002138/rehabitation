#!/usr/bin/env node
/* render_avatar.js - render the avatar to a PNG so you can LOOK at it.
 *
 * Checking the avatar by eye normally means starting the server, opening a
 * browser and standing in front of a sensor. This draws the real human.js
 * against synthetic poses and writes a contact sheet instead, which is how the
 * bowtie torso, the unpainted joints and the floating feet were each found.
 *
 *     npm install canvas        # one-off, dev only
 *     node tools/render_avatar.js
 *
 * Writes avatar_preview.png in the project root.
 */
let createCanvas;
try { ({ createCanvas } = require("canvas")); }
catch (e) {
  console.log("  [skip] node-canvas not installed - run: npm install canvas");
  process.exit(0);
}
const fs = require("fs");
const path = require("path");
const WEB = path.join(__dirname, "..", "web");
const OUT = path.join(__dirname, "..", "avatar_preview.png");
global.GAME_W = 1280; global.GAME_H = 720;
global.performance = { now: () => Date.now() };
eval(fs.readFileSync(path.join(WEB, "human.js"), "utf8") + "\nglobal.Human = Human;");

// A realistic standing skeleton (metres, +y up, ~2.5 m from sensor).
function pose(p = {}) {
  const {armR = 0, armL = 0, kneeBend = 0, lean = 0} = p;
  const H = 1.75, B = Human.BODY;
  const hip = B.hipH * H, sh = B.shoulderH * H;
  const j = {};
  j.SpineBase = [0, hip, 2.5];
  j.SpineShoulder = [lean * 0.1, sh, 2.5];
  j.Head = [lean * 0.14, B.headTop * H - 0.06, 2.5];
  j.Neck = [lean * 0.12, sh + 0.07, 2.5];
  j.HipLeft = [-0.09, hip, 2.5]; j.HipRight = [0.09, hip, 2.5];
  j.ShoulderLeft = [-0.20, sh, 2.5]; j.ShoulderRight = [0.20, sh, 2.5];
  // a = abduction (frontal plane), f = flexion (sagittal plane, forward +)
  const arm = (s, a, f) => {
    f = f || 0;
    const sx = s * 0.20;
    const ux = Math.sin(a) * s, uy = -Math.cos(a) * Math.cos(f), uz = -Math.sin(f);
    const e = [sx + ux * 0.33, sh + uy * 0.33, 2.5 + uz * 0.33];
    const w = [e[0] + ux * 0.26, e[1] + uy * 0.26, e[2] + uz * 0.26];
    return [e, w, [w[0] + ux * 0.10, w[1] + uy * 0.10, w[2] + uz * 0.10]];
  };
  const [el, wl, hl] = arm(-1, armL, p.flexL); const [er, wr, hr] = arm(1, armR, p.flexR);
  j.ElbowLeft = el; j.WristLeft = wl; j.HandLeft = hl;
  j.ElbowRight = er; j.WristRight = wr; j.HandRight = hr;
  const kY = B.kneeH * H + kneeBend * 0.10, aY = B.ankleH * H;
  j.KneeLeft = [-0.10, kY, 2.5 + kneeBend * 0.10];
  j.KneeRight = [0.10, kY, 2.5 + kneeBend * 0.10];
  j.AnkleLeft = [-0.11, aY, 2.5]; j.AnkleRight = [0.11, aY, 2.5];
  j.FootLeft = [-0.11, 0.02, 2.42]; j.FootRight = [0.11, 0.02, 2.42];
  return j;
}

const scenes = [
  ["front: standing",    {}, "front"],
  ["front: arm raised",  { armR: 2.0 }, "front"],
  ["SIDE: arms swung",   { flexR: 1.2, flexL: -0.5 }, "side"],
  ["SIDE: reach forward",{ flexR: 1.5, flexL: 0.2, kneeBend: -1.0 }, "side"],
  ["SIDE: arms down",    {}, "side"],
];
const W = 340, H = 560;
const canvas = createCanvas(W * scenes.length, H);
const ctx = canvas.getContext("2d");
ctx.fillStyle = "#dbeafe"; ctx.fillRect(0, 0, canvas.width, H);
// floor band so we can see grounding
ctx.fillStyle = "#bbf7d0"; ctx.fillRect(0, H - 90, canvas.width, 90);
ctx.strokeStyle = "#16a34a"; ctx.lineWidth = 2;
ctx.beginPath(); ctx.moveTo(0, H - 90); ctx.lineTo(canvas.width, H - 90); ctx.stroke();

scenes.forEach(([label, p, plane], i) => {
  const ox = i * W;
  ctx.save(); ctx.translate(ox, 0);
  global.GAME_W = W; global.GAME_H = H;
  Human.reset();
  // settle the filters
  for (let k = 0; k < 30; k++) Human.draw(ctx, pose(p), { key: "s" + i, cx: W/2, groundY: H - 90, scale: 300, plane: plane, showGround: false });
  ctx.clearRect(0,0,W,H);
  ctx.fillStyle = "#dbeafe"; ctx.fillRect(0,0,W,H-90);
  ctx.fillStyle = "#bbf7d0"; ctx.fillRect(0,H-90,W,90);
  ctx.strokeStyle="#16a34a"; ctx.lineWidth=2; ctx.beginPath(); ctx.moveTo(0,H-90); ctx.lineTo(W,H-90); ctx.stroke();
  const r = Human.draw(ctx, pose(p), { key: "s" + i, cx: W/2, groundY: H - 90, scale: 300, plane: plane });
  ctx.fillStyle = "#0f172a"; ctx.font = "bold 18px sans-serif"; ctx.textAlign = "center";
  ctx.fillText(label, W/2, 28);
  ctx.restore();
  if (r && r.footL) console.log(`${label.padEnd(20)} toeY=${r.footL[1].toFixed(1)}  groundY=${H-90}  gap=${(r.footL[1]-(H-90)).toFixed(1)}px`);
});
fs.writeFileSync(OUT, canvas.toBuffer("image/png"));
console.log("wrote avatar_preview.png");
