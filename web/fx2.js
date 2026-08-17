/* ================================================================
   fx2.js — Shared game-feel / FX layer for the Kinect Rehab Suite.

   Loaded AFTER avatar.js and BEFORE games.js. Everything here is a
   pure canvas helper driven by the same engine packet the games get.

   Provides:
     Shake          screen-shake impulse manager (Shake.kick / Shake.apply)
     Combo          combo streak meter with decay + tier colours
     Splash         radial hit-splash / shockwave rings
     Glow           bloom, neon stroke, soft radial light helpers
     Parallax       multi-depth scrolling backdrop (stars / clouds / dust)
     HandTrail      per-hand motion trail + reach-envelope workspace map
     Telemetry      clinical mocap readout panel (joints, source, hand state)
     mocapBadge     sensor-source pill (KINECT / SIMULATOR / NO SIGNAL)
     Scanline       subtle CRT/holo overlay for sci-fi scenes
     tickFX         call once per frame from a game's draw()
   ================================================================ */

/* ---------------------------------------------------------------- */
/* 0.  small utils                                                   */
/* ---------------------------------------------------------------- */
const FX_TAU = Math.PI * 2;
const fxClamp = (v, a, b) => Math.max(a, Math.min(b, v));
const fxLerp = (a, b, t) => a + (b - a) * t;

