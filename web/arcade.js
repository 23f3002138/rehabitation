/* ================================================================
   arcade.js — 50 rehabilitation games built on 8 movement engines.
   All body input comes from the server's joint stream (S.joints, meters).
   The server logs every joint every frame and computes clinical motion
   metrics (CoM sway, symmetry, path length) independently of the games.
   Games additionally report hits / misses / accuracy / reaction times.
   ================================================================ */

/* ---------------- body input: cursors from 3D joints ---------------- */
const PXM = 520;                       // pixels per meter on screen
function bodyInput(S) {
  const J = S.joints || {};
  const o = { hands: {}, feet: {}, lean: 0, kneeLift: { L: 0, R: 0 },
              punch: { L: 0, R: 0 }, handY: { L: 0, R: 0 }, tracked: false };
  const ref = J.SpineShoulder, base = J.SpineBase;
  if (!ref || !base) return o;
  o.tracked = true;
  for (const [k, name] of [["L", "WristLeft"], ["R", "WristRight"]]) {
    const j = J[name];
    if (j) {
      o.hands[k] = { x: GAME_W / 2 + (j[0] - ref[0]) * PXM,
                     y: GAME_H * 0.46 - (j[1] - ref[1]) * PXM };
      o.punch[k] = ref[2] - j[2];              // + = hand pushed forward (m)
      o.handY[k] = j[1] - ref[1];              // + = hand above shoulders (m)
    }
  }
  for (const [k, name] of [["L", "AnkleLeft"], ["R", "AnkleRight"]]) {
    const j = J[name];
    if (j) o.feet[k] = { x: GAME_W / 2 + (j[0] - base[0]) * PXM,
                         y: GAME_H * 0.92 - (j[1] - base[1]) * PXM * 0.8,
                         ry: j[1] - base[1] };
  }
  o.lean = ref[0] - base[0];                    // meters, + = patient's right
  if (J.KneeLeft && J.HipLeft) o.kneeLift.L = J.KneeLeft[1] - J.HipLeft[1] + 0.45;
  if (J.KneeRight && J.HipRight) o.kneeLift.R = J.KneeRight[1] - J.HipRight[1] + 0.45;
  return o;
}
const dist2 = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

/* ---------------- shared metric tracking ---------------- */
class Meter {
  constructor() { this.hits = 0; this.misses = 0; this.rt = []; }
  hit(bornT, now) { this.hits++; if (bornT) this.rt.push((now - bornT) / 1000); }
  miss() { this.misses++; }
  metrics() {
    const n = this.hits + this.misses;
    return {
      hits: this.hits, misses: this.misses,
      accuracy: n ? +(this.hits / n).toFixed(3) : 0,
      avg_reaction_s: this.rt.length ? +(this.rt.reduce((a, b) => a + b) / this.rt.length).toFixed(2) : 0,
      best_reaction_s: this.rt.length ? +Math.min(...this.rt).toFixed(2) : 0,
    };
  }
}
function drawHands(ctx, inp, style = "✋") {
  personIK(ctx, {
    x: GAME_W / 2, groundY: GAME_H - 60, scale: 1.05,
    lean: Math.max(-0.3, Math.min(0.3, (inp.lean || 0) * 1.4)),
    handL: inp.hands.L, handR: inp.hands.R,
  });
  for (const k of ["L", "R"])
    if (inp.hands[k]) emoji(ctx, style, inp.hands[k].x, inp.hands[k].y - 8, 38);
}
const HUMAN_AVATARS = new Set([undefined, "🧍", "🤸", "🚶"]);
function bigMsg(ctx, txt, color = "#e2e8f0") { label(ctx, txt, GAME_W / 2, 66, 26, color); }
function subMsg(ctx, txt, color = "#94a3b8") { label(ctx, txt, GAME_W / 2, GAME_H - 40, 22, color); }

/* ================================================================
   ENGINE 1 — REACH: touch targets with a hand.
   modes: basic | moving | sort | color | sequence | memory | simon |
          pick | signal
   ================================================================ */
