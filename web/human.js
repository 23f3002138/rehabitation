/* human.js — a lightweight 3D human avatar for the rehab games.
 *
 * Replaces the wooden-mannequin `trackedFigure()`. Same call signature, same
 * return value, so every game picks it up without being edited.
 *
 * ---------------------------------------------------------------------------
 * Why this is Canvas 2D and not Three.js
 * ---------------------------------------------------------------------------
 * The suite runs on low-spec clinic PCs, offline, with no build step and no CDN
 * (docs/GAMES.md §1). Pulling a WebGL engine would break all four of those, and
 * this repo already has the corpse of that attempt in legacy/games3d.js.
 *
 * So the 3D is real but hand-rolled: joints live in a 3D rig, are rotated by a
 * camera and projected with perspective, body parts are depth-sorted painter's
 * algorithm, and each limb is shaded along its cross-axis so it reads as a
 * cylinder rather than a stick. That gets a convincing solid figure for a few
 * hundred lines and no dependency.
 *
 * ---------------------------------------------------------------------------
 * The three problems this fixes
 * ---------------------------------------------------------------------------
 * 1. FLOATING. The old renderer derived the floor from `SpineBase[1] - 0.95`
 *    when feet were not tracked, so the figure hung in the air whenever the
 *    patient's hip height disagreed with that guess. Here the floor is a real
 *    plane and the SOLE of the lowest foot is pinned to it (see grounding).
 *
 * 2. RUBBER LIMBS. It drew raw sensor positions, so every jitter stretched and
 *    shrank the bones. Here bone LENGTHS come from anthropometry and are
 *    constant; only the DIRECTION comes from the sensor. A limb can never
 *    change length, however noisy the tracking.
 *
 * 3. JITTER. No smoothing at all previously. Now every joint runs through a
 *    One Euro filter, which smooths hard when the patient is still and barely
 *    at all when they move fast — so tremor disappears without adding the lag
 *    that a plain moving average would.
 */

/* ===========================================================================
   1. One Euro filter  (Casiez, Roussel & Vogel, CHI 2012)
   ---------------------------------------------------------------------------
   A fixed low-pass filter forces a choice between jitter and lag. This one
   adapts its cutoff to speed: heavy smoothing at rest kills sensor tremor,
   light smoothing during a fast reach keeps the avatar with the patient.
   That trade-off is exactly the one that matters here, because our patients
   move slowly — which is precisely when a fixed filter looks worst.
   =========================================================================== */
class OneEuro {
  constructor(minCutoff = 0.9, beta = 0.012, dCutoff = 1.0) {
    this.minCutoff = minCutoff;   // Hz. Lower = steadier at rest.
    this.beta = beta;             // speed coefficient. Higher = less lag.
    this.dCutoff = dCutoff;
    this.x = null; this.dx = 0;
  }
  static _alpha(cutoff, dt) {
    const tau = 1 / (2 * Math.PI * cutoff);
    return 1 / (1 + tau / dt);
  }
  filter(x, dt) {
    if (!Number.isFinite(x)) return this.x ?? 0;
    if (this.x === null) { this.x = x; return x; }
    dt = Math.min(0.25, Math.max(1 / 240, dt || 1 / 30));
    const dxRaw = (x - this.x) / dt;
    const ad = OneEuro._alpha(this.dCutoff, dt);
    this.dx = ad * dxRaw + (1 - ad) * this.dx;
    const cutoff = this.minCutoff + this.beta * Math.abs(this.dx);
    const a = OneEuro._alpha(cutoff, dt);
    this.x = a * x + (1 - a) * this.x;
    return this.x;
  }
}

class Vec3Filter {
  constructor(...args) {
    this.f = [new OneEuro(...args), new OneEuro(...args), new OneEuro(...args)];
  }
  filter(v, dt) { return [this.f[0].filter(v[0], dt), this.f[1].filter(v[1], dt), this.f[2].filter(v[2], dt)]; }
}

/* ===========================================================================
   2. Body proportions — Drillis & Contini (1966), fractions of stature
   ---------------------------------------------------------------------------
   The standard biomechanics segment table. Using it rather than eyeballed
   numbers is what makes the figure read as a person instead of a doll, and it
   means the avatar's proportions match the population the angles are compared
   against.
   =========================================================================== */
