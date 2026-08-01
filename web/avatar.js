/* ================================================================
   avatar.js — shared 2.5D rendering toolkit used by every game.
   Provides:
     - floor()/groundScene()   perspective ground with converging grid
     - seg()/ballJoint()       wooden-mannequin capsule limb drawing
     - headShape()             head shape with 3D turn/pitch/tilt indicators
     - solveIK2()              2-bone inverse kinematics
     - personAngles()          mannequin posed by EXPLICIT joint angles (front/side/iso)
     - sideFigure()            standing/seated mannequin in true side profile
     - trackedFigure()         mannequin posed directly from live Kinect joints (front, side, iso)
     - angleGauge()            visual ROM arc gauge overlay for therapeutic target feedback
     - Diff                    shared difficulty multiplier
   ================================================================ */

const Diff = { level: 1, mul: 1 };   // updated once per frame by app.js

function lighten(hex, pct) {
  hex = String(hex).replace("#", "");
  if (hex.length === 3) hex = hex.split("").map(c => c + c).join("");
  const num = parseInt(hex, 16);
  if (isNaN(num)) return hex;
  let r = (num >> 16) + pct, g = ((num >> 8) & 0xff) + pct, b = (num & 0xff) + pct;
  r = Math.min(255, Math.max(0, r)); g = Math.min(255, Math.max(0, g)); b = Math.min(255, Math.max(0, b));
  return `rgb(${r},${g},${b})`;
}

/* ---------------- perspective floor ---------------- */
function floor(ctx, opts = {}) {
  const o = Object.assign({
    color1: "#dbeafe", color2: "#93c5fd", horizonY: 250, lanes: 9, rungs: 6,
  }, opts);
  const g = ctx.createLinearGradient(0, o.horizonY, 0, GAME_H);
  g.addColorStop(0, o.color1); g.addColorStop(1, o.color2);
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(GAME_W * 0.5 - 30, o.horizonY);
  ctx.lineTo(GAME_W * 0.5 + 30, o.horizonY);
  ctx.lineTo(GAME_W + 420, GAME_H);
  ctx.lineTo(-420, GAME_H);
  ctx.closePath(); ctx.fill();

  ctx.strokeStyle = "rgba(255,255,255,.30)"; ctx.lineWidth = 2;
  for (let i = -o.lanes; i <= o.lanes; i++) {
    const topX = GAME_W / 2 + i * 7;
    const botX = GAME_W / 2 + i * (GAME_W / (o.lanes * 0.95));
    ctx.beginPath(); ctx.moveTo(topX, o.horizonY); ctx.lineTo(botX, GAME_H); ctx.stroke();
  }
  for (let d = 1; d <= o.rungs; d++) {
    const f = Math.pow(d / o.rungs, 1.6);
    const yy = o.horizonY + (GAME_H - o.horizonY) * f;
    const half = 40 + GAME_W * f * 0.56;
    ctx.beginPath(); ctx.moveTo(GAME_W / 2 - half, yy); ctx.lineTo(GAME_W / 2 + half, yy); ctx.stroke();
  }
  const glow = ctx.createLinearGradient(0, o.horizonY - 60, 0, o.horizonY + 40);
  glow.addColorStop(0, "rgba(255,255,255,0)"); glow.addColorStop(1, "rgba(255,255,255,.35)");
  ctx.fillStyle = glow; ctx.fillRect(0, o.horizonY - 60, GAME_W, 100);
}

function skyBase(ctx, top, bottom) {
  const g = ctx.createLinearGradient(0, 0, 0, GAME_H);
  g.addColorStop(0, top); g.addColorStop(1, bottom);
  ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);
}

function groundScene(ctx, skyTop, floorColor1, floorColor2, opts) {
  skyBase(ctx, skyTop, floorColor1);
  floor(ctx, Object.assign({ color1: floorColor1, color2: floorColor2 }, opts));
}

