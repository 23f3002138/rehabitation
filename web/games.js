/* ================================================================
   games.js — 10 rehabilitation games (Designer-Grade Clinical Suite).
   Every game is a pure renderer driven by the validated engine state:
     s.p        normalized progress toward target (0..1, or -1..1 for
                bidirectional/sweep exercises)
     s.angle    live joint angle (deg)   s.reps / s.valid / s.discarded
     s.running  session active           s.feedback / s.warning
     s.joints   live 3D joint coordinates (when Kinect/Simulator active)

   All 10 games render "the man" (mannequin avatar) in the OPTIMAL VIEWING PLANE
   (Side, 3/4 Iso, or Front) so the joint motion is 100% crystal clear for
   therapists and patients.
   ================================================================ */

const GAME_W = 1280, GAME_H = 720;   // logical canvas size

/* ---------------- shared drawing helpers ---------------- */
function rr(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function skyGradient(ctx, top, bottom) {
  const g = ctx.createLinearGradient(0, 0, 0, GAME_H);
  g.addColorStop(0, top); g.addColorStop(1, bottom);
  ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);
}

function ground(ctx, color = "#14532d", h = 90) {
  floor(ctx, { color1: lighten(color, 55), color2: color, horizonY: GAME_H - h - 210, lanes: 8, rungs: 5 });
}

function emoji(ctx, ch, x, y, size) {
  ctx.font = `${size}px "Segoe UI Emoji", sans-serif`;
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(ch, x, y);
}

function label(ctx, text, x, y, size = 22, color = "#e2e8f0", align = "center") {
  ctx.font = `800 ${size}px "Segoe UI", sans-serif`;
  ctx.textAlign = align; ctx.textBaseline = "middle";
  ctx.fillStyle = color; ctx.fillText(text, x, y);
}

function chip(ctx, text, x, y, color = "#0f172a") {
  ctx.font = "800 22px Segoe UI"; const w = ctx.measureText(text).width + 28;
  ctx.fillStyle = "rgba(255,255,255,.94)"; rr(ctx, x - w / 2, y - 22, w, 44, 12); ctx.fill();
  ctx.strokeStyle = "rgba(0,0,0,.08)"; ctx.lineWidth = 1; ctx.stroke();
  label(ctx, text, x, y + 1, 22, color);
}

/** Draws a subtle avatar watermark label showing the viewing plane in the stage corner. */
function planeBadge(ctx, planeName) {
  ctx.save();
  ctx.fillStyle = "rgba(15,23,42,.65)";
  rr(ctx, 20, GAME_H - 46, 160, 32, 8); ctx.fill();
  ctx.fillStyle = "#38bdf8"; ctx.font = "700 12px Segoe UI"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(`VIEW: ${planeName.toUpperCase()}`, 100, GAME_H - 30);
  ctx.restore();
}


/* ================= 1. APPLE PICK (Elbow Flexion) ================= */
/* Optimal Viewing Plane: PURE SIDE PROFILE (forearm bending upward is 100% visible) */
const appleGame = {
  id: "apple", icon: "🍎", title: "Apple Pick & Drop",
  desc: "Bend your elbow to pick an apple near shoulder level, straighten to drop it in the basket.",
  exercise: "Elbow Flexion-Extension", tag: "Elbow", plane: "Side View",
  init() { this.apples = 0; this.goal = Math.round(10 * GameDiff.toughness);
           this.sway = 0; },
  onRep() { this.apples++; },
  draw(ctx, s, fx, t) {
    groundScene(ctx, "#7dd3fc", "#dbeafe", "#bae6fd", { horizonY: 250 });
    
    // Apple tree foliage & trunk
    ctx.fillStyle = "#7c4a12"; rr(ctx, 980, 210, 44, 340, 12); ctx.fill();
    ctx.fillStyle = "#16a34a";
    for (const [dx, dy, r] of [[0, 0, 130], [-95, 55, 95], [95, 55, 95]]) {
      ctx.beginPath(); ctx.arc(1000 + dx, 200 + dy, r, 0, 7); ctx.fill();
    }
    
    const p = Math.max(0, Math.min(1, s.p));
    
    // Target Apple near shoulder & Basket near hip
    const hx = 480, hy = 420;
    const basketX = 570, basketY = 560;
    
    const topAng = -Math.PI * 0.45;
    
    // Always track the hand along the arc
    const handAng = 0.1 - p * (0.1 - topAng);
    const handX = hx + 140 * Math.cos(handAng);
    const handY = hy + 40 + 140 * Math.sin(handAng);

    // Dotted flexion arc guide
    ctx.strokeStyle = "rgba(239,68,68,.6)"; ctx.setLineDash([8, 8]); ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(hx, hy + 40, 140, topAng, 0.1); ctx.stroke(); ctx.setLineDash([]);

    // Draw animated apple directly tracking the hand progress
    emoji(ctx, "🍎", handX, handY, 52);

    emoji(ctx, "🧺", basketX, basketY, 80);
    goalChip(ctx, "Apples", this.apples, this.goal, basketX, basketY + 48);

    // Mannequin Avatar in Pure Side View
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 380, groundY: 600, scale: AVATAR.tracked, plane: "side" });
    } else {
      // Angle posed mannequin in pure side profile facing right
      const armUp = 0.05;
      const armLow = 0.05 + p * (Math.PI * 0.75); // Forearm flexes up toward shoulder
      sideFigure(ctx, 380, 470, AVATAR.figure, { facing: 1, armUpper: armUp, armLower: armLow });
    }

    angleGauge(ctx, 150, 160, 55, s.angle, s.target, "Elbow Flexion");
    planeBadge(ctx, this.plane);
    label(ctx, "Bend your elbow toward your shoulder to pick the apple (Side Profile)", GAME_W / 2, 54, 25, "#0f172a");
  }
};


/* ================= 2. PEDAL POWER (Knee Flexion) ================= */
/* Optimal Viewing Plane: FULL SIDE PROFILE (knee bending backward/forward is 100% visible) */
const pedalGame = {
  id: "pedal", icon: "🚴", title: "Pedal Power",
  desc: "Each valid knee bend pumps the generator wheel and lights up the laboratory bulbs.",
  exercise: "Knee Flexion-Extension", tag: "Knee", plane: "Side View",
  init() { this.rot = 0; this.lit = 0; this.prevP = 0;
           // Difficulty sets how many bulbs a full board needs.
           this.goal = Math.round(10 * GameDiff.toughness); },
  onRep(fx) { this.lit++; fx.confetti(GAME_W / 2, 160, "#facc15"); },
  draw(ctx, s, fx, t) {
    groundScene(ctx, "#0f172a", "#334155", "#0f172a", { horizonY: 310 });
    const p = Math.max(0, Math.min(1, s.p));
    // Difficulty: a harder band spins the generator faster per degree moved.
    this.rot += (p - this.prevP) * 2.5 * GameDiff.speed; this.prevP = p;

    // Laboratory lightbulbs string
    for (let i = 0; i < 10; i++) {
      const on = i < (this.lit % this.goal === 0 && this.lit > 0 ? 10 : (this.lit % this.goal) * 10 / this.goal);
      const x = 190 + i * 96;
      ctx.strokeStyle = "#475569"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(x, 50); ctx.lineTo(x, 118); ctx.stroke();
      if (on) { ctx.fillStyle = "rgba(250,204,21,.30)"; ctx.beginPath(); ctx.arc(x, 148, 42, 0, 7); ctx.fill(); }
      emoji(ctx, on ? "💡" : "🔌", x, 148, 46);
    }

    // Generator wheel
    const wx = GAME_W / 2 + 230, wy = 470, R = 125;
    ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 14;
    ctx.beginPath(); ctx.arc(wx, wy, R, 0, 7); ctx.stroke();
    ctx.lineWidth = 4; ctx.strokeStyle = "#7dd3fc";
    for (let i = 0; i < 6; i++) {
      const a = this.rot + i * Math.PI / 3;
      ctx.beginPath(); ctx.moveTo(wx, wy);
      ctx.lineTo(wx + R * Math.cos(a), wy + R * Math.sin(a)); ctx.stroke();
    }

    // Seated Mannequin in Side View
    const hipX = wx - 470, hipY = wy - 20;
    emoji(ctx, "🪑", hipX - 8, hipY + 96, 120);

    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: hipX + 80, groundY: wy + 110, scale: AVATAR.tracked, plane: "side" });
    } else {
      profileSeatedLeg(ctx, hipX, hipY, p);
    }

    angleGauge(ctx, 130, 240, 52, s.angle, s.target, "Knee Flexion");
    planeBadge(ctx, this.plane);
    goalChip(ctx, "Bulbs Lit:", this.lit, this.goal, GAME_W / 2, 640);
    label(ctx, "Bend your knee backward & forward to spin the power wheel", GAME_W / 2, 220, 24, "#e2e8f0");
  }
};

/* ================= 3. ROCKET REACH (DISABLED/COMMENTED OUT) =================
const balloonGame = { ... };
============================================================================= */


/* ================= 4. WING FLIGHT (Shoulder Abduction) ================= */
/* Optimal Viewing Plane: FRONT VIEW (out-to-the-side abduction is clearest in Front View) */
const wingsGame = {
  id: "wings", icon: "🕊️", title: "Wing Flight",
  desc: "Raise your arm out to the side to flap like a wing and fly the bird!",
  exercise: "Shoulder Abduction-Adduction", tag: "Shoulder", plane: "Front View",
  init() { this.flaps = 0; this.scroll = 0; this.by = GAME_H / 2;
           this.goal = Math.round(10 * GameDiff.toughness); },
  onRep(fx) { this.flaps++; fx.confetti(GAME_W / 2 + 250, this.by, "#38bdf8"); },
  draw(ctx, s, fx, t) {
    skyGradient(ctx, "#0284c7", "#e0f2fe");
    this.scroll += 3 * GameDiff.speed;   // scenery pace follows the band
    for (let i = 0; i < 4; i++)
      emoji(ctx, "☁️", ((i * 420 - this.scroll) % (GAME_W + 240) + GAME_W + 240) % (GAME_W + 240) - 120,
            110 + i * 90, 70);

    const p = Math.max(0, Math.min(1, s.p));
    const targetY = (GAME_H - 200) - p * (GAME_H - 380);
    // Difficulty: the bird responds more sluggishly, so the patient must
    // hold the abduction rather than flick through it.
    this.by += (targetY - this.by) * (0.12 / Math.max(0.6, GameDiff.speed));
    
    // Bird avatar flying
    ctx.save(); ctx.translate(GAME_W / 2 + 250, this.by);
    const wa = -p * 1.1;
    ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 16; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(90 * Math.cos(wa), 90 * Math.sin(wa)); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-90 * Math.cos(wa), 90 * Math.sin(wa)); ctx.stroke();
    emoji(ctx, "🐦", 0, 0, 80); ctx.restore();

    // Mannequin Avatar in Front View (Abduction)
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 360, groundY: GAME_H - 110, scale: AVATAR.tracked, plane: "front" });
    } else {
      const shX = 360, shY = GAME_H - 300;
      const abdAng = Math.PI * 0.5 - p * Math.PI * 0.5;
      const hx = shX - 150 * Math.sin(abdAng), hy = shY + 150 * Math.cos(abdAng);
      standingFigure(ctx, shX, shY, AVATAR.figure);
      reachArm(ctx, shX - 24, shY + 8, hx, hy, 15, -1);
      reachArm(ctx, shX + 24, shY + 8, shX + 20, shY + 92, 15, 1);
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Abduction Angle");
    planeBadge(ctx, this.plane);
    goalChip(ctx, "Bird Flaps:", this.flaps, this.goal, GAME_W / 2, 60);
    label(ctx, "Raise your arm laterally out to the side (Wing Flap)", GAME_W / 2, 110, 24, "#0c4a6e");
  }
};


/* ================= 5. STEP CLIMBER (Hip Flexion) ================= */
/* Optimal Viewing Plane: PURE SIDE VIEW (thigh lifting forward to step up stairs is 100% visible) */
const stepsGame = {
  id: "steps", icon: "🪜", title: "Step Climber",
  desc: "Lift your thigh forward to step up the mountain stairs to the summit flag!",
  exercise: "Hip Flexion-Extension", tag: "Hip", plane: "Side View",
  init() { this.step = 0; this.goal = Math.round(10 * GameDiff.toughness); },
  onRep(fx) { this.step++; fx.confetti(300 + (this.step % 10) * 90, 560 - (this.step % 10) * 44, "#4ade80"); },
  draw(ctx, s, fx, t) {
    skyGradient(ctx, "#1e1b4b", "#60a5fa");
    
    // Mountain Staircase
    ctx.fillStyle = "#475569";
    for (let i = 0; i < 10; i++) { rr(ctx, 240 + i * 90, 600 - i * 44, 88, GAME_H, 6); ctx.fill(); }
    emoji(ctx, "🚩", 240 + 9 * 90 + 44, 600 - 9 * 44 - 70, 64);
    
    const p = Math.max(0, Math.min(1, s.p));
    const i = this.step % this.goal;
    const px = 300 + i * 90, py = 600 - i * 44;

    // Mannequin Avatar in Pure Side View (Hip Flexion)
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: px - 20, groundY: py, scale: AVATAR.trackedSmall, plane: "side" });
    } else {
      const thighAng = 0.05 + p * (Math.PI * 0.50);
      const shankAng = 0.05 + p * (Math.PI * 0.25);
      sideFigure(ctx, px - 35, py - 90, AVATAR.small, { facing: 1, thighAngle: thighAng, shankAngle: shankAng });
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Hip Flexion");
    planeBadge(ctx, this.plane);
    goalChip(ctx, "Steps:", this.step, this.goal, GAME_W / 2, 60);
    label(ctx, "Lift your thigh forward to climb each step (Side Profile)", GAME_W / 2, 110, 24, "#ffffff");
    if (this.step > 0 && this.step % this.goal === 0) label(ctx, "SUMMIT REACHED! 🎉", GAME_W / 2, 170, 38, "#facc15");
  }
};