const BODY = {
  ankleH: 0.039,      // ankle joint height above the sole
  kneeH:  0.285,
  hipH:   0.530,      // greater trochanter
  shoulderH: 0.818,   // acromion
  headTop: 1.000,
  chinH:  0.870,
  shoulderW: 0.259,   // biacromial, full width
  hipW:   0.191,      // bitrochanteric, full width
  upperArm: 0.186,
  foreArm:  0.146,
  hand:     0.108,
  footL:    0.152,
  headR:    0.065,    // head height 0.130 -> radius
};
BODY.thigh = BODY.hipH - BODY.kneeH;      // 0.245
BODY.shank = BODY.kneeH - BODY.ankleH;    // 0.246
BODY.spine = BODY.shoulderH - BODY.hipH;  // 0.288

/* Bones as (parent, child, length). Directions come from the sensor, lengths
   from the table above — so limbs stay rigid no matter how noisy tracking is. */
const RIG = [
  ["SpineBase", "SpineShoulder", BODY.spine],
  ["SpineShoulder", "Head", BODY.headTop - BODY.shoulderH - BODY.headR],
  ["ShoulderLeft", "ElbowLeft", BODY.upperArm],
  ["ElbowLeft", "WristLeft", BODY.foreArm],
  ["WristLeft", "HandLeft", BODY.hand * 0.6],
  ["ShoulderRight", "ElbowRight", BODY.upperArm],
  ["ElbowRight", "WristRight", BODY.foreArm],
  ["WristRight", "HandRight", BODY.hand * 0.6],
  ["HipLeft", "KneeLeft", BODY.thigh],
  ["KneeLeft", "AnkleLeft", BODY.shank],
  ["HipRight", "KneeRight", BODY.thigh],
  ["KneeRight", "AnkleRight", BODY.shank],
];

/* ===========================================================================
   3. Appearance
   =========================================================================== */
const SKIN = { base: "#e8b58c", dark: "#b97f56", light: "#f7d7bb" };
const SHIRT = { base: "#3b82f6", dark: "#1d4ed8", light: "#93c5fd" };
const PANTS = { base: "#475569", dark: "#27313f", light: "#7c8ba1" };
const SHOE  = { base: "#1f2937", dark: "#0b1220", light: "#4b5563" };
const HAIR  = "#3b2417";

/* Colour the far side of the body is tinted toward. Atmospheric perspective:
   things further away lose contrast and go cooler. This is what lets a viewer
   tell the near arm from the far one. */
const FOG = "#5b6b84";
const FOG_MAX = 0.55;      // strongest tint applied to the furthest part

function _hex(h) {
  return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
}
function mixHex(a, b, t) {
  const A = _hex(a), B = _hex(b);
  return "#" + A.map((v, i) => Math.round(v + (B[i] - v) * t)
    .toString(16).padStart(2, "0")).join("");
}
/** Material tinted for depth. k = 0 nearest, 1 furthest. */
function tint(col, k) {
  if (!k) return col;
  const t = k * FOG_MAX;
  return { base: mixHex(col.base, FOG, t), dark: mixHex(col.dark, FOG, t), light: mixHex(col.light, FOG, t) };
}