function perspectivePosts(ctx, emojiCh, count = 6, horizonY = 250, spread = 0.92) {
  for (let side = -1; side <= 1; side += 2)
    for (let d = 1; d <= count; d++) {
      const f = Math.pow(d / count, 1.5);
      const yy = horizonY + (GAME_H - horizonY) * f;
      const xx = GAME_W / 2 + side * (40 + GAME_W * f * spread * 0.56);
      emoji(ctx, emojiCh, xx, yy - 20 * (1 - f), 16 + 70 * f);
    }
}

/* ---------------- mannequin primitives ---------------- */
const WOOD_LIGHT = "#f5d0a9";
const WOOD_MID = "#d9a066";
const WOOD_DARK = "#9c6332";
const JOINT_COL = "#3d2516";

function seg(ctx, x1, y1, x2, y2, w) {
  const ang = Math.atan2(y2 - y1, x2 - x1);
  const len = Math.hypot(x2 - x1, y2 - y1) || 0.01;
  ctx.save();
  ctx.translate(x1, y1); ctx.rotate(ang);
  const g = ctx.createLinearGradient(0, -w / 2, 0, w / 2);
  g.addColorStop(0, WOOD_DARK); g.addColorStop(0.40, WOOD_LIGHT); g.addColorStop(1, WOOD_MID);
  ctx.fillStyle = g;
  rr(ctx, 0, -w / 2, len, w, w / 2); ctx.fill();
  ctx.strokeStyle = "rgba(0,0,0,.22)"; ctx.lineWidth = 1.5; ctx.stroke();
  ctx.restore();
}

function ballJoint(ctx, x, y, r = 8) {
  ctx.fillStyle = JOINT_COL;
  ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
  ctx.fillStyle = "rgba(255,255,255,.32)";
  ctx.beginPath(); ctx.arc(x - r * 0.3, y - r * 0.3, r * 0.35, 0, 7); ctx.fill();
}

/**
 * Head shape with 3D orientation: turn (yaw), tilt (roll), pitch (nod).
 */
function headShape(ctx, x, y, r, turn = 0, tilt = 0, pitch = 0) {
  const tn = Math.max(-1, Math.min(1, turn));
  const pt = Math.max(-1, Math.min(1, pitch));
  ctx.save(); ctx.translate(x, y); ctx.rotate(tilt + pt * 0.60);
  
  const g = ctx.createRadialGradient(-r * 0.3, -r * 0.3, r * 0.2, 0, 0, r);
  g.addColorStop(0, WOOD_LIGHT); g.addColorStop(1, WOOD_MID);
  ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, r, 0, 7); ctx.fill();
  ctx.strokeStyle = "rgba(0,0,0,.20)"; ctx.lineWidth = 1.8; ctx.stroke();
  
  const nx = tn * r * 0.62;
  const ny = r * 0.10 + pt * r * 0.35;
  ctx.fillStyle = JOINT_COL;
  ctx.beginPath(); ctx.arc(nx, ny, r * 0.14, 0, 7); ctx.fill();            // Nose
  
  const eyeY = -r * 0.16 + pt * r * 0.30;
  const eo = r * 0.32;
  for (const ex of [-eo, eo]) {
    const px = nx * 0.65 + ex * (1 - Math.abs(tn) * 0.45);
    if (Math.abs(px) < r * 0.88) {
      ctx.beginPath(); ctx.arc(px, eyeY, r * 0.10, 0, 7); ctx.fill();
      ctx.fillStyle = "rgba(255,255,255,.6)";
      ctx.beginPath(); ctx.arc(px - 1.5, eyeY - 1.5, r * 0.04, 0, 7); ctx.fill();
      ctx.fillStyle = JOINT_COL;
    }
  }
  ctx.restore();
}

function shadowAt(ctx, x, y, w) {
  ctx.fillStyle = "rgba(15,23,42,.22)";
  ctx.beginPath(); ctx.ellipse(x, y, w, w * 0.28, 0, 0, 7); ctx.fill();
}

const dirDown = (a) => [Math.sin(a), Math.cos(a)];

