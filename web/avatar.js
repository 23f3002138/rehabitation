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

/**
 * sitToStandFigure — 2.5D side view of a chair rise (sit-to-stand).
 *
 * This is a functional TRANSFER, not a crunch. The movement, and what this
 * draws, follows the real sequence a therapist looks for:
 *
 *   1. seated, feet flat, shins vertical, thighs horizontal on the seat
 *   2. trunk leans FORWARD over the feet — the momentum-transfer phase
 *   3. hips lift off the seat and travel forward-and-up
 *   4. knees and hips extend together
 *   5. standing tall, trunk vertical again
 *
 * The feet stay planted throughout, so the knee angle is solved by 2-bone IK
 * from the fixed ankle to the travelling hip — exactly how the real joint
 * behaves, rather than being animated independently and drifting out of sync.
 *
 * p: 0 = seated, 1 = standing.
 */
function sitToStandFigure(ctx, ankleX, floorY, p, opts) {
  const o = Object.assign({ scale: 1, facing: 1, showChair: true }, opts || {});
  const S = o.scale, F = o.facing;
  const t = Math.max(0, Math.min(1, p));
  const smooth = (v) => v * v * (3 - 2 * v);

  const SHANK = 74 * S, THIGH = 76 * S, TORSO = 92 * S;
  const UPPER = 46 * S, FORE = 44 * S;

  /* ---------- hip travels from the seat to above the ankles ----------
     Both endpoints are derived from the ANKLE, not the floor. Measuring from
     the floor leaves the ankle's own offset in the chain, which silently
     shortens the leg: standing came out at 142 deg of knee extension instead
     of ~175, and seated at 80 instead of 90. */
  const ankleY = floorY - 8 * S;

  // Seated: shank vertical (knee directly above the ankle), thigh horizontal
  // on the seat — geometrically exactly 90 deg of knee flexion.
  const seatHipX = ankleX - F * THIGH;
  const seatHipY = ankleY - SHANK;
  // Standing: hip stacked over the ankle at ~full leg length. Kept a hair
  // under 1.0 so the IK never hits the straight-leg singularity.
  const standHipX = ankleX;
  const standHipY = ankleY - (SHANK + THIGH) * 0.997;

  // The hips do not move until the trunk has begun to lean — rising straight
  // up without that lean is the classic compensation, so the animation must
  // not model it as normal.
  const rise = smooth(Math.max(0, (t - 0.22) / 0.78));
  const hipX = seatHipX + (standHipX - seatHipX) * rise;
  const hipY = seatHipY + (standHipY - seatHipY) * rise;

  // Trunk lean is a hump: forward to transfer momentum, then upright.
  const lean = Math.sin(Math.PI * Math.min(1, t / 0.85)) * 0.60;

  /* ---------- chair (drawn behind; the patient rises off it) ---------- */
  if (o.showChair) {
    const sx = seatHipX - F * 46 * S, sw = F * 120 * S;
    const sy = seatHipY + 16 * S;
    ctx.fillStyle = "#334155";
    rr(ctx, Math.min(sx, sx + sw), sy, Math.abs(sw), 13 * S, 4 * S); ctx.fill();
    ctx.fillStyle = "#1e293b";
    rr(ctx, Math.min(sx, sx + sw) + 6 * S, sy + 13 * S, 12 * S, floorY - sy - 13 * S, 3 * S); ctx.fill();
    rr(ctx, Math.max(sx, sx + sw) - 18 * S, sy + 13 * S, 12 * S, floorY - sy - 13 * S, 3 * S); ctx.fill();
    // backrest, behind the patient
    rr(ctx, sx - F * 4 * S, sy - 96 * S, F * 13 * S, 100 * S, 4 * S); ctx.fill();
  }

  // floor line + contact shadow that tightens as they stand
  ctx.strokeStyle = "rgba(148,163,184,.35)"; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(ankleX - 260 * S, floorY); ctx.lineTo(ankleX + 200 * S, floorY); ctx.stroke();
  ctx.fillStyle = `rgba(2,6,23,${0.16 + rise * 0.14})`;
  ctx.beginPath();
  ctx.ellipse(ankleX + F * 6 * S, floorY + 3, (74 - rise * 26) * S, 10 * S, 0, 0, 7);
  ctx.fill();

  /* ---------- legs: ankle fixed, knee solved by IK ---------- */
  const knee = solveIK2(ankleX, ankleY, hipX, hipY, SHANK, THIGH, -F);

  const shade = (fn) => {
    ctx.save(); ctx.globalAlpha = 0.5; ctx.filter = "brightness(0.7)";
    fn(); ctx.filter = "none"; ctx.restore();
  };

  // far leg
  shade(() => {
    seg(ctx, ankleX - F * 9 * S, ankleY, knee.mx - F * 9 * S, knee.my, 19 * S);
    seg(ctx, knee.mx - F * 9 * S, knee.my, hipX - F * 9 * S, hipY, 21 * S);
  });

  /* ---------- torso ---------- */
  const shX = hipX - F * TORSO * Math.sin(lean);
  const shY = hipY - TORSO * Math.cos(lean);
  const headX = shX - F * 30 * S * Math.sin(lean);
  const headY = shY - 30 * S * Math.cos(lean);

  // far arm swings forward during the lean
  const swing = Math.sin(Math.PI * Math.min(1, t / 0.85));
  const elbFarX = shX + F * (16 + swing * 30) * S, elbFarY = shY + UPPER * 0.86;
  const hndFarX = elbFarX + F * (10 + swing * 26) * S, hndFarY = elbFarY + FORE * 0.82;
  shade(() => {
    seg(ctx, shX - F * 8 * S, shY + 6 * S, elbFarX, elbFarY, 12 * S);
    seg(ctx, elbFarX, elbFarY, hndFarX, hndFarY, 11 * S);
  });

  seg(ctx, hipX, hipY, shX, shY, 34 * S);
  ballJoint(ctx, hipX, hipY, 15 * S);
  ballJoint(ctx, shX, shY, 14 * S);

  /* ---------- near leg (on top) ---------- */
  seg(ctx, ankleX, ankleY, knee.mx, knee.my, 21 * S);
  seg(ctx, knee.mx, knee.my, hipX, hipY, 24 * S);
  ballJoint(ctx, knee.mx, knee.my, 13 * S);
  ballJoint(ctx, ankleX, ankleY, 11 * S);
  emoji(ctx, "👟", ankleX + F * 12 * S, floorY - 4 * S, 32 * S);

  /* ---------- head, looking where they are going ---------- */
  headShape(ctx, headX, headY, 25 * S, F * 0.85, 0, F * (lean * 0.5));

  /* ---------- near arm ---------- */
  const elbX = shX + F * (18 + swing * 34) * S, elbY = shY + UPPER * 0.82;
  const hndX = elbX + F * (12 + swing * 30) * S, hndY = elbY + FORE * 0.80;
  seg(ctx, shX + F * 8 * S, shY + 6 * S, elbX, elbY, 13 * S);
  seg(ctx, elbX, elbY, hndX, hndY, 12 * S);
  ballJoint(ctx, elbX, elbY, 9 * S);

  return {
    hip: [hipX, hipY], knee: [knee.mx, knee.my], shoulder: [shX, shY],
    head: [headX, headY], ankle: [ankleX, ankleY],
    lean, rise,
    // knee angle in degrees, so the game can show the same number the engine
    // is scoring the patient on
    kneeAngle: (() => {
      const a = Math.atan2(ankleY - knee.my, ankleX - knee.mx);
      const b = Math.atan2(hipY - knee.my, hipX - knee.mx);
      let d = Math.abs(a - b) * 180 / Math.PI;
      return d > 180 ? 360 - d : d;
    })(),
    phase: t < 0.05 ? "seated" : rise < 0.06 ? "lean forward"
         : t < 0.92 ? "rising" : "standing",
  };
}