/* ================= 6. PENGUIN ICE SLIDER & 7. PENALTY KICKER (DISABLED/COMMENTED OUT) =================
const keeperGame = { ... };
const wiperGame = { ... };
========================================================================================================= */


/* ================= 8. HEADER SOCCER (Neck Flexion) ================= */
/* Optimal Viewing Plane: SIDE VIEW (head nodding forward & backward is crystal clear) */
/* ============ WOODPECKER (Neck Flexion-Extension) — replaces Header Soccer ============ */
/* ============ WOODPECKER (Neck Flexion-Extension) — replaces Header Soccer ============ */
function drawWoodpecker(ctx, trunkLeftX, y, peck, rapidPeck = 0) {
  ctx.save();
  const feetX = trunkLeftX;
  const feetY = y;
  const peckAngle = peck * 0.35 + rapidPeck * 0.18;
  const recoil = rapidPeck * 3;

  ctx.translate(feetX, feetY);

  // 1. Claws gripping tree bark
  ctx.strokeStyle = "#451a03"; ctx.lineWidth = 4; ctx.lineCap = "round";
  ctx.beginPath(); ctx.moveTo(0, -8); ctx.lineTo(-10, -4); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-12, 2); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(0, 8); ctx.lineTo(-8, 12); ctx.stroke();

  // 2. Tail feathers braced against trunk bark
  ctx.fillStyle = "#0f172a";
  ctx.beginPath();
  ctx.moveTo(-2, 10);
  ctx.lineTo(-18 + recoil, 48);
  ctx.lineTo(-2, 38);
  ctx.closePath(); ctx.fill();

  // Rotate body & head toward tree trunk
  ctx.rotate(-peckAngle);

  // 3. Body
  const bodyG = ctx.createLinearGradient(-30, -30, 0, 30);
  bodyG.addColorStop(0, "#ef4444"); bodyG.addColorStop(1, "#b91c1c");
  ctx.fillStyle = bodyG;
  ctx.beginPath(); ctx.ellipse(-20, -22, 22, 32, -0.2, 0, 7); ctx.fill();

  // 4. White Belly Patch
  ctx.fillStyle = "#fef3c7";
  ctx.beginPath(); ctx.ellipse(-12, -18, 11, 20, -0.1, 0, 7); ctx.fill();

  // 5. Wing with feathers
  ctx.fillStyle = "#0f172a";
  ctx.beginPath(); ctx.ellipse(-28, -20, 12, 22, 0.4, 0, 7); ctx.fill();
  ctx.fillStyle = "#f8fafc";
  ctx.fillRect(-34, -22, 12, 3);
  ctx.fillRect(-32, -16, 14, 3);

  // 6. Head & Beak
  ctx.save();
  ctx.translate(-14, -50);
  
  // Head
  ctx.fillStyle = "#dc2626";
  ctx.beginPath(); ctx.arc(0, 0, 17, 0, 7); ctx.fill();
  
  // Red Crest
  ctx.fillStyle = "#991b1b";
  ctx.beginPath(); ctx.moveTo(-8, -12); ctx.lineTo(-24, -18); ctx.lineTo(-12, 0); ctx.closePath(); ctx.fill();

  // Eye
  ctx.fillStyle = "#ffffff"; ctx.beginPath(); ctx.arc(4, -4, 5, 0, 7); ctx.fill();
  ctx.fillStyle = "#0f172a"; ctx.beginPath(); ctx.arc(5.5, -4, 2.5, 0, 7); ctx.fill();

  // Sharp Beak hitting the bark
  ctx.fillStyle = "#334155";
  ctx.beginPath(); 
  ctx.moveTo(10, -4); 
  ctx.lineTo(44, 1); 
  ctx.lineTo(10, 6); 
  ctx.closePath(); ctx.fill();

  ctx.restore();
  ctx.restore();
}

const soccerGame = {
  id: "soccer", icon: "🪶", title: "Woodpecker",
  desc: "Nod your head DOWN to make the woodpecker peck the tree, then lift back up. Drill holes and send the bugs flying!",
  exercise: "Neck Flexion-Extension", tag: "Neck", plane: "Side View",
  init() { this.holes = 0; this.bugs = []; this.chips = [];
           this.goal = Math.round(7 * GameDiff.toughness); },
  onRep(fx) {
    this.holes++;
    // Difficulty: more bugs, moving faster, on each successful peck.
    for (let i = 0; i < Math.round(3 * GameDiff.toughness); i++)
      this.bugs.push({ x: GAME_W - 370, y: 320,
                       vx: (2 + Math.random() * 3) * GameDiff.speed,
                       vy: (-3 - Math.random() * 2) * GameDiff.speed, t: 0 });
    fx.confetti(GAME_W - 370, 320, "#84cc16");
  },
  draw(ctx, s, fx, t) {
    groundScene(ctx, "#bae6fd", "#e0f2fe", "#4ade80", { horizonY: 470 });
    const trunkX = GAME_W - 330;
    const trunkLeftX = trunkX - 44;

    // Trunk
    ctx.fillStyle = "#8b5a2b"; rr(ctx, trunkLeftX, 120, 96, GAME_H, 12); ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,.15)"; ctx.lineWidth = 3;
    for (let i = 0; i < 9; i++) {
      ctx.beginPath(); ctx.moveTo(trunkLeftX + 10, 170 + i * 66);
      ctx.quadraticCurveTo(trunkX, 190 + i * 66, trunkLeftX + 82, 170 + i * 66); ctx.stroke();
    }
    // Foliage
    ctx.fillStyle = "#16a34a";
    for (const [dx, dy, r] of [[0, 0, 130], [-96, 60, 92], [96, 60, 92]]) {
      ctx.beginPath(); ctx.arc(trunkX + 4 + dx, 120 + dy, r, 0, 7); ctx.fill();
    }
    // Drilled holes in tree
    for (let i = 0; i < Math.min(7, this.holes); i++) {
      ctx.fillStyle = "#3b2410";
      ctx.beginPath(); ctx.ellipse(trunkLeftX + 14, 300 + i * 36, 11, 9, 0, 0, 7); ctx.fill();
    }

    const p = Math.max(-1, Math.min(1, s.p));   // p>0 nod down (peck), p<0 lift up
    const peck = Math.max(0, p);
    
    let rapidPeck = 0;
    if (peck > 0.8) {
      rapidPeck = Math.max(0, Math.sin(t / 35));
    }
    
    // Draw Woodpecker cleanly anchored at the tree trunk bark
    drawWoodpecker(ctx, trunkLeftX, 360, peck, rapidPeck);

    // Wood chips trigger continuously on strikes
    if ((peck > 0.7 && rapidPeck === 0 && Math.random() < 0.1) || (rapidPeck > 0.85 && Math.random() < 0.8)) {
      this.chips.push({ x: trunkLeftX, y: 310, vx: -2 - Math.random() * 3, vy: -2 - Math.random() * 4, t: 0 });
    }
    this.chips = this.chips.filter(c => c.t < 1);
    for (const c of this.chips) {
      c.t += 0.06; ctx.fillStyle = "#a16207";
      ctx.fillRect(c.x + c.vx * c.t * 30, c.y + c.vy * c.t * 20 + c.t * c.t * 60, 6, 6);
    }
    // Bugs flying out of holes with wiggle
    this.bugs = this.bugs.filter(b => b.t < 1.5);
    for (const b of this.bugs) {
      b.t += 0.025;
      const wx = Math.sin(b.t * 50) * 8;
      const wy = Math.cos(b.t * 50) * 8;
      emoji(ctx, "🐛", b.x + b.vx * b.t * 34 + wx, b.y + b.vy * b.t * 22 + b.t * b.t * 40 + wy, 28);
    }

    // The patient in side profile — head nods down/up with real neck angle
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 200, groundY: 600, scale: AVATAR.tracked, plane: "side", headPitch: p * 0.75 });
    } else {
      sideFigure(ctx, 200, 560, AVATAR.figure, { facing: 1, headPitch: p * 0.75 });
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Neck Nod Angle");
    planeBadge(ctx, this.plane);
    goalChip(ctx, "Holes drilled:", this.holes, this.goal, GAME_W / 2, 60);
    label(ctx, peck > 0.35 ? "PECK!" : "Nod your head DOWN to peck the tree",
          GAME_W / 2, GAME_H - 34, 24, "#0f172a");
  }
};


/* ================= 9. METRONOME (Neck Lateral Flexion) ================= */
/* Optimal Viewing Plane: FRONT VIEW (ear to shoulder side tilt) */
const metronomeGame = {
  id: "metronome", icon: "🎵", title: "Metronome",
  desc: "Tilt your head toward each shoulder (ear to shoulder) to keep the music beat going.",
  exercise: "Neck Lateral Flexion", tag: "Neck", plane: "Front View",
  init() { this.beats = 0; this.notes = [];
           this.goal = Math.round(12 * GameDiff.toughness); },
  onRep(fx) {
    this.beats++;
    this.notes.push({ x: GAME_W / 2 + (Math.random() * 400 - 200), y: 420, t: 0 });
  },
  draw(ctx, s, fx, t) {
    skyGradient(ctx, "#4c1d95", "#7c3aed");
    const p = Math.max(-1, Math.min(1, s.p));
    
    // Metronome Pendulum Stage
    ctx.fillStyle = "#5b21b6";
    ctx.beginPath(); ctx.moveTo(GAME_W / 2 - 170, 620); ctx.lineTo(GAME_W / 2 + 170, 620);
    ctx.lineTo(GAME_W / 2 + 70, 220); ctx.lineTo(GAME_W / 2 - 70, 220); ctx.closePath(); ctx.fill();
    
    // Difficulty raises the tempo the pendulum expects the patient to keep.
    const pa = -Math.PI / 2 + p * 0.75;
    seg(ctx, GAME_W / 2, 600, GAME_W / 2 + 330 * Math.cos(pa), 600 + 330 * Math.sin(pa), 12);
    ballJoint(ctx, GAME_W / 2, 600, 10);
    ctx.fillStyle = "#facc15"; ctx.beginPath();
    ctx.arc(GAME_W / 2 + 250 * Math.cos(pa), 600 + 250 * Math.sin(pa), 26, 0, 7); ctx.fill();

    label(ctx, "◀", 250, 380, 60, Math.abs(p + 1) < 0.35 ? "#4ade80" : "#c4b5fd");
    label(ctx, "▶", GAME_W - 250, 380, 60, Math.abs(p - 1) < 0.35 ? "#4ade80" : "#c4b5fd");
    
    this.notes = this.notes.filter(n => n.t < 1);
    for (const n of this.notes) {
      n.t += 0.012;
      emoji(ctx, "🎵", n.x + Math.sin(n.t * 9) * 24, n.y - n.t * 260 * GameDiff.speed, 44 - n.t * 12);
    }

    // Mannequin Avatar in Front View (Head Roll / Ear to Shoulder)
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 200, groundY: GAME_H - 120, scale: AVATAR.tracked, plane: "front" });
    } else {
      standingFigure(ctx, 200, GAME_H - 250, AVATAR.figure, { lean: 0, headTilt: p * 0.65 });
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Side Tilt");
    planeBadge(ctx, this.plane);
    goalChip(ctx, "Beats Kept:", this.beats, this.goal, GAME_W / 2, 60);
    label(ctx, "Ear toward shoulder — left, then right", GAME_W / 2, 680, 22, "#e9d5ff");
  }
};


/* ================= 10. OWL WATCH (Neck Rotation) ================= */
/* Optimal Viewing Plane: FRONT / ORIENTATION VIEW (head turning left/right with sight beam) */
/** An owl drawn front-on whose HEAD YAWS left/right (not an emoji that rolls
 *  over sideways). yaw is -1..1; the facial disc, eyes, beak and ear tufts all
 *  shift with perspective so the turn actually reads as a head rotation. */