function solveIK2(ox, oy, tx, ty, lenA, lenB, bend = 1) {
  let dx = tx - ox, dy = ty - oy;
  let d = Math.hypot(dx, dy) || 0.01;
  d = Math.min(d, lenA + lenB - 0.5);
  d = Math.max(d, Math.abs(lenA - lenB) + 0.5);
  const base = Math.atan2(dy, dx);
  const cosA = Math.max(-1, Math.min(1, (lenA * lenA + d * d - lenB * lenB) / (2 * lenA * d)));
  const off = Math.acos(cosA);
  const shoulderA = base + bend * off;
  const mx = ox + Math.cos(shoulderA) * lenA, my = oy + Math.sin(shoulderA) * lenA;
  return { mx, my, ex: tx, ey: ty };
}

function ikLimb(ctx, ox, oy, tx, ty, lenA, lenB, w, bend) {
  const { mx, my, ex, ey } = solveIK2(ox, oy, tx, ty, lenA, lenB, bend);
  seg(ctx, ox, oy, mx, my, w);
  seg(ctx, mx, my, ex, ey, w * 0.82);
  ballJoint(ctx, ox, oy, w * 0.5);
  ballJoint(ctx, mx, my, w * 0.42);
  ballJoint(ctx, ex, ey, w * 0.34);
}

function reachArm(ctx, ox, oy, tx, ty, w, bend = 1) {
  const d = Math.hypot(tx - ox, ty - oy) || 0.01;
  ikLimb(ctx, ox, oy, tx, ty, d * 0.53, d * 0.53, w, bend);
}

function drawLimb2(ctx, ox, oy, aUpper, aLower, lenUpper, lenLower, w) {
  const [dx1, dy1] = dirDown(aUpper);
  const mx = ox + dx1 * lenUpper, my = oy + dy1 * lenUpper;
  const [dx2, dy2] = dirDown(aLower);
  const ex = mx + dx2 * lenLower, ey = my + dy2 * lenLower;
  seg(ctx, ox, oy, mx, my, w);
  seg(ctx, mx, my, ex, ey, w * 0.82);
  ballJoint(ctx, ox, oy, w * 0.5);
  ballJoint(ctx, mx, my, w * 0.42);
  ballJoint(ctx, ex, ey, w * 0.36);
  return { x: ex, y: ey };
}

/**
 * standingFigure — Front view standing mannequin.
 */
function standingFigure(ctx, shoulderX, shoulderY, scale, opts) {
  const o = Object.assign({ lean: 0, legSpread: 16, legLen: 76, legBend: 0.05, headTilt: null, headTurn: 0, headPitch: 0 }, opts || {});
  const S = scale, hipX = shoulderX - Math.sin(o.lean) * 96 * S, hipY = shoulderY + Math.cos(o.lean) * 96 * S;
  shadowAt(ctx, hipX, hipY + o.legLen * S * 1.05, 46 * S);
  drawLimb2(ctx, hipX - o.legSpread * S, hipY, o.legBend, o.legBend, o.legLen * S * 0.53, o.legLen * S * 0.5, 17 * S);
  drawLimb2(ctx, hipX + o.legSpread * S, hipY, -o.legBend, -o.legBend, o.legLen * S * 0.53, o.legLen * S * 0.5, 17 * S);
  ctx.save(); ctx.translate(hipX, hipY); ctx.rotate(o.lean);
  const torsoLen = 96 * S;
  const g = ctx.createLinearGradient(-24 * S, -torsoLen, 24 * S, 0);
  g.addColorStop(0, WOOD_DARK); g.addColorStop(0.5, WOOD_LIGHT); g.addColorStop(1, WOOD_MID);
  ctx.fillStyle = g; rr(ctx, -24 * S, -torsoLen, 48 * S, torsoLen, 18 * S); ctx.fill();
  ctx.strokeStyle = "rgba(0,0,0,.16)"; ctx.stroke();
  ctx.restore();
  const tilt = o.headTilt == null ? o.lean * 0.4 : o.headTilt;
  headShape(ctx, shoulderX, shoulderY - 28 * S, 26 * S, o.headTurn, tilt, o.headPitch);
  return { hipX, hipY };
}