/**
 * sitUpFigure — 2.5D side view of a trunk curl (sit-up) performed on a mat.
 *
 * sideFigure() is built for a STANDING mannequin; leaning it over produces a
 * person toppling sideways, not someone curling up off the floor. A sit-up
 * needs its own geometry:
 *
 *   - the pelvis stays anchored on the mat and does not travel
 *   - the knees are flexed with the feet planted
 *   - the spine CURLS: the thoracic segment flexes first and the lumbar last,
 *     which is the actual movement sequence (chin tuck -> shoulders -> trunk)
 *   - the head keeps a chin tuck relative to the chest
 *
 * Depth is faked properly for 2.5D: the far arm and far leg are drawn first in
 * a darkened pass, the near limbs on top, and the mat is a perspective
 * trapezoid with a contact shadow that shortens as the torso lifts.
 *
 * p: 0 = lying supine, 1 = fully curled up.
 */
function sitUpFigure(ctx, hipX, matY, p, opts) {
  const o = Object.assign({ scale: 1, facing: 1, showMat: true }, opts || {});
  const S = o.scale, F = o.facing;          // F = +1 -> knees to the right
  const t = Math.max(0, Math.min(1, p));

  const LUMBAR = 34 * S, THORAX = 34 * S, NECK = 22 * S;
  const THIGH = 62 * S, SHANK = 58 * S;
  const UPPER = 42 * S, FORE = 40 * S;

  const hy = matY - 16 * S;                 // pelvis sits just above the mat

  /* ---------- mat, drawn with perspective depth ---------- */
  if (o.showMat) {
    const w = 250 * S, d = 30 * S;
    ctx.fillStyle = "#0f172a";
    ctx.beginPath();
    ctx.moveTo(hipX - w * F, matY);
    ctx.lineTo(hipX + w * 0.72 * F, matY);
    ctx.lineTo(hipX + w * 0.72 * F - d * F, matY + d * 0.7);
    ctx.lineTo(hipX - w * F - d * F, matY + d * 0.7);
    ctx.closePath(); ctx.fill();
    ctx.fillStyle = "#1e293b";
    rr(ctx, hipX - w * F - (F > 0 ? 0 : 0), matY - 10 * S,
       w * 1.72 * F, 12 * S, 6 * S); ctx.fill();
  }

  // contact shadow: tight when lying, small when curled up
  ctx.fillStyle = `rgba(2,6,23,${0.30 - t * 0.14})`;
  ctx.beginPath();
  ctx.ellipse(hipX - 40 * S * F * (1 - t), matY - 2,
              (110 - t * 52) * S, 11 * S, 0, 0, 7);
  ctx.fill();

  /* ---------- spine curl ----------
     Each segment flexes on its own schedule so the back rounds instead of
     hinging like a plank. Thoracic leads, lumbar follows. */
  const ease = (v) => v * v * (3 - 2 * v);            // smoothstep
  const lumbarA = ease(Math.max(0, (t - 0.30) / 0.70)) * 1.15 + 0.12;
  const thoraxA = ease(Math.min(1, t / 0.75)) * 0.62 + lumbarA;
  const neckA = thoraxA + 0.10 + (1 - t) * 0.16;      // chin tuck

  // Angles measured from the mat surface; the torso extends "backwards"
  // (opposite the knees), so x moves by -F.
  const P0 = [hipX, hy];
  const P1 = [P0[0] - F * LUMBAR * Math.cos(lumbarA), P0[1] - LUMBAR * Math.sin(lumbarA)];
  const P2 = [P1[0] - F * THORAX * Math.cos(thoraxA), P1[1] - THORAX * Math.sin(thoraxA)];
  const HEAD = [P2[0] - F * NECK * Math.cos(neckA), P2[1] - NECK * Math.sin(neckA)];

  /* ---------- legs: pelvis anchored, knees flexed, feet planted ---------- */
  const kneeX = hipX + F * THIGH * 0.62;
  const kneeY = hy - THIGH * 0.74;
  const footX = kneeX + F * SHANK * 0.30;
  const footY = matY - 6 * S;

  const shade = (fn) => {                    // darkened far-side pass
    ctx.save(); ctx.globalAlpha = 0.55; ctx.filter = "brightness(0.72)";
    fn(); ctx.filter = "none"; ctx.restore();
  };

  // far leg + far arm behind the torso
  shade(() => {
    seg(ctx, hipX - 6 * S * F, hy + 3 * S, kneeX - 8 * S * F, kneeY + 4 * S, 20 * S);
    seg(ctx, kneeX - 8 * S * F, kneeY + 4 * S, footX - 8 * S * F, footY, 17 * S);
  });

  const shoulder = [P2[0] + F * 4 * S, P2[1] + 5 * S];
  const elbowFar = [shoulder[0] - F * UPPER * 0.75, shoulder[1] + UPPER * 0.55];
  const handFar = [HEAD[0] - F * 6 * S, HEAD[1] + 12 * S];
  shade(() => {
    seg(ctx, shoulder[0], shoulder[1], elbowFar[0], elbowFar[1], 13 * S);
    seg(ctx, elbowFar[0], elbowFar[1], handFar[0], handFar[1], 12 * S);
  });

  /* ---------- torso ---------- */
  seg(ctx, P0[0], P0[1], P1[0], P1[1], 32 * S);      // lumbar / pelvis block
  seg(ctx, P1[0], P1[1], P2[0], P2[1], 30 * S);      // thorax
  seg(ctx, P2[0], P2[1], HEAD[0], HEAD[1], 15 * S);  // neck
  ballJoint(ctx, P0[0], P0[1], 14 * S);
  ballJoint(ctx, P1[0], P1[1], 12 * S);
  ballJoint(ctx, P2[0], P2[1], 12 * S);

  /* ---------- near leg ---------- */
  seg(ctx, hipX + 6 * S * F, hy, kneeX, kneeY, 23 * S);
  seg(ctx, kneeX, kneeY, footX, footY, 19 * S);
  ballJoint(ctx, kneeX, kneeY, 12 * S);
  emoji(ctx, "👟", footX + 8 * S * F, footY + 2 * S, 30 * S);

  /* ---------- head (chin tucks toward the chest as they curl) ---------- */
  headShape(ctx, HEAD[0], HEAD[1], 24 * S, F * 0.85, 0, F * (0.30 + t * 0.34));

  /* ---------- near arm: hands behind the head, elbow open ---------- */
  const elbowNear = [shoulder[0] - F * UPPER * 0.52, shoulder[1] - UPPER * 0.34];
  const handNear = [HEAD[0] + F * 2 * S, HEAD[1] - 4 * S];
  seg(ctx, shoulder[0], shoulder[1], elbowNear[0], elbowNear[1], 14 * S);
  seg(ctx, elbowNear[0], elbowNear[1], handNear[0], handNear[1], 13 * S);
  ballJoint(ctx, shoulder[0], shoulder[1], 11 * S);
  ballJoint(ctx, elbowNear[0], elbowNear[1], 9 * S);

  return { hip: P0, chest: P2, head: HEAD, knee: [kneeX, kneeY], trunkAngle: lumbarA };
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

/* The live-tracked avatar. Delegates to human.js (a shaded, depth-sorted 3D
   figure with rigid bones, One Euro smoothing and real foot-grounding) and
   falls back to the original wooden mannequin only if that file is absent.
   Routing it here rather than editing 27 games means every game gets the new
   avatar, and the return shape is identical so nothing downstream changes. */
function trackedFigure(ctx, J, opts) {
  if (typeof Human !== "undefined") return Human.draw(ctx, J, opts);
  return legacyTrackedFigure(ctx, J, opts);
}

function legacyTrackedFigure(ctx, J, opts) {
  if (!J || !J.SpineBase) return null;
  // `mirror` defaults to the shared Mirror setting (fx2.js) rather than a
  // hard-coded -1, so the mannequin and the hand-projected games can no longer
  // disagree about which way is left. Callers may still override it.
  const defaultMirror = (typeof Mirror !== "undefined") ? Mirror.sign : 1;
  const o = Object.assign({ cx: GAME_W / 2, groundY: GAME_H - 110, scale: 250, plane: "front", mirror: defaultMirror, headTurn: null, headPitch: null, headTilt: null }, opts || {});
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