class ReachEngine {
  constructor(cfg) {
    this.cfg = cfg; this.m = new Meter(); this.targets = [];
    this.score = 0; this.lastSpawn = 0; this.seqNext = 1;
    this.memory = { phase: "show", seq: [], idx: 0, t0: 0 };
    this.simonOk = true; this.instr = null; this.instrT = 0;
    this.sortHeld = null;
  }
  zonePoint() {
    const z = this.cfg.zone || "upper";
    const rx = () => 180 + Math.random() * (GAME_W - 360);
    if (z === "overhead" || z === "ceiling") return [rx(), 90 + Math.random() * 130];
    if (z === "upper") return [rx(), 120 + Math.random() * 260];
    if (z === "wide") return [120 + Math.random() * (GAME_W - 240), 120 + Math.random() * 440];
    return [rx(), 110 + Math.random() * (GAME_H - 260)];    // full
  }
  spawn(t) {
    const c = this.cfg;
    const many = c.many || 1;
    while (this.targets.length < many) {
      const [x, y] = this.zonePoint();
      const tg = { x, y, r: c.small ? 34 : 52, born: t,
                   emoji: Array.isArray(c.emoji) ? c.emoji[(Math.random() * c.emoji.length) | 0] : c.emoji,
                   vx: 0, vy: 0 };
      if (c.mode === "color") {
        const cols = [["RED", "#ef4444"], ["BLUE", "#3b82f6"], ["GREEN", "#22c55e"], ["YELLOW", "#eab308"]];
        tg.set = cols; this.instr = cols[(Math.random() * 4) | 0];
        this.targets = cols.map((cc, i) => ({ x: 240 + i * 270, y: 300, r: 60, born: t, color: cc }));
        return;
      }
      if (c.mode === "sequence") {
        this.targets = [1, 2, 3, 4, 5].map(n => {
          const [xx, yy] = this.zonePoint(); return { x: xx, y: yy, r: 50, born: t, num: n };
        });
        this.seqNext = 1; return;
      }
      if (c.mode === "memory") {
        this.memory = { phase: "show", seq: Array.from({ length: 3 }, () => (Math.random() * 6) | 0),
                        idx: 0, t0: t };
        this.targets = Array.from({ length: 6 }, (_, i) =>
          ({ x: 240 + (i % 3) * 400, y: 220 + ((i / 3) | 0) * 260, r: 62, born: t, tile: i }));
        return;
      }
      if (c.mode === "pick") {
        const items = ["🍞", "🥛", "🍎", "🧀", "🥚", "🥕"];
        this.instr = items[(Math.random() * items.length) | 0];
        this.targets = items.map((em, i) =>
          ({ x: 190 + i * 180, y: 260 + (i % 2) * 200, r: 54, born: t, emoji: em }));
        return;
      }
      if (c.mode === "sort") {
        tg.x = GAME_W / 2; tg.y = 300;
        tg.gem = Math.random() < 0.5 ? ["💎", 0] : ["🔴", 1];
        this.targets = [tg]; this.sortHeld = null; return;
      }
      if (c.mode === "simon") { tg.simon = Math.random() < 0.6; this.simonOk = tg.simon; }
      if (c.mode === "signal") {
        tg.sideCmd = Math.random() < 0.5 ? "L" : "R";
        tg.x = tg.sideCmd === "L" ? 300 : GAME_W - 300; tg.y = 170;
      }
      this.targets.push(tg);
    }
  }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || ((cx) => groundScene(cx, "#0e7490", "#a5f3fc", "#164e63", { horizonY: 260 })))(ctx, t);
    if (!this.targets.length || (c.mode === "basic" && this.targets.length < (c.many || 1)))
      this.spawn(t);
    // ttl expiry (shrinks slightly as the player levels up)
    if (c.ttl) {
      const ttl = c.ttl / Diff.mul;
      for (const tg of this.targets)
        if ((t - tg.born) / 1000 > ttl) { this.m.miss(); tg.dead = true; }
      this.targets = this.targets.filter(tg => !tg.dead);
    }
    // movement (butterflies etc.)
    if (c.moving) for (const tg of this.targets) {
      tg.vx += (Math.random() - .5) * 0.6; tg.vy += (Math.random() - .5) * 0.6;
      tg.vx *= 0.97; tg.vy *= 0.97; tg.x += tg.vx; tg.y += tg.vy;
      tg.x = Math.max(140, Math.min(GAME_W - 140, tg.x));
      tg.y = Math.max(110, Math.min(GAME_H - 200, tg.y));
    }

    /* mode-specific drawing & hit logic */
    if (c.mode === "memory") return this.updateMemory(ctx, S, fx, t, inp);
    if (c.mode === "signal") return this.updateSignal(ctx, S, fx, t, inp);

    for (const tg of this.targets) {
      if (tg.color) {                               // color-match circles
        ctx.fillStyle = tg.color[1]; ctx.beginPath(); ctx.arc(tg.x, tg.y, tg.r, 0, 7); ctx.fill();
      } else if (tg.num) {
        ctx.fillStyle = tg.num < this.seqNext ? "#334155" : "#1d4ed8";
        ctx.beginPath(); ctx.arc(tg.x, tg.y, tg.r, 0, 7); ctx.fill();
        label(ctx, tg.num, tg.x, tg.y, 34, "#fff");
      } else if (tg.gem) {
        emoji(ctx, this.sortHeld ? "✊" : tg.gem[0], tg.x, tg.y, 64);
      } else {
        if (c.mode === "simon") {
          ctx.strokeStyle = tg.simon ? "#22c55e" : "#ef4444"; ctx.lineWidth = 8;
          ctx.beginPath(); ctx.arc(tg.x, tg.y, tg.r + 14, 0, 7); ctx.stroke();
        }
        emoji(ctx, tg.emoji, tg.x, tg.y, tg.r * 1.6);
      }
    }
    if (c.mode === "sort") {   // bins
      emoji(ctx, "🟦", 170, 560, 100); emoji(ctx, "🟥", GAME_W - 170, 560, 100);
      label(ctx, "💎", 170, 490, 30); label(ctx, "🔴", GAME_W - 170, 490, 30);
    }
    if (this.instr && c.mode === "color")
      bigMsg(ctx, `Touch  ${this.instr[0]}`, this.instr[1]);
    if (this.instr && c.mode === "pick") bigMsg(ctx, `Find and touch:  ${this.instr}`);
    if (c.mode === "sequence") bigMsg(ctx, `Touch the numbers in order — next: ${this.seqNext}`);
    if (c.mode === "simon") bigMsg(ctx, "GREEN ring = touch it!  RED ring = do NOT touch!");
    if (c.deco) c.deco(ctx, t);

    // hand hits
    for (const k of ["L", "R"]) {
      const h = inp.hands[k]; if (!h) continue;
      for (const tg of this.targets) {
        if (dist2(h, tg) < tg.r + 30) {
          if (tg.color) {
            if (tg.color[0] === this.instr[0]) { this.hitFx(fx, tg, t); this.targets = []; }
            else { this.m.miss(); this.targets = []; }
          } else if (tg.num) {
            if (tg.num === this.seqNext) {
              this.hitFx(fx, tg, t); tg.dead = true; this.seqNext++;
              if (this.seqNext > 5) this.targets = [];
              else this.targets = this.targets.filter(x => !x.dead);
            }
          } else if (tg.gem) {
            if (!this.sortHeld) { this.sortHeld = tg.gem; tg.follow = k; }
          } else if (c.mode === "simon") {
            if (tg.simon) this.hitFx(fx, tg, t); else this.m.miss();
            this.targets = this.targets.filter(x => x !== tg);
          } else if (c.mode === "pick") {
            if (tg.emoji === this.instr) { this.hitFx(fx, tg, t); this.targets = []; }
            else { this.m.miss(); }
          } else {
            this.hitFx(fx, tg, t);
            this.targets = this.targets.filter(x => x !== tg);
          }
          break;
        }
      }
      // sort: carry gem to bin
      if (this.sortHeld && this.targets[0] && this.targets[0].follow === k) {
        this.targets[0].x = h.x; this.targets[0].y = h.y;
        const binL = { x: 170, y: 560 }, binR = { x: GAME_W - 170, y: 560 };
        if (dist2(h, binL) < 90) this.finishSort(fx, 0, t);
        else if (dist2(h, binR) < 90) this.finishSort(fx, 1, t);
      }
    }
    drawHands(ctx, inp);
    subMsg(ctx, c.hint || "Reach and touch the targets!");
  }
  finishSort(fx, bin, t) {
    if (this.sortHeld[1] === bin) this.hitFx(fx, { x: bin ? GAME_W - 170 : 170, y: 560, born: this.targets[0].born }, t);
    else this.m.miss();
    this.targets = []; this.sortHeld = null;
  }
  updateMemory(ctx, S, fx, t, inp) {
    const mem = this.memory;
    for (const tg of this.targets) {
      const lit = (mem.phase === "show" &&
        mem.seq[Math.floor((t - mem.t0) / 700) % mem.seq.length] === tg.tile &&
        ((t - mem.t0) % 700) < 450);
      ctx.fillStyle = lit ? "#facc15" : "#1e3a8a";
      rr(ctx, tg.x - 62, tg.y - 62, 124, 124, 16); ctx.fill();
    }
    if (mem.phase === "show") {
      bigMsg(ctx, "MEMORIZE the flashing tiles…");
      if (t - mem.t0 > 700 * mem.seq.length * 2) { mem.phase = "recall"; mem.idx = 0; }
    } else {
      bigMsg(ctx, `Now touch them in order  (${mem.idx}/${mem.seq.length})`);
      for (const k of ["L", "R"]) {
        const h = inp.hands[k]; if (!h) continue;
        for (const tg of this.targets) {
          if (dist2(h, tg) < 80 && !tg.cool) {
            tg.cool = 30;
            if (tg.tile === mem.seq[mem.idx]) {
              this.hitFx(fx, tg, t); mem.idx++;
              if (mem.idx >= mem.seq.length) this.targets = [];   // new round
            } else this.m.miss();
          }
        }
      }
    }
    for (const tg of this.targets) if (tg.cool) tg.cool--;
    drawHands(ctx, inp);
  }
  updateSignal(ctx, S, fx, t, inp) {
    const tg = this.targets[0];
    if (!tg) return;
    skyGradient(ctx, "#111827", "#1f2937");
    emoji(ctx, "🚦", GAME_W / 2, 200, 130);
    label(ctx, tg.sideCmd === "L" ? "⬅ RAISE LEFT ARM" : "RAISE RIGHT ARM ➡",
          GAME_W / 2, 380, 40, "#4ade80");
    const up = inp.handY[tg.sideCmd] > 0.18;
    const wrong = inp.handY[tg.sideCmd === "L" ? "R" : "L"] > 0.18;
    if (up && !wrong) { this.hitFx(fx, { x: GAME_W / 2, y: 380, born: tg.born }, t); this.targets = []; }
    else if (wrong) { this.m.miss(); this.targets = []; }
    drawHands(ctx, inp);
  }
  hitFx(fx, tg, t) { this.m.hit(tg.born, t); this.score += 10; fx.confetti(tg.x, tg.y, "#facc15"); }
  metrics() { return this.m.metrics(); }
}

/* ================================================================
   ENGINE 2 — CATCH: falling objects caught with hands.
   ================================================================ */
class CatchEngine {
  constructor(cfg) { this.cfg = cfg; this.m = new Meter(); this.items = []; this.score = 0; }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || ((cx) => groundScene(cx, "#7c3aed", "#c4b5fd", "#312e81", { horizonY: 260 })))(ctx, t);
    if (Math.random() < 0.022 * Diff.mul && this.items.length < 4) {
      const lane = c.lanes ? (Math.random() * c.lanes) | 0 : null;
      this.items.push({
        x: lane != null ? 240 + lane * ((GAME_W - 480) / (c.lanes - 1)) : 180 + Math.random() * (GAME_W - 360),
        y: -40, born: t,
        emoji: c.items[(Math.random() * c.items.length) | 0],
        vy: (2.6 + Math.random() * 2) * Diff.mul,
      });
    }
    if (c.deco) c.deco(ctx, t);
    for (const it of this.items) {
      it.y += it.vy;
      emoji(ctx, it.emoji, it.x, it.y, 58);
      if (it.y > GAME_H - 60) { it.dead = true; this.m.miss(); }
      for (const k of ["L", "R"]) {
        const h = inp.hands[k];
        if (h && dist2(h, it) < 70) {
          it.dead = true; this.m.hit(it.born, t); this.score += 10;
          fx.confetti(it.x, it.y, "#4ade80");
        }
      }
    }
    this.items = this.items.filter(i => !i.dead);
    drawHands(ctx, inp, c.hand || "🤲");
    subMsg(ctx, c.hint || "Catch them with either hand before they fall!");
  }
  metrics() { return this.m.metrics(); }
}

/* ================================================================
   ENGINE 3 — TRACE: wipe/paint cells or follow waypoint paths.
   modes: grid | path | free
   ================================================================ */