/**
 * sideFigure — PURE SIDE PROFILE Mannequin (facing right or left).
 * Ideal for Elbow Flexion, Knee Flexion, Shoulder Flexion, and Hip Flexion!
 */
function sideFigure(ctx, hipX, hipY, scale, opts) {
  const o = Object.assign({
    facing: 1,               // 1 right, -1 left
    torsoLean: 0,
    armUpper: 0.05, armLower: 0.05,  // arm angle from down (radians)
    thighAngle: 0.05, shankAngle: 0.05, // leg angle
    headPitch: 0, headTurn: 0.85,    // facing side profile
    seated: false,
  }, opts || {});

  const S = scale;
  const torsoLen = 96 * S, upperLen = 60 * S, lowerLen = 56 * S;
  const legLen = 80 * S;

  shadowAt(ctx, hipX + o.facing * 15 * S, hipY + (o.seated ? 110 : 155) * S, 45 * S);

  const shX = hipX - Math.sin(o.torsoLean) * torsoLen;
  const shY = hipY - Math.cos(o.torsoLean) * torsoLen;

  // 1. Far arm (resting behind torso)
  drawLimb2(ctx, shX - o.facing * 8 * S, shY + 4 * S, 0.05, 0.05, upperLen * 0.9, lowerLen * 0.9, 13 * S);

  // 2. Far leg (behind)
  if (o.seated) {
    const kx = hipX + o.facing * 65 * S, ky = hipY + 10 * S;
    seg(ctx, hipX, hipY, kx, ky, 18 * S);
    seg(ctx, kx, ky, kx + o.facing * 10 * S, ky + 70 * S, 16 * S);
  } else {
    drawLimb2(ctx, hipX - o.facing * 10 * S, hipY, o.thighAngle + 0.08, o.shankAngle + 0.08, legLen * 0.55, legLen * 0.5, 17 * S);
  }

  // 3. Torso slab (side profile)
  seg(ctx, hipX, hipY, shX, shY, 34 * S);
  ballJoint(ctx, hipX, hipY, 16 * S);
  ballJoint(ctx, shX, shY, 15 * S);

  // 4. Near leg (in front)
  if (o.seated) {
    const kx = hipX + o.facing * 75 * S, ky = hipY + 12 * S;
    const ax = kx + o.facing * Math.sin(o.shankAngle) * 68 * S;
    const ay = ky + Math.cos(o.shankAngle) * 68 * S;
    seg(ctx, hipX + o.facing * 6 * S, hipY, kx, ky, 22 * S);
    seg(ctx, kx, ky, ax, ay, 19 * S);
    ballJoint(ctx, kx, ky, 12 * S); ballJoint(ctx, ax, ay, 10 * S);
    emoji(ctx, "👟", ax + 6 * S, ay + 4 * S, 28 * S);
  } else {
    drawLimb2(ctx, hipX + o.facing * 8 * S, hipY, o.thighAngle, o.shankAngle, legLen * 0.55, legLen * 0.5, 19 * S);
  }

  // 5. Near working arm (drawn on top in crisp side profile)
  const armEnd = drawLimb2(ctx, shX + o.facing * 8 * S, shY + 4 * S, o.armUpper, o.armLower, upperLen, lowerLen, 16 * S);

  // 6. Head in side profile
  headShape(ctx, shX, shY - 26 * S, 26 * S, o.facing * o.headTurn, o.torsoLean * 0.3, o.facing * o.headPitch);

  return { shoulderX: shX, shoulderY: shY, handX: armEnd.x, handY: armEnd.y };
}

