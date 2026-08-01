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
  init() { this.apples = 0; },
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
    chip(ctx, `${this.apples} Apples`, basketX, basketY + 48);

    // Mannequin Avatar in Pure Side View
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 380, groundY: 600, scale: 240, plane: "side" });
    } else {
      // Angle posed mannequin in pure side profile facing right
      const armUp = 0.05;
      const armLow = 0.05 + p * (Math.PI * 0.75); // Forearm flexes up toward shoulder
      sideFigure(ctx, 380, 470, 0.88, { facing: 1, armUpper: armUp, armLower: armLow });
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
  init() { this.rot = 0; this.lit = 0; this.prevP = 0; },
  onRep(fx) { this.lit++; fx.confetti(GAME_W / 2, 160, "#facc15"); },
  draw(ctx, s, fx, t) {
    groundScene(ctx, "#0f172a", "#334155", "#0f172a", { horizonY: 310 });
    const p = Math.max(0, Math.min(1, s.p));
    this.rot += (p - this.prevP) * 2.5; this.prevP = p;

    // Laboratory lightbulbs string
    for (let i = 0; i < 10; i++) {
      const on = i < (this.lit % 10 === 0 && this.lit > 0 ? 10 : this.lit % 10);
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
      trackedFigure(ctx, s.joints, { cx: hipX + 80, groundY: wy + 110, scale: 220, plane: "side" });
    } else {
      profileSeatedLeg(ctx, hipX, hipY, p);
    }

    angleGauge(ctx, 130, 240, 52, s.angle, s.target, "Knee Flexion");
    planeBadge(ctx, this.plane);
    chip(ctx, `Bulbs Lit: ${this.lit}`, GAME_W / 2, 640);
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
  init() { this.flaps = 0; this.scroll = 0; this.by = GAME_H / 2; },
  onRep(fx) { this.flaps++; fx.confetti(GAME_W / 2 + 250, this.by, "#38bdf8"); },
  draw(ctx, s, fx, t) {
    skyGradient(ctx, "#0284c7", "#e0f2fe");
    this.scroll += 3;
    for (let i = 0; i < 4; i++)
      emoji(ctx, "☁️", ((i * 420 - this.scroll) % (GAME_W + 240) + GAME_W + 240) % (GAME_W + 240) - 120,
            110 + i * 90, 70);

    const p = Math.max(0, Math.min(1, s.p));
    const targetY = (GAME_H - 200) - p * (GAME_H - 380);
    this.by += (targetY - this.by) * 0.12;
    
    // Bird avatar flying
    ctx.save(); ctx.translate(GAME_W / 2 + 250, this.by);
    const wa = -p * 1.1;
    ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 16; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(90 * Math.cos(wa), 90 * Math.sin(wa)); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-90 * Math.cos(wa), 90 * Math.sin(wa)); ctx.stroke();
    emoji(ctx, "🐦", 0, 0, 80); ctx.restore();

    // Mannequin Avatar in Front View (Abduction)
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 360, groundY: GAME_H - 110, scale: 240, plane: "front" });
    } else {
      const shX = 360, shY = GAME_H - 300;
      const abdAng = Math.PI * 0.5 - p * Math.PI * 0.5;
      const hx = shX - 150 * Math.sin(abdAng), hy = shY + 150 * Math.cos(abdAng);
      standingFigure(ctx, shX, shY, 0.92);
      reachArm(ctx, shX - 24, shY + 8, hx, hy, 15, -1);
      reachArm(ctx, shX + 24, shY + 8, shX + 20, shY + 92, 15, 1);
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Abduction Angle");
    planeBadge(ctx, this.plane);
    chip(ctx, `Bird Flaps: ${this.flaps}`, GAME_W / 2, 60);
    label(ctx, "Raise your arm laterally out to the side (Wing Flap)", GAME_W / 2, 110, 24, "#0c4a6e");
  }
};