/** Parse "#rrggbb" -> [r,g,b]; passes through rgb() strings unchanged. */
function fxRGB(hex) {
  if (typeof hex !== "string") return [255, 255, 255];
  if (hex[0] !== "#") return [255, 255, 255];
  let h = hex.slice(1);
  if (h.length === 3) h = h.split("").map(c => c + c).join("");
  const n = parseInt(h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function fxAlpha(color, a) {
  const [r, g, b] = fxRGB(color);
  return `rgba(${r},${g},${b},${a})`;
}


/* ---------------------------------------------------------------- */
/* 0a. Mirror — ONE definition of which way is left                   */
/* ---------------------------------------------------------------- */
/**
 * The sensor faces the patient, so "the patient's right" and "the right of
 * the screen" are not automatically the same thing — and this codebase used
 * to answer that question in two contradictory places:
 *
 *   trackedFigure()  had  mirror: -1   -> patient's +x drawn to screen LEFT
 *   makeProjector()  had  no mirror    -> patient's +x drawn to screen RIGHT
 *
 * So mannequin games and hand games moved in OPPOSITE directions, and the
 * runner's lane came from a third place again (the engine's lean sign).
 * That is why left/right felt wrong and felt wrong inconsistently.
 *
 * Everything now goes through this one setting.
 *
 *   on = true  -> MIRROR view: the patient moves left, the avatar moves left,
 *                 exactly like looking in a mirror. This is what feels natural
 *                 when someone is facing a screen, and is the default.
 *   on = false -> CAMERA view: what a photographer would see.
 *
 * It is a setting rather than a constant because the sign of the Kinect's X
 * axis differs between sensor generations and driver stacks; if a rig reports
 * the opposite convention this is a one-click fix instead of a code change.
 */
const Mirror = {
  on: true,

  load() {
    try {
      const v = localStorage.getItem("rehab.mirror");
      if (v !== null) this.on = v === "1";
    } catch (e) { /* storage unavailable — keep the default */ }
  },
  save() {
    try { localStorage.setItem("rehab.mirror", this.on ? "1" : "0"); }
    catch (e) { /* ignore */ }
  },
  set(v) { this.on = !!v; this.save(); },
  toggle() { this.set(!this.on); },

  /** Sign to apply to any patient-space X offset before drawing it. */
  get sign() { return this.on ? 1 : -1; },

  /** Map a patient-space X delta (metres) to a screen-space direction. */
  x(dx) { return this.sign * dx; },

  /** Map a discrete left/right choice (-1 / 0 / +1) to a screen direction. */
  lane(n) { return this.sign * n; },
};


/* ---------------------------------------------------------------- */
/* 0b. Avatar sizing — ONE medium size for the mannequin everywhere   */
/* ---------------------------------------------------------------- */
/* Previously every game picked its own scale (0.65 .. 0.92 for posed
   figures, 170 .. 240 for tracked ones), so the patient looked tiny in
   Owl Watch and oversized in Apple Pick. These are the single source of
   truth — a comfortable medium read at 1280x720. */
const AVATAR = {
  tracked: 215,      // trackedFigure()/projSkeleton() scale (px per metre)
  figure: 0.82,      // sideFigure()/standingFigure() scale multiplier
  small: 0.72,       // when the scene genuinely needs a smaller avatar
  trackedSmall: 185,
};


/* ---------------------------------------------------------------- */
/* 0c. GameDifficulty — difficulty that changes the GAME, not a label */
/* ---------------------------------------------------------------- */
/**
 * The engine already scales the prescribed ROM target by difficulty
 * (scale_target in game_server.py). That is the *clinical* half. This is the
 * *gameplay* half: it makes Slow/Medium/Hard genuinely different to play by
 * scaling speeds, spawn rates, hit tolerances and enemy toughness.
 *
 * Read once per frame by app.js via GameDiff.sync().
 */
const GameDiff = {
  name: "Medium",
  level: 1,

  // Tunables, refreshed by sync(). Games read these directly.
  speed: 1,          // object / projectile velocity multiplier
  spawnRate: 1,      // how quickly new targets appear (higher = faster)
  targetScale: 1,    // target size multiplier (smaller = harder to hit)
  tolerance: 1,      // hit-radius multiplier (smaller = must be more precise)
  toughness: 1,      // enemy HP / required dwell multiplier
  targetCount: 5,    // simultaneous targets on screen
  holdTime: 1,       // required hold-at-target multiplier

  /* ---- who these numbers are for -------------------------------------
     The patients are elderly, or recovering from paralysis. For them the
     limiting factor is not strength, it is TIME: movement initiation is
     delayed, reaching is slow, and reaction time is long. A target that
     leaves before the patient can get to it does not train anything - it
     teaches failure and the patient disengages.

     So the whole scale is deliberately slow. Even "Hard" here (0.70) is
     slower than the old "Medium" (1.00) was, because the old scale was
     tuned by someone able-bodied testing at a desk. A therapist who wants
     a specific game faster can raise it in that game's own ⚙ settings;
     the default must never outrun the patient.

     Note the asymmetry between the axes. Going up a band makes things
     modestly quicker and busier, but targets stay LARGE and hit tolerance
     stays GENEROUS at every band (targetScale and tolerance never drop
     below 1.0). Precision is the ability most damaged by hemiparesis, so
     progression is paced by speed, never by demanding finer control.

     This is the GAMEPLAY half of difficulty only. The CLINICAL half - the
     prescribed ROM target the patient must reach - lives server-side in
     game_server.scale_target and is clamped to AAOS norms. Do not slow
     that down to match; the two are independent on purpose. -------------- */
  PRESETS: {
    Slow:   { speed: 0.28, spawnRate: 0.32, targetScale: 1.60, tolerance: 2.00, toughness: 0.30, targetCount: 2, holdTime: 0.45 },
    Medium: { speed: 0.45, spawnRate: 0.50, targetScale: 1.38, tolerance: 1.60, toughness: 0.50, targetCount: 3, holdTime: 0.65 },
    Hard:   { speed: 0.70, spawnRate: 0.78, targetScale: 1.15, tolerance: 1.28, toughness: 0.80, targetCount: 4, holdTime: 0.90 },
  },

  /* Levelling stops here. Before this cap, level was 1 + floor(score/80)
     with no ceiling, and every level multiplied speed by another 6%. A good
     session reached LEVEL 84, where the ramp alone was ~6x - the game ran
     roughly six times faster than designed and became literally unplayable.
     Nobody would ever have chosen those settings; they were reached by
     accident, which is exactly why the cap has to exist in code. */
  MAX_LEVEL: 10,

  /* Total speed-up from level 1 to MAX_LEVEL. 1.15 means the fastest the
     game EVER gets is 15% above the chosen band - so level 10 on Medium
     still feels like Medium, which is the point. */
  MAX_RAMP: 1.15,

  /** Called each frame from app.js with the selected difficulty + player level. */
  sync(name, level) {
    this.name = this.PRESETS[name] ? name : "Medium";
    this.level = Math.min(this.MAX_LEVEL, Math.max(1, level || 1));
    const p = this.PRESETS[this.name];
    // Spread the whole allowed ramp evenly across the levels, then clamp.
    // Deriving the per-level step from MAX_RAMP (rather than hard-coding
    // 0.06) means the ceiling cannot be escaped by changing MAX_LEVEL.
    const step = (this.MAX_RAMP - 1) / Math.max(1, this.MAX_LEVEL - 1);
    const ramp = Math.min(this.MAX_RAMP, 1 + (this.level - 1) * step);

    // Only pace scales with level.
    this.speed = p.speed * ramp;
    this.spawnRate = p.spawnRate * ramp;
    // Size, precision and endurance demands are fixed by the band alone.
    // Shrinking targets and tightening the hit radius as the score climbed
    // was the other half of why long sessions became impossible.
    this.targetScale = p.targetScale;
    this.tolerance = p.tolerance;
    this.toughness = p.toughness;
    this.targetCount = p.targetCount;
    this.holdTime = p.holdTime;
    // keep the legacy Diff object in avatar.js in step
    if (typeof Diff !== "undefined") { Diff.level = this.level; Diff.mul = this.speed; }
  },

  /** Badge so the patient/therapist can see the active band on the stage. */
  badge(ctx, x = GAME_W - 24, y = 40) {
    const col = { Slow: "#4ade80", Medium: "#38bdf8", Hard: "#f43f5e" }[this.name] || "#38bdf8";
    const text = `${this.name.toUpperCase()} · LVL ${this.level}`;
    ctx.save();
    ctx.font = "900 12px Segoe UI";
    const w = ctx.measureText(text).width + 30;
    ctx.fillStyle = "rgba(2,6,23,.74)";
    rr(ctx, x - w, y - 15, w, 30, 15); ctx.fill();
    ctx.strokeStyle = fxAlpha(col, 0.5); ctx.lineWidth = 1.5; ctx.stroke();
    ctx.fillStyle = col; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(text, x - w / 2, y + 1);
    ctx.restore();
  },
};


/* ---------------------------------------------------------------- */
/* 1.  Shake — impulse-based screen shake                            */
/* ---------------------------------------------------------------- */
const Shake = {
  mag: 0, decay: 0.88, seed: Math.random() * 1000,

  /** Add a shake impulse. strength ~ 4 (light) .. 22 (heavy). */
  kick(strength = 8) { this.mag = Math.min(30, this.mag + strength); },

  /** Wrap drawing in Shake.apply(ctx, () => { ... }) or call begin/end. */
  begin(ctx, t) {
    ctx.save();
    if (this.mag > 0.4) {
      const a = this.mag;
      const dx = Math.sin(t / 17 + this.seed) * a;
      const dy = Math.cos(t / 13 + this.seed * 1.7) * a * 0.7;
      ctx.translate(dx, dy);
    }
  },
  end(ctx) { ctx.restore(); },
  apply(ctx, t, fn) { this.begin(ctx, t); fn(); this.end(ctx); },

  step() { this.mag *= this.decay; if (this.mag < 0.2) this.mag = 0; },
  reset() { this.mag = 0; },
};


/* ---------------------------------------------------------------- */
/* 2.  Combo — streak meter                                          */
/* ---------------------------------------------------------------- */
const Combo = {
  count: 0, best: 0, heat: 0, lastT: 0, window: 4200,   // ms before streak lapses

  hit(now) {
    if (this.lastT && now - this.lastT > this.window) this.count = 0;
    this.count++; this.lastT = now;
    this.best = Math.max(this.best, this.count);
    this.heat = 1;
  },
  break_() { this.count = 0; this.heat = 0; },
  reset() { this.count = 0; this.best = 0; this.heat = 0; this.lastT = 0; },

  step(now) {
    if (this.lastT && now - this.lastT > this.window) this.count = 0;
    this.heat *= 0.94;
  },

  /** Multiplier applied to score — grows every 3 in a streak, caps at x5. */
  mult() { return Math.min(5, 1 + Math.floor(this.count / 3)); },

  tier() {
    if (this.count >= 12) return { c: "#f43f5e", n: "UNSTOPPABLE" };
    if (this.count >= 8) return { c: "#f97316", n: "ON FIRE" };
    if (this.count >= 5) return { c: "#facc15", n: "GREAT" };
    if (this.count >= 3) return { c: "#4ade80", n: "NICE" };
    return { c: "#38bdf8", n: "" };
  },

  /** Draw the streak meter. Anchored top-right of the stage by default. */
  draw(ctx, x = GAME_W - 150, y = 118) {
    if (this.count < 2) return;
    const tier = this.tier();
    const pulse = 1 + this.heat * 0.22;

    ctx.save();
    ctx.translate(x, y);
    ctx.scale(pulse, pulse);

    // halo
    const g = ctx.createRadialGradient(0, 0, 4, 0, 0, 62);
    g.addColorStop(0, fxAlpha(tier.c, 0.34));
    g.addColorStop(1, fxAlpha(tier.c, 0));
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(0, 0, 62, 0, FX_TAU); ctx.fill();

    // ring showing time left in the streak window
    const left = this.lastT ? fxClamp(1 - (performance.now() - this.lastT) / this.window, 0, 1) : 0;
    ctx.strokeStyle = "rgba(255,255,255,.16)"; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.arc(0, 0, 34, 0, FX_TAU); ctx.stroke();
    ctx.strokeStyle = tier.c; ctx.lineWidth = 6; ctx.lineCap = "round";
    ctx.beginPath(); ctx.arc(0, 0, 34, -Math.PI / 2, -Math.PI / 2 + left * FX_TAU); ctx.stroke();

    ctx.fillStyle = "#ffffff";
    ctx.font = "900 30px Segoe UI"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(`x${this.mult()}`, 0, -2);
    ctx.fillStyle = tier.c;
    ctx.font = "800 12px Segoe UI";
    ctx.fillText(`${this.count} STREAK`, 0, 18);
    if (tier.n) {
      ctx.font = "900 13px Segoe UI";
      ctx.fillText(tier.n, 0, 52);
    }
    ctx.restore();
  },
};


/* ---------------------------------------------------------------- */
/* 3.  Splash — shockwave rings + floating score popups              */
/* ---------------------------------------------------------------- */
const Splash = {
  rings: [], pops: [],

  ring(x, y, color = "#38bdf8", r = 130) {
    this.rings.push({ x, y, color, r, t: 0 });
  },
  pop(x, y, text, color = "#facc15") {
    this.pops.push({ x, y, text, color, t: 0 });
  },
  /** Convenience: full hit celebration — ring + popup + shake. */
  burst(x, y, text, color = "#facc15", shake = 7) {
    this.ring(x, y, color);
    if (text) this.pop(x, y, text, color);
    Shake.kick(shake);
  },
  reset() { this.rings.length = 0; this.pops.length = 0; },

  draw(ctx) {
    this.rings = this.rings.filter(r => r.t < 1);
    for (const r of this.rings) {
      r.t += 0.045;
      const e = 1 - Math.pow(1 - r.t, 3);           // ease-out
      ctx.strokeStyle = fxAlpha(r.color, (1 - r.t) * 0.85);
      ctx.lineWidth = 9 * (1 - r.t) + 1;
      ctx.beginPath(); ctx.arc(r.x, r.y, r.r * e, 0, FX_TAU); ctx.stroke();
      // inner counter-ring
      ctx.strokeStyle = fxAlpha("#ffffff", (1 - r.t) * 0.45);
      ctx.lineWidth = 3 * (1 - r.t);
      ctx.beginPath(); ctx.arc(r.x, r.y, r.r * e * 0.62, 0, FX_TAU); ctx.stroke();
    }

    this.pops = this.pops.filter(p => p.t < 1);
    for (const p of this.pops) {
      p.t += 0.022;
      const a = 1 - Math.pow(p.t, 2);
      ctx.save();
      ctx.globalAlpha = Math.max(0, a);
      ctx.font = `900 ${34 - p.t * 8}px Segoe UI`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.lineWidth = 5; ctx.strokeStyle = "rgba(2,6,23,.75)";
      ctx.strokeText(p.text, p.x, p.y - p.t * 90);
      ctx.fillStyle = p.color;
      ctx.fillText(p.text, p.x, p.y - p.t * 90);
      ctx.restore();
    }
  },
};


/* ---------------------------------------------------------------- */
/* 4.  Glow — bloom / neon helpers                                   */
/* ---------------------------------------------------------------- */
const Glow = {
  /** Soft radial light pool. */
  pool(ctx, x, y, r, color, strength = 0.45) {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, fxAlpha(color, strength));
    g.addColorStop(0.55, fxAlpha(color, strength * 0.28));
    g.addColorStop(1, fxAlpha(color, 0));
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(x, y, r, 0, FX_TAU); ctx.fill();
  },

  /** Run any draw callback with a neon bloom around it. */
  neon(ctx, color, blur, fn) {
    ctx.save();
    ctx.shadowColor = color; ctx.shadowBlur = blur;
    fn();
    ctx.shadowBlur = blur * 0.5; fn();     // double-pass for a denser core
    ctx.restore();
  },

  /** Glowing circle (target markers, orbs, cursors). */
  orb(ctx, x, y, r, color, t = 0) {
    const pulse = 1 + Math.sin(t / 220) * 0.06;
    this.pool(ctx, x, y, r * 2.6 * pulse, color, 0.38);
    const g = ctx.createRadialGradient(x - r * 0.35, y - r * 0.35, r * 0.15, x, y, r);
    g.addColorStop(0, "#ffffff");
    g.addColorStop(0.35, color);
    g.addColorStop(1, fxAlpha(color, 0.75));
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(x, y, r * pulse, 0, FX_TAU); ctx.fill();
    ctx.strokeStyle = fxAlpha("#ffffff", 0.55); ctx.lineWidth = 2;
    ctx.stroke();
  },

  /** Vignette to focus attention on the centre of the stage. */
  vignette(ctx, strength = 0.42) {
    const g = ctx.createRadialGradient(GAME_W / 2, GAME_H / 2, GAME_H * 0.32,
                                       GAME_W / 2, GAME_H / 2, GAME_W * 0.72);
    g.addColorStop(0, "rgba(0,0,0,0)");
    g.addColorStop(1, `rgba(2,6,23,${strength})`);
    ctx.fillStyle = g; ctx.fillRect(0, 0, GAME_W, GAME_H);
  },
};


/* ---------------------------------------------------------------- */
/* 5.  Parallax — layered scrolling backdrop                         */
/* ---------------------------------------------------------------- */
function makeParallax(layers) {
  // layers: [{ n, speed, size, color, y0, y1, shape }]
  const built = layers.map(L => {
    const items = [];
    for (let i = 0; i < L.n; i++) {
      items.push({
        x: Math.random() * (GAME_W + 200) - 100,
        y: fxLerp(L.y0, L.y1, Math.random()),
        s: L.size * (0.6 + Math.random() * 0.8),
        tw: Math.random() * 1000,
      });
    }
    return Object.assign({}, L, { items });
  });

  return {
    layers: built,
    draw(ctx, t) {
      for (const L of this.layers) {
        for (const it of L.items) {
          it.x -= L.speed;
          if (it.x < -120) { it.x = GAME_W + 120; it.y = fxLerp(L.y0, L.y1, Math.random()); }
          const tw = L.twinkle ? 0.45 + 0.55 * Math.abs(Math.sin((t + it.tw) / 420)) : 1;
          ctx.save();
          ctx.globalAlpha = (L.alpha ?? 1) * tw;
          if (L.shape === "emoji") {
            emoji(ctx, L.char, it.x, it.y, it.s);
          } else if (L.shape === "blob") {
            ctx.fillStyle = L.color;
            ctx.beginPath(); ctx.ellipse(it.x, it.y, it.s * 1.7, it.s, 0, 0, FX_TAU); ctx.fill();
          } else {
            ctx.fillStyle = L.color;
            ctx.beginPath(); ctx.arc(it.x, it.y, it.s * 0.5, 0, FX_TAU); ctx.fill();
          }
          ctx.restore();
        }
      }
    },
  };
}

/** Ready-made backdrops. */
const Backdrops = {
  night: () => makeParallax([
    { n: 46, speed: 0.06, size: 4, color: "#e2e8f0", y0: 20, y1: 380, alpha: 0.85, twinkle: true },
    { n: 18, speed: 0.18, size: 7, color: "#a5b4fc", y0: 40, y1: 300, alpha: 0.7, twinkle: true },
    { n: 6, speed: 0.5, size: 34, color: "#1e293b", y0: 90, y1: 260, alpha: 0.5, shape: "blob" },
  ]),
  sky: () => makeParallax([
    { n: 5, speed: 0.25, size: 46, color: "#ffffff", y0: 70, y1: 240, alpha: 0.35, shape: "blob" },
    { n: 4, speed: 0.6, size: 62, color: "#ffffff", y0: 100, y1: 300, alpha: 0.55, shape: "blob" },
  ]),
  space: () => makeParallax([
    { n: 70, speed: 0.9, size: 3, color: "#ffffff", y0: 0, y1: GAME_H, alpha: 0.8, twinkle: true },
    { n: 26, speed: 2.1, size: 5, color: "#93c5fd", y0: 0, y1: GAME_H, alpha: 0.9 },
    { n: 9, speed: 3.6, size: 8, color: "#c4b5fd", y0: 0, y1: GAME_H, alpha: 0.75 },
  ]),
  arena: () => makeParallax([
    { n: 22, speed: 0.4, size: 5, color: "#38bdf8", y0: 60, y1: 320, alpha: 0.45, twinkle: true },
    { n: 10, speed: 1.1, size: 9, color: "#0ea5e9", y0: 80, y1: 260, alpha: 0.3 },
  ]),
};


/* ---------------------------------------------------------------- */
/* 6.  HandTrail — motion trails + reach-envelope workspace map       */
/* ---------------------------------------------------------------- */
const HandTrail = {
  left: [], right: [],
  envL: null, envR: null,       // {minX,maxX,minY,maxY}
  pathL: 0, pathR: 0,           // cumulative travelled distance (px)
  MAX: 46,

  reset() {
    this.left.length = 0; this.right.length = 0;
    this.envL = this.envR = null; this.pathL = this.pathR = 0;
  },

  /** Feed screen-space hand positions each frame. Pass null when untracked. */
  push(L, R) {
    this._push("left", "envL", "pathL", L);
    this._push("right", "envR", "pathR", R);
  },
  _push(key, envKey, pathKey, p) {
    if (!p) return;
    const arr = this[key];
    const last = arr[arr.length - 1];
    if (last) this[pathKey] += Math.hypot(p[0] - last[0], p[1] - last[1]);
    arr.push([p[0], p[1]]);
    if (arr.length > this.MAX) arr.shift();
    const e = this[envKey];
    if (!e) this[envKey] = { minX: p[0], maxX: p[0], minY: p[1], maxY: p[1] };
    else {
      e.minX = Math.min(e.minX, p[0]); e.maxX = Math.max(e.maxX, p[0]);
      e.minY = Math.min(e.minY, p[1]); e.maxY = Math.max(e.maxY, p[1]);
    }
  },

  /** Comet-tail trail behind each hand. */
  draw(ctx, colL = "#38bdf8", colR = "#f43f5e") {
    for (const [arr, col] of [[this.left, colL], [this.right, colR]]) {
      for (let i = 1; i < arr.length; i++) {
        const a = i / arr.length;
        ctx.strokeStyle = fxAlpha(col, a * 0.55);
        ctx.lineWidth = 2 + a * 12;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(arr[i - 1][0], arr[i - 1][1]);
        ctx.lineTo(arr[i][0], arr[i][1]);
        ctx.stroke();
      }
    }
  },

  /** Faint boxes showing the reach envelope explored this session. */
  drawEnvelope(ctx, colL = "#38bdf8", colR = "#f43f5e") {
    for (const [e, col, tag] of [[this.envL, colL, "L"], [this.envR, colR, "R"]]) {
      if (!e || (e.maxX - e.minX) < 24) continue;
      ctx.save();
      ctx.setLineDash([7, 9]);
      ctx.strokeStyle = fxAlpha(col, 0.34); ctx.lineWidth = 2;
      ctx.strokeRect(e.minX, e.minY, e.maxX - e.minX, e.maxY - e.minY);
      ctx.setLineDash([]);
      ctx.fillStyle = fxAlpha(col, 0.06);
      ctx.fillRect(e.minX, e.minY, e.maxX - e.minX, e.maxY - e.minY);
      ctx.fillStyle = fxAlpha(col, 0.75);
      ctx.font = "800 12px Segoe UI"; ctx.textAlign = "left"; ctx.textBaseline = "bottom";
      ctx.fillText(`${tag} REACH`, e.minX + 4, e.minY - 4);
      ctx.restore();
    }
  },

  /** 0..1 left/right symmetry of explored workspace area. */
  symmetry() {
    const area = (e) => (e ? Math.max(1, (e.maxX - e.minX) * (e.maxY - e.minY)) : 0);
    const a = area(this.envL), b = area(this.envR);
    if (!a || !b) return null;
    return Math.min(a, b) / Math.max(a, b);
  },
};


/* ---------------------------------------------------------------- */
/* 7.  Telemetry — clinical mocap readout panel                      */
/* ---------------------------------------------------------------- */
/**
 * Bottom-left glass panel showing what the sensor is actually seeing.
 * rows: [[label, value, colorOrNull], ...]
 */
function telemetryPanel(ctx, rows, opts = {}) {
  const o = Object.assign({ x: 20, y: GAME_H - 232, w: 258, title: "MOTION CAPTURE" }, opts);
  const rowH = 24;
  const h = 42 + rows.length * rowH;

  ctx.save();
  ctx.fillStyle = "rgba(2,6,23,.74)";
  rr(ctx, o.x, o.y, o.w, h, 14); ctx.fill();
  ctx.strokeStyle = "rgba(56,189,248,.32)"; ctx.lineWidth = 1.5; ctx.stroke();

  ctx.fillStyle = "#38bdf8";
  ctx.font = "900 11px Segoe UI"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillText(o.title, o.x + 14, o.y + 18);
  ctx.strokeStyle = "rgba(148,163,184,.22)"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(o.x + 12, o.y + 30); ctx.lineTo(o.x + o.w - 12, o.y + 30); ctx.stroke();

  rows.forEach((r, i) => {
    const y = o.y + 46 + i * rowH;
    ctx.fillStyle = "#94a3b8"; ctx.font = "700 12px Segoe UI"; ctx.textAlign = "left";
    ctx.fillText(r[0], o.x + 14, y);
    ctx.fillStyle = r[2] || "#e2e8f0"; ctx.font = "800 13px Segoe UI"; ctx.textAlign = "right";
    ctx.fillText(String(r[1]), o.x + o.w - 14, y);
  });
  ctx.restore();
}

/**
 * Sensor-source pill. Reads the engine packet's `mode` + joint count.
 * Green = live Kinect, amber = simulator, red = nothing tracked.
 */
function mocapBadge(ctx, s, x = GAME_W - 24, y = GAME_H - 30) {
  const n = s.joints ? Object.keys(s.joints).length : 0;
  const mode = (s.mode || "").toLowerCase();
  let text, col;
  if (!n) { text = "NO SIGNAL"; col = "#f43f5e"; }
  else if (mode.includes("sim")) { text = `SIMULATOR · ${n} JOINTS`; col = "#facc15"; }
  else { text = `KINECT LIVE · ${n} JOINTS`; col = "#22c55e"; }

  ctx.save();
  ctx.font = "800 12px Segoe UI";
  const w = ctx.measureText(text).width + 40;
  ctx.fillStyle = "rgba(2,6,23,.74)";
  rr(ctx, x - w, y - 15, w, 30, 15); ctx.fill();
  ctx.strokeStyle = fxAlpha(col, 0.45); ctx.lineWidth = 1.5; ctx.stroke();

  const blink = 0.55 + 0.45 * Math.abs(Math.sin(performance.now() / 420));
  ctx.fillStyle = fxAlpha(col, n ? blink : 0.9);
  ctx.beginPath(); ctx.arc(x - w + 17, y, 5, 0, FX_TAU); ctx.fill();

  ctx.fillStyle = col; ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillText(text, x - w + 29, y + 1);
  ctx.restore();
}

/** Hand open/closed indicator chips (grasp games). */
function graspChips(ctx, s, x = GAME_W / 2, y = GAME_H - 92) {
  const hs = s.handState || {};
  const items = [["LEFT", hs.left, hs.distLeft], ["RIGHT", hs.right, hs.distRight]];
  ctx.save();
  items.forEach((it, i) => {
    const cx = x + (i === 0 ? -110 : 110);
    const closed = it[1] === "closed";
    const known = it[1] && it[1] !== "unknown";
    const col = !known ? "#64748b" : closed ? "#ef4444" : "#22c55e";
    ctx.fillStyle = "rgba(2,6,23,.72)";
    rr(ctx, cx - 92, y - 20, 184, 40, 12); ctx.fill();
    ctx.strokeStyle = fxAlpha(col, 0.5); ctx.lineWidth = 1.5; ctx.stroke();
    ctx.fillStyle = col; ctx.font = "900 14px Segoe UI";
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(`${it[0]}  ${!known ? "—" : closed ? "✊ CLOSED" : "✋ OPEN"}`, cx, y - 4);
    if (it[2] != null) {
      ctx.fillStyle = "#94a3b8"; ctx.font = "700 10px Segoe UI";
      ctx.fillText(`grasp gap ${Number(it[2]).toFixed(3)} m`, cx, y + 12);
    }
  });
  ctx.restore();
}


/* ---------------------------------------------------------------- */
/* 8.  Scanline — holographic overlay for sci-fi scenes              */
/* ---------------------------------------------------------------- */
function scanlines(ctx, alpha = 0.05, gap = 4) {
  ctx.save();
  ctx.fillStyle = `rgba(148,163,184,${alpha})`;
  for (let y = 0; y < GAME_H; y += gap) ctx.fillRect(0, y, GAME_W, 1);
  ctx.restore();
}

/** Corner HUD brackets — frames the play area like a targeting system. */
function hudFrame(ctx, color = "#38bdf8", inset = 16, len = 44) {
  ctx.save();
  ctx.strokeStyle = fxAlpha(color, 0.42); ctx.lineWidth = 3; ctx.lineCap = "round";
  const P = [[inset, inset, 1, 1], [GAME_W - inset, inset, -1, 1],
             [inset, GAME_H - inset, 1, -1], [GAME_W - inset, GAME_H - inset, -1, -1]];
  for (const [x, y, sx, sy] of P) {
    ctx.beginPath();
    ctx.moveTo(x + sx * len, y); ctx.lineTo(x, y); ctx.lineTo(x, y + sy * len);
    ctx.stroke();
  }
  ctx.restore();
}


/* ---------------------------------------------------------------- */
/* 9.  Shared joint->screen projector for free-movement games         */
/* ---------------------------------------------------------------- */
/**
 * Builds a stable projector from Kinect metres to stage pixels, anchored on
 * the spine (so the player doesn't slide off-screen when they step sideways)
 * and smoothed with an EMA to remove sensor jitter.
 */
const _projAnchor = {};
function makeProjector(s, key = "default", scale = 360) {
  const J = s.joints || {};
  const base = J.SpineBase || J.SpineMid || [0, 0, 2];
  if (!_projAnchor[key]) _projAnchor[key] = [base[0], base[1]];
  const a = _projAnchor[key];
  a[0] += 0.28 * (base[0] - a[0]);
  a[1] += 0.28 * (base[1] - a[1]);

  // Mirror.x() is the single place that decides which way is left.
  const px = (pt) => (pt ? GAME_W / 2 + Mirror.x(pt[0] - a[0]) * scale : null);
  const py = (pt) => (pt ? GAME_H / 2 - (pt[1] - a[1]) * scale : null);
  const pt2 = (p) => (p ? [px(p), py(p)] : null);

  return {
    px, py, pt: pt2,
    handL: pt2(J.HandLeft || J.WristLeft),
    handR: pt2(J.HandRight || J.WristRight),
    tipL: J.HandTipLeft || null, tipR: J.HandTipRight || null,
    tracked: Object.keys(J).length > 0,
    J,
  };
}
function resetProjector(key) { delete _projAnchor[key]; }

/**
 * projSkeleton — draws the wooden mannequin using the SAME projector the game
 * uses for its targets, so the avatar's hands land exactly where the game's
 * hit-testing happens. (trackedFigure() has its own independent projection and
 * is meant for scenes where the avatar sits beside the action, not inside it.)
 */
function projSkeleton(ctx, proj, opts = {}) {
  const o = Object.assign({ width: 20, ghost: 0.92, showJoints: true }, opts);
  const J = proj.J;
  if (!J || !J.SpineBase) return;
  const P = (n) => proj.pt(J[n]);

  ctx.save();
  ctx.globalAlpha = o.ghost;

  const sb = P("SpineBase"), ss = P("SpineShoulder");
  if (sb && ss) seg(ctx, sb[0], sb[1], ss[0], ss[1], o.width * 1.7);

  for (const [a, b] of FIG_BONES) {
    const pa = P(a), pb = P(b);
    if (pa && pb) seg(ctx, pa[0], pa[1], pb[0], pb[1], o.width);
  }
  if (o.showJoints) {
    for (const n of ["ShoulderLeft", "ElbowLeft", "WristLeft", "ShoulderRight", "ElbowRight",
                     "WristRight", "HipLeft", "KneeLeft", "AnkleLeft", "HipRight", "KneeRight",
                     "AnkleRight", "SpineShoulder", "SpineBase"]) {
      const p = P(n); if (p) ballJoint(ctx, p[0], p[1], o.width * 0.5);
    }
  }
  const hd = P("Head");
  if (hd) headShape(ctx, hd[0], hd[1], o.width * 1.5, o.headTurn || 0, o.headTilt || 0, o.headPitch || 0);
  ctx.restore();
}

/**
 * handOnly — renders JUST the forearm and hand for the free-movement games.
 *
 * Balloon Popping, Goalkeeper and Monster Blaster are hand-reach tasks: the
 * torso and legs add nothing clinically and clutter the play space, so the
 * body is deliberately not drawn. The forearm stub gives the hand a sense of
 * direction and reach without putting a whole mannequin in the way.
 */
function handOnly(ctx, proj, opts = {}) {
  const o = Object.assign({ colL: "#38bdf8", colR: "#f43f5e", width: 17, forearm: true }, opts);
  const J = proj.J;
  const out = { L: null, R: null };

  for (const [side, wristName, handName, col] of [
        ["L", "ElbowLeft", "WristLeft", o.colL],
        ["R", "ElbowRight", "WristRight", o.colR]]) {
    const hand = side === "L" ? proj.handL : proj.handR;
    if (!hand) continue;
    out[side] = hand;

    if (o.forearm) {
      const elbow = proj.pt(J[wristName]);          // elbow joint
      const wrist = proj.pt(J[handName]);           // wrist joint
      const from = wrist || elbow;
      if (from) {
        // taper the forearm toward the hand so it reads as a limb, not a stick
        const g = ctx.createLinearGradient(from[0], from[1], hand[0], hand[1]);
        g.addColorStop(0, fxAlpha(col, 0.10));
        g.addColorStop(1, fxAlpha(col, 0.55));
        ctx.strokeStyle = g;
        ctx.lineWidth = o.width; ctx.lineCap = "round";
        ctx.beginPath(); ctx.moveTo(from[0], from[1]); ctx.lineTo(hand[0], hand[1]); ctx.stroke();
        ballJoint(ctx, from[0], from[1], o.width * 0.42);
      }
    }
  }
  return out;
}

/** Ground shadow beneath the projected avatar's feet. */
function projShadow(ctx, proj) {
  const J = proj.J;
  const f = J.FootLeft || J.AnkleLeft, g = J.FootRight || J.AnkleRight;
  if (!f && !g) return;
  const a = proj.pt(f), b = proj.pt(g);
  const cx = a && b ? (a[0] + b[0]) / 2 : (a || b)[0];
  const cy = a && b ? Math.max(a[1], b[1]) : (a || b)[1];
  shadowAt(ctx, cx, cy + 8, 90);
}


/* ---------------------------------------------------------------- */
/* 10. tickFX — one call per frame, after the scene, before HUD      */
/* ---------------------------------------------------------------- */
function tickFX(ctx, t) {
  Splash.draw(ctx);
  Combo.step(performance.now());
  Combo.draw(ctx);
  Shake.step();
}

/** Full reset — call from every game's init(). */
/* Progress toward a goal, which never shows an impossible fraction.
 *
 * Games were rendering `${count} / ${goal}` raw, so a patient who kept going
 * past the target saw "13 / 5 Apples". That reads as broken, and it quietly
 * removes the one thing the counter is for — knowing how far through you are.
 *
 * Completing the goal is meant to be repeatable (the reward loop is what keeps
 * a patient exercising), so this shows position within the CURRENT round and
 * counts finished rounds beside it:
 *
 *     3 of 5   ->  "Apples 3 / 5"
 *     5 of 5   ->  "Apples 5 / 5  ✓"
 *     13 of 5  ->  "Apples 3 / 5  ·  2x done"
 *
 * An exact multiple shows a FULL bar rather than 0, because finishing a round
 * should read as finished, not as being back at nothing.
 */
function goalChip(ctx, label, count, goal, x, y) {
  goal = Math.max(1, Math.round(goal || 1));
  count = Math.max(0, Math.round(count || 0));
  const rounds = Math.floor(count / goal);
  const rem = count % goal;
  const shown = (rem === 0 && count > 0) ? goal : rem;
  let txt = `${label} ${shown} / ${goal}`;
  if (rounds >= 1) txt += (rem === 0 && rounds === 1) ? "  ✓" : `  ·  ${rounds}x done`;
  chip(ctx, txt, x, y);
}

function resetFX() {
  Shake.reset(); Combo.reset(); Splash.reset(); HandTrail.reset();
  // Clear the avatar's smoothing and floor reference too. Without this the
  // filters carry the previous patient's pose into the next game and the
  // figure visibly slides into place over the first second.
  if (typeof Human !== "undefined") Human.reset();
}