function profileSeatedLeg(ctx, hipX, hipY, p) {
  shadowAt(ctx, hipX + 40, hipY + 150, 90);
  const thighLen = 118, shankLen = 112;
  const kneeX = hipX + thighLen, kneeY = hipY + 6;
  const shankAng = (-0.05) + p * (Math.PI * 0.62);
  const ankX = kneeX + shankLen * Math.cos(shankAng);
  const ankY = kneeY + shankLen * Math.sin(shankAng);

  // Far leg
  seg(ctx, hipX - 6, hipY + 6, hipX + 70, hipY + 120, 20);
  seg(ctx, hipX + 70, hipY + 120, hipX + 60, hipY + 210, 18);
  // Near leg
  seg(ctx, hipX, hipY, kneeX, kneeY, 24);
  seg(ctx, kneeX, kneeY, ankX, ankY, 21);
  ballJoint(ctx, hipX, hipY, 14);
  ballJoint(ctx, kneeX, kneeY, 12);
  ballJoint(ctx, ankX, ankY, 10);
  emoji(ctx, "👟", ankX + 8, ankY + 6, 34);

  // Torso
  const shX = hipX - 34, shY = hipY - 150;
  seg(ctx, hipX, hipY, shX, shY, 40);
  ballJoint(ctx, shX, shY, 14);
  seg(ctx, shX + 6, shY + 18, kneeX - 26, kneeY - 40, 15);
  headShape(ctx, shX - 6, shY - 30, 26, 0.85, 0, 0);
}

function personAngles(ctx, opts) {
  const o = Object.assign({
    scale: 1, torsoLean: 0, facing: 1,
    lShoulder: 0.12, lElbow: 0.12, rShoulder: -0.12, rElbow: -0.12,
    lHip: 0.05, lKnee: 0.05, rHip: -0.05, rKnee: -0.05,
    headTurn: 0, headTilt: 0, headPitch: 0,
    hipX: GAME_W / 2, hipY: GAME_H - 220,
  }, opts);
  const S = o.scale, hx = o.hipX, hy = o.hipY;
  const torsoLen = 96 * S, upperLen = 62 * S, lowerLen = 58 * S, legLen = 78 * S;

  shadowAt(ctx, hx, hy + legLen * 1.05, 48 * S);

  drawLimb2(ctx, hx - 15 * S, hy, o.lHip, o.lKnee, legLen * 0.55, legLen * 0.5, 17 * S);
  drawLimb2(ctx, hx + 15 * S, hy, o.rHip, o.rKnee, legLen * 0.55, legLen * 0.5, 17 * S);

  ctx.save(); ctx.translate(hx, hy); ctx.rotate(o.torsoLean);
  const shX = 0, shY = -torsoLen;
  const g = ctx.createLinearGradient(-24 * S, shY, 24 * S, 0);
  g.addColorStop(0, WOOD_DARK); g.addColorStop(0.5, WOOD_LIGHT); g.addColorStop(1, WOOD_MID);
  ctx.fillStyle = g;
  rr(ctx, -24 * S, shY, 48 * S, torsoLen, 18 * S); ctx.fill();
  ctx.strokeStyle = "rgba(0,0,0,.16)"; ctx.stroke();
  ctx.restore();

  const cosL = Math.cos(o.torsoLean), sinL = Math.sin(o.torsoLean);
  const shWX = hx + shX * cosL - shY * sinL, shWY = hy + shX * sinL + shY * cosL;

  drawLimb2(ctx, shWX - 24 * S, shWY + 6 * S, o.lShoulder, o.lElbow, upperLen, lowerLen, 15 * S);
  drawLimb2(ctx, shWX + 24 * S, shWY + 6 * S, o.rShoulder, o.rElbow, upperLen, lowerLen, 15 * S);

  headShape(ctx, shWX, shWY - 30 * S, 26 * S, o.headTurn, o.headTilt + o.torsoLean * 0.4, o.headPitch);

  return { shoulderX: shWX, shoulderY: shWY };
}

function solveIK2(ox, oy, tx, ty, lenA, lenB, bend) {
  let dx = tx - ox, dy = ty - oy;
  let d = Math.hypot(dx, dy) || 0.01;
  d = Math.min(d, lenA + lenB - 0.5);
  d = Math.max(d, Math.abs(lenA - lenB) + 0.5);
  const base = Math.atan2(dy, dx);
  const cosA = Math.max(-1, Math.min(1, (lenA * lenA + d * d - lenB * lenB) / (2 * lenA * d)));
  const off = Math.acos(cosA);
  const shoulderA = base + bend * off;
  const mx = ox + Math.cos(shoulderA) * lenA, my = oy + Math.sin(shoulderA) * lenA;
  return { mx, my, ex: tx, ey: ty };
}