const Human = (() => {
  const state = {};   // per-figure smoothing + grounding state, keyed by name

  function st(key) {
    if (!state[key]) {
      state[key] = {
        filters: {},
        groundRef: null,     // sole height, in metres
        rootRef: null,       // calibrated neutral standing position [x, z]
        lastT: 0,
        lastPose: null,
      };
    }
    return state[key];
  }

  /** Drop smoothing/grounding state — call when a game restarts. */
  function reset(key) {
    if (key) delete state[key]; else for (const k in state) delete state[k];
  }

  // ---- vector helpers ---------------------------------------------------
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const len = (a) => Math.hypot(a[0], a[1], a[2]);
  function norm(a, fallback) {
    const l = len(a);
    return l < 1e-6 ? (fallback || [0, -1, 0]) : [a[0] / l, a[1] / l, a[2] / l];
  }

  /* -----------------------------------------------------------------------
     4. Retarget: sensor joints -> rigid rig
     -----------------------------------------------------------------------
     For each bone take the DIRECTION the sensor reports and walk the fixed
     anthropometric LENGTH along it. Limb lengths therefore never change, which
     removes the stretching that made the old figure look like rubber, and
     removes an entire class of visual noise before it reaches the screen.
     --------------------------------------------------------------------- */
  function retarget(J, S, scaleH) {
    const out = {};
    const root = S.SpineBase || J.SpineBase;
    if (!root) return null;
    out.SpineBase = [0, 0, 0];

    // Hips and shoulders get their width from the table, oriented by the
    // sensor's own hip/shoulder axis so the torso turns with the patient.
    const hipAxis = norm(sub(S.HipRight || [1, 0, 0], S.HipLeft || [-1, 0, 0]), [1, 0, 0]);
    out.HipLeft  = mul(hipAxis, -BODY.hipW / 2);
    out.HipRight = mul(hipAxis,  BODY.hipW / 2);

    const spineDir = norm(sub(S.SpineShoulder || [0, 1, 0], root), [0, 1, 0]);
    out.SpineShoulder = mul(spineDir, BODY.spine);

    const shAxis = norm(sub(S.ShoulderRight || [1, 0, 0], S.ShoulderLeft || [-1, 0, 0]), hipAxis);
    out.ShoulderLeft  = add(out.SpineShoulder, mul(shAxis, -BODY.shoulderW / 2));
    out.ShoulderRight = add(out.SpineShoulder, mul(shAxis,  BODY.shoulderW / 2));

    const headDir = norm(sub(S.Head || add(out.SpineShoulder, [0, 1, 0]), S.SpineShoulder || root), spineDir);
    out.Neck = add(out.SpineShoulder, mul(headDir, 0.04));
    out.Head = add(out.SpineShoulder, mul(headDir, BODY.headTop - BODY.shoulderH - BODY.headR));

    // Chains. Each child hangs off its already-placed parent.
    const chain = (parent, child, length, fallbackDir) => {
      const a = S[parent], b = S[child];
      const dir = (a && b) ? norm(sub(b, a), fallbackDir) : fallbackDir;
      out[child] = add(out[parent], mul(dir, length));
    };
    const DOWN = [0, -1, 0];
    for (const side of ["Left", "Right"]) {
      const outward = [side === "Left" ? -0.35 : 0.35, -0.94, 0];
      chain("Shoulder" + side, "Elbow" + side, BODY.upperArm, outward);
      chain("Elbow" + side, "Wrist" + side, BODY.foreArm, outward);
      chain("Wrist" + side, "Hand" + side, BODY.hand * 0.6, outward);
      chain("Hip" + side, "Knee" + side, BODY.thigh, DOWN);
      chain("Knee" + side, "Ankle" + side, BODY.shank, DOWN);
      /* Foot points along the body's facing direction, not wherever the
         sensor's noisy toe joint happens to be. It also drops by the ankle
         height so the TOE rests on the floor plane — the ankle is a joint
         inside the leg, not the part that touches the ground, and treating it
         as ground contact is what left the whole figure hovering.

         forward = up x right. With right = +x and up = +y that gives -z,
         which matches the sensor convention (the patient faces the sensor, so
         their toes sit at a LOWER z than their heels). The first version used
         right x up instead, giving +z — so the feet pointed out of the back of
         the ankles. Invisible head-on, obvious the moment a side view had the
         body facing the right way. */
      const face = norm([hipAxis[2], 0, -hipAxis[0]], [0, 0, -1]);
      out["Foot" + side] = add(add(out["Ankle" + side], mul(face, BODY.footL * 0.62)),
                               [0, -BODY.ankleH, 0]);
    }
    return out;
  }

  /* -----------------------------------------------------------------------
     5. Grounding
     -----------------------------------------------------------------------
     The rig is built with SpineBase at the origin, so the sole of the lowest
     foot sits at some negative height. Rendering with that height as the floor
     offset pins the feet to the ground plane exactly.

     Jitter is NOT handled here. The joints have already been through the One
     Euro filter by this point, so the sole height arriving here is smooth, and
     this can simply track it. An earlier version tried to do the smoothing a
     second time with a slow asymmetric filter that resisted upward movement —
     which fought every genuine change of stance, so the feet visibly lagged
     behind the patient and sank into or hovered above the floor for a second
     after any squat. Filtering the same signal twice is how you get a system
     that is both laggy and still not steady.

     Because the sole is pinned, real vertical movement survives for free: a
     squat genuinely shortens the hip-to-sole distance, so the body comes down
     while the feet stay planted. That is what a squat looks like.
     --------------------------------------------------------------------- */
  const GROUND_DEADBAND = 0.004;  // m — sub-pixel shimmer only
  const GROUND_TRACK = 0.6;       // fraction of the remaining error per frame

  function groundOffset(s, rig) {
    let sole = null;
    for (const a of ["AnkleLeft", "AnkleRight"]) {
      if (rig[a]) sole = sole === null ? rig[a][1] : Math.min(sole, rig[a][1]);
    }
    // Both feet lost: hold the last known floor rather than guessing from the
    // hip, which is what used to drop the whole figure through the ground.
    if (sole === null) return s.groundRef ?? -BODY.hipH;
    sole -= BODY.ankleH;                                   // ankle joint -> sole

    if (s.groundRef === null) { s.groundRef = sole; return sole; }
    const d = sole - s.groundRef;
    if (Math.abs(d) > GROUND_DEADBAND) s.groundRef += d * GROUND_TRACK;
    return s.groundRef;
  }

  /* -----------------------------------------------------------------------
     6. Camera
     --------------------------------------------------------------------- */
  /* Sensor convention, from src/kinect_reader.py::_base_skeleton:
       +x = the PATIENT'S RIGHT,  +y = up,  patient's FORWARD = -z
     (the patient faces the sensor, so their toes sit at a lower z than their
     heels). Everything below is derived from that; nothing assumes a screen
     direction.

     `mirror` is applied to the patient's LATERAL AXIS, before the camera
     rotation — not to the final screen x. That distinction is the whole
     reason side views were broken. Mirroring screen x flips whatever the
     camera happens to be showing along it: harmless in a front view, where
     screen x is the lateral axis, but in a side view screen x is the FORWARD
     axis, so the "mirror" setting silently reversed which way the avatar
     faced. Mirroring the lateral axis instead means the setting does exactly
     one job — swap the patient's left and right — at every camera angle. */
  function project(p, o) {
    const yaw = o.yaw, c = Math.cos(yaw), sn = Math.sin(yaw);
    const r = o.root || [0, 0, 0];
    // Root added in PATIENT space, before the camera rotation, so walking
    // sideways reads correctly whatever angle the camera is at.
    const px = (p[0] + r[0]) * o.mirror, pz = p[2] + r[2];
    const x = px * c + pz * sn;
    const z = -px * sn + pz * c;
    // Weak perspective: enough depth cue to read as 3D, no vanishing-point
    // distortion that would misrepresent a clinical joint angle.
    const d = 1 / (1 + z * 0.16);
    return [o.cx + x * o.scale * d, o.groundY - (p[1] - o.floor) * o.scale * d, z];
  }

  /* -----------------------------------------------------------------------
     7. Shaded parts
     --------------------------------------------------------------------- */
  function capsule(ctx, A, B, wA, wB, col) {
    const dx = B[0] - A[0], dy = B[1] - A[1];
    const L = Math.hypot(dx, dy) || 1;
    const nx = -dy / L, ny = dx / L;          // screen-space cross axis
    // Gradient across the limb, not along it: that is what makes a flat quad
    // read as a cylinder. Light comes from the upper left.
    //
    // It is anchored on the limb's MIDPOINT and sized to the widest end. When
    // it was anchored at A instead, every point past A's radius fell outside
    // the gradient and clamped to the end colour, so each round cap painted
    // itself near-white and the figure grew a white blob at every joint.
    const mx = (A[0] + B[0]) / 2, my = (A[1] + B[1]) / 2;
    const w = Math.max(wA, wB);
    const g = ctx.createLinearGradient(mx - nx * w, my - ny * w, mx + nx * w, my + ny * w);
    g.addColorStop(0, col.light);
    g.addColorStop(0.42, col.base);
    g.addColorStop(1, col.dark);
    ctx.fillStyle = g;
    /* Cap sweep direction matters. Canvas sweeps toward INCREASING angle when
       the last argument is false, and rotating the cross-axis n by +90 deg
       points back along the limb — so `false` made both caps bulge INWARD,
       leaving the joint itself unpainted. Those gaps showed the background
       through and looked like a white blob at every joint. Sweeping the other
       way (true) puts each cap on the outside where it belongs. */
    const th = Math.atan2(ny, nx);
    ctx.beginPath();
    ctx.moveTo(A[0] + nx * wA, A[1] + ny * wA);
    ctx.lineTo(B[0] + nx * wB, B[1] + ny * wB);
    ctx.arc(B[0], B[1], wB, th, th - Math.PI, true);
    ctx.lineTo(A[0] - nx * wA, A[1] - ny * wA);
    ctx.arc(A[0], A[1], wA, th + Math.PI, th, true);
    ctx.closePath();
    ctx.fill();
    // A hairline of the shadow tone keeps the silhouette readable when a limb
    // crosses the torso in the same colour.
    ctx.strokeStyle = col.dark; ctx.lineWidth = 1; ctx.globalAlpha = 0.35;
    ctx.stroke(); ctx.globalAlpha = 1;
  }

  /* Chest and pelvis depth (front-to-back), as a fraction of stature. The rig
     places shoulders and hips on a single flat plane, so viewed from the side
     that plane collapses edge-on and the body vanished to a stick. A real
     torso is a box, not a sheet: these give it the missing dimension. */
  const CHEST_D = 0.126, HIP_D = 0.115;   // ~0.22 m and ~0.20 m at H = 1.75 m

  /* Built around the SPINE AXIS rather than from the four corner joints, with
     the half-width at each end taken as max(projected span, body depth). In a
     front view the projected shoulder span wins and the shape is anatomically
     correct; turned side-on the span goes to zero, the depth term takes over,
     and the torso stays solid. One expression covers every camera angle.

     Note the vertex order runs around the outline. Ordering it
     shoulderL -> shoulderR -> hipL -> hipR crosses the polygon and canvas
     fills it as a bowtie — which is what the first version drew. */
  function torso(ctx, sl, sr, hl, hr, sc, col) {
    const smx = (sl[0] + sr[0]) / 2, smy = (sl[1] + sr[1]) / 2;
    const hmx = (hl[0] + hr[0]) / 2, hmy = (hl[1] + hr[1]) / 2;
    const ax = smx - hmx, ay = smy - hmy;
    const L = Math.hypot(ax, ay) || 1;
    const px = -ay / L, py = ax / L;                 // perpendicular to the spine
    const wS = Math.max(Math.hypot(sr[0] - sl[0], sr[1] - sl[1]) / 2, CHEST_D * sc / 2);
    const wH = Math.max(Math.hypot(hr[0] - hl[0], hr[1] - hl[1]) / 2, HIP_D * sc / 2);
    const wW = Math.min(wS, wH) * 0.88;              // waist
    const mx = (smx + hmx) / 2, my = (smy + hmy) / 2;

    const P = (cx, cy, w, s) => [cx + px * w * s, cy + py * w * s];
    const [sA, sB] = [P(smx, smy, wS, 1), P(smx, smy, wS, -1)];
    const [wA, wB] = [P(mx, my, wW, 1), P(mx, my, wW, -1)];
    const [hA, hB] = [P(hmx, hmy, wH, 1), P(hmx, hmy, wH, -1)];

    const g = ctx.createLinearGradient(sB[0], sB[1], sA[0], sA[1]);
    g.addColorStop(0, col.light); g.addColorStop(0.45, col.base); g.addColorStop(1, col.dark);
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.moveTo(sA[0], sA[1]);
    ctx.quadraticCurveTo(wA[0], wA[1], hA[0], hA[1]);
    ctx.lineTo(hB[0], hB[1]);
    ctx.quadraticCurveTo(wB[0], wB[1], sB[0], sB[1]);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = col.dark; ctx.lineWidth = 1; ctx.globalAlpha = 0.35;
    ctx.stroke(); ctx.globalAlpha = 1;

    // Rounded shoulder line, so the neck does not meet a hard corner.
    ctx.fillStyle = col.base;
    ctx.beginPath(); ctx.ellipse(smx, smy, wS, wS * 0.30, Math.atan2(sA[1] - sB[1], sA[0] - sB[0]), 0, 7);
    ctx.fill();
  }

  function head(ctx, p, r, yaw, pitch, tilt) {
    ctx.save();
    ctx.translate(p[0], p[1]);
    ctx.rotate(tilt || 0);
    const g = ctx.createRadialGradient(-r * 0.3, -r * 0.35, r * 0.15, 0, 0, r * 1.15);
    g.addColorStop(0, SKIN.light); g.addColorStop(0.6, SKIN.base); g.addColorStop(1, SKIN.dark);
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.ellipse(0, 0, r * 0.88, r, 0, 0, 7); ctx.fill();
    // Hair cap
    ctx.fillStyle = HAIR;
    ctx.beginPath();
    ctx.ellipse(0, -r * 0.28, r * 0.9, r * 0.72, 0, Math.PI, 2 * Math.PI);
    ctx.fill();
    // Face features slide with yaw and pitch — cheaper and more legible than
    // rotating a sprite, which would tip the face sideways instead of turning it.
    const t = Math.max(-1, Math.min(1, yaw || 0));
    const py = (pitch || 0) * r * 0.5;
    const eyeY = -r * 0.05 + py;
    ctx.fillStyle = "#2b2018";
    for (const s of [-1, 1]) {
      const ex = (s * 0.3 - t * 0.34) * r;
      if (Math.abs(ex) > r * 0.82) continue;      // occluded by the head turn
      ctx.beginPath(); ctx.ellipse(ex, eyeY, r * 0.09, r * 0.11, 0, 0, 7); ctx.fill();
    }
    ctx.strokeStyle = "#8a5b3d"; ctx.lineWidth = Math.max(1, r * 0.08); ctx.lineCap = "round";
    ctx.beginPath();
    ctx.arc(-t * 0.3 * r, r * 0.3 + py, r * 0.26, 0.25 * Math.PI, 0.75 * Math.PI);
    ctx.stroke();
    ctx.restore();
  }

  function contactShadow(ctx, p, w, strength) {
    ctx.save();
    const g = ctx.createRadialGradient(p[0], p[1], 0, p[0], p[1], w);
    g.addColorStop(0, `rgba(15,23,42,${0.34 * strength})`);
    g.addColorStop(1, "rgba(15,23,42,0)");
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.ellipse(p[0], p[1], w, w * 0.30, 0, 0, 7); ctx.fill();
    ctx.restore();
  }

  /* -----------------------------------------------------------------------
     8. draw()
     --------------------------------------------------------------------- */
  function draw(ctx, J, opts) {
    if (!J || !J.SpineBase) return null;
    const defaultMirror = (typeof Mirror !== "undefined") ? Mirror.sign : 1;
    const o = Object.assign({
      key: "main", cx: (typeof GAME_W !== "undefined" ? GAME_W : 1280) / 2,
      groundY: (typeof GAME_H !== "undefined" ? GAME_H : 720) - 110,
      scale: 250, plane: "front", mirror: defaultMirror, facing: 1,
      headTurn: null, headPitch: null, headTilt: null, showGround: true,
    }, opts || {});

    /* Which way the avatar faces in a profile view. +1 = toward screen right,
       which is where every game in this suite puts its action (the basket in
       Apple Pick, the stairs in Step Climber, the wheel in Pedal Power all sit
       to the right of the figure). The previous yaw of +90 deg pointed the
       patient's forward axis at screen LEFT, so the avatar stood with its back
       to the thing it was supposed to be reaching for.

       Derivation, not a guess: forward is -z, and screen x = x*cos(yaw) +
       z*sin(yaw). Substituting forward gives screen x = -sin(yaw), so facing
       screen-right needs sin(yaw) = -1, i.e. yaw = -90 deg.

       A game that lays its scene out the other way passes facing: -1. */
    const q = o.facing < 0 ? -1 : 1;
    o.yaw = o.plane === "side" ? -q * Math.PI / 2
          : (o.plane === "iso" ? -q * 0.55 : 0);

    const s = st(o.key);
    const now = (typeof performance !== "undefined" ? performance.now() : Date.now()) / 1000;
    const dt = s.lastT ? Math.min(0.25, now - s.lastT) : 1 / 30;
    s.lastT = now;

    // ---- smooth every incoming joint -----------------------------------
    const S = {};
    for (const name in J) {
      const v = J[name];
      if (!Array.isArray(v) || v.length < 3) continue;
      if (!s.filters[name]) s.filters[name] = new Vec3Filter();
      S[name] = s.filters[name].filter(v, dt);
    }

    const rig = retarget(J, S, 1);
    if (!rig) return null;
    o.floor = groundOffset(s, rig);

    /* ---- root ------------------------------------------------------------
       The rig is built with SpineBase at the origin, so on its own the avatar
       never moves sideways however far the patient walks. The ROOT carries
       whole-body position, and it is taken from the PELVIS — never the head or
       a hand, whose tracking noise would otherwise shove the entire character
       about (the spec's "if the player moves their hand slightly, the whole
       character must not move").

       The neutral position is captured on the first frame after a reset, which
       is what makes the game work with the patient standing anywhere in the
       sensor's view rather than on an exact spot. Human.reset() runs from
       resetFX() at the start of every game, so each game recalibrates.

       Clamped so a patient who wanders cannot slide out of the panel the
       avatar is drawn in. */
    const ROOT_RANGE = 0.6;   // metres of travel before the avatar stops following
    const clamp = (v, m) => Math.max(-m, Math.min(m, v));
    if (s.rootRef === null && S.SpineBase) s.rootRef = [S.SpineBase[0], S.SpineBase[2]];
    o.root = (s.rootRef && S.SpineBase)
      ? [clamp(S.SpineBase[0] - s.rootRef[0], ROOT_RANGE), 0,
         clamp(S.SpineBase[2] - s.rootRef[1], ROOT_RANGE)]
      : [0, 0, 0];

    const sc = o.scale;

    /* ---- profile spread -------------------------------------------------
       Turned side-on, the body's left-right axis IS the depth axis, so both
       arms land on one screen x and both legs on another. Anatomically that
       is correct — a true lateral projection really does superimpose them —
       but on screen the patient appears to have one arm and one leg, and a
       therapist cannot see which limb is being exercised.

       So near-lateral views separate the two sides by a few centimetres of
       screen space. It is a readability affordance, not a measurement: the
       clinical angles come from the engine, never from this drawing, and
       trackedFigure is the avatar drawn BESIDE the action, never the
       projection games hit-test against (that is makeProjector/handOnly).
       It scales with how side-on the camera is, so a front view is untouched. */
    const spread = Math.abs(Math.sin(o.yaw)) * 0.055 * sc;
    const sideOf = (n) => n.endsWith("Left") ? -1 : (n.endsWith("Right") ? 1 : 0);

    const P = {};
    for (const k in rig) {
      P[k] = project(rig[k], o);
      if (spread) P[k][0] += sideOf(k) * spread * o.mirror;
    }
    /* Limb HALF-widths as a fraction of stature, from adult segment-diameter
       data: thigh ~0.15 m, calf ~0.11 m, upper arm ~0.10 m, forearm ~0.085 m
       at H = 1.75 m. The first pass had every limb about 1.3x too thick, which
       made a thigh almost exactly as wide as the torso is deep — so seen in
       profile the legs looked heavier than the body. */
    const W = {
      shoulder: 0.035 * sc, upperArm: 0.029 * sc, elbow: 0.026 * sc,
      foreArm: 0.025 * sc, wrist: 0.020 * sc, hand: 0.026 * sc,
      thigh: 0.043 * sc, knee: 0.036 * sc, shank: 0.032 * sc,
      ankle: 0.023 * sc, foot: 0.030 * sc, neck: 0.034 * sc,
    };

    // ---- ground plane + contact shadows --------------------------------
    if (o.showGround) {
      const fl = P.AnkleLeft, fr = P.AnkleRight;
      const mid = [(fl && fr) ? (fl[0] + fr[0]) / 2 : o.cx, o.groundY];
      contactShadow(ctx, mid, 0.40 * sc, 0.7);
      // A shadow under each foot is what actually sells contact with the floor.
      for (const f of [fl, fr]) if (f) contactShadow(ctx, [f[0], o.groundY], 0.13 * sc, 1);
    }

    /* ---- depth sort + depth shading -------------------------------------
       Painter's algorithm on camera-space z, and each part is also TINTED by
       its depth.

       The tint is not decoration, it is what makes a profile view legible.
       Turned side-on, the body's left-right axis becomes the depth axis, so
       the left and right arm project to exactly the same screen position and
       likewise the two legs. Sorting alone cannot help — the near limb simply
       covers the far one and the patient appears to have one arm and one leg,
       which is precisely what the Apple Pick, Step Climber and Pedal Power
       screenshots showed. Fading the far limb makes both read. */
    const parts = [];
    const push = (z, fn) => parts.push({ z, fn });
    const zOf = (...ps) => ps.reduce((a, p) => a + (p ? p[2] : 0), 0) / ps.length;

    for (const side of ["Left", "Right"]) {
      const sh = P["Shoulder" + side], el = P["Elbow" + side],
            wr = P["Wrist" + side], hd = P["Hand" + side],
            hp = P["Hip" + side], kn = P["Knee" + side],
            an = P["Ankle" + side], ft = P["Foot" + side];
      // Short sleeve over the top of the upper arm, skin below it. The colour
      // change lands at the elbow, which also makes the elbow angle easier for
      // a therapist to read at a glance.
      if (sh && el) {
        const sleeve = [sh[0] + (el[0] - sh[0]) * 0.55, sh[1] + (el[1] - sh[1]) * 0.55, sh[2]];
        push(zOf(sh, el), (k) => {
          capsule(ctx, sh, el, W.shoulder, W.elbow, tint(SKIN, k));
          capsule(ctx, sh, sleeve, W.shoulder * 1.05, W.upperArm * 0.95, tint(SHIRT, k));
        });
      }
      if (el && wr) push(zOf(el, wr), (k) => capsule(ctx, el, wr, W.elbow * 0.92, W.wrist, tint(SKIN, k)));
      if (wr && hd) push(zOf(wr, hd), (k) => capsule(ctx, wr, hd, W.wrist, W.hand * 0.78, tint(SKIN, k)));
      if (hp && kn) push(zOf(hp, kn), (k) => capsule(ctx, hp, kn, W.thigh, W.knee, tint(PANTS, k)));
      if (kn && an) push(zOf(kn, an), (k) => capsule(ctx, kn, an, W.knee * 0.9, W.ankle, tint(PANTS, k)));
      if (an && ft) push(zOf(an, ft), (k) => capsule(ctx, an, ft, W.ankle, W.foot, tint(SHOE, k)));
    }

    const sl = P.ShoulderLeft, sr = P.ShoulderRight, hl = P.HipLeft, hr = P.HipRight;
    // Neck first, then the torso over it, so the shirt collar hides the join.
    if (P.SpineShoulder && P.Neck)
      push(zOf(P.Neck) + 0.02, (k) => capsule(ctx, P.SpineShoulder, P.Neck, W.neck, W.neck * 0.82, tint(SKIN, k)));
    if (sl && sr && hl && hr)
      push(zOf(sl, sr, hl, hr), () => torso(ctx, sl, sr, hl, hr, sc, SHIRT));

    parts.sort((a, b) => b.z - a.z);   // far first
    // Normalise depth across the figure so the tint is relative to THIS pose:
    // an arm reached forward should read as near whatever the camera angle.
    const zs = parts.map(p => p.z);
    const zMin = Math.min(...zs), zMax = Math.max(...zs);
    const span = Math.max(0.12, zMax - zMin);      // floor stops a flat pose flickering
    for (const p of parts) p.fn((p.z - zMin) / span);

    if (P.Head) {
      const turn = o.headTurn != null ? o.headTurn : (o.plane === "side" ? 0.85 : 0);
      head(ctx, P.Head, 0.10 * sc, turn, o.headPitch || 0, o.headTilt || 0);
    }

    // Same shape the old trackedFigure returned, so callers are unaffected.
    return {
      handL: P.HandLeft, handR: P.HandRight,
      footL: P.FootLeft, footR: P.FootRight, head: P.Head,
    };
  }

  return { draw, reset, BODY, OneEuro, _state: state };
})();