class TraceEngine {
  constructor(cfg) {
    this.cfg = cfg; this.m = new Meter(); this.score = 0;
    this.cells = []; this.way = []; this.trail = []; this.round = 0;
    this.reset(0);
  }
  reset(t) {
    const c = this.cfg;
    if (c.mode === "grid") {
      this.cells = [];
      const rows = c.rows || 4, cols = c.cols || 6, cw = 900 / cols, ch = 420 / rows;
      for (let r = 0; r < rows; r++) for (let q = 0; q < cols; q++)
        this.cells.push({ x: 190 + q * cw + cw / 2, y: 140 + r * ch + ch / 2, w: cw, h: ch, done: false, born: t });
    } else if (c.mode === "path") {
      const shapes = [
        [[0,-1],[0.95,-0.31],[0.59,0.81],[-0.59,0.81],[-0.95,-0.31]],       // star
        [[1,0],[0.5,0.87],[-0.5,0.87],[-1,0],[-0.5,-0.87],[0.5,-0.87]],     // hexagon
        [[0,-1],[1,0.8],[-1,0.8]],                                          // triangle
      ];
      const sh = shapes[this.round % shapes.length];
      this.way = sh.map(([x, y], i) => ({ x: GAME_W / 2 + x * 240, y: 360 + y * 200, i, done: false, born: t }));
      this.wayIdx = 0;
    }
  }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || ((cx) => groundScene(cx, "#164e63", "#a5f3fc", "#0e7490", { horizonY: 260 })))(ctx, t);
    if (c.deco) c.deco(ctx, t);
    if (c.mode === "grid") {
      let left = 0;
      for (const cell of this.cells) {
        if (!cell.done) {
          left++;
          ctx.fillStyle = c.dirtColor || "#78350f";
          rr(ctx, cell.x - cell.w / 2 + 3, cell.y - cell.h / 2 + 3, cell.w - 6, cell.h - 6, 8); ctx.fill();
        } else {
          ctx.fillStyle = c.cleanColor || "rgba(56,189,248,.18)";
          rr(ctx, cell.x - cell.w / 2 + 3, cell.y - cell.h / 2 + 3, cell.w - 6, cell.h - 6, 8); ctx.fill();
        }
        for (const k of ["L", "R"]) {
          const h = inp.hands[k];
          if (h && !cell.done && Math.abs(h.x - cell.x) < cell.w / 2 && Math.abs(h.y - cell.y) < cell.h / 2) {
            cell.done = true; this.m.hit(cell.born, t); this.score += 2;
          }
        }
      }
      bigMsg(ctx, `${c.title2 || "Clear the surface"} — ${left} spots left`);
      if (left === 0) { fx.confetti(GAME_W / 2, 300, "#4ade80"); this.round++; this.reset(t); }
    } else if (c.mode === "path") {
      ctx.strokeStyle = "rgba(255,255,255,.3)"; ctx.lineWidth = 3; ctx.beginPath();
      this.way.forEach((w, i) => i ? ctx.lineTo(w.x, w.y) : ctx.moveTo(w.x, w.y));
      ctx.closePath(); ctx.stroke();
      this.way.forEach((w, i) => {
        emoji(ctx, w.done ? "✅" : (i === this.wayIdx ? "🎯" : "⚪"), w.x, w.y, i === this.wayIdx ? 56 : 40);
      });
      const w = this.way[this.wayIdx];
      for (const k of ["L", "R"]) {
        const h = inp.hands[k];
        if (h && w && dist2(h, w) < 60) {
          w.done = true; this.m.hit(w.born, t); this.score += 5;
          fx.confetti(w.x, w.y, "#38bdf8");
          this.wayIdx++;
          if (this.wayIdx >= this.way.length) { this.round++; this.reset(t); }
        }
      }
      bigMsg(ctx, "Trace the shape point by point");
    } else { // free paint
      for (const k of ["L", "R"]) {
        const h = inp.hands[k];
        if (h) this.trail.push({ x: h.x, y: h.y, c: k === "L" ? "#f472b6" : "#38bdf8", life: 600 });
      }
      if (this.trail.length > 2500) this.trail.splice(0, 400);
      for (const p of this.trail) { ctx.fillStyle = p.c; ctx.beginPath(); ctx.arc(p.x, p.y, 9, 0, 7); ctx.fill(); }
      this.score = Math.floor(this.trail.length / 25);
      this.m.hits = this.score;
      bigMsg(ctx, "Paint freely — both hands are brushes!");
    }
    drawHands(ctx, inp, c.hand || "🖐️");
  }
  metrics() { return this.m.metrics(); }
}

/* ================================================================
   ENGINE 4 — PUNCH: forward/vertical hand thrusts hit targets.
   modes: forward | vertical | pull
   ================================================================ */
class PunchEngine {
  constructor(cfg) {
    this.cfg = cfg; this.m = new Meter(); this.score = 0;
    this.targets = []; this.prevPunch = { L: 0, R: 0 }; this.prevY = { L: 0, R: 0 };
    this.holdT = 0;
  }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || ((cx) => groundScene(cx, "#18181b", "#71717a", "#3f3f46", { horizonY: 260 })))(ctx, t);
    if (c.deco) c.deco(ctx, t);
    if (!this.targets.length) {
      const lanes = c.lanes || 3;
      const lane = (Math.random() * lanes) | 0;
      this.targets.push({ x: GAME_W / 2 + (lane - (lanes - 1) / 2) * 300,
                          y: c.mode === "vertical" ? 480 : 280, born: t,
                          emoji: c.target, lane });
    }
    const tg = this.targets[0];
    if (tg) emoji(ctx, tg.emoji, tg.x, tg.y, 90);

    if (c.mode === "pull") {
      // Fishing: hold hand low near the water, then pull up fast
      emoji(ctx, "🌊", GAME_W / 2, 600, 200);
      const h = inp.hands.R || inp.hands.L;
      if (h) {
        const low = h.y > 520;
        if (low) this.holdT += 1;
        const k = inp.hands.R ? "R" : "L";
        const vy = this.prevY[k] - inp.handY[k];       // + = moving up
        if (this.holdT > 25 && inp.handY[k] > -0.1 && vy < -0.015) {
          this.m.hit(tg.born, t); this.score += 15;
          fx.confetti(GAME_W / 2, 400, "#38bdf8"); this.targets = []; this.holdT = 0;
        }
        this.prevY[k] = inp.handY[k];
      }
      bigMsg(ctx, "Lower your hand to the water… then PULL up to catch!");
      label(ctx, "🎣", GAME_W / 2, 300, 90);
    } else {
      for (const k of ["L", "R"]) {
        const h = inp.hands[k]; if (!h || !tg) continue;
        if (c.mode === "vertical") {
          const vy = inp.handY[k] - this.prevY[k];      // - = moving down
          if (Math.abs(h.x - tg.x) < 130 && vy < -0.03 && h.y > 340) {
            this.smash(fx, tg, t);
          }
          this.prevY[k] = inp.handY[k];
        } else {
          const thrust = inp.punch[k] - this.prevPunch[k];
          if (Math.abs(h.x - tg.x) < 150 && h.y < 460 && inp.punch[k] > 0.33 && thrust > 0.02) {
            this.smash(fx, tg, t);
          }
          this.prevPunch[k] = inp.punch[k];
        }
      }
      bigMsg(ctx, c.mode === "vertical" ? "Swing DOWN onto the target!" : "PUNCH forward at the target!");
    }
    drawHands(ctx, inp, c.hand || "🥊");
    subMsg(ctx, c.hint || "");
  }
  smash(fx, tg, t) {
    this.m.hit(tg.born, t); this.score += 12;
    fx.confetti(tg.x, tg.y, "#f97316");
    this.targets = [];
  }
  metrics() { return this.m.metrics(); }
}

/* ================================================================
   ENGINE 5 — ELEVATION: arm height steers a vehicle vertically.
   modes: gates | flap
   ================================================================ */