function personIK(ctx, opts) {
  const o = Object.assign({ scale: 1, lean: 0 }, opts);
  const S = o.scale;
  const hipY = o.groundY - 96 * S, hipX = o.x;
  const upperLen = 62 * S, lowerLen = 60 * S;
  const legUpper = 46 * S, legLower = 44 * S;

  shadowAt(ctx, hipX, o.groundY, 50 * S);

  const lFoot = o.footL || { x: hipX - 22 * S, y: o.groundY };
  const rFoot = o.footR || { x: hipX + 22 * S, y: o.groundY };
  ikLimb(ctx, hipX - 15 * S, hipY + 4 * S, lFoot.x, lFoot.y, legUpper, legLower, 18 * S, -1);
  ikLimb(ctx, hipX + 15 * S, hipY + 4 * S, rFoot.x, rFoot.y, legUpper, legLower, 18 * S, 1);

  const lean = Math.max(-0.5, Math.min(0.5, o.lean));
  ctx.save(); ctx.translate(hipX, hipY); ctx.rotate(lean);
  const torsoLen = 92 * S;
  const g = ctx.createLinearGradient(-24 * S, -torsoLen, 24 * S, 0);
  g.addColorStop(0, WOOD_DARK); g.addColorStop(0.5, WOOD_LIGHT); g.addColorStop(1, WOOD_MID);
  ctx.fillStyle = g;
  rr(ctx, -24 * S, -torsoLen, 48 * S, torsoLen, 18 * S); ctx.fill();
  ctx.strokeStyle = "rgba(0,0,0,.16)"; ctx.stroke();
  ctx.restore();
  const cosL = Math.cos(lean), sinL = Math.sin(lean);
  const shX = hipX - torsoLen * sinL, shY = hipY - torsoLen * cosL;

  const lHand = o.handL || { x: shX - 26 * S, y: shY + 90 * S };
  const rHand = o.handR || { x: shX + 26 * S, y: shY + 90 * S };
  ikLimb(ctx, shX - 24 * S, shY + 8 * S, lHand.x, lHand.y, upperLen, lowerLen, 15 * S, -1);
  ikLimb(ctx, shX + 24 * S, shY + 8 * S, rHand.x, rHand.y, upperLen, lowerLen, 15 * S, 1);

  headShape(ctx, shX, shY - 28 * S, 26 * S, lean * 0.5, lean * 0.3, 0);
  return { shoulderX: shX, shoulderY: shY };
}

/**
 * trackedFigure — draws the wooden mannequin DIRECTLY from live tracked joints.
 * Supports planes: "front", "side", "iso".
 */
const FIG_BONES = [
  ["SpineBase", "SpineMid"], ["SpineMid", "SpineShoulder"], ["SpineShoulder", "Neck"],
  ["SpineShoulder", "ShoulderLeft"], ["ShoulderLeft", "ElbowLeft"], ["ElbowLeft", "WristLeft"], ["WristLeft", "HandLeft"],
  ["SpineShoulder", "ShoulderRight"], ["ShoulderRight", "ElbowRight"], ["ElbowRight", "WristRight"], ["WristRight", "HandRight"],
  ["SpineBase", "HipLeft"], ["HipLeft", "KneeLeft"], ["KneeLeft", "AnkleLeft"], ["AnkleLeft", "FootLeft"],
  ["SpineBase", "HipRight"], ["HipRight", "KneeRight"], ["KneeRight", "AnkleRight"], ["AnkleRight", "FootRight"],
];