/* ================= 5. STEP CLIMBER (Hip Flexion) ================= */
/* Optimal Viewing Plane: PURE SIDE VIEW (thigh lifting forward to step up stairs is 100% visible) */
const stepsGame = {
  id: "steps", icon: "🪜", title: "Step Climber",
  desc: "Lift your thigh forward to step up the mountain stairs to the summit flag!",
  exercise: "Hip Flexion-Extension", tag: "Hip", plane: "Side View",
  init() { this.step = 0; },
  onRep(fx) { this.step++; fx.confetti(300 + (this.step % 10) * 90, 560 - (this.step % 10) * 44, "#4ade80"); },
  draw(ctx, s, fx, t) {
    skyGradient(ctx, "#1e1b4b", "#60a5fa");
    
    // Mountain Staircase
    ctx.fillStyle = "#475569";
    for (let i = 0; i < 10; i++) { rr(ctx, 240 + i * 90, 600 - i * 44, 88, GAME_H, 6); ctx.fill(); }
    emoji(ctx, "🚩", 240 + 9 * 90 + 44, 600 - 9 * 44 - 70, 64);
    
    const p = Math.max(0, Math.min(1, s.p));
    const i = this.step % 10;
    const px = 300 + i * 90, py = 600 - i * 44;

    // Mannequin Avatar in Pure Side View (Hip Flexion)
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: px - 20, groundY: py, scale: 190, plane: "side" });
    } else {
      const thighAng = 0.05 + p * (Math.PI * 0.50);
      const shankAng = 0.05 + p * (Math.PI * 0.25);
      sideFigure(ctx, px - 35, py - 90, 0.76, { facing: 1, thighAngle: thighAng, shankAngle: shankAng });
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Hip Flexion");
    planeBadge(ctx, this.plane);
    chip(ctx, `Steps: ${this.step}`, GAME_W / 2, 60);
    label(ctx, "Lift your thigh forward to climb each step (Side Profile)", GAME_W / 2, 110, 24, "#ffffff");
    if (this.step > 0 && this.step % 10 === 0) label(ctx, "SUMMIT REACHED! 🎉", GAME_W / 2, 170, 38, "#facc15");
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
  init() { this.holes = 0; this.bugs = []; this.chips = []; },
  onRep(fx) {
    this.holes++;
    for (let i = 0; i < 3; i++)
      this.bugs.push({ x: GAME_W - 370, y: 320, vx: 2 + Math.random() * 3, vy: -3 - Math.random() * 2, t: 0 });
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
      trackedFigure(ctx, s.joints, { cx: 200, groundY: 600, scale: 200, plane: "side", headPitch: p * 0.75 });
    } else {
      sideFigure(ctx, 200, 560, 0.82, { facing: 1, headPitch: p * 0.75 });
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Neck Nod Angle");
    planeBadge(ctx, this.plane);
    chip(ctx, `Holes drilled: ${this.holes}`, GAME_W / 2, 60);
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
  init() { this.beats = 0; this.notes = []; },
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
      emoji(ctx, "🎵", n.x + Math.sin(n.t * 9) * 24, n.y - n.t * 260, 44 - n.t * 12);
    }

    // Mannequin Avatar in Front View (Head Roll / Ear to Shoulder)
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 200, groundY: GAME_H - 120, scale: 220, plane: "front" });
    } else {
      standingFigure(ctx, 200, GAME_H - 250, 0.82, { lean: 0, headTilt: p * 0.65 });
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Side Tilt");
    planeBadge(ctx, this.plane);
    chip(ctx, `Beats Kept: ${this.beats}`, GAME_W / 2, 60);
    label(ctx, "Ear toward shoulder — left, then right", GAME_W / 2, 680, 22, "#e9d5ff");
  }
};


/* ================= 10. OWL WATCH (Neck Rotation) ================= */
/* Optimal Viewing Plane: FRONT / ORIENTATION VIEW (head turning left/right with sight beam) */
const owlGame = {
  id: "owl", icon: "🦉", title: "Owl Watch",
  desc: "Turn your head fully from left to right (yaw rotation) to spot every hidden mouse.",
  exercise: "Neck Rotation", tag: "Neck", plane: "Front View (Yaw)",
  init() { this.caught = 0; this.mouseSide = 1; },
  onRep(fx) {
    this.caught++;
    fx.confetti(this.mouseSide > 0 ? GAME_W - 140 : 140, 520, "#facc15");
    this.mouseSide *= -1;
  },
  draw(ctx, s, fx, t) {
    skyGradient(ctx, "#0f172a", "#312e81");
    emoji(ctx, "🌙", 160, 110, 80);
    for (let i = 0; i < 14; i++)
      emoji(ctx, "✨", (i * 173) % GAME_W, (i * 97) % 250 + 30, 16);
    
    // Perch Branch
    ctx.strokeStyle = "#7c4a12"; ctx.lineWidth = 26; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(240, 470); ctx.quadraticCurveTo(GAME_W / 2, 430, GAME_W - 240, 470); ctx.stroke();
    
    const p = Math.max(-1, Math.min(1, s.p));
    
    // Owl Avatar head turning
    ctx.save(); ctx.translate(GAME_W / 2, 330); ctx.rotate(p * 0.95);
    emoji(ctx, "🦉", 0, 0, 130); ctx.restore();

    // Target Mouse
    const mx = this.mouseSide > 0 ? GAME_W - 140 : 140;
    const looking = (this.mouseSide > 0 && p > 0.85) || (this.mouseSide < 0 && p < -0.85);
    emoji(ctx, "🐭", mx, 560 + Math.sin(t / 250) * 8, looking ? 74 : 56);
    
    if (looking) {
      emoji(ctx, "👀", mx, 490, 40);
      // Sight line beam
      ctx.strokeStyle = "rgba(250,204,21,.40)"; ctx.lineWidth = 6;
      ctx.beginPath(); ctx.moveTo(GAME_W / 2, 330); ctx.lineTo(mx, 530); ctx.stroke();
    }

    // Mannequin Avatar in Front View (Head Yaw Turn)
    if (s.joints && Object.keys(s.joints).length) {
      trackedFigure(ctx, s.joints, { cx: 200, groundY: GAME_H - 120, scale: 170, plane: "front", headTurn: p * 0.95 });
    } else {
      standingFigure(ctx, 200, GAME_H - 220, 0.65, { lean: 0, headTurn: p * 0.95 });
    }

    angleGauge(ctx, 130, 160, 52, s.angle, s.target, "Neck Turn Angle");
    planeBadge(ctx, this.plane);
    chip(ctx, `Mice Spotted: ${this.caught}`, GAME_W / 2, 60);
    label(ctx, this.mouseSide > 0 ? "Turn your head fully RIGHT →" : "← Turn your head fully LEFT",
          GAME_W / 2, 660, 26, "#c7d2fe");
  }
};


/* ---------------- registry (7 active games) ---------------- */
const GAMES = [
  appleGame, pedalGame, wingsGame, stepsGame,
  soccerGame, metronomeGame, owlGame,
];