class ElevationEngine {
  constructor(cfg) {
    this.cfg = cfg; this.m = new Meter(); this.score = 0;
    this.y = GAME_H / 2; this.gates = []; this.scroll = 0; this.flapPhase = 0; this.prevAvg = 0;
  }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || (() => skyGradient(ctx, "#0ea5e9", "#bfdbfe")))(ctx, t);
    this.scroll += 4;
    for (let i = 0; i < 3; i++)
      emoji(ctx, "☁️", ((i * 500 - this.scroll * 0.5) % (GAME_W + 300) + GAME_W + 300) % (GAME_W + 300) - 150, 120 + i * 100, 80);

    const avg = ((inp.handY.L || 0) + (inp.handY.R || 0)) / 2;
    if (c.mode === "flap") {
      const d = avg - this.prevAvg;
      if (d < -0.02 && this.prevD >= -0.02) { this.y -= 70; this.flapPhase = 1; }  // downstroke = lift
      this.prevD = d; this.prevAvg = avg;
      this.y += 2.2;                                     // gravity
    } else {
      const targetY = GAME_H * 0.72 - avg * 620;
      this.y += (targetY - this.y) * 0.15;
    }
    this.y = Math.max(90, Math.min(GAME_H - 90, this.y));

    if (!this.gates.length || this.gates[this.gates.length - 1].x < GAME_W - 420)
      this.gates.push({ x: GAME_W + 60, gy: 140 + Math.random() * (GAME_H - 320), born: t, passed: false });
    for (const g of this.gates) {
      g.x -= 4;
      ctx.strokeStyle = "#f59e0b"; ctx.lineWidth = 10;
      ctx.beginPath(); ctx.moveTo(g.x, 0); ctx.lineTo(g.x, g.gy - 90); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(g.x, g.gy + 90); ctx.lineTo(g.x, GAME_H); ctx.stroke();
      if (!g.passed && g.x < 300) {
        g.passed = true;
        if (Math.abs(this.y - g.gy) < 95 / Diff.mul) { this.m.hit(g.born, t); this.score += 10; fx.confetti(300, this.y, "#38bdf8"); }
        else this.m.miss();
      }
    }
    this.gates = this.gates.filter(g => g.x > -40);
    emoji(ctx, c.vehicle, 300, this.y, 90);
    bigMsg(ctx, c.mode === "flap" ? "FLAP both arms to stay in the air!" :
           "Raise / lower your arms to fly through the gates", "#0c4a6e");
  }
  metrics() { return this.m.metrics(); }
}

/* ================================================================
   ENGINE 6 — LEAN: trunk lean steers / balances.
   modes: gates | hold | rhythm | catch | weighthold | collect | progress
   ================================================================ */
class LeanEngine {
  constructor(cfg) {
    this.cfg = cfg; this.m = new Meter(); this.score = 0;
    this.items = []; this.holdT = 0; this.sideWanted = "L"; this.progress = 0;
    this.perturb = 0; this.scroll = 0;
  }
  x(inp) { return GAME_W / 2 + Math.max(-1, Math.min(1, inp.lean / 0.22)) * (GAME_W / 2 - 220); }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || ((cx) => groundScene(cx, "#0c4a6e", "#7dd3fc", "#075985", { horizonY: 260 })))(ctx, t);
    if (c.deco) c.deco(ctx, t, this.scroll);
    this.scroll += 5;
    const px = this.x(inp);

    if (c.mode === "gates" || c.mode === "collect") {
      if (!this.items.length || this.items[this.items.length - 1].y < GAME_H - 300)
        this.items.push({ x: 260 + Math.random() * (GAME_W - 520), y: -60, born: t, done: false });
      for (const g of this.items) {
        g.y += 5 * Diff.mul;
        emoji(ctx, c.mode === "collect" ? (c.item || "⭐") : "🚩", g.x, g.y, 60);
        if (c.mode === "gates") emoji(ctx, "🚩", g.x + 190, g.y, 60);
        if (!g.done && g.y > GAME_H - 200) {
          g.done = true;
          const ok = c.mode === "collect" ? Math.abs(px - g.x) < 90
                                          : (px > g.x && px < g.x + 190);
          if (ok) { this.m.hit(g.born, t); this.score += 10; fx.confetti(px, GAME_H - 180, "#4ade80"); }
          else this.m.miss();
        }
      }
      this.items = this.items.filter(g => g.y < GAME_H + 60);
      bigMsg(ctx, c.instr || "LEAN left / right to steer!", "#e0f2fe");
    } else if (c.mode === "hold" || c.mode === "progress") {
      this.perturb += (Math.random() - .5) * 0.4;
      this.perturb *= 0.98;
      const targetX = GAME_W / 2 + (c.perturb ? this.perturb * 260 : 0);
      ctx.strokeStyle = "rgba(255,255,255,.4)"; ctx.setLineDash([10, 10]); ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(targetX, 120); ctx.lineTo(targetX, GAME_H - 100); ctx.stroke(); ctx.setLineDash([]);
      const on = Math.abs(px - targetX) < 110;
      if (on) { this.holdT++; if (this.holdT % 90 === 0) { this.m.hit(null, t); this.score += 10; fx.confetti(px, 300, "#4ade80"); } }
      if (c.mode === "progress") {
        this.progress += on ? 0.15 : 0;
        if (this.progress >= 100) { this.progress = 0; this.m.hit(null, t); this.score += 25; fx.confetti(GAME_W / 2, 200, "#facc15"); }
        ctx.fillStyle = "#1e293b"; rr(ctx, 240, 90, GAME_W - 480, 22, 11); ctx.fill();
        ctx.fillStyle = "#4ade80"; rr(ctx, 240, 90, (GAME_W - 480) * this.progress / 100, 22, 11); ctx.fill();
      }
      bigMsg(ctx, c.instr || "Stay balanced on the line!", on ? "#4ade80" : "#f87171");
    } else if (c.mode === "rhythm" || c.mode === "weighthold") {
      const need = this.sideWanted;
      const lim = c.mode === "weighthold" ? 0.13 : 0.10;
      const onSide = need === "L" ? inp.lean < -lim : inp.lean > lim;
      label(ctx, need === "L" ? "⬅ LEAN LEFT" : "LEAN RIGHT ➡", GAME_W / 2, 160, 44,
            onSide ? "#4ade80" : "#e2e8f0");
      if (onSide) {
        this.holdT++;
        const needHold = c.mode === "weighthold" ? 60 : 12;
        if (this.holdT > needHold) {
          this.m.hit(null, t); this.score += 10;
          fx.confetti(px, 300, "#38bdf8");
          this.sideWanted = need === "L" ? "R" : "L"; this.holdT = 0;
        }
      } else this.holdT = Math.max(0, this.holdT - 2);
      if (c.mode === "weighthold") {
        ctx.fillStyle = "#1e293b"; rr(ctx, GAME_W / 2 - 150, 210, 300, 18, 9); ctx.fill();
        ctx.fillStyle = "#38bdf8"; rr(ctx, GAME_W / 2 - 150, 210, 300 * Math.min(1, this.holdT / 60), 18, 9); ctx.fill();
      }
    } else if (c.mode === "catch") {
      if (!this.items.length) {
        const side = Math.random() < 0.5 ? -1 : 1;
        this.items.push({ x: GAME_W / 2 + side * (GAME_W / 2 - 240), y: 260, born: t });
      }
      const g = this.items[0];
      emoji(ctx, c.item || "🎁", g.x, g.y, 66);
      if (Math.abs(px - g.x) < 100) { this.m.hit(g.born, t); this.score += 10; fx.confetti(g.x, g.y, "#facc15"); this.items = []; }
      if ((t - g.born) / 1000 > 6) { this.m.miss(); this.items = []; }
      bigMsg(ctx, "LEAN to reach the object at the side!");
    }
    if (HUMAN_AVATARS.has(c.avatar))
      personIK(ctx, { x: px, groundY: GAME_H - 90, scale: 1.05, lean: Math.max(-0.4, Math.min(0.4, inp.lean * 2.2)) });
    else emoji(ctx, c.avatar, px, GAME_H - 150, 110);
    subMsg(ctx, c.hint || "Keep your feet planted — move your trunk only.");
  }
  metrics() { const m = this.m.metrics(); m.holds = this.m.hits; return m; }
}

/* ================================================================
   ENGINE 7 — STEP: foot placement, kicks and jumps.
   modes: zones | kick | arrows | jump
   ================================================================ */