function drawOwl(ctx, cx, cy, yaw, scale = 1, t = 0) {
  const S = scale, y = fxClamp(yaw, -1, 1);
  ctx.save();
  ctx.translate(cx, cy);

  /* ---- body (stays put — only the head turns, like a real owl) ---- */
  const bg = ctx.createLinearGradient(0, -50 * S, 0, 70 * S);
  bg.addColorStop(0, "#a16207"); bg.addColorStop(1, "#78350f");
  ctx.fillStyle = bg;
  ctx.beginPath(); ctx.ellipse(0, 34 * S, 46 * S, 54 * S, 0, 0, Math.PI * 2); ctx.fill();

  // breast speckles
  ctx.fillStyle = "rgba(253,230,138,.55)";
  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * Math.PI * 2;
    ctx.beginPath();
    ctx.ellipse(Math.cos(a) * 22 * S, 34 * S + Math.sin(a) * 26 * S, 4 * S, 6 * S, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  // wings tuck slightly opposite the turn (counterbalance)
  ctx.fillStyle = "#78350f";
  for (const sgn of [-1, 1]) {
    ctx.beginPath();
    ctx.ellipse(sgn * 42 * S - y * 5 * S, 36 * S, 15 * S, 42 * S, sgn * 0.16, 0, Math.PI * 2);
    ctx.fill();
  }
  // talons on the perch
  ctx.strokeStyle = "#facc15"; ctx.lineWidth = 4 * S; ctx.lineCap = "round";
  for (const sgn of [-1, 1]) {
    ctx.beginPath(); ctx.moveTo(sgn * 14 * S, 84 * S); ctx.lineTo(sgn * 22 * S, 94 * S); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(sgn * 14 * S, 84 * S); ctx.lineTo(sgn * 6 * S, 94 * S); ctx.stroke();
  }

  /* ---- head: yaw is faked with horizontal offset + facial-disc squash ---- */
  const hx = y * 26 * S;                 // head slides toward the turn side
  const squash = 1 - Math.abs(y) * 0.30; // face narrows as it turns away
  ctx.save();
  ctx.translate(hx, -34 * S);

  // ear tufts — the far one disappears behind the head as it turns
  ctx.fillStyle = "#78350f";
  for (const sgn of [-1, 1]) {
    const vis = 1 - fxClamp(-sgn * y, 0, 1) * 0.85;
    if (vis < 0.2) continue;
    ctx.globalAlpha = vis;
    ctx.beginPath();
    ctx.moveTo(sgn * 30 * S * squash, -22 * S);
    ctx.lineTo(sgn * 44 * S * squash, -52 * S);
    ctx.lineTo(sgn * 12 * S * squash, -34 * S);
    ctx.closePath(); ctx.fill();
  }
  ctx.globalAlpha = 1;

  // skull
  const hg = ctx.createRadialGradient(-10 * S * squash, -12 * S, 6 * S, 0, 0, 46 * S);
  hg.addColorStop(0, "#d97706"); hg.addColorStop(1, "#92400e");
  ctx.fillStyle = hg;
  ctx.beginPath(); ctx.ellipse(0, 0, 44 * S * squash, 40 * S, 0, 0, Math.PI * 2); ctx.fill();

  // facial disc
  ctx.fillStyle = "#fef3c7";
  ctx.beginPath(); ctx.ellipse(y * 5 * S, 4 * S, 34 * S * squash, 31 * S, 0, 0, Math.PI * 2); ctx.fill();

  // eyes — offset by yaw, the far eye compresses and slides off the disc
  for (const sgn of [-1, 1]) {
    const ex = (sgn * 15 * S + y * 9 * S) * squash;
    const vis = 1 - fxClamp(-sgn * y, 0, 1) * 0.9;
    if (vis < 0.15) continue;
    ctx.globalAlpha = vis;
    ctx.fillStyle = "#fffbeb";
    ctx.beginPath(); ctx.ellipse(ex, -2 * S, 13 * S * squash, 14 * S, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#f59e0b";
    ctx.beginPath(); ctx.ellipse(ex, -2 * S, 10 * S * squash, 11 * S, 0, 0, Math.PI * 2); ctx.fill();
    // pupil tracks the turn direction
    ctx.fillStyle = "#0f172a";
    ctx.beginPath(); ctx.ellipse(ex + y * 4 * S, -2 * S, 6 * S * squash, 7 * S, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,.85)";
    ctx.beginPath(); ctx.arc(ex + y * 4 * S - 2 * S, -6 * S, 2.4 * S, 0, Math.PI * 2); ctx.fill();
    ctx.globalAlpha = 1;
  }

  // beak points where the owl is looking
  ctx.fillStyle = "#f59e0b";
  ctx.beginPath();
  ctx.moveTo(y * 12 * S, 8 * S);
  ctx.lineTo(y * 12 * S - 6 * S * squash, 16 * S);
  ctx.lineTo(y * 12 * S + 6 * S * squash, 16 * S);
  ctx.closePath(); ctx.fill();

  ctx.restore();
  ctx.restore();
}

const owlGame = {
  id: "owl", icon: "🦉", title: "Owl Watch",
  desc: "Turn your head fully from left to right (yaw rotation) to spot every hidden mouse.",
  exercise: "Neck Rotation", tag: "Neck", plane: "Front View (Yaw)",

  /* Neck Rotation is a SWEEP exercise: the engine only counts a rep once the
     target angle has been reached on BOTH sides. The old version showed one
     mouse at a time and flipped sides per rep, which taught the patient to
     turn one way and stop — the opposite of what's being measured. Both
     targets are now always visible and latch independently. */
  init() {
    resetFX();
    this.caught = 0;
    this.goal = Math.round(8 * GameDiff.toughness);
    this.gotLeft = false; this.gotRight = false;
    this.mice = [{ side: -1, hidden: false }, { side: 1, hidden: false }];
  },

  onRep(fx) {
    this.caught++;
    fx.confetti(140, 520, "#facc15");
    fx.confetti(GAME_W - 140, 520, "#facc15");
    Combo.hit(performance.now());
    Splash.burst(GAME_W / 2, 330, `FULL SWEEP +${10 * Combo.mult()}`, "#facc15", 10);
    this.gotLeft = this.gotRight = false;   // next rep must sweep both ways again
  },

  draw(ctx, s, fx, t) {
    skyGradient(ctx, "#020617", "#312e81");
    emoji(ctx, "🌙", 150, 106, 82);
    Glow.pool(ctx, 150, 106, 190, "#e0e7ff", 0.22);
    for (let i = 0; i < 16; i++) {
      const sx = (i * 173) % GAME_W, sy = (i * 97) % 250 + 30;
      ctx.globalAlpha = 0.4 + 0.6 * Math.abs(Math.sin((t + i * 400) / 700));
      emoji(ctx, "✨", sx, sy, 15);
    }
    ctx.globalAlpha = 1;

    // perch branch
    ctx.strokeStyle = "#7c4a12"; ctx.lineWidth = 28; ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(230, 476); ctx.quadraticCurveTo(GAME_W / 2, 434, GAME_W - 230, 476);
    ctx.stroke();
    ctx.strokeStyle = "rgba(0,0,0,.22)"; ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(250, 470); ctx.quadraticCurveTo(GAME_W / 2, 430, GAME_W - 250, 470);
    ctx.stroke();

    const p = Math.max(-1, Math.min(1, s.p));
    // Difficulty sets how close to full range counts as "spotted".
    const need = fxClamp(0.86 / GameDiff.tolerance, 0.6, 0.97);

    Shake.begin(ctx, t);

    /* ---- the owl, yawing (NOT rolling) with the patient's head ---- */
    drawOwl(ctx, GAME_W / 2, 330, p, 1.0, t);

    /* ---- both mice always visible; each latches when properly spotted ---- */
    for (const m of this.mice) {
      const mx = m.side > 0 ? GAME_W - 150 : 150;
      const my = 560 + Math.sin((t + (m.side > 0 ? 0 : 500)) / 250) * 8;
      const looking = m.side > 0 ? p > need : p < -need;
      const got = m.side > 0 ? this.gotRight : this.gotLeft;

      if (looking && !got) {
        if (m.side > 0) this.gotRight = true; else this.gotLeft = true;
        Splash.ring(mx, my, "#facc15", 100);
        // Sound lives in app.js, which loads after this file — guard the
        // reference so games.js stays standalone (e.g. for preview.html).
        if (typeof Sound !== "undefined" && Sound.hit) Sound.hit();
      }

      // spotlight cone from the owl when it's looking this way
      if (looking) {
        ctx.save();
        const g = ctx.createLinearGradient(GAME_W / 2, 330, mx, my);
        g.addColorStop(0, "rgba(250,204,21,.42)");
        g.addColorStop(1, "rgba(250,204,21,0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.moveTo(GAME_W / 2, 330);
        ctx.lineTo(mx - 90, my + 40); ctx.lineTo(mx + 90, my + 40);
        ctx.closePath(); ctx.fill();
        ctx.restore();
      }

      Glow.pool(ctx, mx, my, got ? 96 : 60, got ? "#4ade80" : "#facc15", got ? 0.4 : 0.18);
      emoji(ctx, "🐭", mx, my, looking ? 76 : 58);
      if (got) emoji(ctx, "✅", mx + 44, my - 44, 40);

      // per-side progress arc showing how far this way the head has turned
      const prog = fxClamp(m.side > 0 ? p / need : -p / need, 0, 1);
      ctx.strokeStyle = "rgba(255,255,255,.16)"; ctx.lineWidth = 8;
      ctx.beginPath(); ctx.arc(mx, my, 64, 0, Math.PI * 2); ctx.stroke();
      ctx.strokeStyle = got ? "#4ade80" : "#facc15"; ctx.lineWidth = 8; ctx.lineCap = "round";
      ctx.beginPath(); ctx.arc(mx, my, 64, -Math.PI / 2, -Math.PI / 2 + prog * Math.PI * 2); ctx.stroke();

      label(ctx, m.side > 0 ? "RIGHT" : "LEFT", mx, my + 92, 16, got ? "#4ade80" : "#c7d2fe");
    }

    /* ---- sweep tracker: shows BOTH halves of the rep ---- */
    const bw = 300, bx = GAME_W / 2 - bw / 2, by = 636;
    ctx.fillStyle = "rgba(2,6,23,.7)";
    rr(ctx, bx - 12, by - 26, bw + 24, 52, 14); ctx.fill();
    ctx.strokeStyle = "rgba(148,163,184,.3)"; ctx.lineWidth = 1.5; ctx.stroke();
    // live head position marker on a left..right track
    ctx.strokeStyle = "rgba(148,163,184,.4)"; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(bx + bw, by); ctx.stroke();
    for (const [frac, done, tag] of [[0, this.gotLeft, "◀"], [1, this.gotRight, "▶"]]) {
      ctx.fillStyle = done ? "#4ade80" : "#475569";
      ctx.beginPath(); ctx.arc(bx + frac * bw, by, 12, 0, Math.PI * 2); ctx.fill();
      label(ctx, tag, bx + frac * bw, by, 14, "#0f172a");
    }
    const mk = bx + (p + 1) / 2 * bw;
    Glow.orb(ctx, mk, by, 10, "#38bdf8", t);

    /* ---- the patient, medium size, front view with real head yaw ---- */
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, {
        cx: 200, groundY: GAME_H - 110, scale: AVATAR.tracked,
        plane: "front", headTurn: p * 0.95,
      });
    } else {
      standingFigure(ctx, 200, GAME_H - 250, AVATAR.figure, { lean: 0, headTurn: p * 0.95 });
    }

    Shake.end(ctx);
    Glow.vignette(ctx, 0.36);
    tickFX(ctx, t);

    angleGauge(ctx, 140, 170, 56, s.angle, s.target, "Neck Turn Angle");
    planeBadge(ctx, this.plane);

    telemetryPanel(ctx, [
      ["Full sweeps", this.caught, "#facc15"],
      ["Left spotted", this.gotLeft ? "YES" : "no", this.gotLeft ? "#4ade80" : "#64748b"],
      ["Right spotted", this.gotRight ? "YES" : "no", this.gotRight ? "#4ade80" : "#64748b"],
      ["Turn angle", s.angle == null ? "—" : `${s.angle.toFixed(0)}°`, "#38bdf8"],
      ["Required", `±${(s.target || 55).toFixed(0)}°`, "#94a3b8"],
      ["Best streak", Combo.best, "#a78bfa"],
    ], { title: "NECK ROTATION" });

    mocapBadge(ctx, s);
    goalChip(ctx, "🦉 Sweeps completed:", this.caught, this.goal, GAME_W / 2, 58);

    const msg = this.gotLeft && this.gotRight ? "Both sides spotted — hold to bank the sweep!"
              : this.gotLeft ? "Good — now turn fully RIGHT →"
              : this.gotRight ? "← Good — now turn fully LEFT"
              : "Turn your head fully to BOTH sides to complete one sweep";
    label(ctx, msg, GAME_W / 2, 692, 22, "#c7d2fe");
  }
};


/* ================= 8. BALLOON POPPING (Free Movement / Hands) =================
   Optimal Viewing Plane: FRONT VIEW. The mannequin is drawn INSIDE the play
   space with the same projector used for hit-testing, so the therapist sees
   exactly which limb reached which balloon. Reach envelope + hand trails give
   a live workspace map for both arms.
   ============================================================================ */
const BALLOON_PALETTE = [
  { c: "#ef4444", pts: 10 }, { c: "#3b82f6", pts: 10 }, { c: "#eab308", pts: 10 },
  { c: "#10b981", pts: 10 }, { c: "#a855f7", pts: 10 },
];

const balloonPopGame = {
  id: "balloon_pop", icon: "🎈", title: "Balloon Popping",
  desc: "Reach out with your left or right hand to pop floating target balloons.",
  exercise: "Free Movement", tag: "Hands", plane: "Front View",

  /* Per-game settings (rendered into the ⚙ panel by game_settings.js).
     `def: null` = follow the difficulty band unless a therapist overrides it. */
  settings: [
    { key: "count", label: "Balloons on screen", type: "range", min: 1, max: 12, step: 1, def: null,
      help: "Auto = follow the difficulty band. Fewer balloons suits early rehab and reduces visual load." },
    { key: "size", label: "Balloon size", type: "range", min: 60, max: 180, step: 10, def: 100,
      help: "Percent of normal. Larger targets need less reach accuracy." },
    { key: "zone", label: "Reach zone", type: "select", def: "all",
      options: [["all", "Whole screen"], ["upper", "Overhead only"], ["mid", "Shoulder height"]],
      help: "Constrains where balloons spawn, so you can target overhead reach specifically." },
    { key: "drift", label: "Balloon movement", type: "select", def: "float",
      options: [["float", "Float upward"], ["still", "Hold position"]],
      help: "Hold position removes the timing demand — useful for patients tracking slowly." },
  ],

  init() {
    resetFX(); resetProjector("balloon");
    this.popped = 0; this.missedTime = 0; this.byHand = { L: 0, R: 0 };
    this.sky = Backdrops.sky();
    this.confetti = [];
    this.balloons = [];
    // A therapist override wins; otherwise the difficulty band decides.
    this.nBalloons = GS.get(this, "count") ?? Math.round(GameDiff.targetCount);
    this.sizeMul = (GS.get(this, "size") ?? 100) / 100;
    this.zone = GS.get(this, "zone") || "all";
    this.still = (GS.get(this, "drift") || "float") === "still";
    for (let i = 0; i < this.nBalloons; i++) this.balloons.push(this.spawn(i));
  },

  spawn(i) {
    const p = BALLOON_PALETTE[i % BALLOON_PALETTE.length];
    // Reach zone bands, as a fraction of stage height. "upper" forces the
    // patient to reach above shoulder height, which is a different clinical
    // target from a free reach anywhere on screen.
    const band = { upper: [0.10, 0.34], mid: [0.34, 0.60], all: [0.18, 0.78] }[this.zone] || [0.18, 0.78];
    const y = GAME_H * (band[0] + Math.random() * (band[1] - band[0]));
    return {
      x: 220 + Math.random() * (GAME_W - 440),
      y,
      // Difficulty shrinks the balloons; the size setting scales on top.
      r: (40 + Math.random() * 14) * GameDiff.targetScale * this.sizeMul,
      color: p.c, pts: p.pts,
      vx: this.still ? 0 : (Math.random() < 0.5 ? -1 : 1) * (0.7 + Math.random() * 0.8) * GameDiff.speed,
      vy: this.still ? 0 : -(0.5 + Math.random() * 0.7) * GameDiff.speed,
      bob: Math.random() * 1000,
      born: performance.now(),
    };
  },

  onRep() {},

  /** Balloon body with highlight, knot, string and a golden target halo. */
  drawBalloon(ctx, b, t, near) {
    const sway = Math.sin((t + b.bob) / 520) * 6;
    const bx = b.x + sway, by = b.y;

    if (near) Glow.pool(ctx, bx, by, b.r * 3.1, "#facc15", 0.34);

    // string
    ctx.strokeStyle = "rgba(255,255,255,.34)"; ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(bx, by + b.r);
    ctx.quadraticCurveTo(bx + sway * 1.6, by + b.r + 22, bx - sway, by + b.r + 46);
    ctx.stroke();

    // body
    const g = ctx.createRadialGradient(bx - b.r * 0.36, by - b.r * 0.42, b.r * 0.12, bx, by, b.r * 1.12);
    g.addColorStop(0, "#ffffff");
    g.addColorStop(0.22, lighten(b.color, 60));
    g.addColorStop(1, b.color);
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.ellipse(bx, by, b.r * 0.92, b.r, 0, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,.16)"; ctx.lineWidth = 1.5; ctx.stroke();

    // knot
    ctx.fillStyle = b.color;
    ctx.beginPath(); ctx.moveTo(bx - 7, by + b.r); ctx.lineTo(bx + 7, by + b.r);
    ctx.lineTo(bx, by + b.r + 11); ctx.closePath(); ctx.fill();

    // specular
    ctx.fillStyle = "rgba(255,255,255,.55)";
    ctx.beginPath(); ctx.ellipse(bx - b.r * 0.33, by - b.r * 0.4, b.r * 0.19, b.r * 0.3, -0.5, 0, Math.PI * 2); ctx.fill();

    b.sx = bx; b.sy = by;   // cache screen pos for hit-testing
  },

  draw(ctx, s, fx, t) {
    /* ---- backdrop ---- */
    groundScene(ctx, "#0c4a6e", "#7dd3fc", "#38bdf8", { horizonY: 300, lanes: 9, rungs: 6 });
    this.sky.draw(ctx, t);

    const proj = makeProjector(s, "balloon", 360);
    const hands = [];
    if (proj.handL) hands.push({ p: proj.handL, side: "L", col: "#38bdf8" });
    if (proj.handR) hands.push({ p: proj.handR, side: "R", col: "#f43f5e" });
    HandTrail.push(proj.handL, proj.handR);

    Shake.begin(ctx, t);

    /* ---- reach envelope (clinical workspace map, drawn under everything) ---- */
    HandTrail.drawEnvelope(ctx);

    /* ---- HANDS ONLY — no torso/legs. This is a hand-reach task; the body
           would only clutter the play space. Forearm stubs give direction. ---- */
    handOnly(ctx, proj);

    /* ---- balloons ---- */
    for (let i = 0; i < this.balloons.length; i++) {
      const b = this.balloons[i];
      b.x += b.vx; b.y += b.vy;
      if (b.x < 170 || b.x > GAME_W - 170) b.vx *= -1;
      if (b.y < 130 || b.y > GAME_H - 150) b.vy *= -1;

      // nearest hand distance -> proximity glow
      let nearest = 1e9;
      for (const h of hands) nearest = Math.min(nearest, Math.hypot(h.p[0] - b.x, h.p[1] - b.y));
      this.drawBalloon(ctx, b, t, nearest < b.r + 130);

      for (const h of hands) {
        // Difficulty tightens how precisely the hand must land on the balloon.
        if (Math.hypot(h.p[0] - b.sx, h.p[1] - b.sy) < b.r + 26 * GameDiff.tolerance) {
          this.popped++; this.byHand[h.side]++;
          Combo.hit(performance.now());
          const pts = b.pts * Combo.mult();
          Splash.burst(b.sx, b.sy, `+${pts}`, b.color, 9);
          fx.confetti(b.sx, b.sy, b.color);
          this.balloons[i] = this.spawn(i);
          break;
        }
      }
    }

    /* ---- hand cursors ---- */
    HandTrail.draw(ctx);
    for (const h of hands) {
      Glow.orb(ctx, h.p[0], h.p[1], 17, h.col, t);
      ctx.strokeStyle = fxAlpha(h.col, 0.5); ctx.lineWidth = 2;
      ctx.setLineDash([5, 6]);
      ctx.beginPath(); ctx.arc(h.p[0], h.p[1], 42, 0, Math.PI * 2); ctx.stroke();
      ctx.setLineDash([]);
      label(ctx, h.side, h.p[0], h.p[1] - 44, 15, h.col);
    }

    Shake.end(ctx);
    Glow.vignette(ctx, 0.34);
    hudFrame(ctx, "#7dd3fc");
    tickFX(ctx, t);

    /* ---- clinical telemetry ---- */
    const sym = HandTrail.symmetry();
    telemetryPanel(ctx, [
      ["Popped", this.popped, "#facc15"],
      ["Left / Right", `${this.byHand.L} / ${this.byHand.R}`, "#e2e8f0"],
      ["Hand path L", `${(HandTrail.pathL / 360).toFixed(2)} m`, "#38bdf8"],
      ["Hand path R", `${(HandTrail.pathR / 360).toFixed(2)} m`, "#f43f5e"],
      ["Reach symmetry", sym == null ? "—" : `${(sym * 100).toFixed(0)}%`,
        sym == null ? "#64748b" : sym > 0.8 ? "#22c55e" : sym > 0.6 ? "#facc15" : "#f43f5e"],
      ["Best streak", Combo.best, "#a78bfa"],
    ], { title: "REACH TELEMETRY" });

    mocapBadge(ctx, s);
    planeBadge(ctx, this.plane);
    chip(ctx, `🎈 ${this.popped} Popped`, GAME_W / 2, 50);
    label(ctx, proj.tracked ? "Reach out and pop every balloon — use BOTH hands"
                            : "Step into the sensor's view",
          GAME_W / 2, GAME_H - 34, 24, "#0f172a");
  }
};


/* ================= 9. GOALKEEPER (Free Movement / Hands) =================
   Optimal Viewing Plane: FRONT VIEW. Stadium net in true perspective; the ball
   arrives on a depth track with a ground shadow so distance is readable. The
   keeper mannequin is drawn in-goal on the shared projector.
   ======================================================================== */
/* Ball-speed wording shown to the therapist. The suite-wide difficulty band
   names the intensity; here it reads as what it physically is. */
const SHOT_SPEED_LABEL = { Slow: "SLOW", Medium: "MEDIUM", Hard: "FAST" };
const SHOT_SPEED_COL = { Slow: "#4ade80", Medium: "#38bdf8", Hard: "#f43f5e" };

const goalkeeperGame = {
  id: "goalkeeper", icon: "⚽", title: "Goalkeeper",
  desc: "Defend your soccer net by reaching left and right with your hands to block incoming shots.",
  exercise: "Free Movement", tag: "Hands", plane: "Front View",

  init() {
    resetFX(); resetProjector("keeper");
    this.saves = 0; this.conceded = 0; this.bySide = { L: 0, R: 0 };
    this.crowd = Backdrops.arena();
    this.flash = 0;
    this.lastT = 0;
    this.ball = this.newShot();
  },

  /** How long a shot takes to reach the keeper, in SECONDS, per band.
   *
   *  Expressed as a flight time rather than a per-frame step for two reasons:
   *
   *  1. It was frame-based (`z += speed` once per draw), so the ball's real
   *     speed depended on the monitor's refresh rate — shots arrived roughly
   *     2.4x faster on a 144 Hz screen than on 60 Hz. Two patients on
   *     different machines were not doing the same exercise.
   *  2. A flight time is the number that actually matters clinically: it is
   *     how long the patient has to see the ball, decide, and reach. The old
   *     values gave 0.6-1.0 s on Hard, which is not a reachable window for
   *     someone in rehab — it just produced misses.
   */
  FLIGHT_SECONDS: { Slow: 3.6, Medium: 2.4, Hard: 1.5 },

  flightTime() {
    const base = this.FLIGHT_SECONDS[GameDiff.name] || this.FLIGHT_SECONDS.Medium;
    // +/-15% natural variation so shots are not metronomic
    return base * (0.85 + Math.random() * 0.3);
  },

  newShot() {
    const lane = Math.random();
    return {
      z: 0,
      flight: this.flightTime(),
      // Harder bands also widen the spread, forcing bigger cross-body reaches.
      targetX: GAME_W / 2 + (lane - 0.5) * (GAME_W - 560) * (0.7 + GameDiff.spawnRate * 0.4),
      targetY: 300 + Math.random() * 250,
      spin: 0,
      judged: false,
    };
  },

  onRep() {},

  /** Goal frame + netting drawn with perspective depth. */
  drawGoal(ctx) {
    const L = 150, R = GAME_W - 150, T = 120, B = GAME_H - 118;
    const d = 46;   // depth offset of the back of the net

    // back plane of the net
    ctx.fillStyle = "rgba(15,23,42,.55)";
    ctx.fillRect(L + d, T + d * 0.5, (R - L) - d * 2, (B - T) - d);

    // netting mesh
    ctx.strokeStyle = "rgba(226,232,240,.20)"; ctx.lineWidth = 1.2;
    for (let x = L + d; x <= R - d; x += 26) {
      ctx.beginPath(); ctx.moveTo(x, T + d * 0.5); ctx.lineTo(x, B - d * 0.5); ctx.stroke();
    }
    for (let y = T + d * 0.5; y <= B - d * 0.5; y += 26) {
      ctx.beginPath(); ctx.moveTo(L + d, y); ctx.lineTo(R - d, y); ctx.stroke();
    }
    // depth struts from front frame to back plane
    ctx.strokeStyle = "rgba(226,232,240,.28)"; ctx.lineWidth = 2;
    for (const [fx_, fy, bx, by] of [[L, T, L + d, T + d * 0.5], [R, T, R - d, T + d * 0.5],
                                     [L, B, L + d, B - d * 0.5], [R, B, R - d, B - d * 0.5]]) {
      ctx.beginPath(); ctx.moveTo(fx_, fy); ctx.lineTo(bx, by); ctx.stroke();
    }

    // front frame posts
    Glow.neon(ctx, "#ffffff", 16, () => {
      ctx.strokeStyle = "#f8fafc"; ctx.lineWidth = 13; ctx.lineJoin = "round";
      ctx.strokeRect(L, T, R - L, B - T);
    });
  },

  draw(ctx, s, fx, t) {
    /* ---- stadium ---- */
    groundScene(ctx, "#082f49", "#166534", "#14532d", { horizonY: 210, lanes: 10, rungs: 7 });
    this.crowd.draw(ctx, t);

    // floodlight pools
    Glow.pool(ctx, 260, 90, 340, "#e0f2fe", 0.16);
    Glow.pool(ctx, GAME_W - 260, 90, 340, "#e0f2fe", 0.16);

    Shake.begin(ctx, t);
    this.drawGoal(ctx);

    // penalty spot + arc
    ctx.strokeStyle = "rgba(255,255,255,.35)"; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.arc(GAME_W / 2, GAME_H - 60, 190, Math.PI, Math.PI * 2); ctx.stroke();

    const proj = makeProjector(s, "keeper", 360);
    HandTrail.push(proj.handL, proj.handR);

    /* ---- HANDS ONLY — gloves + forearms, no torso. Reaching is the task. ---- */
    handOnly(ctx, proj, { width: 19 });

    /* ---- the shot ---- */
    // Real elapsed time, clamped so a stall (tab switch, GC pause) can't
    // teleport the ball past the keeper in a single frame.
    const dt = this.lastT ? Math.min(0.05, (t - this.lastT) / 1000) : 0.016;
    this.lastT = t;

    const b = this.ball;
    // A streak speeds shots up a little, but capped at +25% so a good run
    // can't accelerate the ball out of a reachable window.
    const streak = 1 + Math.min(0.25, Combo.count * 0.02);
    b.z = Math.min(1.02, b.z + (dt / b.flight) * streak);
    b.spin += 9 * dt;
    const ease = Math.pow(b.z, 0.85);
    const bx = fxLerp(GAME_W / 2, b.targetX, ease);
    const by = fxLerp(150, b.targetY, ease);
    const radius = 12 + 44 * b.z;

    // travel guideline + ground shadow so depth is unmistakable
    ctx.strokeStyle = fxAlpha("#facc15", 0.22); ctx.lineWidth = 3;
    ctx.setLineDash([10, 12]);
    ctx.beginPath(); ctx.moveTo(GAME_W / 2, 150); ctx.lineTo(bx, by); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = `rgba(2,6,23,${0.12 + 0.26 * b.z})`;
    ctx.beginPath(); ctx.ellipse(bx, GAME_H - 74, radius * 1.25, radius * 0.34, 0, 0, Math.PI * 2); ctx.fill();

    Glow.pool(ctx, bx, by, radius * 2.4, "#facc15", 0.3);
    ctx.save(); ctx.translate(bx, by); ctx.rotate(b.spin);
    emoji(ctx, "⚽", 0, 0, radius * 2.05);
    ctx.restore();

    // danger ring once it enters the save window
    if (b.z > 0.5) {
      ctx.strokeStyle = fxAlpha(b.z > 0.8 ? "#f43f5e" : "#facc15", 0.7);
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(bx, by, radius + 34, 0, Math.PI * 2); ctx.stroke();
    }

    /* ---- save detection ---- */
    if (!b.judged && b.z > 0.52) {
      const cand = [[proj.handL, "L", "#38bdf8"], [proj.handR, "R", "#f43f5e"]];
      for (const [p, side, col] of cand) {
        if (p && Math.hypot(p[0] - bx, p[1] - by) < radius + 46 * GameDiff.tolerance) {
          this.saves++; this.bySide[side]++;
          Combo.hit(performance.now());
          Splash.burst(bx, by, `SAVE +${10 * Combo.mult()}`, "#22c55e", 13);
          fx.confetti(bx, by, col);
          this.flash = 1;
          b.judged = true;
          this.ball = this.newShot();
          break;
        }
      }
    }
    if (!b.judged && b.z >= 1.0) {
      this.conceded++; Combo.break_();
      Splash.pop(bx, by, "GOAL!", "#f43f5e");
      Shake.kick(16);
      b.judged = true;
      this.ball = this.newShot();
    }

    /* ---- gloves ---- */
    HandTrail.draw(ctx);
    for (const [p, col, tag] of [[proj.handL, "#38bdf8", "L"], [proj.handR, "#f43f5e", "R"]]) {
      if (!p) continue;
      Glow.pool(ctx, p[0], p[1], 62, col, 0.4);
      emoji(ctx, "🧤", p[0], p[1], 62);
      ctx.strokeStyle = fxAlpha(col, 0.55); ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(p[0], p[1], 46, 0, Math.PI * 2); ctx.stroke();
      label(ctx, tag, p[0], p[1] - 52, 15, col);
    }

    Shake.end(ctx);

    if (this.flash > 0) {
      ctx.fillStyle = `rgba(34,197,94,${this.flash * 0.16})`;
      ctx.fillRect(0, 0, GAME_W, GAME_H);
      this.flash -= 0.06;
    }

    Glow.vignette(ctx, 0.4);
    hudFrame(ctx, "#22c55e");
    tickFX(ctx, t);

    const shots = this.saves + this.conceded;
    const pct = shots ? Math.round((this.saves / shots) * 100) : 0;
    telemetryPanel(ctx, [
      ["Saves", this.saves, "#22c55e"],
      ["Conceded", this.conceded, "#f43f5e"],
      ["Save rate", `${pct}%`, pct >= 70 ? "#22c55e" : pct >= 40 ? "#facc15" : "#f43f5e"],
      ["Saved L / R", `${this.bySide.L} / ${this.bySide.R}`, "#e2e8f0"],
      ["Ball speed", `${SHOT_SPEED_LABEL[GameDiff.name] || "Medium"} · ${(this.FLIGHT_SECONDS[GameDiff.name] || 2.4).toFixed(1)}s`,
        SHOT_SPEED_COL[GameDiff.name] || "#38bdf8"],
      ["Hand path L/R", `${(HandTrail.pathL / 360).toFixed(1)} / ${(HandTrail.pathR / 360).toFixed(1)} m`, "#94a3b8"],
      ["Best streak", Combo.best, "#a78bfa"],
    ], { title: "KEEPER TELEMETRY" });

    mocapBadge(ctx, s);
    planeBadge(ctx, this.plane);
    chip(ctx, `🧤 Saves ${this.saves}  ·  Conceded ${this.conceded}  ·  ` +
              `${SHOT_SPEED_LABEL[GameDiff.name] || "MEDIUM"} balls`, GAME_W / 2, 52);
    label(ctx, proj.tracked ? "Reach ACROSS your body to block the shot"
                            : "Step into the sensor's view",
          GAME_W / 2, GAME_H - 34, 24, "#e2e8f0");
  }
};

/* ================= 10. RISE & LAUNCH (Sit-to-Stand) =================
   Optimal Viewing Plane: PURE SIDE PROFILE — a chair rise is only readable
   from the side (knee extension, hip travel and the forward trunk lean all
   happen in the sagittal plane).

   This is the SIT-TO-STAND transfer, not a sit-up: the patient sits on a
   chair, leans forward to transfer momentum, rises to standing, and sits back
   down. It is one of the most used functional measures in physiotherapy
   (30-second chair stand, five-times sit-to-stand), and the engine scores it
   on knee extension with an asymmetric-push-off compensation check.
   ==================================================================== */
const LAUNCH_STAGES = [
  { alt: 0, name: "PAD", icon: "🏗️" },
  { alt: 2000, name: "TROPOSPHERE", icon: "☁️" },
  { alt: 6000, name: "STRATOSPHERE", icon: "🌤️" },
  { alt: 12000, name: "MESOSPHERE", icon: "🌑" },
  { alt: 20000, name: "ORBIT", icon: "🛰️" },
];

const sitToStandGame = {
  id: "sit_to_stand", icon: "🪑", title: "Rise & Launch",
  desc: "Stand up from the chair to fire the boosters — lean forward, push through both legs, stand tall, then sit back down.",
  exercise: "Sit-to-Stand", tag: "Legs · Functional", plane: "Side View",

  init() {
    resetFX();
    this.altitude = 0; this.peakAngle = 0; this.exhaust = [];
    this.stands = 0;
    this.stars = Backdrops.space();
    this.shipY = GAME_H * 0.52;
  },

  onRep(fx) {
    // Harder bands award LESS altitude per stand, so reaching orbit takes
    // more repetitions — the difficulty is in the volume, not just the ROM.
    const gain = Math.round(1400 / GameDiff.toughness);
    this.altitude += gain;
    this.stands++;
    Combo.hit(performance.now());
    Splash.burst(GAME_W / 2 + 60, this.shipY + 90, `+${gain * Combo.mult()} m`, "#f97316", 12);
    fx.confetti(GAME_W / 2 + 60, this.shipY, "#fb923c");
  },

  stage() {
    let cur = LAUNCH_STAGES[0];
    for (const st of LAUNCH_STAGES) if (this.altitude >= st.alt) cur = st;
    return cur;
  },

  drawRocket(ctx, x, y, p, t) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(-p * 0.10);                     // tips as thrust builds

    // exhaust plume
    if (p > 0.08) {
      const len = 60 + p * 190 + Math.sin(t / 38) * 16;
      const g = ctx.createLinearGradient(0, 66, 0, 66 + len);
      g.addColorStop(0, "rgba(255,255,255,.95)");
      g.addColorStop(0.25, "rgba(250,204,21,.9)");
      g.addColorStop(0.6, "rgba(249,115,22,.7)");
      g.addColorStop(1, "rgba(239,68,68,0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.moveTo(-20 * (0.5 + p), 64);
      ctx.quadraticCurveTo(0, 66 + len * 1.05, 20 * (0.5 + p), 64);
      ctx.closePath(); ctx.fill();
      Glow.pool(ctx, 0, 110, 130 * p, "#f97316", 0.5);
    }

    // body
    const bg = ctx.createLinearGradient(-34, 0, 34, 0);
    bg.addColorStop(0, "#94a3b8"); bg.addColorStop(0.4, "#f8fafc"); bg.addColorStop(1, "#64748b");
    ctx.fillStyle = bg;
    rr(ctx, -26, -60, 52, 124, 16); ctx.fill();
    ctx.strokeStyle = "rgba(15,23,42,.35)"; ctx.lineWidth = 2; ctx.stroke();

    // nose cone
    ctx.fillStyle = "#ef4444";
    ctx.beginPath(); ctx.moveTo(-26, -58); ctx.quadraticCurveTo(0, -132, 26, -58); ctx.closePath(); ctx.fill();

    // fins
    ctx.fillStyle = "#dc2626";
    ctx.beginPath(); ctx.moveTo(-26, 30); ctx.lineTo(-52, 68); ctx.lineTo(-26, 64); ctx.closePath(); ctx.fill();
    ctx.beginPath(); ctx.moveTo(26, 30); ctx.lineTo(52, 68); ctx.lineTo(26, 64); ctx.closePath(); ctx.fill();

    // porthole
    ctx.fillStyle = "#0ea5e9";
    ctx.beginPath(); ctx.arc(0, -18, 15, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 4; ctx.stroke();
    ctx.fillStyle = "rgba(255,255,255,.5)";
    ctx.beginPath(); ctx.arc(-5, -23, 5, 0, Math.PI * 2); ctx.fill();

    ctx.restore();
  },

  /** Vertical thrust column showing live trunk flexion vs the target. */
  drawThrustBar(ctx, x, y, h, p) {
    const w = 30;
    ctx.fillStyle = "rgba(2,6,23,.7)";
    rr(ctx, x - w / 2, y, w, h, 15); ctx.fill();
    ctx.strokeStyle = "rgba(148,163,184,.35)"; ctx.lineWidth = 1.5; ctx.stroke();

    const fill = h * fxClamp(p, 0, 1);
    const g = ctx.createLinearGradient(0, y + h, 0, y);
    g.addColorStop(0, "#f97316"); g.addColorStop(0.6, "#facc15"); g.addColorStop(1, "#fef08a");
    ctx.fillStyle = g;
    rr(ctx, x - w / 2 + 4, y + h - fill + 4, w - 8, Math.max(0, fill - 8), 11); ctx.fill();

    // ignition threshold line
    const ty = y + h * 0.15;
    ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 3; ctx.setLineDash([5, 4]);
    ctx.beginPath(); ctx.moveTo(x - w / 2 - 8, ty); ctx.lineTo(x + w / 2 + 8, ty); ctx.stroke();
    ctx.setLineDash([]);
    label(ctx, "THRUST", x, y + h + 20, 12, "#fbbf24");
  },

  draw(ctx, s, fx, t) {
    const p = Math.max(0, Math.min(1, s.p));
    if (s.angle != null) this.peakAngle = Math.max(this.peakAngle, Math.abs(s.angle));
    const alt = this.altitude + Math.round(p * 1400 / GameDiff.toughness);
    const st = this.stage();

    /* ---- deep space, tinted by altitude ---- */
    const climb = fxClamp(alt / 20000, 0, 1);
    skyGradient(ctx, "#020617", climb > 0.6 ? "#020617" : climb > 0.3 ? "#1e1b4b" : "#312e81");
    this.stars.draw(ctx, t);

    // Earth's limb receding as altitude grows
    const earthY = 1180 + climb * 620 + p * 90;
    const eg = ctx.createRadialGradient(GAME_W / 2, earthY, 700, GAME_W / 2, earthY, 940);
    eg.addColorStop(0, "#0ea5e9"); eg.addColorStop(0.85, "#0369a1"); eg.addColorStop(1, "#082f49");
    ctx.fillStyle = eg;
    ctx.beginPath(); ctx.arc(GAME_W / 2, earthY, 900, 0, Math.PI * 2); ctx.fill();
    // atmosphere halo
    ctx.strokeStyle = "rgba(125,211,252,.5)"; ctx.lineWidth = 12;
    ctx.beginPath(); ctx.arc(GAME_W / 2, earthY, 906, Math.PI, Math.PI * 2); ctx.stroke();

    Shake.begin(ctx, t);

    /* ---- rocket ---- */
    // Centred: with no avatar on stage the rocket is the focal point.
    const rx = GAME_W / 2 + 60;
    this.shipY += ((GAME_H * 0.54 - p * 130) - this.shipY) * (0.14 * GameDiff.speed);
    this.drawRocket(ctx, rx, this.shipY, p, t);

    // altitude ladder on the right edge
    ctx.save();
    ctx.strokeStyle = "rgba(148,163,184,.3)"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(GAME_W - 66, 120); ctx.lineTo(GAME_W - 66, GAME_H - 150); ctx.stroke();
    LAUNCH_STAGES.forEach((sg, i) => {
      const y = GAME_H - 150 - (i / (LAUNCH_STAGES.length - 1)) * (GAME_H - 280);
      const reached = alt >= sg.alt;
      ctx.fillStyle = reached ? "#facc15" : "#475569";
      ctx.beginPath(); ctx.arc(GAME_W - 66, y, reached ? 9 : 6, 0, Math.PI * 2); ctx.fill();
      label(ctx, sg.icon, GAME_W - 36, y, 22);
      ctx.fillStyle = reached ? "#fde68a" : "#64748b";
      ctx.font = "800 10px Segoe UI"; ctx.textAlign = "right"; ctx.textBaseline = "middle";
      ctx.fillText(sg.name, GAME_W - 82, y);
    });
    ctx.restore();

    /* ---- NO on-stage avatar ----------------------------------------
       This game deliberately draws no mannequin. The patient is standing in
       front of the sensor doing the movement themselves — a second figure
       miming it back adds nothing, and at a readable size it covered the
       telemetry panel and the phase rail. The camera inset (📷 in the control
       bar) already shows the live skeleton for anyone who wants to see it. */

    /* ---- phase coach: names the part of the rise they are in ----
       The phase comes from the engine (exercises.sts_phase), not from a
       local guess, so the coaching matches what is being scored. */
    const PHASE_TXT = {
      "seated": "Sit tall, feet flat under your knees",
      "lean forward": "Lean your chest forward over your feet",
      "rising": "Push through BOTH legs and rise",
      "standing": "Stand tall — hips and knees straight",
    };
    const PHASE_COL = { "seated": "#94a3b8", "lean forward": "#facc15",
                        "rising": "#fb923c", "standing": "#4ade80" };
    const rail = ["seated", "lean forward", "rising", "standing"];
    // Fall back to deriving it from progress when the engine hasn't sent one
    // (e.g. the preview harness, or before the first tracked frame).
    const ph = s.phase || (p < 0.08 ? "seated" : p < 0.3 ? "lean forward"
                                   : p < 0.9 ? "rising" : "standing");

    // phase rail, centred in the space the avatar used to occupy
    const railY = GAME_H - 152, railX0 = 250, railGap = 200;
    rail.forEach((nme, i) => {
      const x = railX0 + i * railGap, done = rail.indexOf(ph) >= i;
      if (i < 3) {
        ctx.strokeStyle = rail.indexOf(ph) > i ? PHASE_COL[nme] : "rgba(148,163,184,.22)";
        ctx.lineWidth = 4; ctx.lineCap = "round";
        ctx.beginPath(); ctx.moveTo(x + 16, railY); ctx.lineTo(x + railGap - 16, railY);
        ctx.stroke();
      }
      if (done) Glow.pool(ctx, x, railY, 34, PHASE_COL[nme], 0.4);
      ctx.fillStyle = done ? PHASE_COL[nme] : "rgba(148,163,184,.30)";
      ctx.beginPath(); ctx.arc(x, railY, nme === ph ? 13 : 8, 0, Math.PI * 2); ctx.fill();
      if (nme === ph) {
        ctx.strokeStyle = "#fff"; ctx.lineWidth = 2.5; ctx.stroke();
      }
      label(ctx, nme.toUpperCase(), x, railY + 28, 12,
            done ? PHASE_COL[nme] : "#64748b");
    });

    chip(ctx, PHASE_TXT[ph] || "", GAME_W / 2, GAME_H - 96, PHASE_COL[ph] || "#0f172a");

    Shake.end(ctx);

    this.drawThrustBar(ctx, 300, 200, 300, p);
    Glow.vignette(ctx, 0.36);
    scanlines(ctx, 0.035);
    hudFrame(ctx, "#f97316");
    tickFX(ctx, t);

    angleGauge(ctx, 140, 180, 56, s.angle, s.target, "Knee Extension");

    telemetryPanel(ctx, [
      ["Altitude", `${alt.toLocaleString()} m`, "#facc15"],
      ["Stands completed", s.valid ?? 0, "#22c55e"],
      ["Knee extension", s.angle == null ? "—" : `${s.angle.toFixed(0)}°`, "#38bdf8"],
      ["Peak this session", `${this.peakAngle.toFixed(0)}°`, "#a78bfa"],
      ["Phase", ph, PHASE_COL[ph] || "#e2e8f0"],
      ["Discarded", s.discarded ?? 0, "#f43f5e"],
    ], { title: "CHAIR-RISE TELEMETRY" });

    mocapBadge(ctx, s);
    planeBadge(ctx, this.plane);
    chip(ctx, `${st.icon} ${st.name} · ${alt.toLocaleString()} m`, GAME_W / 2, 52);
    label(ctx, p > 0.85 ? "STANDING — hold it, then sit back down under control"
                       : "Stand up from the chair to fire the boosters",
          GAME_W / 2, GAME_H - 30, 22, "#fde68a");
  }
};


/* ================= 11. MONSTER BLASTER (Hand Grasp / Cannon Fire) =================
   Optimal Viewing Plane: FRONT VIEW. Hover a hand over a target to lock on,
   then CLOSE the fist to fire. Grasp is read from the engine's handState (with
   a fingertip-distance fallback), so open/close therapy is measured, not faked.
   ================================================================================= */
const monsterBlasterGame = {
  id: "monster_blaster", icon: "👾", title: "Monster Blaster",
  desc: "Hover hand over a monster and close your fingers (hand grasp) to burn it with cannon lasers!",
  exercise: "Free Movement", tag: "Hand Grasp", plane: "Front View",

  init() {
    resetFX(); resetProjector("blaster");
    this.score = 0; this.kills = 0; this.grasps = 0;
    this.wasClosed = { left: false, right: false };
    this.closedFrames = { left: 0, right: 0 };
    this.stars = Backdrops.night();
    this.lasers = []; this.embers = [];
    // Difficulty sets how many monsters, how tough they are and how fast they
    // strafe. Hard = 7 fast monsters with 170 HP; Slow = 3 slow ones with 60.
    const SKINS = ["👾", "👹", "🤖", "👽", "🦑", "🐉", "🕷️"];
    // Health is set from the GRASP-HOLD DURATION we want, not picked by feel.
    // Damage is 3.2 per frame at ~60 fps, so 380 HP ~= 2 s of sustained hold
    // at Medium — a realistic therapeutic grasp hold. Slow ~1.2 s, Hard ~3.4 s.
    // (Was 100 HP = about half a second, which trained a flick, not a hold.)
    const hp = 380 * GameDiff.toughness;
    this.monsters = [];
    for (let i = 0; i < GameDiff.targetCount; i++) {
      this.monsters.push({
        x: 250 + Math.random() * (GAME_W - 500),
        y: 170 + Math.random() * 160,
        emoji: SKINS[i % SKINS.length],
        alive: true, hp, maxHp: hp,
        vx: (i % 2 ? -1 : 1) * (1.2 + Math.random() * 0.7) * GameDiff.speed,
        bob: Math.random() * 900,
      });
    }
  },

  onRep() {},

  drawCannon(ctx, x, y, aimX, aimY, hot) {
    const a = Math.atan2(aimY - y, aimX - x);
    ctx.save(); ctx.translate(x, y);
    Glow.pool(ctx, 0, 0, hot ? 96 : 58, hot ? "#f97316" : "#38bdf8", hot ? 0.6 : 0.3);
    // base
    ctx.fillStyle = "#334155";
    rr(ctx, -36, -14, 72, 46, 12); ctx.fill();
    ctx.strokeStyle = "#64748b"; ctx.lineWidth = 2; ctx.stroke();
    // barrel
    ctx.rotate(a);
    const bg = ctx.createLinearGradient(0, -12, 0, 12);
    bg.addColorStop(0, "#94a3b8"); bg.addColorStop(0.5, "#e2e8f0"); bg.addColorStop(1, "#475569");
    ctx.fillStyle = bg;
    rr(ctx, 0, -13, 82, 26, 8); ctx.fill();
    ctx.fillStyle = hot ? "#f97316" : "#38bdf8";
    ctx.beginPath(); ctx.arc(84, 0, 11, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  },

  /** Targeting reticle that tightens as the hand nears a monster. */
  drawReticle(ctx, x, y, locked, closed, t, known = true) {
    // Grey when the sensor can't classify the hand, so an untracked hand is
    // visibly different from a deliberately open one.
    const col = !known ? "#64748b" : closed ? "#f97316" : locked ? "#facc15" : "#38bdf8";
    const r = locked ? 46 : 62;
    const spin = t / (locked ? 340 : 900);
    ctx.save(); ctx.translate(x, y);
    Glow.pool(ctx, 0, 0, r * 1.9, col, closed ? 0.55 : 0.3);
    ctx.rotate(spin);
    ctx.strokeStyle = col; ctx.lineWidth = closed ? 4.5 : 3;
    for (let i = 0; i < 4; i++) {
      ctx.rotate(Math.PI / 2);
      ctx.beginPath(); ctx.arc(0, 0, r, 0.18, Math.PI / 2 - 0.18); ctx.stroke();
    }
    ctx.rotate(-spin);
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(-r - 14, 0); ctx.lineTo(-r + 12, 0); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(r - 12, 0); ctx.lineTo(r + 14, 0); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, -r - 14); ctx.lineTo(0, -r + 12); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, r - 12); ctx.lineTo(0, r + 14); ctx.stroke();
    ctx.fillStyle = col;
    ctx.beginPath(); ctx.arc(0, 0, closed ? 7 : 4, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  },

  draw(ctx, s, fx, t) {
    /* ---- night battlefield ---- */
    skyGradient(ctx, "#020617", "#111827");
    this.stars.draw(ctx, t);
    floor(ctx, { color1: "#1e293b", color2: "#020617", horizonY: 430, lanes: 10, rungs: 6 });

    const proj = makeProjector(s, "blaster", 360);
    HandTrail.push(proj.handL, proj.handR);

    Shake.begin(ctx, t);

    /* ---- monsters ---- */
    const mSize = 84 * GameDiff.targetScale;
    for (const m of this.monsters) {
      if (!m.alive) continue;
      m.x += m.vx * (1 + this.kills * 0.04);
      if (m.x < 200 || m.x > GAME_W - 200) m.vx *= -1;
      const my = m.y + Math.sin((t + m.bob) / 480) * 14;

      const hurt = m.hp < m.maxHp;
      Glow.pool(ctx, m.x, my, mSize * 0.88, hurt ? "#ef4444" : "#a855f7", 0.34);
      emoji(ctx, m.emoji, m.x, my, mSize);

      // health bar
      const bw = 84, bh = 9;
      ctx.fillStyle = "rgba(2,6,23,.75)";
      rr(ctx, m.x - bw / 2, my - 62, bw, bh, 4); ctx.fill();
      const frac = m.hp / m.maxHp;
      ctx.fillStyle = frac > 0.6 ? "#22c55e" : frac > 0.3 ? "#facc15" : "#ef4444";
      rr(ctx, m.x - bw / 2, my - 62, bw * Math.max(0, frac), bh, 4); ctx.fill();

      m.sy = my;
    }

    /* ---- HANDS ONLY — grasp is the exercise; the body is not scored here ---- */
    handOnly(ctx, proj, { width: 17 });
    HandTrail.draw(ctx);

    /* ---- hands: lock on + fire ---- */
    const checkHand = (screenPt, jointPt, tipPt, sideName, cannonX) => {
      if (!screenPt) return;
      const [hx, hy] = screenPt;
      const cannonY = GAME_H - 92;

      // Grasp comes from the engine, which prefers the Kinect's own hand
      // classifier. "unknown" means the sensor could not tell — treat that as
      // DO NOT FIRE, never as closed.
      //
      // The old client-side fallback (fingertip distance < 0.10 m) is gone on
      // purpose: HandTip is almost always an *inferred* joint and the SDK puts
      // an inferred tip on top of the hand, so that distance was ~0 and the
      // cannon fired permanently and could not be released.
      const hs = s.handState || {};
      const st = hs[sideName];
      const rawClosed = st === "closed";
      const known = st === "closed" || st === "open";

      // Require the fist to read closed for two CONSECUTIVE frames before it
      // counts. A single noisy frame from the hand classifier would otherwise
      // fire a shot the patient never intended, and with an open hand resting
      // over a monster that reads as the cannon firing by itself.
      this.closedFrames[sideName] = rawClosed ? (this.closedFrames[sideName] || 0) + 1 : 0;
      const closed = known && this.closedFrames[sideName] >= 2;

      if (closed && !this.wasClosed[sideName]) this.grasps++;
      this.wasClosed[sideName] = closed;

      // nearest live target
      let target = null, best = 1e9;
      for (const m of this.monsters) {
        if (!m.alive) continue;
        const d = Math.hypot(hx - m.x, hy - m.sy);
        if (d < best) { best = d; target = m; }
      }
      const locked = target && best < 88 * GameDiff.tolerance;

      this.drawReticle(ctx, hx, hy, locked, closed, t, known);
      this.drawCannon(ctx, cannonX, cannonY, hx, hy, closed && locked);

      // Tell the patient exactly why nothing is happening, rather than
      // leaving them waving an open hand at a monster wondering why.
      const why = !known ? "HAND NOT SEEN"
                : !closed ? "OPEN — CLOSE YOUR FIST"
                : !locked ? "CLOSED — MOVE OVER A MONSTER"
                : "FIRING";
      const whyCol = !known ? "#64748b" : !closed ? "#38bdf8"
                   : !locked ? "#facc15" : "#f97316";
      label(ctx, why, hx, hy + 72, 15, whyCol);

      if (locked && closed) {
        // Damage per frame is fixed, so higher toughness = must hold the fist
        // closed for longer. That IS the grasp-endurance progression.
        target.hp -= 3.2;
        this.lasers.push({ x1: cannonX, y1: cannonY, x2: target.x, y2: target.sy, t: 1.0 });
        for (let i = 0; i < 2; i++)
          this.embers.push({ x: target.x, y: target.sy, vx: (Math.random() - 0.5) * 6,
                             vy: -Math.random() * 5 - 1, t: 0 });
        emoji(ctx, "🔥", target.x, target.sy - 6, 46 + Math.sin(t / 40) * 6);

        if (target.hp <= 0) {
          target.alive = false;
          this.kills++;
          Combo.hit(performance.now());
          const pts = 100 * Combo.mult();
          this.score += pts;
          Splash.burst(target.x, target.sy, `+${pts}`, "#f97316", 15);
          fx.confetti(target.x, target.sy, "#ef4444");
          const m = target;
          setTimeout(() => {
            m.alive = true; m.hp = m.maxHp;
            m.x = 250 + Math.random() * (GAME_W - 500);
            m.y = 170 + Math.random() * 180;
          }, 1400 / GameDiff.spawnRate);   // Hard respawns much sooner
        }
      }
    };

    checkHand(proj.handL, proj.J.HandLeft || proj.J.WristLeft, proj.J.HandTipLeft || proj.J.ThumbLeft,
              "left", 130);
    checkHand(proj.handR, proj.J.HandRight || proj.J.WristRight, proj.J.HandTipRight || proj.J.ThumbRight,
              "right", GAME_W - 130);

    /* ---- laser beams ---- */
    for (let i = this.lasers.length - 1; i >= 0; i--) {
      const l = this.lasers[i];
      Glow.neon(ctx, "#f97316", 22, () => {
        ctx.strokeStyle = `rgba(254,215,170,${l.t})`; ctx.lineWidth = 12 * l.t + 2;
        ctx.lineCap = "round";
        ctx.beginPath(); ctx.moveTo(l.x1, l.y1); ctx.lineTo(l.x2, l.y2); ctx.stroke();
        ctx.strokeStyle = `rgba(255,255,255,${l.t * 0.9})`; ctx.lineWidth = 4 * l.t + 1;
        ctx.beginPath(); ctx.moveTo(l.x1, l.y1); ctx.lineTo(l.x2, l.y2); ctx.stroke();
      });
      l.t -= 0.16;
      if (l.t <= 0) this.lasers.splice(i, 1);
    }

    /* ---- embers ---- */
    this.embers = this.embers.filter(e => e.t < 1);
    for (const e of this.embers) {
      e.t += 0.04;
      ctx.fillStyle = `rgba(251,146,60,${1 - e.t})`;
      ctx.fillRect(e.x + e.vx * e.t * 26, e.y + e.vy * e.t * 22 + e.t * e.t * 70, 5, 5);
    }

    Shake.end(ctx);
    Glow.vignette(ctx, 0.46);
    scanlines(ctx, 0.045);
    hudFrame(ctx, "#f97316");
    tickFX(ctx, t);

    graspChips(ctx, s);

    telemetryPanel(ctx, [
      ["Score", this.score, "#facc15"],
      ["Monsters burned", this.kills, "#f97316"],
      ["Grasp cycles", this.grasps, "#22c55e"],
      ["Left hand", (s.handState && s.handState.left) || "—", "#38bdf8"],
      ["Right hand", (s.handState && s.handState.right) || "—", "#f43f5e"],
      ["Best streak", Combo.best, "#a78bfa"],
    ], { title: "GRASP TELEMETRY" });

    mocapBadge(ctx, s);
    planeBadge(ctx, this.plane);
    chip(ctx, `👾 Score ${this.score} · ${this.kills} burned`, GAME_W / 2, 52);
    label(ctx, proj.tracked ? "Hover a hand over a monster, then CLOSE your fist to fire"
                            : "Step into the sensor's view",
          GAME_W / 2, GAME_H - 34, 23, "#fed7aa");
  }
};


/* ================= 12. REHAB RUNNER (Endless Runner / Full Body) =================
   A Subway-Surfers-style endless runner steered entirely by whole-body posture:

     lean LEFT / RIGHT  ->  change lane
     jump (hips rise)   ->  hop the barriers

   Deliberately only two movements. A squat-to-duck mechanic was removed:
   combining a deep squat with a fast lane change is a fall risk for the
   patients this is aimed at, and two clean gestures are easier to coach and
   to score than three.

   All three gestures are read by the PYTHON engine
   (`exercises.compute_posture_gestures`) and arrive on the packet as
   `s.gestures`, so the movements are logged to the session CSV like every
   other clinical measure. The game never infers a gesture itself — it only
   renders and scores what the engine reports.

   3 hearts. Hitting an obstacle costs one and grants a brief invulnerability
   window. Losing all three ends the run. Missing a gesture is NOT punished on
   its own — only a collision is.
   ================================================================================= */

const RUN_LANES = [-1, 0, 1];
const RUN_LANE_W = 210;        // lane separation at the player's depth (px)
const RUN_HORIZON = 250;       // vanishing point Y
const RUN_PLAYER_Y = GAME_H - 118;
const RUN_DEPTH_K = 3.4;       // perspective falloff
/* Minimum depth separation between hazards (0..1 of the track). At 0.42 the
   next hazard cannot appear until the previous one is ~40% of the way in,
   which guarantees a reachable gap and stops obstacles arriving abreast. */
const RUN_MIN_GAP = 0.42;

/** Perspective factor for a normalized depth d (0 = at the player, 1 = horizon). */
const runPersp = (d) => 1 / (1 + Math.max(0, d) * RUN_DEPTH_K);

const runnerGame = {
  id: "runner", icon: "🏃", title: "Rehab Runner",
  desc: "Endless runner steered with your whole body — lean left/right to switch lanes and jump the barriers. Three hearts.",
  exercise: "Endless Runner", tag: "Full Body", plane: "Front View",

  /* The only game in the suite with a fail state, so its settings are mostly
     about how forgiving that fail state is. A patient who loses all three
     hearts in 20 s disengages; "no fail" keeps a frail patient moving. */
  settings: [
    { key: "lives", label: "Hearts", type: "range", min: 1, max: 9, step: 1, def: 3,
      help: "How many collisions before the run ends." },
    { key: "nofail", label: "No-fail mode", type: "toggle", def: false,
      help: "Collisions still flash and are counted in the report, but the run never ends." },
    { key: "obstacles", label: "Obstacle types", type: "select", def: "all",
      options: [["all", "Lean + jump + squat"], ["lean", "Lean only"], ["leanjump", "Lean + jump"]],
      help: "Restrict to the movements this patient is cleared to perform. Squats are the usual first exclusion." },
    { key: "speed", label: "Run speed", type: "range", min: 50, max: 150, step: 10, def: 100,
      help: "Percent of the difficulty band's speed. Lower gives more reaction time." },
  ],

  init() {
    resetFX(); resetProjector("runner");
    this.noFail = !!GS.get(this, "nofail");
    this.maxLives = GS.get(this, "lives") ?? 3;
    this.lives = this.maxLives;
    this.allowed = GS.get(this, "obstacles") || "all";
    this.speedMul = (GS.get(this, "speed") ?? 100) / 100;
    this.dist = 0;
    this.coins = 0;
    this.cleared = { jump: 0, dodge: 0 };
    this.obstacles = [];
    this.lane = 0;            // smoothed visual lane position
    this.targetLane = 0;
    this.laneChanges = 0; this._prevTargetLane = undefined;
    this.airborne = 0;        // seconds of jump remaining
    this.prevJump = false;
    this.invuln = 0;
    this.over = false;
    this.restartIn = 0;
    this.spawnAcc = 0;
    this.stars = Backdrops.night();
    this.lastT = 0;
    this.hitFlash = 0;
    this.bestDist = this.bestDist || 0;   // survives across runs in a session
  },

  onRep() {},   // no rep detector — this is a Free-Movement style session

  /* ---- world geometry ---------------------------------------------- */
  laneX(lane, d) {
    return GAME_W / 2 + lane * RUN_LANE_W * runPersp(d);
  },
  depthY(d) {
    return RUN_HORIZON + (RUN_PLAYER_Y - RUN_HORIZON) * runPersp(d);
  },

  /** Depth of the closest-to-spawn hazard, used to keep hazards apart. */
  nearestObstacleDepth() {
    let far = -1;
    for (const o of this.obstacles) if (o.kind !== "coin" && o.d > far) far = o.d;
    return far;
  },

  spawn() {
    // Never let two hazards sit close together in depth. Without this they
    // bunched up side by side across the lanes and there was simply nowhere
    // to go — the player lost hearts to a situation no movement could have
    // solved, which reads as broken rather than hard.
    if (this.nearestObstacleDepth() > 1 - RUN_MIN_GAP) return;

    // Only two obstacle types: hop it ("barrier"), or change lane around it
    // ("block"). The obstacle-types setting can exclude the jump, for a
    // patient cleared to weight-shift but not to leave the floor.
    const jumpOK = this.allowed !== "lean";
    const roll = Math.random();
    const kind = (jumpOK && roll < 0.5) ? "barrier" : "block";
    const lane = RUN_LANES[Math.floor(Math.random() * 3)];
    this.obstacles.push({ kind, lane, d: 1, hit: false, scored: false });

    // A coin trail in a DIFFERENT lane, rewarding a committed lane change.
    if (Math.random() < 0.5) {
      const free = RUN_LANES.filter(l => l !== lane);
      const cl = free[Math.floor(Math.random() * free.length)];
      for (let i = 0; i < 3; i++)
        this.obstacles.push({ kind: "coin", lane: cl, d: 1 + i * 0.06, hit: false });
    }
  },

  /* ---- drawing ------------------------------------------------------ */
  drawTrack(ctx, t) {
    // sky + ground
    skyGradient(ctx, "#0b1120", "#1e293b");
    this.stars.draw(ctx, t);
    const g = ctx.createLinearGradient(0, RUN_HORIZON, 0, GAME_H);
    g.addColorStop(0, "#1e293b"); g.addColorStop(1, "#0f172a");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.moveTo(this.laneX(-1.6, 1), RUN_HORIZON);
    ctx.lineTo(this.laneX(1.6, 1), RUN_HORIZON);
    ctx.lineTo(this.laneX(1.6, 0) + 500, GAME_H);
    ctx.lineTo(this.laneX(-1.6, 0) - 500, GAME_H);
    ctx.closePath(); ctx.fill();

    // lane divider rails
    for (const l of [-1.5, -0.5, 0.5, 1.5]) {
      ctx.strokeStyle = "rgba(148,163,184,.35)"; ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(this.laneX(l, 1), RUN_HORIZON);
      ctx.lineTo(this.laneX(l, 0) + (l > 0 ? 160 : -160), GAME_H);
      ctx.stroke();
    }
    // scrolling depth rungs — the sense of speed
    const scroll = (this.dist * 0.06) % 1;
    for (let i = 0; i < 14; i++) {
      const d = ((i + scroll) / 14);
      const y = this.depthY(d), p = runPersp(d);
      ctx.strokeStyle = `rgba(56,189,248,${0.05 + p * 0.22})`;
      ctx.lineWidth = 2 + p * 4;
      ctx.beginPath();
      ctx.moveTo(this.laneX(-1.6, d), y);
      ctx.lineTo(this.laneX(1.6, d), y);
      ctx.stroke();
    }
    Glow.pool(ctx, GAME_W / 2, RUN_HORIZON, 300, "#38bdf8", 0.22);
  },

  drawObstacle(ctx, o, t) {
    const p = runPersp(o.d);
    const x = this.laneX(o.lane, o.d);
    const y = this.depthY(o.d);
    const w = RUN_LANE_W * 0.78 * p;

    if (o.kind === "coin") {
      const r = 26 * p;
      const spin = Math.abs(Math.cos((t + o.lane * 300) / 260));
      Glow.pool(ctx, x, y - 60 * p, r * 3, "#facc15", 0.35);
      ctx.fillStyle = "#facc15";
      ctx.beginPath(); ctx.ellipse(x, y - 60 * p, r * (0.35 + spin * 0.65), r, 0, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#fde68a"; ctx.lineWidth = 2 * p + 1; ctx.stroke();
      return;
    }

    if (o.kind === "barrier") {
      // low hurdle — JUMP it
      const h = 76 * p;
      Glow.pool(ctx, x, y, w * 0.9, "#22c55e", 0.3);
      ctx.fillStyle = "#166534";
      rr(ctx, x - w / 2, y - h, w, h, 8 * p); ctx.fill();
      ctx.fillStyle = "#22c55e";
      rr(ctx, x - w / 2, y - h, w, h * 0.30, 8 * p); ctx.fill();
      for (let i = 0; i < 4; i++) {
        ctx.fillStyle = i % 2 ? "#f8fafc" : "#16a34a";
        ctx.fillRect(x - w / 2 + (i * w) / 4, y - h * 0.45, w / 4, h * 0.22);
      }
      if (p > 0.42) label(ctx, "JUMP", x, y - h - 22 * p, 26 * p, "#4ade80");


    } else {
      // full block — must CHANGE LANE
      const h = 190 * p;
      Glow.pool(ctx, x, y - h / 2, w, "#f43f5e", 0.32);
      const bg = ctx.createLinearGradient(x - w / 2, 0, x + w / 2, 0);
      bg.addColorStop(0, "#7f1d1d"); bg.addColorStop(0.5, "#dc2626"); bg.addColorStop(1, "#7f1d1d");
      ctx.fillStyle = bg;
      rr(ctx, x - w / 2, y - h, w, h, 10 * p); ctx.fill();
      ctx.strokeStyle = "rgba(254,226,226,.65)"; ctx.lineWidth = 3 * p;
      ctx.stroke();
      emoji(ctx, "🚧", x, y - h * 0.55, 64 * p);
      if (p > 0.42) label(ctx, "DODGE", x, y - h - 22 * p, 26 * p, "#fb7185");
    }
  },

  drawHearts(ctx, t) {
    const cx = 150, cy = 62;
    for (let i = 0; i < this.maxLives; i++) {
      const alive = i < this.lives;
      const x = cx + i * 54;
      const pulse = alive && this.lives === 1 ? 1 + 0.12 * Math.sin(t / 120) : 1;
      ctx.save();
      ctx.translate(x, cy); ctx.scale(pulse, pulse);
      if (alive) Glow.pool(ctx, 0, 0, 34, "#f43f5e", 0.45);
      ctx.globalAlpha = alive ? 1 : 0.22;
      emoji(ctx, alive ? "❤️" : "🖤", 0, 0, 44);
      ctx.restore();
    }
  },

  /* ---- main ---------------------------------------------------------- */
  draw(ctx, s, fx, t) {
    const dt = this.lastT ? Math.min(0.05, (t - this.lastT) / 1000) : 0.016;
    this.lastT = t;

    const g = s.gestures || null;
    const tracked = !!(g && g.tracked);

    /* ---- speed ramps with distance, scaled by difficulty ---- */
    const speed = (0.42 + Math.min(0.55, this.dist / 4200)) * GameDiff.speed * (this.speedMul ?? 1);

    /* ---- read the engine's gesture state ---- */
    if (tracked && !this.over) {
      // Route the engine's lane through the same Mirror setting every other
      // game uses, so leaning left always moves the runner left.
      this.targetLane = Mirror.lane(g.lane);
      // rising edge of the jump -> commit a fixed airtime, so a quick hop
      // still clears the hurdle even if the sensor only sees it briefly
      if (g.jump && !this.prevJump && this.airborne <= 0) {
        this.airborne = 0.78;
        if (typeof Sound !== "undefined" && Sound.tone) Sound.tone(560, 0.1, "triangle");
      }
      this.prevJump = g.jump;
    }
    if (this.airborne > 0) this.airborne -= dt;
    if (this.invuln > 0) this.invuln -= dt;
    if (this.hitFlash > 0) this.hitFlash -= dt * 2.2;

    // count committed lane changes (a trunk-lean transition) for the report
    if (this.targetLane !== this._prevTargetLane) {
      if (this._prevTargetLane !== undefined) this.laneChanges = (this.laneChanges || 0) + 1;
      this._prevTargetLane = this.targetLane;
    }
    // smooth the visual lane so switching reads as a slide, not a teleport
    this.lane += (this.targetLane - this.lane) * Math.min(1, dt * 9);

    const isAir = this.airborne > 0;

    /* ---- advance the world ---- */
    if (!this.over && tracked) {
      this.dist += speed * 60 * dt;
      this.spawnAcc += dt * GameDiff.spawnRate * (0.85 + speed * 0.6);
      const gap = 1.6;   // seconds between spawn attempts (was 1.05)
      if (this.spawnAcc >= gap) { this.spawnAcc = 0; this.spawn(); }

      for (const o of this.obstacles) o.d -= speed * dt * 0.62;

      /* ---- collision / clearing ---- */
      for (const o of this.obstacles) {
        if (o.scored || o.d > 0.075 || o.d < -0.075) continue;
        const sameLane = Math.abs(o.lane - this.lane) < 0.45;

        if (o.kind === "coin") {
          if (sameLane) {
            o.scored = true; o.collected = true;
            this.coins++;
            Combo.hit(performance.now());
            Splash.pop(this.laneX(o.lane, 0), this.depthY(0) - 60, `+${Combo.mult()}`, "#facc15");
          }
          continue;
        }

        o.scored = true;
        if (!sameLane) { this.cleared.dodge++; Combo.hit(performance.now()); continue; }

        const safe = (o.kind === "barrier" && isAir);
        if (safe) {
          this.cleared.jump++;
          Combo.hit(performance.now());
          Splash.ring(this.laneX(o.lane, 0), this.depthY(0) - 70, "#4ade80", 120);
        } else if (this.invuln <= 0) {
          // ---- took a hit ----
          // No-fail still counts and shows the collision (the report needs an
          // honest count) but never takes the last heart, so the run continues.
          this.collisions = (this.collisions || 0) + 1;
          if (!this.noFail) this.lives--;
          this.invuln = 1.6;
          this.hitFlash = 1;
          Combo.break_();
          Shake.kick(22);
          Splash.burst(this.laneX(o.lane, 0), this.depthY(0) - 70,
                       this.noFail ? "HIT" : "-1 ❤️", "#f43f5e", 18);
          if (typeof Sound !== "undefined" && Sound.miss) Sound.miss();
          if (this.lives <= 0) {
            this.over = true;
            this.restartIn = 6;
            this.bestDist = Math.max(this.bestDist, Math.round(this.dist));
          }
        }
      }
      this.obstacles = this.obstacles.filter(o => o.d > -0.2 && !o.collected);
    }

    if (this.over) {
      this.restartIn -= dt;
      if (this.restartIn <= 0) { const b = this.bestDist; this.init(); this.bestDist = b; }
    }

    /* ================= RENDER ================= */
    this.drawTrack(ctx, t);
    Shake.begin(ctx, t);

    // obstacles far -> near so nearer ones overlap correctly
    const sorted = this.obstacles.slice().sort((a, b) => b.d - a.d);
    for (const o of sorted) if (o.d > 0.02) this.drawObstacle(ctx, o, t);

    /* ---- the runner ---- */
    const px = this.laneX(this.lane, 0);
    const jumpArc = isAir ? Math.sin((1 - this.airborne / 0.78) * Math.PI) : 0;
    const lift = jumpArc * 150;
    const groundY = RUN_PLAYER_Y - lift;

    // shadow shrinks as they rise
    ctx.save();
    ctx.globalAlpha = 0.5 - jumpArc * 0.32;
    shadowAt(ctx, px, RUN_PLAYER_Y + 6, 74 - jumpArc * 26);
    ctx.restore();

    // flash while invulnerable
    const blink = this.invuln > 0 && Math.floor(this.invuln * 12) % 2 === 0;
    ctx.save();
    if (blink) ctx.globalAlpha = 0.35;
    if (tracked) {
      // The live skeleton already shows the real lean/squat — that IS the
      // feedback. Only the jump lift and lane slide are added by the game.
      trackedFigure(ctx, s.joints, {
        cx: px, groundY, scale: AVATAR.tracked, plane: "front",
      });
    } else {
      standingFigure(ctx, px, groundY - 150, AVATAR.figure, { lean: 0 });
    }
    ctx.restore();

    // speed lines while running
    if (!this.over && tracked) {
      ctx.strokeStyle = "rgba(226,232,240,.16)"; ctx.lineWidth = 3;
      for (let i = 0; i < 7; i++) {
        const ly = 300 + ((t * speed * 0.9 + i * 130) % 420);
        const lx = px + (i % 2 ? 150 : -150) + Math.sin(i) * 40;
        ctx.beginPath(); ctx.moveTo(lx, ly); ctx.lineTo(lx, ly + 46); ctx.stroke();
      }
    }

    Shake.end(ctx);

    /* ---- overlays ---- */
    if (this.hitFlash > 0) {
      ctx.fillStyle = `rgba(244,63,94,${this.hitFlash * 0.3})`;
      ctx.fillRect(0, 0, GAME_W, GAME_H);
    }
    Glow.vignette(ctx, 0.4);
    hudFrame(ctx, this.lives === 1 ? "#f43f5e" : "#38bdf8");
    tickFX(ctx, t);

    /* ---- HUD ---- */
    this.drawHearts(ctx, t);
    chip(ctx, `🏃 ${Math.round(this.dist)} m   ·   🪙 ${this.coins}`, GAME_W / 2, 58);

    // live gesture indicator — shows the patient exactly what the sensor reads
    const gy = GAME_H - 74;
    const chipFor = (txt, on, col, x) => {
      ctx.save();
      ctx.font = "900 15px Segoe UI";
      const w = ctx.measureText(txt).width + 40;
      ctx.fillStyle = on ? fxAlpha(col, 0.22) : "rgba(2,6,23,.7)";
      rr(ctx, x - w / 2, gy - 20, w, 40, 12); ctx.fill();
      ctx.strokeStyle = on ? col : "rgba(148,163,184,.28)"; ctx.lineWidth = on ? 2.5 : 1.5;
      ctx.stroke();
      ctx.fillStyle = on ? col : "#64748b";
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(txt, x, gy + 1);
      ctx.restore();
    };
    chipFor("◀ LEAN LEFT", this.targetLane === -1, "#38bdf8", GAME_W / 2 - 210);
    chipFor("JUMP", isAir, "#4ade80", GAME_W / 2);
    chipFor("LEAN RIGHT ▶", this.targetLane === 1, "#38bdf8", GAME_W / 2 + 210);

    telemetryPanel(ctx, [
      ["Distance", `${Math.round(this.dist)} m`, "#38bdf8"],
      ["Best run", `${this.bestDist} m`, "#a78bfa"],
      ["Trunk lean", g ? `${g.lean.toFixed(0)}°` : "—", "#e2e8f0"],
      ["Jumps cleared", this.cleared.jump, "#4ade80"],
      ["Lane dodges", this.cleared.dodge, "#38bdf8"],
      ["Lane changes", this.laneChanges || 0, "#a78bfa"],
    ], { title: "RUNNER TELEMETRY" });

    mocapBadge(ctx, s);
    planeBadge(ctx, this.plane);

    if (!tracked) {
      ctx.fillStyle = "rgba(2,6,23,.72)"; ctx.fillRect(0, 0, GAME_W, GAME_H);
      label(ctx, "Step into the sensor's view to start running", GAME_W / 2, GAME_H / 2, 34, "#e2e8f0");
    } else if (this.over) {
      ctx.fillStyle = "rgba(2,6,23,.80)"; ctx.fillRect(0, 0, GAME_W, GAME_H);
      label(ctx, "RUN OVER", GAME_W / 2, 250, 84, "#f43f5e");
      label(ctx, `${Math.round(this.dist)} m   ·   ${this.coins} coins`, GAME_W / 2, 340, 40, "#facc15");
      label(ctx, `Jumped ${this.cleared.jump}   ·   Dodged ${this.cleared.dodge}`,
            GAME_W / 2, 400, 26, "#94a3b8");
      label(ctx, `Restarting in ${Math.ceil(this.restartIn)}…`, GAME_W / 2, 480, 30, "#e2e8f0");
      label(ctx, "Stay in frame — the next run starts on its own.", GAME_W / 2, 530, 20, "#64748b");
    } else {
      label(ctx, "Lean left or right to switch lanes  ·  Jump the green hurdles",
            GAME_W / 2, GAME_H - 26, 21, "#cbd5e1");
    }
  }
};


/* ---------------- registry (12 original + Plus games merge in games_plus.js) ---------------- */
const GAMES = [
  appleGame, pedalGame, wingsGame, stepsGame,
  soccerGame, metronomeGame, owlGame,
  balloonPopGame, goalkeeperGame, sitToStandGame, monsterBlasterGame,
  runnerGame
];
// games_plus.js appends 15 more into GAMES after this file loads.