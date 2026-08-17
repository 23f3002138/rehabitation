/* ================================================================
   games_plus.js — 15 visually DISTINCT rehab games (not reskins).

   Design rules:
   - No wooden mannequin unless the avatar IS the clinical feedback.
     Squats / jumps / balance / reach / grasp → NO mannequin.
   - Each game has its own visual language (radar, curtains, ice rink,
     rocket pad, zipper track, constellation…) — not emoji swaps of
     Apple Pick / Wing Flight.
   - Motion still comes only from the engine (s.p, s.motion, s.gestures).
   - metrics() returns doctor-facing numbers sent on session stop.
   ================================================================ */

(function () {
  "use strict";

  const M = (s) => s.motion || {};
  const G = (s) => s.gestures || {};

  function plusScore(game, n) {
    game._score = (game._score || 0) + (n || 0);
    if (typeof gameScore !== "undefined") gameScore += (n || 0);
  }

  function holdBar(ctx, x, y, w, h, frac, ok) {
    ctx.fillStyle = "rgba(15,23,42,.55)";
    rr(ctx, x, y, w, h, 8); ctx.fill();
    const f = Math.max(0, Math.min(1, frac));
    ctx.fillStyle = ok ? "#22c55e" : "#38bdf8";
    rr(ctx, x + 3, y + 3, Math.max(0, (w - 6) * f), h - 6, 6); ctx.fill();
  }

  function vignetteDark(ctx, a) {
    const g = ctx.createRadialGradient(GAME_W / 2, GAME_H / 2, 80, GAME_W / 2, GAME_H / 2, GAME_W * 0.7);
    g.addColorStop(0, "rgba(0,0,0,0)");
    g.addColorStop(1, `rgba(2,6,23,${a})`);
    ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);
  }

  /* Shared: live arm arc (side view) driven by progress — no mannequin */
  function drawArmArc(ctx, cx, cy, p, color) {
    const ang0 = 0.15, ang1 = -Math.PI * 0.85;
    const ang = ang0 + p * (ang1 - ang0);
    ctx.strokeStyle = "rgba(148,163,184,.35)"; ctx.setLineDash([6, 8]); ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(cx, cy, 160, ang1, ang0); ctx.stroke(); ctx.setLineDash([]);
    ctx.strokeStyle = color; ctx.lineWidth = 10; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(ang) * 160, cy + Math.sin(ang) * 160); ctx.stroke();
    ctx.fillStyle = "#f8fafc";
    ctx.beginPath(); ctx.arc(cx + Math.cos(ang) * 160, cy + Math.sin(ang) * 160, 16, 0, 7); ctx.fill();
  }

  /* ---- Pace ----------------------------------------------------------
     Pace used to be three on-screen pads the user had to CLICK, wired up via
     document.getElementById from inside render code.

     Two things wrong with that:
       1. The patient is standing 2-3 m from the sensor doing a full-body
          Kinect exercise. They cannot reach a mouse. A click-only control is
          unusable by the person the game is for.
       2. Binding a DOM listener from a game's draw() broke the rule the whole
          architecture rests on - games are pure renderers. It also made those
          games impossible to test headlessly, which is exactly why this
          survived: they threw the moment they ran outside a browser.

     Pace is just another difficulty axis, and the suite already has one the
     therapist sets and that is recorded with the session. So pace now derives
     from GameDiff, and the pads became a read-only indicator. -------------- */
  /* Pace multiplies ON TOP of GameDiff.speed, and both already track the
     difficulty band - so the band is effectively applied twice in these
     games. That is deliberate: they are the balance games, where the patient
     is shifting weight while standing, and an over-quick scroll provokes the
     one thing rehab must not provoke, a fall. Kept well below 1.0 at every
     band so even "Brisk" stays gentler than the suite's old default pace. */
  const PACE = { Calm: 0.35, Normal: 0.55, Brisk: 0.80 };
  const PACE_FOR_BAND = { Slow: "Calm", Medium: "Normal", Hard: "Brisk" };

  function currentPace(game) {
    const band = (typeof GameDiff !== "undefined" && GameDiff.name) || "Medium";
    game.pace = PACE_FOR_BAND[band] || "Normal";
    return game.pace;
  }

  function drawPacePads(ctx, game, y = 620) {
    const active = currentPace(game);
    ["Calm", "Normal", "Brisk"].forEach((name, i) => {
      const x = GAME_W / 2 - 210 + i * 150;
      const on = active === name;
      ctx.fillStyle = on ? "#22c55e" : "rgba(15,23,42,.7)";
      rr(ctx, x, y, 130, 40, 10); ctx.fill();
      ctx.strokeStyle = on ? "#bbf7d0" : "rgba(255,255,255,.25)"; ctx.lineWidth = 2; ctx.stroke();
      label(ctx, name, x + 65, y + 21, 16, on ? "#fff" : "#94a3b8");
    });
    label(ctx, "PACE - set by Difficulty", GAME_W / 2, y - 16, 12, "#94a3b8");
  }

  function paceMul(game) { return PACE[currentPace(game)] || 0.4; }

  /* ================================================================
     1. STAR CATCHER — constellation fills as shoulder flexion hits target
     ================================================================ */
  const starCatcherGame = {
    id: "star_catcher", icon: "✦", title: "Star Catcher",
    desc: "Raise your arm forward — each valid raise locks a star into the constellation.",
    exercise: "Shoulder Flexion-Extension", tag: "Shoulder · Plus", plane: "Side View",
    noAvatar: true,
    init() {
      resetFX();
      this.caught = 0; this.missed = 0;
      this.goal = Math.round(8 * GameDiff.toughness);
      // Fixed constellation nodes (not random falling emoji)
      this.nodes = [
        [640, 180], [720, 240], [580, 250], [800, 160], [540, 140],
        [760, 320], [600, 340], [700, 120], [820, 280], [560, 300],
      ].slice(0, this.goal).map(([x, y], i) => ({ x, y, lit: false, i }));
      this.spark = [];
    },
    onRep(fx) {
      const n = this.nodes.find(nd => !nd.lit);
      if (!n) return;
      n.lit = true; this.caught++; plusScore(this, 12);
      for (let i = 0; i < 14; i++)
        this.spark.push({ x: n.x, y: n.y, vx: (Math.random() - 0.5) * 6, vy: (Math.random() - 0.5) * 6, life: 1 });
      Splash.burst(n.x, n.y, "LOCKED", "#fde68a", 8);
      fx.confetti(n.x, n.y, "#fbbf24");
    },
    metrics() {
      return {
        hits: this.caught, misses: this.missed,
        accuracy: this.caught / Math.max(1, this.goal),
        goal: this.goal, score_kind: "constellation_locks",
      };
    },
    draw(ctx, s, fx, t) {
      const g = ctx.createLinearGradient(0, 0, 0, GAME_H);
      g.addColorStop(0, "#020617"); g.addColorStop(1, "#1e1b4b");
      ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);
      // drifting dust
      ctx.fillStyle = "rgba(226,232,240,.35)";
      for (let i = 0; i < 40; i++) {
        const x = ((i * 97 + t * 0.02) % GAME_W);
        const y = (i * 53 + Math.sin(t / 800 + i) * 8) % GAME_H;
        ctx.fillRect(x, y, 2, 2);
      }
      const p = Math.max(0, Math.min(1, s.p));
      // Constellation lines between lit nodes
      ctx.strokeStyle = "rgba(250,204,21,.55)"; ctx.lineWidth = 2;
      ctx.beginPath();
      this.nodes.filter(n => n.lit).forEach((n, i, arr) => {
        if (i === 0) ctx.moveTo(n.x, n.y); else ctx.lineTo(n.x, n.y);
      });
      ctx.stroke();
      for (const n of this.nodes) {
        const pulse = n.lit ? 1 + 0.15 * Math.sin(t / 200 + n.i) : 0.4;
        ctx.fillStyle = n.lit ? "#fde68a" : "rgba(148,163,184,.35)";
        ctx.beginPath(); ctx.arc(n.x, n.y, 8 * pulse, 0, 7); ctx.fill();
        if (n.lit) Glow.pool(ctx, n.x, n.y, 40, "#fbbf24", 0.35);
      }
      this.spark = this.spark.filter(sp => (sp.life -= 0.04) > 0);
      for (const sp of this.spark) {
        sp.x += sp.vx; sp.y += sp.vy;
        ctx.globalAlpha = sp.life; ctx.fillStyle = "#fef08a";
        ctx.fillRect(sp.x, sp.y, 3, 3); ctx.globalAlpha = 1;
      }
      // Progress arm as glowing arc (clinical cue) — NOT a mannequin
      drawArmArc(ctx, 280, 420, p, p > 0.85 ? "#4ade80" : "#38bdf8");
      angleGauge(ctx, 130, 150, 50, s.angle, s.target, "Flexion");
      planeBadge(ctx, this.plane);
      goalChip(ctx, "Constellation", this.caught, this.goal, GAME_W / 2, 56);
      label(ctx, "Raise arm FORWARD — lock each star at target angle", GAME_W / 2, 100, 20, "#cbd5e1");
      vignetteDark(ctx, 0.45);
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     2. CURTAIN PULL — theatre curtains driven by elbow angle
     ================================================================ */
  const curtainPullGame = {
    id: "curtain_pull", icon: "🎭", title: "Curtain Pull",
    desc: "Flex then extend your elbow — the curtains open with each valid pull.",
    exercise: "Elbow Flexion-Extension", tag: "Elbow · Plus", plane: "Side View",
    noAvatar: true,
    init() {
      resetFX();
      this.opens = 0; this.goal = Math.round(8 * GameDiff.toughness);
      this.folds = 14;
    },
    onRep(fx) {
      this.opens++; plusScore(this, 10);
      Splash.burst(GAME_W / 2, 300, "OPEN", "#c4b5fd", 10);
      fx.confetti(GAME_W / 2, 280, "#a78bfa");
    },
    metrics() {
      return { hits: this.opens, accuracy: this.opens / Math.max(1, this.goal),
               goal: this.goal, score_kind: "curtain_opens" };
    },
    draw(ctx, s, fx, t) {
      // Stage floor + dark house
      ctx.fillStyle = "#0f0a1a"; ctx.fillRect(0, 0, GAME_W, GAME_H);
      const spot = ctx.createRadialGradient(GAME_W / 2, 200, 40, GAME_W / 2, 320, 420);
      spot.addColorStop(0, "rgba(253,224,71,.35)"); spot.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = spot; ctx.fillRect(0, 0, GAME_W, GAME_H);

      const p = Math.max(0, Math.min(1, s.p));
      const openFrac = Math.min(1, this.opens / this.goal) * 0.75 + p * 0.12;
      const maxW = GAME_W * 0.42;
      const leftW = maxW * (1 - openFrac);
      const rightX = GAME_W - leftW;

      // Pleated curtains
      for (const [x0, w, dir] of [[0, leftW, 1], [rightX, leftW, -1]]) {
        for (let i = 0; i < this.folds; i++) {
          const u = i / this.folds;
          const px = x0 + u * w;
          const pw = w / this.folds + 2;
          const shade = 0.35 + 0.35 * Math.sin(u * Math.PI * 6 + t / 900);
          ctx.fillStyle = `rgb(${90 + shade * 40},${30 + shade * 20},${140 + shade * 40})`;
          ctx.beginPath();
          ctx.moveTo(px, 70);
          ctx.quadraticCurveTo(px + pw * 0.5 * dir, 200 + Math.sin(t / 400 + i) * 8, px, GAME_H - 40);
          ctx.lineTo(px + pw, GAME_H - 40);
          ctx.quadraticCurveTo(px + pw * 0.5 * dir, 200, px + pw, 70);
          ctx.closePath(); ctx.fill();
        }
      }
      // Valance + rope
      ctx.fillStyle = "#fbbf24"; rr(ctx, 20, 50, GAME_W - 40, 28, 6); ctx.fill();
      const ropeY = 120 + (1 - p) * 280;
      ctx.strokeStyle = "#e7e5e4"; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(GAME_W / 2, 78); ctx.lineTo(GAME_W / 2 - 40, ropeY); ctx.stroke();
      ctx.fillStyle = "#a8a29e";
      ctx.beginPath(); ctx.arc(GAME_W / 2 - 40, ropeY, 14, 0, 7); ctx.fill();

      // Revealed stage message
      if (openFrac > 0.35) {
        ctx.fillStyle = "rgba(255,255,255,.12)";
        rr(ctx, GAME_W / 2 - 160, 280, 320, 80, 12); ctx.fill();
        label(ctx, this.opens >= this.goal ? "SHOWTIME" : "STAGE", GAME_W / 2, 320, 36, "#fef3c7");
      }
      angleGauge(ctx, 120, 160, 48, s.angle, s.target, "Elbow");
      planeBadge(ctx, this.plane);
      goalChip(ctx, "Curtain", this.opens, this.goal, GAME_W / 2, 56);
      label(ctx, "Bend to grab · straighten to pull", GAME_W / 2, 100, 20, "#e9d5ff");
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     3. SCARECROW — twin arm meters + crows flee & return (no mannequin)
     ================================================================ */
  const scarecrowGame = {
    id: "scarecrow", icon: "🌽", title: "Scarecrow Arms",
    desc: "Hold BOTH arms out. Crows flee only after a solid bilateral hold.",
    exercise: "Shoulder Abduction-Adduction", tag: "Shoulder · Plus", plane: "Front View",
    noAvatar: true, preferBoth: true,
    init() {
      resetFX();
      this.holds = 0; this.goal = Math.round(5 * GameDiff.toughness);
      this.crows = Array.from({ length: 6 }, (_, i) => {
        const x = 200 + i * 150, y = 160 + (i % 2) * 40;
        return { x, y, homeX: x, homeY: y, fled: false, vx: 0, returnAt: 0 };
      });
    },
    onRep() {},
    metrics() {
      return { hits: this.holds, accuracy: this.holds / Math.max(1, this.goal),
               goal: this.goal, score_kind: "bilateral_holds",
               avg_hold_s: 1.0 };
    },
    draw(ctx, s, fx, t) {
      const sky = ctx.createLinearGradient(0, 0, 0, GAME_H);
      sky.addColorStop(0, "#7dd3fc"); sky.addColorStop(1, "#854d0e");
      ctx.fillStyle = sky; ctx.fillRect(0, 0, GAME_W, GAME_H);
      ctx.fillStyle = "#65a30d"; ctx.fillRect(0, 480, GAME_W, 240);

      const now = performance.now();
      const m = M(s);
      if (m.scarecrowReady) {
        this.holds++; plusScore(this, 15);
        const crow = this.crows.find(c => !c.fled);
        if (crow) {
          crow.fled = true;
          crow.vx = 4 + Math.random() * 3;
          crow.returnAt = now + 4000 + Math.random() * 3000;
        }
        Splash.burst(GAME_W / 2, 220, "HOLD ✓", "#fef08a", 12);
      }

      // Prop scarecrow (static prop — not patient avatar)
      ctx.fillStyle = "#a16207";
      rr(ctx, GAME_W / 2 - 10, 300, 20, 200, 4); ctx.fill();
      ctx.strokeStyle = "#ca8a04"; ctx.lineWidth = 14; ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(GAME_W / 2 - 90, 360); ctx.lineTo(GAME_W / 2 + 90, 360); ctx.stroke();
      ctx.fillStyle = "#fef3c7";
      ctx.beginPath(); ctx.arc(GAME_W / 2, 290, 28, 0, 7); ctx.fill();

      // Twin arm meters (clinical)
      const abl = m.abdL || 0, abr = m.abdR || 0;
      const drawMeter = (x, val, name) => {
        const h = Math.min(1, val / 90) * 180;
        ctx.fillStyle = "rgba(15,23,42,.35)"; rr(ctx, x, 420 - 180, 36, 180, 8); ctx.fill();
        ctx.fillStyle = val >= 70 ? "#22c55e" : "#f59e0b";
        rr(ctx, x + 3, 420 - h, 30, h, 6); ctx.fill();
        label(ctx, name, x + 18, 440, 14, "#fff");
        label(ctx, val.toFixed(0) + "°", x + 18, 400 - h, 14, "#fff");
      };
      drawMeter(80, abl, "L"); drawMeter(GAME_W - 116, abr, "R");

      let nextReturn = Infinity;
      for (const c of this.crows) {
        if (c.fled && c.returnAt && now > c.returnAt) {
          c.fled = false; c.vx = 0;
        }
        if (c.fled) {
          c.x += c.vx; c.y -= 1.2;
          if (c.returnAt) nextReturn = Math.min(nextReturn, c.returnAt);
        } else {
          // Glide home
          c.x += (c.homeX - c.x) * 0.08;
          c.y += (c.homeY - c.y) * 0.08 + Math.sin(t / 300 + c.homeX) * 0.4;
        }
        ctx.fillStyle = "#0f172a";
        ctx.beginPath(); ctx.ellipse(c.x, c.y, 18, 10, 0, 0, 7); ctx.fill();
        ctx.beginPath(); ctx.moveTo(c.x, c.y);
        ctx.lineTo(c.x - 22, c.y - 14 - Math.sin(t / 80) * 6); ctx.lineTo(c.x - 8, c.y); ctx.fill();
      }

      const allFled = this.crows.every(c => c.fled);
      if (allFled && nextReturn < Infinity) {
        const sec = Math.max(0, Math.ceil((nextReturn - now) / 1000));
        label(ctx, `returning in ${sec}s`, GAME_W / 2, 540, 22, "#fef08a");
      }

      holdBar(ctx, GAME_W / 2 - 160, 120, 320, 22, (m.scarecrowSec || 0), !!m.scarecrow);
      planeBadge(ctx, this.plane);
      goalChip(ctx, "Holds", this.holds, this.goal, GAME_W / 2, 56);
      label(ctx, "Both arms OUT — hold until crows flee", GAME_W / 2, 96, 20, "#14532d");
      telemetryPanel(ctx, [
        ["Abd L", abl.toFixed(0) + "°"], ["Abd R", abr.toFixed(0) + "°"],
        ["Hold", (m.scarecrowSec || 0).toFixed(1) + "s"],
      ], { title: "BILATERAL" });
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     4. HIGH SHELF — Sky Fruit (aim at glowing fruit with hand)
     ================================================================ */
  const highShelfGame = {
    id: "high_shelf", icon: "🗄️", title: "High Shelf Reach",
    desc: "Reach above your shoulder to seat each box on the shelf.",
    exercise: "Free Movement", tag: "Reach · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX(); resetProjector("shelf");
      this.placed = 0; this.goal = Math.round(6 * GameDiff.toughness);
      this.combo = 0; this.flash = 0; this.spawnAt = 0;
      this.fruits = [];
      const n = 4 + Math.floor(Math.random() * 3);
      for (let i = 0; i < n; i++) this._spawnFruit(i === 0);
      this.active = 0;
      if (this.fruits[0]) this.fruits[0].active = true;
    },
    _spawnFruit(active) {
      const colors = ["#fb7185", "#fbbf24", "#a78bfa", "#34d399", "#38bdf8"];
      this.fruits.push({
        x: 280 + Math.random() * 720,
        y: 120 + Math.random() * 280,
        bob: Math.random() * Math.PI * 2,
        drift: (Math.random() - 0.5) * 0.4,
        color: colors[Math.floor(Math.random() * colors.length)],
        active: !!active,
        popped: false,
      });
    },
    onRep() {},
    metrics() {
      return { hits: this.placed, accuracy: this.placed / Math.max(1, this.goal),
               goal: this.goal, score_kind: "overhead_placements" };
    },
    draw(ctx, s, fx, t) {
      const sky = ctx.createLinearGradient(0, 0, 0, GAME_H);
      sky.addColorStop(0, "#0c4a6e"); sky.addColorStop(1, "#7dd3fc");
      ctx.fillStyle = sky; ctx.fillRect(0, 0, GAME_W, GAME_H);
      // Soft clouds
      ctx.fillStyle = "rgba(255,255,255,.15)";
      for (let i = 0; i < 5; i++) {
        const cx = ((i * 280 + t * 0.01) % (GAME_W + 100)) - 50;
        ctx.beginPath(); ctx.ellipse(cx, 100 + i * 40, 80, 28, 0, 0, 7); ctx.fill();
      }

      const m = M(s);
      const over = !!(m.overheadL || m.overheadR);
      const lift = Math.max(m.reachL || 0, m.reachR || 0);
      const highEnough = over || lift > 0.22;
      const proj = makeProjector(s, "shelf", 360);
      const hands = [proj.handL, proj.handR].filter(Boolean);
      const now = performance.now();

      if (this.spawnAt && now > this.spawnAt) {
        this._spawnFruit(false);
        this.spawnAt = 0;
        const next = this.fruits.find(f => !f.popped && !f.active);
        if (next) { next.active = true; }
      }

      this.flash = Math.max(0, this.flash - 0.04);
      for (const f of this.fruits) {
        if (f.popped) continue;
        f.x += f.drift;
        if (f.x < 80 || f.x > GAME_W - 80) f.drift *= -1;
        const by = f.y + Math.sin(t / 450 + f.bob) * 10;
        const pulse = f.active ? 1 + 0.18 * Math.sin(t / 120) : 1;
        if (f.active) Glow.pool(ctx, f.x, by, 50 * pulse, "#fde68a", 0.45);
        ctx.fillStyle = f.active ? "#fef08a" : f.color;
        ctx.beginPath(); ctx.arc(f.x, by, 22 * pulse, 0, 7); ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,.35)";
        ctx.beginPath(); ctx.arc(f.x - 6, by - 6, 6, 0, 7); ctx.fill();

        if (f.active && highEnough && !this.spawnAt) {
          for (const h of hands) {
            const dx = h[0] - f.x, dy = h[1] - by;
            if (Math.hypot(dx, dy) < 48 * GameDiff.tolerance) {
              f.popped = true; f.active = false;
              this.placed++; this.combo++; this.flash = 1;
              plusScore(this, 10 + Math.min(10, this.combo));
              Splash.burst(f.x, by, this.combo > 1 ? `COMBO x${this.combo}` : "POP!", "#fde68a", 10);
              fx.confetti(f.x, by, f.color);
              this.spawnAt = now + 500;
              break;
            }
          }
        }
      }
      this.fruits = this.fruits.filter(f => !f.popped);

      if (this.flash > 0) {
        ctx.fillStyle = `rgba(253,224,71,${this.flash * 0.2})`;
        ctx.fillRect(0, 0, GAME_W, GAME_H);
      }

      handOnly(ctx, proj);
      HandTrail.push(proj.handL, proj.handR); HandTrail.draw(ctx);
      planeBadge(ctx, this.plane);
      chip(ctx, `Fruit ${this.placed}/${this.goal}  ·  combo ${this.combo}`, GAME_W / 2, 56);
      label(ctx, "Aim at the GLOWING fruit — reach high to pop it", GAME_W / 2, 100, 20, "#e0f2fe");
      telemetryPanel(ctx, [
        ["Reach L", m.reachL == null ? "—" : m.reachL.toFixed(2)],
        ["Reach R", m.reachR == null ? "—" : m.reachR.toFixed(2)],
        ["Overhead", over ? "YES" : "no"],
      ], { title: "SKY FRUIT" });
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     5. DOOR KNOB — Vault Cracker (3 tumblers)
     ================================================================ */
  const doorKnobGame = {
    id: "door_knob", icon: "🚪", title: "Door Knob Turn",
    desc: "Close then open your fist to turn the knob — the door swings open.",
    exercise: "Free Movement", tag: "Grasp · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX(); resetProjector("knob");
      this.turns = 0; this.goal = Math.round(8 * GameDiff.toughness);
      this.tumbler = 0; this.fill = 0; this.phase = "open";
      this.done = [false, false, false]; this.doorOpen = 0; this.roundFlash = 0;
    },
    onRep() {},
    metrics() {
      return { hits: this.turns, accuracy: this.turns / Math.max(1, this.goal),
               goal: this.goal, score_kind: "grasp_cycles" };
    },
    draw(ctx, s, fx, t) {
      skyGradient(ctx, "#1e293b", "#475569");
      const cx = GAME_W / 2, cy = 360;
      // Vault door
      ctx.fillStyle = "#334155";
      ctx.beginPath(); ctx.arc(cx, cy, 210, 0, 7); ctx.fill();
      ctx.fillStyle = "#0f172a";
      ctx.beginPath(); ctx.arc(cx, cy, 170, 0, 7); ctx.fill();

      const need = 1.0 * GameDiff.toughness;
      const m = M(s);
      const closed = m.graspR === "closed" || m.graspL === "closed";

      if (this.tumbler < 3) {
        if (this.phase === "open" && closed) {
          this.phase = "holding"; this.fill = 0;
        } else if (this.phase === "holding") {
          if (closed) {
            this.fill += 1 / 60 / need;
            if (this.fill >= 1) this.phase = "ready";
          } else {
            // Opened early — reset tumbler
            this.fill = 0; this.phase = "open";
            Splash.burst(cx, cy - 40, "RESET", "#f87171", 6);
          }
        } else if (this.phase === "ready") {
          if (!closed) {
            this.done[this.tumbler] = true;
            this.tumbler++;
            this.fill = 0; this.phase = "open";
            plusScore(this, 8);
            Splash.burst(cx, cy - 60, "CLICK", "#fde68a", 8);
            if (this.tumbler >= 3) {
              this.turns++; this.doorOpen = 1; this.roundFlash = 1;
              Splash.burst(cx, cy, "OPEN!", "#86efac", 12);
              fx.confetti(cx, cy, "#fbbf24");
            }
          }
        }
      } else {
        this.doorOpen = Math.min(1, this.doorOpen + 0.02);
        if (this.doorOpen >= 1 && this.roundFlash < 0.05) {
          // Respawn challenge
          this.tumbler = 0; this.done = [false, false, false];
          this.phase = "open"; this.fill = 0; this.doorOpen = 0;
        }
      }
      this.roundFlash = Math.max(0, this.roundFlash - 0.02);

      // Rings / tumblers
      for (let i = 0; i < 3; i++) {
        const r = 60 + i * 40;
        const active = i === this.tumbler;
        const done = this.done[i];
        ctx.strokeStyle = done ? "#22c55e" : (active ? "#fbbf24" : "rgba(148,163,184,.35)");
        ctx.lineWidth = done || active ? 10 : 5;
        ctx.beginPath(); ctx.arc(cx, cy, r, 0, 7); ctx.stroke();
        if (active && this.fill > 0) {
          ctx.strokeStyle = "#4ade80"; ctx.lineWidth = 10;
          ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + this.fill * Math.PI * 2); ctx.stroke();
        }
        if (active) Glow.pool(ctx, cx, cy, r + 20, "#fbbf24", 0.25);
      }

      // Inner door reveal
      if (this.doorOpen > 0) {
        ctx.fillStyle = `rgba(254,243,199,${0.3 + this.doorOpen * 0.5})`;
        ctx.beginPath(); ctx.arc(cx, cy, 50 + this.doorOpen * 40, 0, 7); ctx.fill();
        label(ctx, "VAULT OPEN", cx, cy, 22, "#fef3c7");
      } else {
        const hint = this.phase === "open" ? "CLOSE fist" :
          this.phase === "holding" ? "HOLD closed…" :
          this.phase === "ready" ? "OPEN fist to click" : "";
        label(ctx, hint, cx, cy, 18, "#e2e8f0");
      }

      handOnly(ctx, makeProjector(s, "knob", 360));
      graspChips(ctx, s);
      planeBadge(ctx, this.plane);
      chip(ctx, `Vaults ${this.turns}/${this.goal}  ·  tumbler ${Math.min(3, this.tumbler + 1)}/3`, GAME_W / 2, 56);
      label(ctx, "CLOSE → HOLD → OPEN each tumbler", GAME_W / 2, 100, 20, "#f8fafc");
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     6. BUCKET POUR — cup catcher under spout
     ================================================================ */
  const bucketPourGame = {
    id: "bucket_pour", icon: "💧", title: "Bucket Pour",
    desc: "Flex to fill, extend to pour. Clean valid reps fill the trough.",
    exercise: "Elbow Flexion-Extension", tag: "Elbow · Plus", plane: "Side View",
    noAvatar: true,
    init() {
      resetFX();
      this.pours = 0; this.missed = 0; this.goal = Math.round(7 * GameDiff.toughness);
      this.cups = []; this.spawn = 0; this.drops = [];
    },
    onRep() {},
    metrics() {
      const tot = this.pours + this.missed;
      return { hits: this.pours, misses: this.missed,
               accuracy: tot ? this.pours / tot : this.pours / Math.max(1, this.goal),
               goal: this.goal, score_kind: "clean_pours" };
    },
    draw(ctx, s, fx, t) {
      groundScene(ctx, "#bae6fd", "#e0f2fe", "#7dd3fc", { horizonY: 480 });
      const p = Math.max(0, Math.min(1, s.p));
      const pouring = p > 0.55;
      const spoutX = GAME_W / 2;

      // Spout
      ctx.fillStyle = "#64748b";
      rr(ctx, spoutX - 28, 140, 56, 50, 8); ctx.fill();
      ctx.fillStyle = "#475569";
      rr(ctx, spoutX - 10, 185, 20, 30, 4); ctx.fill();
      if (pouring) {
        ctx.fillStyle = "rgba(14,165,233,.7)";
        ctx.fillRect(spoutX - 6, 215, 12, 200);
        for (let i = 0; i < 4; i++)
          this.drops.push({ x: spoutX + (Math.random() - 0.5) * 8, y: 220, vy: 4 + Math.random() * 3, life: 1 });
      }

      this.spawn += GameDiff.speed;
      if (this.spawn > 90 / GameDiff.spawnRate) {
        this.spawn = 0;
        this.cups.push({ x: -60, y: 430, fill: 0, scored: false, missed: false });
      }

      for (const c of this.cups) {
        c.x += 2.2 * GameDiff.speed;
        const under = Math.abs(c.x + 30 - spoutX) < 40;
        if (under && pouring && !c.scored) {
          c.fill = Math.min(1, c.fill + 0.025 * GameDiff.speed);
          if (c.fill >= 1) {
            c.scored = true; this.pours++; plusScore(this, 10);
            Splash.burst(c.x + 30, c.y, "FULL", "#38bdf8", 8);
            fx.confetti(c.x + 30, c.y, "#0ea5e9");
          }
        }
        if (!c.scored && !c.missed && c.x > GAME_W + 20) {
          if (c.fill < 1) { c.missed = true; this.missed++; }
        }
        // Cup
        ctx.fillStyle = c.scored ? "#86efac" : "#64748b";
        ctx.beginPath();
        ctx.moveTo(c.x, c.y); ctx.lineTo(c.x + 60, c.y);
        ctx.lineTo(c.x + 50, c.y + 55); ctx.lineTo(c.x + 10, c.y + 55);
        ctx.closePath(); ctx.fill();
        if (c.fill > 0) {
          ctx.fillStyle = "rgba(14,165,233,.8)";
          const fh = c.fill * 40;
          ctx.fillRect(c.x + 14, c.y + 50 - fh, 32, fh);
        }
      }
      this.cups = this.cups.filter(c => c.x < GAME_W + 80);

      this.drops = this.drops.filter(d => (d.life -= 0.05) > 0);
      for (const d of this.drops) {
        d.y += d.vy;
        ctx.globalAlpha = d.life; ctx.fillStyle = "#38bdf8";
        ctx.beginPath(); ctx.arc(d.x, d.y, 4, 0, 7); ctx.fill(); ctx.globalAlpha = 1;
      }

      angleGauge(ctx, 120, 150, 48, s.angle, s.target, "Elbow");
      planeBadge(ctx, this.plane);
      chip(ctx, `Cups ${this.pours}/${this.goal}  ·  miss ${this.missed}`, GAME_W / 2, 56);
      label(ctx, pouring ? "POURING — keep cup under spout" : "Flex elbow to pour when cup is under",
            GAME_W / 2, 100, 20, "#0c4a6e");
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     7. CROSSING GUARD — bidirectional traffic + warning zone
     ================================================================ */
  const crossingGuardGame = {
    id: "crossing_guard", icon: "🚸", title: "Crossing Guard",
    desc: "Reach across your midline to drop the gate and stop traffic.",
    exercise: "Free Movement", tag: "Reach · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX(); resetProjector("cross");
      this.stops = 0; this.missed = 0; this.goal = Math.round(8 * GameDiff.toughness);
      this.cars = []; this.spawn = 0; this.gate = 0;
    },
    onRep() {},
    metrics() {
      const tot = this.stops + this.missed;
      return { hits: this.stops, misses: this.missed,
               accuracy: tot ? this.stops / tot : 0,
               goal: this.goal, score_kind: "midline_stops" };
    },
    draw(ctx, s, fx, t) {
      ctx.fillStyle = "#166534"; ctx.fillRect(0, 0, GAME_W, GAME_H);
      ctx.fillStyle = "#1e293b"; ctx.fillRect(0, 280, GAME_W, 200);
      // Crosswalk stripes
      ctx.fillStyle = "#f8fafc";
      for (let i = 0; i < 8; i++) ctx.fillRect(GAME_W / 2 - 60, 290 + i * 24, 120, 12);

      // Warning (amber) + danger zones
      const warnFlash = 0.15 + 0.15 * Math.sin(t / 120);
      ctx.fillStyle = `rgba(245,158,11,${warnFlash})`;
      ctx.fillRect(GAME_W / 2 - 160, 280, 80, 200);
      ctx.fillRect(GAME_W / 2 + 80, 280, 80, 200);
      ctx.fillStyle = "rgba(239,68,68,.25)";
      ctx.fillRect(GAME_W / 2 - 80, 280, 160, 200);
      label(ctx, "WARN", GAME_W / 2 - 120, 270, 12, "#fbbf24");
      label(ctx, "DANGER", GAME_W / 2, 270, 12, "#fca5a5");

      const m = M(s);
      const thr = 0.35 / GameDiff.tolerance;
      const crossed = (m.midlineR || 0) > thr || (m.midlineL || 0) > thr;
      this.gate += ((crossed ? 1 : 0) - this.gate) * 0.2;

      // Gate arm
      ctx.save();
      ctx.translate(GAME_W / 2 - 70, 300);
      ctx.rotate(-this.gate * 1.3);
      ctx.fillStyle = this.gate > 0.5 ? "#ef4444" : "#fbbf24";
      rr(ctx, 0, -10, 200, 20, 6); ctx.fill();
      ctx.restore();
      if (this.gate > 0.55) {
        label(ctx, "GATE DOWN — hold!", GAME_W / 2, 250, 16, "#fecaca");
      }

      const carSpeed = 3.4 * 0.55 * GameDiff.speed;
      this.spawn += GameDiff.speed;
      if (this.spawn > 85 / GameDiff.spawnRate) {
        this.spawn = 0;
        const dir = Math.random() < 0.5 ? 1 : -1;
        this.cars.push({
          x: dir > 0 ? -80 : GAME_W + 80,
          y: 320 + (dir > 0 ? 0 : 60) + Math.random() * 40,
          dir, hit: false, missed: false,
        });
      }
      for (const c of this.cars) {
        c.x += carSpeed * c.dir;
        const inDanger = c.x > GAME_W / 2 - 80 && c.x < GAME_W / 2 + 80;
        const inWarn = !inDanger && (
          (c.x > GAME_W / 2 - 160 && c.x < GAME_W / 2 - 80) ||
          (c.x > GAME_W / 2 + 80 && c.x < GAME_W / 2 + 160)
        );
        if (inDanger && !c.hit && this.gate > 0.55) {
          c.hit = true; this.stops++; plusScore(this, 10);
          Splash.burst(c.x, c.y, "STOP", "#ef4444", 8);
        } else if (!c.hit && !c.missed && (
          (c.dir > 0 && c.x > GAME_W / 2 + 100) ||
          (c.dir < 0 && c.x < GAME_W / 2 - 100)
        )) {
          c.missed = true; this.missed++;
          Splash.burst(c.x, c.y, "MISS", "#f87171", 6);
        }
        ctx.fillStyle = c.hit ? "#64748b" : (inWarn ? "#f59e0b" : "#dc2626");
        rr(ctx, c.x, c.y, 70, 32, 8); ctx.fill();
        ctx.fillStyle = "#7dd3fc";
        rr(ctx, c.dir > 0 ? c.x + 40 : c.x + 8, c.y + 4, 22, 14, 4); ctx.fill();
      }
      this.cars = this.cars.filter(c => c.x > -120 && c.x < GAME_W + 120);

      handOnly(ctx, makeProjector(s, "cross", 360));
      planeBadge(ctx, this.plane);
      chip(ctx, `Stops ${this.stops}/${this.goal}  ·  miss ${this.missed}`, GAME_W / 2, 56);
      label(ctx, "Hold gate DOWN while cars are in the red zone", GAME_W / 2, 100, 20, "#ecfdf5");
      telemetryPanel(ctx, [
        ["Mid L", (m.midlineL || 0).toFixed(2)],
        ["Mid R", (m.midlineR || 0).toFixed(2)],
        ["Gate", (this.gate * 100).toFixed(0) + "%"],
      ], { title: "GUARD" });
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     8. TIDE POOLS — top-down shore path (no mannequin)
     ================================================================ */
  const tidePoolsGame = {
    id: "tide_pools", icon: "🌊", title: "Tide Pools",
    desc: "Abduct the hip — each valid side-step lights the next tide stone.",
    exercise: "Hip Abduction-Adduction", tag: "Hip · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX();
      this.lands = 0; this.goal = Math.round(8 * GameDiff.toughness);
      this.path = Array.from({ length: this.goal }, (_, i) => ({
        x: 180 + i * ((GAME_W - 280) / Math.max(1, this.goal - 1)),
        y: 420 + Math.sin(i * 0.9) * 70,
        lit: false,
      }));
      this.ripples = [];
    },
    onRep(fx) {
      const st = this.path.find(p => !p.lit);
      if (!st) return;
      st.lit = true; this.lands++; plusScore(this, 10);
      this.ripples.push({ x: st.x, y: st.y, r: 10, life: 1 });
      fx.confetti(st.x, st.y, "#22d3ee");
    },
    metrics() {
      return { hits: this.lands, accuracy: this.lands / Math.max(1, this.goal),
               goal: this.goal, score_kind: "hip_abduction_steps" };
    },
    draw(ctx, s, fx, t) {
      const g = ctx.createLinearGradient(0, 0, 0, GAME_H);
      g.addColorStop(0, "#082f49"); g.addColorStop(0.55, "#0e7490"); g.addColorStop(1, "#164e63");
      ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);
      // Wave bands
      ctx.strokeStyle = "rgba(165,243,252,.25)"; ctx.lineWidth = 2;
      for (let i = 0; i < 5; i++) {
        ctx.beginPath();
        for (let x = 0; x < GAME_W; x += 20)
          ctx.lineTo(x, 200 + i * 70 + Math.sin(x / 60 + t / 400 + i) * 10);
        ctx.stroke();
      }
      // Path guide
      ctx.strokeStyle = "rgba(255,255,255,.15)"; ctx.setLineDash([8, 10]); ctx.lineWidth = 2;
      ctx.beginPath();
      this.path.forEach((p, i) => i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y));
      ctx.stroke(); ctx.setLineDash([]);

      const prog = Math.max(0, Math.min(1, s.p));
      for (const st of this.path) {
        ctx.fillStyle = st.lit ? "#67e8f9" : "rgba(21,94,117,.85)";
        ctx.beginPath(); ctx.ellipse(st.x, st.y, 42, 20, 0, 0, 7); ctx.fill();
        if (st.lit) Glow.pool(ctx, st.x, st.y, 55, "#22d3ee", 0.4);
      }
      // Foot cursor along progress toward next stone
      const next = this.path.find(p => !p.lit) || this.path[this.path.length - 1];
      const prev = this.path.filter(p => p.lit).slice(-1)[0] || this.path[0];
      const fx_ = prev.x + (next.x - prev.x) * prog;
      const fy_ = prev.y + (next.y - prev.y) * prog;
      ctx.fillStyle = "#fef08a";
      ctx.beginPath(); ctx.ellipse(fx_, fy_ - 8, 16, 28, 0, 0, 7); ctx.fill();

      this.ripples = this.ripples.filter(r => (r.life -= 0.03) > 0);
      for (const r of this.ripples) {
        r.r += 2; ctx.strokeStyle = `rgba(103,232,249,${r.life})`; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(r.x, r.y, r.r, 0, 7); ctx.stroke();
      }

      angleGauge(ctx, 120, 140, 46, s.angle, s.target, "Hip Abd");
      planeBadge(ctx, this.plane);
      goalChip(ctx, "Stones", this.lands, this.goal, GAME_W / 2, 56);
      label(ctx, "Move the leg OUT to the side — light each stone", GAME_W / 2, 100, 20, "#ecfeff");
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     9. MARCHING BAND — music staff + drum pulse (no mannequin)
     ================================================================ */
  const marchingBandGame = {
    id: "marching_band", icon: "🥁", title: "Marching Band",
    desc: "March in place — each valid hip raise drops a note on the staff.",
    exercise: "Hip Flexion-Extension", tag: "Hip · Plus", plane: "Side View",
    noAvatar: true,
    init() {
      resetFX();
      this.steps = 0; this.goal = Math.round(12 * GameDiff.toughness);
      this.notes = []; this.pulse = 0;
    },
    onRep(fx) {
      this.steps++; this.pulse = 1; plusScore(this, 8);
      this.notes.push({ x: 200 + (this.notes.length % 14) * 60, y: 260 + (this.steps % 3) * 28, life: 1 });
      fx.confetti(GAME_W / 2, 300, "#f97316");
    },
    metrics() {
      return { hits: this.steps, accuracy: this.steps / Math.max(1, this.goal),
               goal: this.goal, score_kind: "march_steps" };
    },
    draw(ctx, s, fx, t) {
      skyGradient(ctx, "#1c1917", "#44403c");
      // Staff
      ctx.strokeStyle = "#e7e5e4"; ctx.lineWidth = 2;
      for (let i = 0; i < 5; i++) {
        ctx.beginPath(); ctx.moveTo(120, 220 + i * 28); ctx.lineTo(GAME_W - 80, 220 + i * 28); ctx.stroke();
      }
      // Treble clef mark
      label(ctx, "𝄞", 90, 280, 54, "#fafaf9");

      this.pulse = Math.max(0, this.pulse - 0.04);
      const p = Math.max(0, Math.min(1, s.p));
      // Bass drum
      ctx.save();
      ctx.translate(GAME_W / 2, 520);
      const sc = 1 + this.pulse * 0.12 + p * 0.05;
      ctx.scale(sc, sc);
      ctx.fillStyle = "#292524";
      ctx.beginPath(); ctx.arc(0, 0, 70, 0, 7); ctx.fill();
      ctx.strokeStyle = "#f97316"; ctx.lineWidth = 8;
      ctx.beginPath(); ctx.arc(0, 0, 70, 0, 7); ctx.stroke();
      ctx.fillStyle = "#fafaf9";
      ctx.beginPath(); ctx.arc(0, 0, 50, 0, 7); ctx.fill();
      ctx.restore();

      for (const n of this.notes) {
        ctx.fillStyle = `rgba(251,146,60,${0.5 + n.life * 0.5})`;
        ctx.beginPath(); ctx.ellipse(n.x, n.y, 12, 9, -0.4, 0, 7); ctx.fill();
        ctx.strokeStyle = "#fdba74"; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(n.x + 10, n.y); ctx.lineTo(n.x + 10, n.y - 40); ctx.stroke();
      }

      angleGauge(ctx, 120, 140, 46, s.angle, s.target, "Hip Flex");
      planeBadge(ctx, this.plane);
      goalChip(ctx, "Beats", this.steps, this.goal, GAME_W / 2, 56);
      label(ctx, "Lift the thigh on each beat", GAME_W / 2, 100, 20, "#fef3c7");
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     10. ICE SKATER — 3-lane coin skate (NO mannequin)
     ================================================================ */
  const iceSkaterGame = {
    id: "ice_skater", icon: "🏒", title: "Ice Skater",
    desc: "Shift weight left/right to skate the lane. Leave the lean band and you fall.",
    exercise: "Balance Control", tag: "Balance · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX();
      this.dist = 0; this.falls = 0; this.coins = 0; this.best = 0;
      this.lane = 0; this.laneX = GAME_W / 2; this.pace = "Calm";
      this.items = []; this.spawn = 0; this._fallen = false;
    },
    onRep() {},
    metrics() {
      return {
        hits: this.coins, misses: this.falls,
        accuracy: this.coins / Math.max(1, this.coins + this.falls),
        distance_m: +this.dist.toFixed(2), falls: this.falls,
        best_m: +this.best.toFixed(2), score_kind: "balance_distance",
      };
    },
    draw(ctx, s, fx, t) {
      const g = ctx.createLinearGradient(0, 0, 0, GAME_H);
      g.addColorStop(0, "#e0f2fe"); g.addColorStop(1, "#f8fafc");
      ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);

      const laneXs = [GAME_W / 2 - 180, GAME_W / 2, GAME_W / 2 + 180];
      // Lanes
      ctx.strokeStyle = "#2563eb"; ctx.lineWidth = 3;
      for (const lx of laneXs) {
        ctx.beginPath(); ctx.moveTo(lx, 120); ctx.lineTo(lx, GAME_H - 140); ctx.stroke();
      }
      ctx.strokeStyle = "#ef4444"; ctx.lineWidth = 6;
      rr(ctx, 80, 120, GAME_W - 160, GAME_H - 260, 40); ctx.stroke();

      const targetLane = Math.max(-1, Math.min(1, Math.round(G(s).lane || 0)));
      this.lane += (targetLane - this.lane) * 0.2;
      const dispLane = Math.round(this.lane);
      this.laneX += (laneXs[dispLane + 1] - this.laneX) * 0.25;

      const scroll = 3.2 * paceMul(this) * GameDiff.speed;
      if (s.running) {
        this.dist += 0.06 * paceMul(this) * GameDiff.speed;
        if (typeof gameScore !== "undefined") gameScore = Math.floor(this.dist * 10) + this.coins * 5;
      }
      this.best = Math.max(this.best, this.dist);

      this.spawn += GameDiff.speed;
      if (this.spawn > 55 / (paceMul(this) * GameDiff.spawnRate)) {
        this.spawn = 0;
        const lane = Math.floor(Math.random() * 3) - 1;
        const kind = Math.random() < 0.65 ? "coin" : "puddle";
        this.items.push({ lane, y: 100, kind, hit: false });
      }

      const playerY = GAME_H - 200;
      for (const it of this.items) {
        it.y += scroll;
        const ix = laneXs[it.lane + 1];
        if (!it.hit && Math.abs(it.y - playerY) < 30 && Math.round(this.lane) === it.lane) {
          it.hit = true;
          if (it.kind === "coin") {
            this.coins++; plusScore(this, 8);
            Splash.burst(ix, it.y, "+1", "#fde68a", 6);
          } else {
            this.falls++; this._fallen = true;
            Splash.burst(ix, it.y, "FALL", "#38bdf8", 8);
          }
        }
        if (it.kind === "coin") {
          ctx.fillStyle = it.hit ? "#94a3b8" : "#fbbf24";
          ctx.beginPath(); ctx.arc(ix, it.y, 14, 0, 7); ctx.fill();
        } else {
          ctx.fillStyle = "rgba(14,165,233,.55)";
          ctx.beginPath(); ctx.ellipse(ix, it.y, 36, 14, 0, 0, 7); ctx.fill();
        }
      }
      this.items = this.items.filter(it => it.y < GAME_H + 40);

      // Skater token
      ctx.fillStyle = "#0f172a";
      ctx.beginPath(); ctx.ellipse(this.laneX, playerY, 28, 14, 0, 0, 7); ctx.fill();
      ctx.fillStyle = "#f8fafc";
      ctx.beginPath(); ctx.arc(this.laneX, playerY - 12, 16, 0, 7); ctx.fill();

      drawPacePads(ctx, this, 640);
      planeBadge(ctx, this.plane);
      chip(ctx, `${this.dist.toFixed(1)} m  ·  coins ${this.coins}  ·  falls ${this.falls}`, GAME_W / 2, 56);
      label(ctx, "Lean LEFT / RIGHT — collect coins, dodge puddles", GAME_W / 2, 96, 20, "#0c4a6e");
      telemetryPanel(ctx, [
        ["Lane", dispLane], ["Coins", this.coins],
        ["Falls", this.falls], ["Best", this.best.toFixed(1) + " m"],
      ], { title: "SKATE" });
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     11. DUCK & COVER — slower beams + pace control
     ================================================================ */
  const duckCoverGame = {
    id: "duck_cover", icon: "🛡️", title: "Duck & Cover",
    desc: "Squat to raise your shield and clear overhead beams. No avatar — your crouch IS the control.",
    exercise: "Jump Training", tag: "Legs · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX();
      this.clears = 0; this.hits = 0; this.goal = Math.round(8 * GameDiff.toughness);
      this.beams = []; this.spawn = 0; this.pace = "Calm";
    },
    onRep() {},
    metrics() {
      const tot = this.clears + this.hits;
      return { hits: this.clears, misses: this.hits,
               accuracy: tot ? this.clears / tot : 0,
               goal: this.goal, score_kind: "squat_clears",
               crouches: this.clears };
    },
    draw(ctx, s, fx, t) {
      const g = ctx.createLinearGradient(0, 0, 0, GAME_H);
      g.addColorStop(0, "#1c1917"); g.addColorStop(1, "#44403c");
      ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);
      ctx.strokeStyle = "rgba(168,162,158,.25)"; ctx.lineWidth = 2;
      for (let i = 1; i <= 6; i++) {
        const inset = i * 70;
        rr(ctx, inset, inset * 0.5, GAME_W - inset * 2, GAME_H - inset, 8); ctx.stroke();
      }

      const crouching = !!G(s).crouch;
      const drop = G(s).crouchDrop || M(s).crouchDrop || 0;
      const shieldH = crouching ? 0.75 + Math.min(0.25, drop * 2) : 0.2;
      ctx.fillStyle = crouching ? "rgba(34,197,94,.35)" : "rgba(239,68,68,.2)";
      rr(ctx, GAME_W / 2 - 120, GAME_H - 80 - shieldH * 280, 240, shieldH * 280, 16); ctx.fill();
      ctx.strokeStyle = crouching ? "#4ade80" : "#f87171"; ctx.lineWidth = 4;
      rr(ctx, GAME_W / 2 - 120, GAME_H - 80 - shieldH * 280, 240, shieldH * 280, 16); ctx.stroke();
      label(ctx, crouching ? "SHIELD UP" : "SQUAT!", GAME_W / 2, GAME_H - 100 - shieldH * 140, 22,
            crouching ? "#bbf7d0" : "#fecaca");

      const pm = paceMul(this);
      this.spawn += GameDiff.speed;
      if (this.spawn > 140 / (pm * GameDiff.spawnRate)) {
        this.spawn = 0;
        this.beams.push({ d: 1, cleared: false, hit: false });
      }
      // Wider clear window on Calm
      const clearHi = 0.28, clearLo = this.pace === "Calm" ? 0.02 : 0.05;
      const hitLo = this.pace === "Calm" ? 0.06 : 0.12;
      for (const b of this.beams) {
        b.d -= 0.0045 * pm * GameDiff.speed;
        const scale = 1 / (0.2 + b.d * 2.2);
        const y = 120 + (1 - b.d) * 200;
        const w = 220 * scale + 180;
        ctx.fillStyle = b.cleared ? "#4ade80" : (b.hit ? "#ef4444" : "#fb923c");
        rr(ctx, GAME_W / 2 - w / 2, y, w, 22 * scale + 10, 6); ctx.fill();
        if (b.d < clearHi && b.d > clearLo && !b.cleared && !b.hit) {
          if (crouching) {
            b.cleared = true; this.clears++; plusScore(this, 12);
            Splash.burst(GAME_W / 2, y, "CLEAR", "#4ade80", 8);
          } else if (b.d < hitLo) {
            b.hit = true; this.hits++;
            Splash.burst(GAME_W / 2, y, "HIT", "#f87171", 6);
          }
        }
      }
      this.beams = this.beams.filter(b => b.d > -0.05);

      drawPacePads(ctx, this);
      planeBadge(ctx, this.plane);
      chip(ctx, `Clears ${this.clears}/${this.goal}   hits ${this.hits}   ·  ${this.pace}`, GAME_W / 2, 56);
      label(ctx, "Squat to raise the shield under each beam", GAME_W / 2, 96, 20, "#fafaf9");
      telemetryPanel(ctx, [
        ["Crouch", crouching ? "YES" : "no"],
        ["Drop", (drop * 100).toFixed(0) + "%"],
        ["Pace", this.pace],
        ["Clears", this.clears], ["Hits", this.hits],
      ], { title: "SQUAT" });
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     12. LAUNCH PAD — meteor smash (jump to smash)
     ================================================================ */
  const launchPadGame = {
    id: "launch_pad", icon: "🚀", title: "Launch Pad",
    desc: "Jump to ignite the engines. Soft hops do not count.",
    exercise: "Jump Training", tag: "Legs · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX();
      this.launches = 0; this.missed = 0; this.goal = Math.round(6 * GameDiff.toughness);
      this.meteors = []; this.spawn = 0; this.particles = [];
      this.shipY = GAME_H * 0.55;
      if (!this._bg) this._bg = Backdrops.space();
    },
    onRep() {},
    metrics() {
      const tot = this.launches + this.missed;
      return { hits: this.launches, misses: this.missed,
               accuracy: tot ? this.launches / tot : this.launches / Math.max(1, this.goal),
               goal: this.goal, score_kind: "jumps", jumps: this.launches };
    },
    draw(ctx, s, fx, t) {
      skyGradient(ctx, "#020617", "#1e3a8a");
      this._bg.draw(ctx, t);

      const m = M(s); const g = G(s);
      this.spawn += GameDiff.speed;
      if (this.spawn > 70 / GameDiff.spawnRate || this.meteors.length < 2) {
        this.spawn = 0;
        this.meteors.push({
          x: 200 + Math.random() * (GAME_W - 400),
          y: -40 - Math.random() * 80,
          r: 18 + Math.random() * 14,
          vy: 1.6 * GameDiff.speed + Math.random() * 1.2,
          smashed: false,
        });
      }

      if (m.jumpEdge) {
        // Smash nearest meteor in range
        let best = null, bestD = 180;
        for (const met of this.meteors) {
          if (met.smashed) continue;
          const d = Math.hypot(met.x - GAME_W / 2, met.y - (GAME_H * 0.45));
          if (d < bestD) { bestD = d; best = met; }
        }
        if (best) {
          best.smashed = true; this.launches++; plusScore(this, 15);
          Splash.burst(best.x, best.y, "SMASH", "#fb923c", 12);
          for (let i = 0; i < 16; i++)
            this.particles.push({
              x: best.x, y: best.y,
              vx: (Math.random() - 0.5) * 10, vy: (Math.random() - 0.5) * 10, life: 1
            });
        } else {
          Splash.burst(GAME_W / 2, GAME_H * 0.4, "MISS", "#94a3b8", 6);
        }
      }

      for (const met of this.meteors) {
        if (met.smashed) continue;
        met.y += met.vy;
        // Meteor
        Glow.pool(ctx, met.x, met.y, met.r * 2, "#f97316", 0.35);
        ctx.fillStyle = "#78716c";
        ctx.beginPath(); ctx.arc(met.x, met.y, met.r, 0, 7); ctx.fill();
        ctx.fillStyle = "#f97316";
        ctx.beginPath(); ctx.moveTo(met.x - 6, met.y - met.r);
        ctx.lineTo(met.x, met.y - met.r - 18); ctx.lineTo(met.x + 6, met.y - met.r); ctx.fill();
        if (met.y > GAME_H - 90) {
          met.smashed = true; this.missed++;
          Splash.burst(met.x, GAME_H - 100, "CRASH", "#ef4444", 8);
        }
      }
      this.meteors = this.meteors.filter(met => !met.smashed);

      // Decorative rocket on side
      ctx.save(); ctx.translate(110, this.shipY);
      ctx.fillStyle = "#e2e8f0";
      rr(ctx, -22, -55, 44, 110, 14); ctx.fill();
      ctx.fillStyle = "#ef4444";
      ctx.beginPath(); ctx.moveTo(-22, -53); ctx.quadraticCurveTo(0, -110, 22, -53); ctx.fill();
      ctx.fillStyle = "#0ea5e9";
      ctx.beginPath(); ctx.arc(0, -15, 10, 0, 7); ctx.fill();
      ctx.restore();

      // Ground
      ctx.fillStyle = "#334155";
      ctx.beginPath(); ctx.ellipse(GAME_W / 2, GAME_H - 60, 280, 24, 0, 0, 7); ctx.fill();

      this.particles = this.particles.filter(p => (p.life -= 0.03) > 0);
      for (const p of this.particles) {
        p.x += p.vx; p.y += p.vy;
        ctx.globalAlpha = p.life; ctx.fillStyle = "#fb923c";
        ctx.fillRect(p.x, p.y, 4, 4); ctx.globalAlpha = 1;
      }

      planeBadge(ctx, this.plane);
      chip(ctx, `Smashes ${this.launches}/${this.goal}  ·  miss ${this.missed}`, GAME_W / 2, 56);
      label(ctx, "JUMP to smash the nearest meteor", GAME_W / 2, 96, 20, "#e2e8f0");
      telemetryPanel(ctx, [
        ["Jump", g.jump ? "YES" : "no"],
        ["Rise", ((g.jumpRise || 0) * 100).toFixed(0) + "%"],
        ["Smashes", this.launches],
      ], { title: "METEOR" });
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     13. LOOKOUT TOWER — radar lock → disappear → reappear
     ================================================================ */
  const lookoutTowerGame = {
    id: "lookout_tower", icon: "🛰️", title: "Lookout Tower",
    desc: "Turn your head to sweep the radar. HOLD gaze 1s to lock a contact.",
    exercise: "Neck Rotation", tag: "Neck · Plus", plane: "Front View (Yaw)",
    noAvatar: true,
    init() {
      resetFX();
      this.ships = 0; this.goal = Math.round(6 * GameDiff.toughness);
      this.contacts = [
        { a: -0.9, r: 0.7, locked: false, visible: true, returnAt: 0 },
        { a: 0.85, r: 0.55, locked: false, visible: true, returnAt: 0 },
        { a: -0.4, r: 0.85, locked: false, visible: true, returnAt: 0 },
        { a: 0.35, r: 0.65, locked: false, visible: true, returnAt: 0 },
        { a: 1.2, r: 0.75, locked: false, visible: true, returnAt: 0 },
        { a: -1.3, r: 0.5, locked: false, visible: true, returnAt: 0 },
      ].slice(0, Math.max(this.goal, 4));
      this.sweep = 0;
    },
    onRep() {},
    metrics() {
      return { hits: this.ships, accuracy: this.ships / Math.max(1, this.goal),
               goal: this.goal, score_kind: "gaze_locks" };
    },
    draw(ctx, s, fx, t) {
      ctx.fillStyle = "#022c22"; ctx.fillRect(0, 0, GAME_W, GAME_H);
      const cx = GAME_W / 2, cy = GAME_H / 2 + 20, R = 220;
      ctx.fillStyle = "#064e3b";
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fill();
      ctx.strokeStyle = "rgba(52,211,153,.35)"; ctx.lineWidth = 1;
      for (let i = 1; i <= 4; i++) {
        ctx.beginPath(); ctx.arc(cx, cy, R * i / 4, 0, 7); ctx.stroke();
      }
      ctx.beginPath(); ctx.moveTo(cx - R, cy); ctx.lineTo(cx + R, cy); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(cx, cy - R); ctx.lineTo(cx, cy + R); ctx.stroke();

      const yaw = (s.angle || 0) * Math.PI / 180;
      this.sweep = yaw;
      ctx.fillStyle = "rgba(52,211,153,.18)";
      ctx.beginPath(); ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, R, this.sweep - 0.25, this.sweep + 0.25); ctx.fill();
      ctx.strokeStyle = "#34d399"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(this.sweep) * R, cy + Math.sin(this.sweep) * R); ctx.stroke();

      const now = performance.now();
      const m = M(s);
      if (m.holdReady) {
        const c = this.contacts.find(c => c.visible && !c.locked);
        if (c) {
          c.locked = true; c.visible = false;
          c.returnAt = now + 3000 + Math.random() * 3000;
          this.ships++; plusScore(this, 12);
          Splash.burst(cx + Math.cos(c.a) * R * c.r, cy + Math.sin(c.a) * R * c.r, "LOCK", "#fef08a", 10);
        }
      }
      for (const c of this.contacts) {
        if (!c.visible && c.returnAt && now > c.returnAt) {
          c.visible = true; c.locked = false;
          c.a = (Math.random() * 2 - 1) * Math.PI;
          c.returnAt = 0;
        }
        if (!c.visible) continue;
        const x = cx + Math.cos(c.a) * R * c.r;
        const y = cy + Math.sin(c.a) * R * c.r;
        ctx.fillStyle = "#34d399";
        ctx.beginPath(); ctx.arc(x, y, 5 + Math.sin(t / 200) * 2, 0, 7); ctx.fill();
      }

      holdBar(ctx, cx - 150, 90, 300, 18, (m.holdSec || 0), (m.holdSec || 0) >= 1);
      angleGauge(ctx, 120, 160, 46, Math.abs(s.angle || 0), s.target, "Yaw");
      planeBadge(ctx, this.plane);
      goalChip(ctx, "Contacts", this.ships, this.goal, GAME_W / 2, 56);
      label(ctx, "Turn head · HOLD 1s to lock — blips reappear", GAME_W / 2, 78, 18, "#a7f3d0");
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     14. YES / NO NOD — timed signal call
     ================================================================ */
  const yesNoNodGame = {
    id: "yes_no_nod", icon: "⇄", title: "Yes / No Nod",
    desc: "Nod down for YES, then look up for NO — sequence matters.",
    exercise: "Neck Flexion-Extension", tag: "Neck · Plus", plane: "Side View",
    noAvatar: true,
    init() {
      resetFX();
      this.seqs = 0; this.missed = 0; this.goal = Math.round(6 * GameDiff.toughness);
      this.cue = null; this.holdAcc = 0;
      this._spawnCue();
    },
    _spawnCue() {
      const type = Math.random() < 0.5 ? "yes" : "no";
      this.cue = { type, expires: performance.now() + 3500 };
      this.holdAcc = 0;
    },
    onRep() {},
    metrics() {
      const tot = this.seqs + this.missed;
      return { hits: this.seqs, misses: this.missed,
               accuracy: tot ? this.seqs / tot : this.seqs / Math.max(1, this.goal),
               goal: this.goal, score_kind: "yes_no_sequences" };
    },
    draw(ctx, s, fx, t) {
      skyGradient(ctx, "#831843", "#fce7f3");
      const now = performance.now();
      const p = s.p || 0;
      if (!this.cue) this._spawnCue();
      const cue = this.cue;
      const left = Math.max(0, cue.expires - now);
      const frac = left / 3500;

      // Timer ring
      const cx = GAME_W / 2, cy = 300;
      ctx.strokeStyle = "rgba(255,255,255,.2)"; ctx.lineWidth = 10;
      ctx.beginPath(); ctx.arc(cx, cy, 130, 0, 7); ctx.stroke();
      ctx.strokeStyle = cue.type === "yes" ? "#4ade80" : "#f87171";
      ctx.lineWidth = 10; ctx.lineCap = "round";
      ctx.beginPath(); ctx.arc(cx, cy, 130, -Math.PI / 2, -Math.PI / 2 + frac * Math.PI * 2); ctx.stroke();

      // Cue card
      ctx.fillStyle = cue.type === "yes" ? "#86efac" : "#fca5a5";
      rr(ctx, cx - 140, cy - 90, 280, 180, 18); ctx.fill();
      label(ctx, cue.type === "yes" ? "YES" : "NO", cx, cy - 20, 64, cue.type === "yes" ? "#14532d" : "#7f1d1d");
      label(ctx, cue.type === "yes" ? "NOD DOWN" : "LOOK UP", cx, cy + 40, 22,
            cue.type === "yes" ? "#166534" : "#991b1b");

      // Hold progress toward cue
      let matching = false;
      if (cue.type === "yes" && p > 0.7) matching = true;
      if (cue.type === "no" && p < -0.5) matching = true;
      if (matching) {
        this.holdAcc += 1 / 60;
        if (this.holdAcc >= 0.4) {
          this.seqs++; plusScore(this, 12);
          Splash.burst(cx, cy, "HIT", "#fde68a", 10);
          fx.confetti(cx, cy, cue.type === "yes" ? "#86efac" : "#fca5a5");
          this._spawnCue();
        }
      } else {
        this.holdAcc = Math.max(0, this.holdAcc - 0.02);
      }

      if (cue === this.cue && now > cue.expires) {
        this.missed++;
        Splash.burst(cx, cy, "MISS", "#f87171", 8);
        this._spawnCue();
      }

      holdBar(ctx, cx - 100, 460, 200, 16, this.holdAcc / 0.4, matching);
      angleGauge(ctx, 120, 140, 46, s.angle, s.target, "Neck");
      planeBadge(ctx, this.plane);
      chip(ctx, `Signals ${this.seqs}/${this.goal}  ·  miss ${this.missed}`, GAME_W / 2, 56);
      label(ctx, "Hold the pose until the cue clears", GAME_W / 2, 100, 20, "#500724");
      tickFX(ctx, t);
    }
  };

  /* ================================================================
     15. ZIP & ZIP — checkpoint zip race
     ================================================================ */
  const zipZipGame = {
    id: "zip_zip", icon: "🧥", title: "Zip & Zip",
    desc: "Grab the zipper pull with a closed fist and drag it up the track.",
    exercise: "Free Movement", tag: "Grasp · Plus", plane: "Front View",
    noAvatar: true,
    init() {
      resetFX(); resetProjector("zip");
      this.zips = 0; this.goal = Math.round(6 * GameDiff.toughness);
      this.pullY = 500; this.locked = false;
      this._makeCheckpoints();
    },
    _makeCheckpoints() {
      const base = [440, 360, 280, 200];
      this.cps = base.map((y, i) => ({
        y,
        xOff: (Math.random() - 0.5) * 50,
        hit: false,
      }));
    },
    onRep() {},
    metrics() {
      return { hits: this.zips, accuracy: this.zips / Math.max(1, this.goal),
               goal: this.goal, score_kind: "zipper_completions" };
    },
    draw(ctx, s, fx, t) {
      skyGradient(ctx, "#4c1d95", "#c4b5fd");
      // Track panel
      ctx.fillStyle = "#5b21b6";
      rr(ctx, GAME_W / 2 - 120, 140, 240, 400, 16); ctx.fill();

      // Zigzag track through checkpoints
      ctx.strokeStyle = "#a78bfa"; ctx.lineWidth = 8; ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(GAME_W / 2, 500);
      for (const cp of this.cps) ctx.lineTo(GAME_W / 2 + cp.xOff, cp.y);
      ctx.lineTo(GAME_W / 2, 170);
      ctx.stroke();

      for (const cp of this.cps) {
        const x = GAME_W / 2 + cp.xOff;
        if (cp.hit) Glow.pool(ctx, x, cp.y, 40, "#4ade80", 0.4);
        else Glow.pool(ctx, x, cp.y, 36, "#fde68a", 0.3 + 0.15 * Math.sin(t / 200));
        ctx.fillStyle = cp.hit ? "#4ade80" : "#fbbf24";
        ctx.beginPath(); ctx.arc(x, cp.y, 12, 0, 7); ctx.fill();
      }

      const m = M(s);
      const closed = m.graspR === "closed" || m.graspL === "closed";
      const proj = makeProjector(s, "zip", 360);
      const hand = proj.handR || proj.handL;
      const nearPull = hand && Math.abs(hand[0] - GAME_W / 2) < 80 * GameDiff.tolerance
        && Math.abs(hand[1] - this.pullY) < 60;
      if (hand && closed && nearPull) {
        this.pullY += (hand[1] - this.pullY) * 0.35;
        this.locked = true;
      } else if (this.locked && !closed) {
        // Grasp released — slow decay
        this.pullY = Math.min(500, this.pullY + 0.8);
        this.locked = false;
      } else if (!closed) {
        this.pullY = Math.min(500, this.pullY + 0.4);
      }

      // Checkpoint crossings
      for (const cp of this.cps) {
        if (!cp.hit && this.pullY <= cp.y + 8) {
          cp.hit = true; plusScore(this, 5);
          Splash.burst(GAME_W / 2 + cp.xOff, cp.y, "PING", "#fde68a", 6);
        }
      }

      if (this.cps.every(c => c.hit) && this.pullY < 190) {
        this.zips++; plusScore(this, 12);
        this.pullY = 500;
        this._makeCheckpoints();
        Splash.burst(GAME_W / 2, 200, "ZIPPED", "#c4b5fd", 10);
        fx.confetti(GAME_W / 2, 220, "#a78bfa");
      }

      // Pull tab
      ctx.fillStyle = "#fbbf24";
      rr(ctx, GAME_W / 2 - 18, this.pullY - 14, 36, 36, 8); ctx.fill();
      ctx.fillStyle = "#78350f";
      rr(ctx, GAME_W / 2 - 6, this.pullY + 16, 12, 28, 4); ctx.fill();

      handOnly(ctx, proj);
      graspChips(ctx, s);
      planeBadge(ctx, this.plane);
      const pinged = this.cps.filter(c => c.hit).length;
      chip(ctx, `Zips ${this.zips}/${this.goal}  ·  CP ${pinged}/4`, GAME_W / 2, 56);
      label(ctx, "CLOSE fist · drag UP through checkpoints", GAME_W / 2, 96, 20, "#ede9fe");
      telemetryPanel(ctx, [
        ["Grasp", closed ? "closed" : "open"],
        ["Pull Y", Math.round(this.pullY)],
        ["Checkpoints", pinged + "/4"],
        ["Zips", this.zips],
      ], { title: "ZIPPER" });
      tickFX(ctx, t);
    }
  };

  /* ---------------- registry ---------------- */
  const PLUS_GAMES = [
    starCatcherGame, curtainPullGame, scarecrowGame, highShelfGame, doorKnobGame,
    bucketPourGame, crossingGuardGame, tidePoolsGame, marchingBandGame, iceSkaterGame,
    duckCoverGame, launchPadGame, lookoutTowerGame, yesNoNodGame, zipZipGame,
  ];

  // ---- registration -------------------------------------------------
  // ONE registry. These games are appended to the shared GAMES array, which
  // is what the hub builds its cards from.
  //
  // `window.PLUS_GAMES` is a read-only VIEW for tooling and tests — it holds
  // the same object references, not copies. Treating it as a second registry
  // and concatenating it with GAMES yields every Plus game twice (42 entries
  // instead of 27), which would render duplicate cards.
  if (typeof GAMES !== "undefined" && Array.isArray(GAMES)) {
    for (const g of PLUS_GAMES) {
      if (!GAMES.some(x => x.id === g.id)) GAMES.push(g);
    }
  }
  if (typeof window !== "undefined") {
    Object.defineProperty(window, "PLUS_GAMES", {
      value: Object.freeze(PLUS_GAMES.slice()),
      writable: false, configurable: true,
    });
  }
})();