class StepEngine {
  constructor(cfg) {
    this.cfg = cfg; this.m = new Meter(); this.score = 0;
    this.target = null; this.prevFeetY = 0; this.airborne = false; this.prevBallZ = 0;
  }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || ((cx) => groundScene(cx, "#14532d", "#4ade80", "#166534", { horizonY: 260 })))(ctx, t);
    if (c.deco) c.deco(ctx, t);

    if (c.mode === "jump") {
      const bothY = ((inp.feet.L ? inp.feet.L.ry : 0) + (inp.feet.R ? inp.feet.R.ry : 0)) / 2;
      if (!this.target) this.target = { x: GAME_W + 60, born: t };
      this.target.x -= 6;
      emoji(ctx, c.obstacle || "🪵", this.target.x, GAME_H - 140, 90);
      const up = bothY > this.prevFeetY + 0.012 && bothY > -0.78;
      if (up) this.airborne = true;
      if (this.target.x < GAME_W / 2 + 60 && this.target.x > GAME_W / 2 - 60) {
        if (this.airborne) { this.m.hit(this.target.born, t); this.score += 15; fx.confetti(GAME_W / 2, GAME_H - 250, "#4ade80"); this.target = null; }
      } else if (this.target.x < -50) { this.m.miss(); this.target = null; }
      if (this.target == null) this.airborne = false;
      this.prevFeetY = bothY;
      personIK(ctx, { x: GAME_W / 2, groundY: GAME_H - 120 - (this.airborne ? 90 : 0), scale: 1.05,
                       footL: inp.feet.L, footR: inp.feet.R });
      bigMsg(ctx, "JUMP over the obstacles!", "#dcfce7");
    } else if (c.mode === "kick") {
      if (!this.target) this.target = { x: GAME_W / 2 + (Math.random() - .5) * 500, y: 500, born: t, z: 0 };
      const b = this.target;
      emoji(ctx, "⚽", b.x, b.y, 70);
      emoji(ctx, "🥅", GAME_W / 2, 190, 220);
      for (const k of ["L", "R"]) {
        const f = inp.feet[k];
        if (f && dist2(f, b) < 90) {
          this.m.hit(b.born, t); this.score += 12;
          fx.confetti(GAME_W / 2, 200, "#f8fafc"); this.target = null; break;
        }
      }
      if ((t - b.born) / 1000 > 8 / Diff.mul) { this.m.miss(); this.target = null; }
      bigMsg(ctx, "KICK the ball with your foot!", "#dcfce7");
    } else {
      // zones / arrows: step a foot onto the highlighted pad
      if (!this.target) {
        const spots = c.mode === "arrows"
          ? [[GAME_W / 2 - 260, GAME_H - 130, "⬅"], [GAME_W / 2 + 260, GAME_H - 130, "➡"],
             [GAME_W / 2, GAME_H - 240, "⬆"], [GAME_W / 2, GAME_H - 60, "⬇"]]
          : [[GAME_W / 2 - 300, GAME_H - 120], [GAME_W / 2 + 300, GAME_H - 120],
             [GAME_W / 2 - 150, GAME_H - 200], [GAME_W / 2 + 150, GAME_H - 200]];
        const s = spots[(Math.random() * spots.length) | 0];
        this.target = { x: s[0], y: s[1], sym: s[2], born: t };
      }
      const tg = this.target;
      ctx.fillStyle = "rgba(250,204,21,.25)"; ctx.beginPath(); ctx.arc(tg.x, tg.y, 85, 0, 7); ctx.fill();
      ctx.strokeStyle = "#facc15"; ctx.lineWidth = 5; ctx.stroke();
      emoji(ctx, tg.sym || (c.stone || "🪨"), tg.x, tg.y, 60);
      for (const k of ["L", "R"]) {
        const f = inp.feet[k];
        if (f && dist2(f, tg) < 95) {
          this.m.hit(tg.born, t); this.score += 10;
          fx.confetti(tg.x, tg.y, "#facc15"); this.target = null; break;
        }
      }
      if (this.target && (t - this.target.born) / 1000 > 8 / Diff.mul) { this.m.miss(); this.target = null; }
      bigMsg(ctx, c.instr || "STEP onto the glowing pad!", "#fef9c3");
    }
    if (c.mode !== "jump")
      personIK(ctx, { x: GAME_W / 2, groundY: GAME_H - 100, scale: 1.05, footL: inp.feet.L, footR: inp.feet.R });
    for (const k of ["L", "R"]) if (inp.feet[k]) emoji(ctx, "👟", inp.feet[k].x, inp.feet[k].y, 46);
    subMsg(ctx, c.hint || "");
  }
  metrics() { return this.m.metrics(); }
}

/* ================================================================
   ENGINE 8 — GAIT: walking in place drives an avatar forward.
   ================================================================ */
class GaitEngine {
  constructor(cfg) {
    this.cfg = cfg; this.m = new Meter(); this.score = 0;
    this.dist = 0; this.lastLift = null; this.steps = 0; this.stop = false; this.stopT = 0;
    this.speed = 0;
  }
  update(ctx, S, fx, t, inp) {
    const c = this.cfg;
    (c.bg || (() => skyGradient(ctx, "#166534", "#4ade80")))(ctx, t);
    // step detection: alternating knee lifts
    const th = c.highKnee ? 0.16 : 0.10;
    for (const k of ["L", "R"]) {
      if (inp.kneeLift[k] > th && this.lastLift !== k) {
        this.lastLift = k; this.steps++; this.speed = 6;
        this.m.hit(null, t); this.score += 2;
      }
    }
    this.speed *= 0.97;
    // stop & go (street crossing)
    if (c.stopGo) {
      if (t - this.stopT > 5000 / Diff.mul) { this.stop = !this.stop; this.stopT = t; }
      emoji(ctx, this.stop ? "🔴" : "🟢", GAME_W - 140, 130, 90);
      if (this.stop && this.speed > 1.5) { this.m.miss(); this.speed = 0; }   // walked on red
    }
    if (!c.stopGo || !this.stop) this.dist += this.speed / 10;

    // scrolling scenery
    const off = (this.dist * 40) % 300;
    for (let i = -1; i < 6; i++)
      emoji(ctx, c.sceneEmoji || "🌳", i * 300 - off + 100, GAME_H - 260, 110);
    ctx.fillStyle = "#57534e"; ctx.fillRect(0, GAME_H - 170, GAME_W, 90);
    ctx.strokeStyle = "#fde68a"; ctx.setLineDash([50, 40]); ctx.lineWidth = 6;
    ctx.beginPath(); ctx.moveTo(-off * 2 % 90, GAME_H - 125); ctx.lineTo(GAME_W, GAME_H - 125); ctx.stroke(); ctx.setLineDash([]);
    const walking = this.speed > 1;
    const phase = this.dist * 6;
    const liftL = walking ? Math.max(0, Math.sin(phase)) * 34 : 0;
    const liftR = walking ? Math.max(0, Math.sin(phase + Math.PI)) * 34 : 0;
    const gy = GAME_H - 150;
    personIK(ctx, {
      x: 360, groundY: gy, scale: 1.15,
      footL: { x: 360 - 18 + liftL * 0.4, y: gy - liftL },
      footR: { x: 360 + 18 + liftR * 0.4, y: gy - liftR },
    });
    bigMsg(ctx, c.instr || "MARCH in place — lift your knees to walk!", "#f0fdf4");
    label(ctx, `Steps: ${this.steps}   Distance: ${this.dist.toFixed(0)} m`, GAME_W / 2, 120, 26, "#fefce8");
    if (c.stopGo) subMsg(ctx, "Green = walk.  Red = STOP immediately!");
    else subMsg(ctx, c.hint || "Steady rhythm — left, right, left, right.");
  }
  metrics() { const m = this.m.metrics(); m.steps = this.steps; m.distance_m = +this.dist.toFixed(1); return m; }
}

/* ================================================================
   THE 50 GAME CATALOG
   ================================================================ */
function mk(id, icon, title, desc, tag, Engine, cfg) {
  return {
    id, icon, title, desc, tag, arcade: true,
    make() { const e = new Engine(cfg || {}); return e; },
  };
}
const treeDeco = (ctx) => { emoji(ctx, "🌳", 160, 250, 220); emoji(ctx, "🌳", GAME_W - 160, 250, 220); };
const spaceBg = (ctx) => { skyGradient(ctx, "#020617", "#1e1b4b");
  for (let i = 0; i < 20; i++) emoji(ctx, "✨", (i * 167) % GAME_W, (i * 131) % 500, 14); };