function trackedFigure(ctx, J, opts) {
  if (!J || !J.SpineBase) return null;
  const o = Object.assign({ cx: GAME_W / 2, groundY: GAME_H - 110, scale: 250, plane: "front", mirror: -1, headTurn: null, headPitch: null, headTilt: null }, opts || {});
  const sc = o.scale, base = J.SpineBase;
  
  let floorY = base[1] - 0.95;
  for (const f of ["FootLeft", "FootRight", "AnkleLeft", "AnkleRight"])
    if (J[f]) floorY = Math.min(floorY, J[f][1]);

  const horiz = (j) => {
    if (o.plane === "side") return -(j[2] - base[2]);
    if (o.plane === "iso") return o.mirror * (j[0] - base[0]) * 0.85 + (base[2] - j[2]) * 0.65;
    return o.mirror * (j[0] - base[0]);
  };

  const P = (name) => {
    const j = J[name]; if (!j) return null;
    return [o.cx + horiz(j) * sc, o.groundY - (j[1] - floorY) * sc];
  };

  shadowAt(ctx, o.cx, o.groundY, 0.42 * sc);
  
  const sb = P("SpineBase"), ss = P("SpineShoulder");
  if (sb && ss) seg(ctx, sb[0], sb[1], ss[0], ss[1], 0.20 * sc);
  
  const W = 0.075 * sc;
  for (const [a, b] of FIG_BONES) {
    const pa = P(a), pb = P(b);
    if (pa && pb) seg(ctx, pa[0], pa[1], pb[0], pb[1], W);
  }
  for (const name of ["ShoulderLeft","ElbowLeft","WristLeft","ShoulderRight","ElbowRight","WristRight",
                       "HipLeft","KneeLeft","AnkleLeft","HipRight","KneeRight","AnkleRight","SpineShoulder","SpineBase"]) {
    const p = P(name); if (p) ballJoint(ctx, p[0], p[1], W * 0.55);
  }
  const hd = P("Head");
  const turn = o.headTurn != null ? o.headTurn : (o.plane === "side" ? 0.85 : 0);
  const pitch = o.headPitch || 0;
  const tilt = o.headTilt || 0;
  if (hd) headShape(ctx, hd[0], hd[1], 0.11 * sc, turn, tilt, pitch);

  return {
    handL: P("HandLeft"), handR: P("HandRight"),
    footL: P("FootLeft"), footR: P("FootRight"), head: hd,
  };
}

/**
 * angleGauge — Visual ROM arc gauge overlay displaying live vs target joint angle.
 */
function angleGauge(ctx, cx, cy, r, currentAng, targetAng, labelText, opts = {}) {
  const cur = currentAng == null ? 0 : currentAng;
  const tgt = targetAng || 90;
  
  ctx.save();
  ctx.translate(cx, cy);

  ctx.strokeStyle = "rgba(255,255,255,.18)"; ctx.lineWidth = 12;
  ctx.beginPath(); ctx.arc(0, 0, r, Math.PI * 0.75, Math.PI * 2.25); ctx.stroke();

  const targetPct = Math.min(1.0, Math.max(0, tgt / 180));
  const tEnd = Math.PI * 0.75 + targetPct * Math.PI * 1.5;
  ctx.strokeStyle = "rgba(56,189,248,.35)"; ctx.lineWidth = 12;
  ctx.beginPath(); ctx.arc(0, 0, r, Math.PI * 0.75, tEnd); ctx.stroke();

  const curPct = Math.min(1.0, Math.max(0, Math.abs(cur) / 180));
  const cEnd = Math.PI * 0.75 + curPct * Math.PI * 1.5;
  ctx.strokeStyle = Math.abs(cur) >= tgt * 0.9 ? "#22c55e" : "#38bdf8"; ctx.lineWidth = 12;
  ctx.beginPath(); ctx.arc(0, 0, r, Math.PI * 0.75, cEnd); ctx.stroke();

  ctx.fillStyle = "#ffffff"; ctx.font = "800 24px Segoe UI"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(`${cur.toFixed(0)}°`, 0, -6);
  ctx.fillStyle = "#94a3b8"; ctx.font = "700 13px Segoe UI";
  ctx.fillText(`TARGET ${tgt.toFixed(0)}°`, 0, 18);
  if (labelText) {
    ctx.fillStyle = "#cbd5e1"; ctx.font = "600 12px Segoe UI";
    ctx.fillText(labelText, 0, r + 22);
  }

  ctx.restore();
}