const ARCADE_GAMES = [
  /* -------- Upper limb (1-10) -------- */
  mk("balloonpop", "🎈", "Balloon Pop", "Pop the floating balloons with either hand.", "Upper Limb",
     ReachEngine, { emoji: ["🎈", "🟠", "🔵"], zone: "upper", ttl: 6, many: 2, hint: "Reach up and out — pop them all!" }),
  mk("fruitcatch", "🍎", "Fruit Catch", "Catch the falling fruit with both hands.", "Upper Limb",
     CatchEngine, { items: ["🍎", "🍌", "🍊", "🍇", "🍓"] }),
  mk("applepicking", "🍏", "Apple Picking", "Reach overhead to pick apples from the trees.", "Upper Limb",
     ReachEngine, { emoji: "🍏", zone: "overhead", ttl: 8, deco: treeDeco, hint: "Full overhead reach — shift weight if needed." }),
  mk("butterflycatch", "🦋", "Butterfly Catch", "Follow and catch the fluttering butterflies.", "Upper Limb",
     ReachEngine, { emoji: "🦋", moving: true, ttl: 10, hint: "Smooth tracking — follow, then catch." }),
  mk("starcollector", "⭐", "Star Collector", "Touch stars appearing all around the screen.", "Upper Limb",
     ReachEngine, { emoji: "⭐", zone: "full", ttl: 5, bg: spaceBg }),
  mk("bubbleburst", "🫧", "Bubble Burst", "Pop the small soap bubbles — quick precise reaches.", "Upper Limb",
     ReachEngine, { emoji: "🫧", zone: "full", ttl: 4, small: true, many: 3 }),
  mk("treasurechest", "🪙", "Treasure Chest", "Collect coins high and low around the room.", "Upper Limb",
     ReachEngine, { emoji: "🪙", zone: "wide", ttl: 7,
       deco: (ctx) => emoji(ctx, "🧰", GAME_W / 2, GAME_H - 120, 110), hint: "Squat for the low ones!" }),
  mk("spaceshooter", "🚀", "Space Shooter", "Punch forward to destroy the asteroids.", "Upper Limb",
     PunchEngine, { target: "☄️", lanes: 4, bg: spaceBg, hand: "🚀", hint: "Alternate arms — fast reactions!" }),
  mk("paintwall", "🎨", "Paint the Wall", "Move your hand over every panel to paint it.", "Upper Limb",
     TraceEngine, { mode: "grid", rows: 4, cols: 6, dirtColor: "#e2e8f0", cleanColor: "#f472b6",
       title2: "Paint the wall", hand: "🖌️" }),
  mk("windowcleaning", "🪟", "Window Cleaning", "Big circular wipes — clean every dirty spot.", "Upper Limb",
     TraceEngine, { mode: "grid", rows: 5, cols: 5, dirtColor: "#78350f", title2: "Clean the window", hand: "🧽" }),

  /* -------- Shoulder (11-15) -------- */
  mk("airplane", "✈️", "Airplane Pilot", "Raise and lower both arms to fly through the gates.", "Shoulder",
     ElevationEngine, { vehicle: "✈️", mode: "gates" }),
  mk("birdfly", "🐦", "Bird Flying", "Flap both arms together to keep the bird airborne.", "Shoulder",
     ElevationEngine, { vehicle: "🐦", mode: "flap" }),
  mk("trafficsignals", "🚦", "Traffic Signals", "Raise the LEFT or RIGHT arm as commanded — fast!", "Shoulder",
     ReachEngine, { mode: "signal" }),
  mk("firefighter", "🚒", "Firefighter", "Aim your hand at the flames to spray them out.", "Shoulder",
     ReachEngine, { emoji: "🔥", zone: "upper", ttl: 6, many: 2, hand: "💦",
       bg: (ctx) => skyGradient(ctx, "#7f1d1d", "#1c1917"), hint: "Reach across your body too!" }),
  mk("lightswitch", "💡", "Light Switch", "Reach right up to the ceiling lights to switch them on.", "Shoulder",
     ReachEngine, { emoji: "💡", zone: "ceiling", ttl: 8,
       bg: (ctx) => skyGradient(ctx, "#111827", "#374151"), hint: "Maximum overhead reach!" }),

  /* -------- Elbow (16-20) -------- */
  mk("boxing", "🥊", "Boxing", "Punch the pads — full elbow extension!", "Elbow",
     PunchEngine, { target: "🎯", lanes: 3, hand: "🥊" }),
  mk("cannon", "💣", "Cannon Blast", "Push the cannonballs away with powerful punches.", "Elbow",
     PunchEngine, { target: "⚫", lanes: 3, hand: "🧤",
       deco: (ctx) => emoji(ctx, "🏴‍☠️", 130, 130, 90) }),
  mk("robotrepair", "🤖", "Robot Repair", "Press the buttons with slow, controlled reaches.", "Elbow",
     ReachEngine, { emoji: "🔘", zone: "upper", ttl: 9,
       deco: (ctx) => emoji(ctx, "🤖", GAME_W / 2, GAME_H - 160, 150), hint: "Controlled elbow extension." }),
  mk("hammer", "🔨", "Hammer Game", "Swing down to hammer every nail flush.", "Elbow",
     PunchEngine, { target: "📍", lanes: 3, mode: "vertical", hand: "🔨" }),
  mk("fishing", "🎣", "Fishing", "Hold the line low… then pull up fast to land the fish!", "Elbow",
     PunchEngine, { target: "🐟", mode: "pull",
       bg: (ctx) => skyGradient(ctx, "#0ea5e9", "#0c4a6e") }),

  /* -------- Hand simulation (21-25) -------- */
  mk("magicwand", "🪄", "Magic Wand", "Trace the magic symbols point by point.", "Hand",
     TraceEngine, { mode: "path", hand: "🪄", bg: (ctx) => skyGradient(ctx, "#312e81", "#1e1b4b") }),
  mk("laserpointer", "🔴", "Laser Pointer", "Trace the outlines precisely with your laser.", "Hand",
     TraceEngine, { mode: "path", hand: "🔦", bg: (ctx) => skyGradient(ctx, "#18181b", "#27272a") }),
  mk("pianotiles", "🎹", "Piano Tiles", "Touch the falling notes on the correct key lane.", "Hand",
     CatchEngine, { items: ["🎵", "🎶"], lanes: 4, hand: "🖐️",
       deco: (ctx) => { ctx.fillStyle = "#f8fafc"; ctx.fillRect(0, GAME_H - 90, GAME_W, 90);
         ctx.fillStyle = "#0f172a"; for (let i = 0; i < 8; i++) ctx.fillRect(90 + i * 160, GAME_H - 90, 70, 55); } }),
  mk("jewelsorting", "💎", "Jewel Sorting", "Grab each jewel and carry it to its matching bin.", "Hand",
     ReachEngine, { mode: "sort", hint: "Touch the jewel, then move to the correct bin." }),
  mk("handpainting", "🖌️", "Hand Painting", "Free painting — both hands leave color trails.", "Hand",
     TraceEngine, { mode: "free" }),

  /* -------- Trunk control (26-30) -------- */
  mk("leancatch", "🎁", "Lean Left–Right", "Lean your trunk to reach the objects at your sides.", "Trunk",
     LeanEngine, { mode: "catch", item: "🎁" }),
  mk("canoeing", "🛶", "Canoeing", "Rhythmic paddling — lean left, then right, in tempo.", "Trunk",
     LeanEngine, { mode: "rhythm", avatar: "🛶",
       bg: (ctx) => skyGradient(ctx, "#0ea5e9", "#155e75") }),
  mk("skislalom", "⛷️", "Ski Slalom", "Lean to steer between the slalom flags.", "Trunk",
     LeanEngine, { mode: "gates", avatar: "⛷️", instr: "LEAN through the gates!",
       bg: (ctx) => skyGradient(ctx, "#e0f2fe", "#bae6fd") }),
  mk("surfbalance", "🏄", "Surf Balance", "The wave keeps shifting — stay over your board!", "Trunk",
     LeanEngine, { mode: "hold", perturb: true, avatar: "🏄", instr: "Follow the moving balance line!",
       bg: (ctx) => skyGradient(ctx, "#0ea5e9", "#0369a1") }),
  mk("rocketlaunch", "🚀", "Rocket Launch", "Lean to steer the rocket and collect the stars.", "Trunk",
     LeanEngine, { mode: "collect", avatar: "🚀", item: "⭐", bg: spaceBg }),

  /* -------- Balance (31-35) -------- */
  mk("tightrope", "🎪", "Tightrope Walker", "Keep your body perfectly centered on the rope.", "Balance",
     LeanEngine, { mode: "progress", avatar: "🤸", instr: "Stay centered to cross the rope!",
       deco: (ctx) => { ctx.strokeStyle = "#a16207"; ctx.lineWidth = 8;
         ctx.beginPath(); ctx.moveTo(0, GAME_H - 100); ctx.lineTo(GAME_W, GAME_H - 100); ctx.stroke(); } }),
  mk("penguinice", "🐧", "Penguin Ice", "Steer the penguin — don't slide into the cracks!", "Balance",
     LeanEngine, { mode: "collect", avatar: "🐧", item: "🐟",
       bg: (ctx) => skyGradient(ctx, "#e0f2fe", "#7dd3fc"), instr: "Lean to catch fish, avoid the cracks!" }),
  mk("mountainclimber", "🧗", "Mountain Climber", "Shift your full weight to each side and HOLD it.", "Balance",
     LeanEngine, { mode: "weighthold", avatar: "🧗", bg: (ctx) => skyGradient(ctx, "#44403c", "#78716c") }),
  mk("snowboard", "🏂", "Snowboard", "Fast slalom — carve through every gate.", "Balance",
     LeanEngine, { mode: "gates", avatar: "🏂", bg: (ctx) => skyGradient(ctx, "#f0f9ff", "#bae6fd") }),
  mk("balancebridge", "🌉", "Balance Bridge", "Cross the rope bridge — steady in the middle.", "Balance",
     LeanEngine, { mode: "progress", avatar: "🚶", instr: "Hold the center line to advance across!",
       bg: (ctx) => skyGradient(ctx, "#166534", "#14532d") }),

  /* -------- Lower limb (36-40) -------- */
  mk("stepstones", "🪨", "Step Stones", "Step onto each highlighted stone in the river.", "Lower Limb",
     StepEngine, { mode: "zones", stone: "🪨", bg: (ctx) => skyGradient(ctx, "#0ea5e9", "#0c4a6e") }),
  mk("goalkeeper", "⚽", "Soccer Striker", "Kick every ball into the goal.", "Lower Limb",
     StepEngine, { mode: "kick" }),
  mk("dancefloor", "🕺", "Dance Floor", "Step on the arrows as they light up — feel the beat!", "Lower Limb",
     StepEngine, { mode: "arrows", bg: (ctx) => skyGradient(ctx, "#4c1d95", "#7c3aed") }),
  mk("obstaclejump", "🤸", "Obstacle Jump", "Jump over the rolling logs!", "Lower Limb",
     StepEngine, { mode: "jump", obstacle: "🪵" }),
  mk("stairclimb", "🪜", "Stair Climbing", "March with high knees to climb the virtual stairs.", "Lower Limb",
     GaitEngine, { highKnee: true, sceneEmoji: "🏢", instr: "HIGH knees — climb the stairs!" }),

  /* -------- Gait training (41-45) -------- */
  mk("walkpark", "🌳", "Walk in the Park", "A relaxed walk — steady stepping rhythm.", "Gait",
     GaitEngine, { sceneEmoji: "🌳" }),
  mk("airportwalk", "🧳", "Airport Walk", "Walk briskly to catch your flight!", "Gait",
     GaitEngine, { sceneEmoji: "🛄", instr: "Brisk steady steps — gate closes soon!" }),
  mk("streetcross", "🚦", "Street Crossing", "Walk on green. STOP instantly on red.", "Gait",
     GaitEngine, { stopGo: true, sceneEmoji: "🏙️" }),
  mk("mazewalk", "🌀", "Maze Walking", "Keep walking — every step gets you closer to the exit.", "Gait",
     GaitEngine, { sceneEmoji: "🌿", instr: "March steadily through the maze!" }),
  mk("hiking", "🏔️", "Hiking Trail", "Uphill! Higher knees, stronger steps.", "Gait",
     GaitEngine, { highKnee: true, sceneEmoji: "🏔️", instr: "Uphill — lift those knees HIGH!" }),

  /* -------- Cognitive (46-50) -------- */
  mk("colormatch", "🎨", "Color Match", "Touch the circle that matches the color word.", "Cognitive",
     ReachEngine, { mode: "color", bg: (ctx) => skyGradient(ctx, "#1e293b", "#0f172a") }),
  mk("memorytiles", "🧠", "Memory Tiles", "Watch the tiles flash, then repeat the sequence.", "Cognitive",
     ReachEngine, { mode: "memory", bg: (ctx) => skyGradient(ctx, "#1e1b4b", "#312e81") }),
  mk("numberseq", "🔢", "Number Sequence", "Touch the numbers in ascending order.", "Cognitive",
     ReachEngine, { mode: "sequence", zone: "full", bg: (ctx) => skyGradient(ctx, "#0f172a", "#1e293b") }),
  mk("simonsays", "🟢", "Simon Says", "Touch ONLY the green-ringed targets. Red = hands off!", "Cognitive",
     ReachEngine, { mode: "simon", emoji: "🎈", zone: "upper", ttl: 5 }),
  mk("grocery", "🛒", "Grocery Shopping", "Find and pick exactly the item on the shopping list.", "Cognitive",
     ReachEngine, { mode: "pick", bg: (ctx) => skyGradient(ctx, "#365314", "#3f6212") }),
];

/* ================================================================
   BALLOON POPPING — hand-pointer arcade game (2.5D, end-to-end).
   The player's tracked hand is the pointer: move it freely in the air
   ("orbital space") and touch a balloon to pop it. Balloons drift upward;
   let one escape off the top and it counts as a miss. Score = pops * 10,
   difficulty scales spawn rate + rise speed with the level.
   ================================================================ */
function drawBalloon(ctx, x, y, r, col) {
  ctx.save();
  const g = ctx.createRadialGradient(x - r * 0.32, y - r * 0.4, r * 0.15, x, y, r);
  g.addColorStop(0, lighten(col, 70)); g.addColorStop(1, col);
  ctx.fillStyle = g;
  ctx.beginPath(); ctx.ellipse(x, y, r * 0.84, r, 0, 0, 7); ctx.fill();
  ctx.strokeStyle = "rgba(0,0,0,.12)"; ctx.lineWidth = 1.5; ctx.stroke();
  ctx.fillStyle = "rgba(255,255,255,.4)";
  ctx.beginPath(); ctx.ellipse(x - r * 0.28, y - r * 0.34, r * 0.16, r * 0.26, -0.4, 0, 7); ctx.fill();
  ctx.fillStyle = col;
  ctx.beginPath(); ctx.moveTo(x - 6, y + r); ctx.lineTo(x + 6, y + r); ctx.lineTo(x, y + r + 12); ctx.closePath(); ctx.fill();
  ctx.strokeStyle = "rgba(255,255,255,.6)"; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(x, y + r + 12);
  ctx.quadraticCurveTo(x + 12, y + r + 46, x, y + r + 78); ctx.stroke();
  ctx.restore();
}
function drawSoccerBall(ctx, x, y, r) {
  ctx.save();
  // soft shadow so the ball reads against sky and net
  ctx.fillStyle = "rgba(15,23,42,.25)";
  ctx.beginPath(); ctx.ellipse(x, y + r * 0.9, r * 0.9, r * 0.3, 0, 0, 7); ctx.fill();
  const g = ctx.createRadialGradient(x - r * 0.3, y - r * 0.3, r * 0.2, x, y, r);
  g.addColorStop(0, "#ffffff"); g.addColorStop(1, "#cbd5e1");
  ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
  ctx.strokeStyle = "#0f172a"; ctx.lineWidth = Math.max(2, r * 0.07); ctx.stroke();
  // central black pentagon + spokes for the classic ball look
  ctx.fillStyle = "#0f172a";
  ctx.beginPath();
  for (let i = 0; i < 5; i++) {
    const a = -Math.PI / 2 + i * 2 * Math.PI / 5, rr2 = r * 0.42;
    const px = x + Math.cos(a) * rr2, py = y + Math.sin(a) * rr2;
    i ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
  }
  ctx.closePath(); ctx.fill();
  ctx.strokeStyle = "#0f172a"; ctx.lineWidth = Math.max(1.5, r * 0.05);
  for (let i = 0; i < 5; i++) {
    const a = -Math.PI / 2 + i * 2 * Math.PI / 5;
    ctx.beginPath(); ctx.moveTo(x + Math.cos(a) * r * 0.42, y + Math.sin(a) * r * 0.42);
    ctx.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r); ctx.stroke();
  }
  ctx.restore();
}
class BalloonPopEngine {
  constructor(cfg) {
    this.cfg = cfg || {}; this.m = new Meter(); this.score = 0;
    this.balloons = []; this.spawnT = -9999; this.pops = [];
    this.cols = ["#ef4444", "#3b82f6", "#22c55e", "#eab308", "#f472b6", "#a855f7", "#06b6d4"];
  }
  spawn(t) {
    const r = 42 + Math.random() * 14;
    this.balloons.push({
      x: 220 + Math.random() * (GAME_W - 440),
      y: GAME_H - 120 + Math.random() * 80,
      vy: -(0.7 + Math.random() * 0.8) * Diff.mul,
      sway: Math.random() * 6.28, r,
      col: this.cols[(Math.random() * this.cols.length) | 0], born: t,
    });
  }
  // Map a tracked wrist to a FULL-SCREEN cursor: the whole reachable arm span
  // is stretched to cover the entire canvas, so a normal reach can touch any
  // corner. No mannequin — just the floating hand cursors.
  cursor(S, name) {
    const J = S.joints || {};
    const w = J[name], ref = J.SpineShoulder || J.SpineMid;
    if (!w || !ref) return null;
    let nx = (w[0] - ref[0]) / 0.55;             // reach half-span ~0.55 m -> screen half
    let vy = ((w[1] - ref[1]) + 0.80) / 1.25;    // hand low(0) .. high(1)
    nx = Math.max(-1.15, Math.min(1.15, nx * 1.15));
    vy = Math.max(0, Math.min(1, vy));
    return {
      x: GAME_W / 2 + nx * (GAME_W / 2 - 24),
      y: (GAME_H - 24) - vy * (GAME_H - 48),
    };
  }
  update(ctx, S, fx, t, inp) {
    groundScene(ctx, "#1e3a8a", "#bfdbfe", "#3b82f6", { horizonY: 300 });
    for (let i = 0; i < 3; i++)
      emoji(ctx, "☁️", ((t / 40 + i * 500) % (GAME_W + 300)) - 150, 120 + i * 70, 70);

    // spawn balloons over time (faster as the level rises)
    if (t - this.spawnT > 950 / Diff.mul && this.balloons.length < 8) { this.spawn(t); this.spawnT = t; }

    // full-screen hand cursors from the tracked wrists (no person drawn)
    const cursors = {};
    for (const [k, name] of [["L", "WristLeft"], ["R", "WristRight"]]) {
      const c = this.cursor(S, name);
      if (c) cursors[k] = c;
    }

    for (const b of this.balloons) {
      b.y += b.vy;
      b.x += Math.sin(t / 500 + b.sway) * 0.7;
      drawBalloon(ctx, b.x, b.y, b.r, b.col);
      for (const k of ["L", "R"]) {
        const h = cursors[k];
        if (h && Math.hypot(h.x - b.x, h.y - b.y) < b.r + 30) {
          b.dead = true; this.m.hit(b.born, t); this.score += 10;
          this.pops.push({ x: b.x, y: b.y, t: 0, col: b.col });
          if (typeof Sound !== "undefined") Sound.hit();
        }
      }
      if (b.y < -70) { b.dead = true; this.m.miss(); }
    }
    this.balloons = this.balloons.filter(b => !b.dead);

    // pop bursts
    this.pops = this.pops.filter(p => p.t < 1);
    for (const p of this.pops) {
      p.t += 0.09; ctx.strokeStyle = p.col; ctx.lineWidth = 4;
      for (let i = 0; i < 8; i++) {
        const a = i / 8 * Math.PI * 2;
        ctx.beginPath();
        ctx.moveTo(p.x + Math.cos(a) * 18 * p.t, p.y + Math.sin(a) * 18 * p.t);
        ctx.lineTo(p.x + Math.cos(a) * (18 + 34 * p.t), p.y + Math.sin(a) * (18 + 34 * p.t));
        ctx.stroke();
      }
    }

    // hand pointer cursors (crosshair + hand)
    for (const k of ["L", "R"]) {
      const h = cursors[k]; if (!h) continue;
      ctx.strokeStyle = k === "R" ? "#f97316" : "#22d3ee"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(h.x, h.y, 26, 0, 7); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(h.x - 34, h.y); ctx.lineTo(h.x - 12, h.y);
      ctx.moveTo(h.x + 12, h.y); ctx.lineTo(h.x + 34, h.y);
      ctx.moveTo(h.x, h.y - 34); ctx.lineTo(h.x, h.y - 12);
      ctx.moveTo(h.x, h.y + 12); ctx.lineTo(h.x, h.y + 34); ctx.stroke();
      emoji(ctx, "🖐️", h.x, h.y, 44);
    }
    bigMsg(ctx, "Move your hand to POP the balloons!", "#0c4a6e");
    subMsg(ctx, "Your hand reaches the whole screen — pop them before they float away.");
  }
  metrics() { return this.m.metrics(); }
}

/* ================================================================
   GOALKEEPER — hand-pointer arcade game (2.5D, end-to-end).
   You are the keeper. Balls are shot toward the goal mouth; move your
   gloved hands (tracked) to intercept each shot before it crosses the
   save line. A save = +score; a shot that gets past you = a goal against.
   ================================================================ */
class KeeperEngine {
  constructor(cfg) {
    this.cfg = cfg || {}; this.m = new Meter(); this.score = 0;
    this.shots = []; this.spawnT = -9999; this.flash = 0; this.flashCol = "";
    // goal mouth rectangle on screen
    this.goal = { x: GAME_W / 2, top: 150, w: 720, h: 300 };
  }
  cursor(S, name) {
    const J = S.joints || {};
    const w = J[name], ref = J.SpineShoulder || J.SpineMid;
    if (!w || !ref) return null;
    let nx = (w[0] - ref[0]) / 0.55;
    let vy = ((w[1] - ref[1]) + 0.80) / 1.25;
    nx = Math.max(-1.15, Math.min(1.15, nx * 1.15));
    vy = Math.max(0, Math.min(1, vy));
    return { x: GAME_W / 2 + nx * (GAME_W / 2 - 24), y: (GAME_H - 24) - vy * (GAME_H - 48) };
  }
  spawn(t) {
    const g = this.goal;
    // aim at a random point inside the goal mouth
    const tx = g.x - g.w / 2 + 60 + Math.random() * (g.w - 120);
    const ty = g.top + 40 + Math.random() * (g.h - 60);
    this.shots.push({ tx, ty, born: t, dur: 1600 / Diff.mul, resolved: false });
  }
  drawGoal(ctx) {
    const g = this.goal, L = g.x - g.w / 2, R = g.x + g.w / 2, B = g.top + g.h;
    ctx.strokeStyle = "#f8fafc"; ctx.lineWidth = 12;
    ctx.strokeRect(L, g.top, g.w, g.h);
    ctx.strokeStyle = "rgba(248,250,252,.35)"; ctx.lineWidth = 1.5;
    for (let x = L; x <= R; x += 34) { ctx.beginPath(); ctx.moveTo(x, g.top); ctx.lineTo(x, B); ctx.stroke(); }
    for (let y = g.top; y <= B; y += 34) { ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(R, y); ctx.stroke(); }
  }
  update(ctx, S, fx, t, inp) {
    groundScene(ctx, "#1d4ed8", "#93c5fd", "#16a34a", { horizonY: 300 });
    // pitch stripes
    ctx.fillStyle = "rgba(255,255,255,.05)";
    for (let i = 0; i < 6; i += 2) ctx.fillRect(0, 470 + i * 42, GAME_W, 42);
    this.drawGoal(ctx);

    if (t - this.spawnT > 1500 / Diff.mul && this.shots.length < 3) { this.spawn(t); this.spawnT = t; }

    const cursors = {};
    for (const [k, name] of [["L", "WristLeft"], ["R", "WristRight"]]) {
      const c = this.cursor(S, name); if (c) cursors[k] = c;
    }

    const startX = GAME_W / 2, startY = 330;      // ball launches from midfield
    for (const s of this.shots) {
      const p = Math.min(1, (t - s.born) / s.dur);
      const x = startX + (s.tx - startX) * p;
      const y = startY + (s.ty - startY) * p;
      const r = 22 + p * 34;                       // grows large as it nears the goal
      // dashed aim line + target ring so the shot is always clearly readable
      ctx.strokeStyle = "rgba(255,255,255,.45)"; ctx.setLineDash([10, 10]); ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(startX, startY); ctx.lineTo(s.tx, s.ty); ctx.stroke(); ctx.setLineDash([]);
      ctx.strokeStyle = "rgba(255,255,255,.7)"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(s.tx, s.ty, 44, 0, 7); ctx.stroke();
      drawSoccerBall(ctx, x, y, r);
      if (!s.resolved && p >= 0.86) {
        s.resolved = true;
        let saved = false;
        for (const k of ["L", "R"]) {
          const h = cursors[k];
          if (h && Math.hypot(h.x - s.tx, h.y - s.ty) < 90) saved = true;
        }
        if (saved) { this.m.hit(s.born, t); this.score += 10; this.flash = 1; this.flashCol = "#22c55e"; fx.confetti(s.tx, s.ty, "#f8fafc"); if (typeof Sound !== "undefined") Sound.hit(); }
        else { this.m.miss(); this.flash = 1; this.flashCol = "#ef4444"; if (typeof Sound !== "undefined") Sound.miss(); }
      }
      if (p >= 1) s.dead = true;
    }
    this.shots = this.shots.filter(s => !s.dead);

    // gloved hand cursors
    for (const k of ["L", "R"]) {
      const h = cursors[k]; if (!h) continue;
      ctx.fillStyle = "rgba(255,255,255,.18)"; ctx.beginPath(); ctx.arc(h.x, h.y, 46, 0, 7); ctx.fill();
      emoji(ctx, "🧤", h.x, h.y, 60);
    }
    if (this.flash > 0) {
      ctx.fillStyle = (this.flashCol === "#22c55e" ? "rgba(34,197,94," : "rgba(239,68,68,") + (this.flash * 0.25) + ")";
      ctx.fillRect(0, 0, GAME_W, GAME_H); this.flash -= 0.05;
    }
    bigMsg(ctx, "Move your hands to SAVE the shots!", "#0c4a6e");
    subMsg(ctx, "Get a glove onto the ball before it crosses the line.");
  }
  metrics() { return this.m.metrics(); }
}

/* Visible hand-pointer game(s) shown in the game hub alongside the 10 exercises. */
const HAND_GAMES = [
  mk("handballoonpop", "🎈", "Balloon Popping",
     "Move your hand freely in the air and pop the rising balloons with either hand.",
     "Hand", BalloonPopEngine, {}),
  mk("handgoalkeeper", "🧤", "Goalkeeper",
     "Be the keeper — move your hands to dive and save the shots before they reach the goal.",
     "Hand", KeeperEngine, {}),
];
