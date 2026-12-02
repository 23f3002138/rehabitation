/* ================================================================
   app.js — web shell for the Kinect Rehabilitation Suite.
   Connects to the Python engine (SSE /stream + REST /api/*), renders
   the skeleton, the sequential coordinate console, and hosts the games.
   ================================================================ */

const $ = (id) => document.getElementById(id);
const api = {
  get: (p) => fetch(p).then(r => r.json()),
  post: (p, body) => fetch(p, { method: "POST", body: JSON.stringify(body || {}) }).then(r => r.json()),
};

let S = {};                 // latest engine packet
let exercises = [];
let sessionActive = false;
let currentGame = null;

/* ---------------- navigation ---------------- */
document.querySelectorAll(".nav-btn").forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll(".nav-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    ["live", "games", "reports"].forEach(p =>
      $("page-" + p).classList.toggle("hidden", p !== btn.dataset.page));
    if (btn.dataset.page === "reports") loadSessions();
  };
});

/* ---------------- SSE stream ---------------- */
const BONES = [
  ["SpineBase", "SpineMid"], ["SpineMid", "SpineShoulder"], ["SpineShoulder", "Neck"], ["Neck", "Head"],
  ["SpineShoulder", "ShoulderLeft"], ["ShoulderLeft", "ElbowLeft"], ["ElbowLeft", "WristLeft"], ["WristLeft", "HandLeft"],
  ["HandLeft", "HandTipLeft"], ["WristLeft", "ThumbLeft"],
  ["SpineShoulder", "ShoulderRight"], ["ShoulderRight", "ElbowRight"], ["ElbowRight", "WristRight"], ["WristRight", "HandRight"],
  ["HandRight", "HandTipRight"], ["WristRight", "ThumbRight"],
  ["SpineBase", "HipLeft"], ["HipLeft", "KneeLeft"], ["KneeLeft", "AnkleLeft"], ["AnkleLeft", "FootLeft"],
  ["SpineBase", "HipRight"], ["HipRight", "KneeRight"], ["KneeRight", "AnkleRight"], ["AnkleRight", "FootRight"],
];

function connectStream() {
  const es = new EventSource("/stream");
  es.onmessage = (e) => { S = JSON.parse(e.data); onPacket(); };
  es.onerror = () => {
    setStatus("disconnected", "err");
    setTimeout(() => { es.close(); connectStream(); }, 1500);
  };
}

function setStatus(text, kind) {
  const el = $("sensor-status");
  el.textContent = text;
  el.className = "pill pill-" + (kind || "muted");
}

function onPacket() {
  const st = (S.status || "").toLowerCase();
  if (st.includes("tracking")) setStatus("tracking body", "ok");
  else if (st.includes("no sensor") || st.includes("not loaded") ||
           st.includes("no kinect") || st.includes("error"))
    setStatus("no sensor", "err");
  else if (st.includes("waiting") || st.includes("initial"))
    setStatus("waiting for sensor", "warn");
  else if (st.includes("no body")) setStatus("no body in frame", "warn");
  else if (st.includes("simulator")) setStatus("simulator", "ok");
  else if (st.includes("connected")) setStatus("connected", "ok");
  else setStatus(S.status || "…", "muted");

  drawSkeletonInto("skeleton-canvas", 60);
  logCoordinates();
  updateLiveMetrics();
  handleEvents();
}

/* ---------------- live metrics (Live Tracking page) ---------------- */
function updateLiveMetrics() {
  if (!S.running) return;
  $("m-reps").textContent = S.reps ?? 0;
  $("m-angle").textContent = S.angle == null ? "--°" : S.angle.toFixed(1) + "°";
  $("m-rom").textContent = (S.rom ?? 0).toFixed(0) + "°";
  $("m-vel").textContent = (S.vel ?? 0).toFixed(0);
  $("m-valid").textContent = S.valid ?? 0;
  $("m-disc").textContent = S.discarded ?? 0;
  $("live-feedback").textContent = S.feedback || "";
  const w = $("live-warning");
  if (S.warning) { w.textContent = S.warning; w.classList.remove("hidden"); }
  else w.classList.add("hidden");
}

/* ---------------- skeleton canvas (shared: main view + mini inset) ---------------- */
const canvasAnchors = {};

function drawSkeletonInto(canvasId, pad) {
  const c = $(canvasId);
  if (!c || c.clientWidth === 0) return;
  if (c.width !== c.clientWidth) { c.width = c.clientWidth; c.height = c.clientHeight; }
  const ctx = c.getContext("2d");
  ctx.clearRect(0, 0, c.width, c.height);
  const J = S.joints || {};
  const names = Object.keys(J);
  if (!names.length) {
    delete canvasAnchors[canvasId];
    if (pad > 30) {
      ctx.fillStyle = "#94a3b8";
      ctx.font = "700 18px Segoe UI"; ctx.textAlign = "center";
      ctx.fillText("No body detected — stand 2–3 m from the Kinect", c.width / 2, c.height / 2);
    }
    return;
  }
  // FIXED scale anchored on the spine — NOT a per-frame fit to joint extremes.
  const VIEW_W = 1.6, VIEW_H = 2.2;          // metres shown horizontally / vertically
  const sc = Math.min((c.width - pad * 2) / VIEW_W,
                      (c.height - pad * 2) / VIEW_H);
  // Centre on the torso with strict priority order and canvas-level anchor EMA smoothing.
  const anchor = J.SpineBase || J.SpineMid || J.SpineShoulder || J.Neck || J[names[0]];
  const raw_ax = anchor[0], raw_ay = anchor[1];
  if (!canvasAnchors[canvasId]) {
    canvasAnchors[canvasId] = [raw_ax, raw_ay];
  } else {
    canvasAnchors[canvasId][0] += 0.35 * (raw_ax - canvasAnchors[canvasId][0]);
    canvasAnchors[canvasId][1] += 0.35 * (raw_ay - canvasAnchors[canvasId][1]);
  }
  const ax = canvasAnchors[canvasId][0], ay = canvasAnchors[canvasId][1];

  const cx = c.width / 2, cyM = c.height / 2;
  const px = (n) => {
    const [x, y] = J[n];
    return [cx + (x - ax) * sc, cyM - (y - ay) * sc];
  };
  ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = pad > 30 ? 4 : 2.5; ctx.lineCap = "round";
  for (const [a, b] of BONES) {
    if (J[a] && J[b]) {
      const [x1, y1] = px(a), [x2, y2] = px(b);
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    }
  }
  for (const n of names) {
    const [x, y] = px(n);
    ctx.fillStyle = n === "Head" ? "#f472b6" : "#22c55e";
    ctx.beginPath(); ctx.arc(x, y, (n === "Head" ? 14 : 6) * (pad > 30 ? 1 : 0.55), 0, 7); ctx.fill();
  }
}

/* ---------------- sequential coordinates console ---------------- */
let coordsPaused = false;
let coordsBuffer = [];
let coordsFrame = 0;      // client-side frame counter, resets on Clear
let coordsT0 = null;      // time offset captured on first frame after Clear
const COORD_ORDER = ["SpineBase","SpineMid","SpineShoulder","Neck","Head",
  "ShoulderLeft","ElbowLeft","WristLeft","HandLeft","HandTipLeft","ThumbLeft",
  "ShoulderRight","ElbowRight","WristRight","HandRight","HandTipRight","ThumbRight",
  "HipLeft","KneeLeft","AnkleLeft","FootLeft",
  "HipRight","KneeRight","AnkleRight","FootRight"];

function logCoordinates() {
  if (coordsPaused) return;
  const J = S.joints || {};
  if (!Object.keys(J).length) return;
  const el = $("coords-log");
  // Number frames from the last Clear (or page load) — start at #1, t=0.000s —
  // and use CLIENT wall-clock elapsed time so it always increases, even on the
  // Live Tracking page where no session is running (the server's session clock
  // stays at 0 until a session starts).
  if (coordsT0 == null) coordsT0 = performance.now();
  coordsFrame += 1;
  const relT = (performance.now() - coordsT0) / 1000;
  let block = `── frame #${coordsFrame}  t=${relT.toFixed(3)}s ` + "─".repeat(20) + "\n";
  for (const n of COORD_ORDER) {
    if (J[n]) {
      const [x, y, z] = J[n];
      block += `${n.padEnd(14)} X=${fmt(x)}  Y=${fmt(y)}  Z=${fmt(z)}\n`;
      coordsBuffer.push([coordsFrame, +relT.toFixed(3), n, x, y, z]);
    }
  }
  const div = document.createElement("div");
  const head = block.split("\n")[0];
  div.innerHTML = `<span class="frame-head">${head}</span>\n` +
                  block.split("\n").slice(1).join("\n");
  el.appendChild(div);
  while (el.childNodes.length > 40) el.removeChild(el.firstChild);
  if (coordsBuffer.length > 150000) coordsBuffer.splice(0, 50000);
  el.scrollTop = el.scrollHeight;
}
const fmt = (v) => (v >= 0 ? "+" : "") + v.toFixed(4);

$("coords-pause").onclick = () => {
  coordsPaused = !coordsPaused;
  $("coords-pause").textContent = coordsPaused ? "Resume" : "Pause";
};
$("coords-clear").onclick = () => {
  $("coords-log").innerHTML = ""; coordsBuffer = [];
  coordsFrame = 0; coordsT0 = null;   // restart numbering + time from zero
};
$("coords-save").onclick = () => {
  const rows = [["frame_seq","time_s","joint","x_m","y_m","z_m"], ...coordsBuffer];
  const blob = new Blob([rows.map(r => r.join(",")).join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "joint_coordinates.csv";
  a.click();
};

/* ---------------- session controls (Live Tracking page) ---------------- */
async function loadSetup() {
  exercises = await api.get("/api/exercises");
  // The cards are built at boot before this resolves, so rebuild them now that
  // we know which exercises this server build actually supports.
  buildGameCards();
  $("exercise-select").innerHTML = exercises.map(e => `<option>${e.name}</option>`).join("");
  $("exercise-select").onchange = () => {
    const ex = exercises.find(e => e.name === $("exercise-select").value);
    if (ex) $("target-input").value = ex.target;
    $("side-select").disabled = ex && !ex.usesSide;
  };
  $("exercise-select").onchange();
  await loadPatients();
}
async function loadPatients() {
  const ps = await api.get("/api/patients");
  $("patient-select").innerHTML =
    ps.map(p => `<option value="${p.patient_id}">${p.last_name}, ${p.first_name}</option>`).join("") ||
    `<option value="">— add a patient —</option>`;
}
$("add-patient-btn").onclick = async () => {
  const name = prompt("Patient name (First Last):");
  if (!name) return;
  const [first, ...rest] = name.trim().split(/\s+/);
  await api.post("/api/patients", { firstName: first, lastName: rest.join(" ") || "-" });
  await loadPatients();
};
$("source-select").onchange = () =>
  api.post("/api/source", { mode: $("source-select").value });

/* ---------------- Dynamic Source Discovery ---------------- */
async function syncActiveSources() {
  try {
    const res = await api.get("/api/sources");
    if (!res || !res.sources) return;
    const select = $("source-select");
    const activeValues = res.sources.map(s => s.value);
    const selectedVal = select.value;

    const existingValues = Array.from(select.options).map(o => o.value);
    if (JSON.stringify(existingValues) !== JSON.stringify(activeValues)) {
      select.innerHTML = "";
      res.sources.forEach(s => {
        const opt = document.createElement("option");
        opt.value = s.value;
        opt.textContent = s.label;
        if (s.value === selectedVal) opt.selected = true;
        select.appendChild(opt);
      });
      // If previous selection disappeared because its terminal stopped, fall back gracefully
      if (!activeValues.includes(selectedVal) && res.sources.length > 0) {
        select.value = res.sources[0].value;
        api.post("/api/source", { mode: select.value });
      }
    }
  } catch (e) {
    // Ignore fetch errors during polling
  }
}

setInterval(syncActiveSources, 1500);
syncActiveSources();

$("session-btn").onclick = async () => {
  if (!sessionActive) {
    const r = await api.post("/api/session", {
      action: "start",
      exercise: $("exercise-select").value,
      side: $("side-select").value,
      target: parseFloat($("target-input").value),
      patientId: parseInt($("patient-select").value) || null,
    });
    if (r.error) {
      // Same reasoning as refuseToStart(): report in-app, never a modal alert.
      const fb = $("live-feedback");
      fb.textContent = "⚠ " + r.error +
        (/Unknown exercise/i.test(r.error)
          ? " — the server is running older Python than this page. Restart it and reload."
          : "");
      fb.style.color = "#dc2626";
      return;
    }
    $("live-feedback").style.color = "";
    sessionActive = true;
    $("session-btn").textContent = "Stop & Save";
    $("session-btn").classList.add("stop");
  } else {
    const sum = await api.post("/api/session", { action: "stop" });
    sessionActive = false;
    $("session-btn").textContent = "Start Session";
    $("session-btn").classList.remove("stop");
    if (!sum.error)
      $("live-feedback").textContent =
        `Saved: ${sum.reps_count} reps · ROM ${Number(sum.rom).toFixed(0)}° · ` +
        `score ${sum.score} · reports/${sum.report_csv}`;
  }
};

/* ================================================================
   GAMES
   ================================================================ */
const fx = {
  parts: [],
  confetti(x, y, color) {
    for (let i = 0; i < 26; i++)
      this.parts.push({ x, y, vx: (Math.random() - .5) * 9, vy: -Math.random() * 8 - 2,
                        c: color, life: 1 });
  },
  draw(ctx) {
    this.parts = this.parts.filter(p => p.life > 0);
    for (const p of this.parts) {
      p.x += p.vx; p.y += p.vy; p.vy += 0.25; p.life -= 0.016;
      ctx.globalAlpha = Math.max(0, p.life);
      ctx.fillStyle = p.c;
      ctx.fillRect(p.x, p.y, 7, 7);
    }
    ctx.globalAlpha = 1;
  },
};

/* ---- sound (Web Audio synth — no asset files needed) ---- */
const Sound = {
  ctx: null, on: true,
  ensure() { if (!this.ctx) this.ctx = new (window.AudioContext || window.webkitAudioContext)(); },
  tone(freq, dur, type, gain) {
    if (!this.on) return;
    try {
      this.ensure();
      const o = this.ctx.createOscillator(), g = this.ctx.createGain();
      o.type = type || "sine"; o.frequency.value = freq;
      g.gain.value = gain ?? 0.08;
      o.connect(g); g.connect(this.ctx.destination);
      const t0 = this.ctx.currentTime;
      g.gain.setValueAtTime(g.gain.value, t0);
      g.gain.exponentialRampToValueAtTime(0.001, t0 + dur);
      o.start(t0); o.stop(t0 + dur);
    } catch (e) { /* audio not available - fail silently */ }
  },
  hit() { this.tone(880, 0.12, "triangle"); },
  miss() { this.tone(180, 0.18, "sawtooth", 0.05); },
  levelUp() { this.tone(660, 0.1); setTimeout(() => this.tone(880, 0.15), 90); setTimeout(() => this.tone(1100, 0.2), 180); },
  countdown() { this.tone(520, 0.08); },
  go() { this.tone(880, 0.25, "triangle"); },
};

/* ---- level / score progression ---- */
const Level = { level: 1, score: 0 };

/* Levels are capped. Uncapped, this was `1 + floor(score / 80)`, so a patient
   who did well simply kept levelling — LEVEL 84 was reached in a real session
   — and every level made the game faster. The cap lives in GameDiff so the
   ceiling is defined in exactly one place; read it rather than repeating 10. */
const MAX_LEVEL = (typeof GameDiff !== "undefined" && GameDiff.MAX_LEVEL) || 10;

/* Points needed per level. Raised from 80 so the ten levels span a whole
   session rather than the first few minutes: reaching the top should feel
   earned, and at this pace scores accumulate more slowly anyway. */
const POINTS_PER_LEVEL = 120;

function updateLevel(score) {
  Level.score = score;
  const newLevel = Math.min(MAX_LEVEL, 1 + Math.floor(score / POINTS_PER_LEVEL));
  if (newLevel !== Level.level) {
    const leveledUp = newLevel > Level.level;
    Level.level = newLevel;
    if (leveledUp) {
      showBanner(newLevel >= MAX_LEVEL ? `LEVEL ${MAX_LEVEL} — TOP LEVEL!`
                                       : `LEVEL ${Level.level}!`, false, "info");
      Sound.levelUp();
    }
  }
  const diffName = $("difficulty-select") ? $("difficulty-select").value : "Medium";
  // Push the selected band into the gameplay difficulty model so Slow/Medium/
  // Hard actually change speeds, spawn rates, hit tolerance and enemy HP —
  // not just the prescribed ROM target on the server.
  //
  // GameDiff.sync() also sets Diff.level and Diff.mul for avatar.js, so this
  // must NOT compute Diff.mul itself. It used to, with its own uncapped
  // `1 + (level-1) * 0.08` ramp — a second, faster, invisible speed curve that
  // sync() then silently overwrote. Two ramps, one of them dead code.
  GameDiff.sync(diffName, Level.level);
  $("hud-level").textContent = `${diffName} · L${Level.level}`;
  $("hud-score").textContent = Math.round(score);
}

function cardHTML(g) {
  // Only judge support once the catalog has actually arrived, so cards aren't
  // briefly flagged while /api/exercises is still in flight.
  const unsupported = exercises.length && !exercises.some(e => e.name === g.exercise);
  return `
    <div class="game-card${unsupported ? " unsupported" : ""}" data-id="${g.id}"
         ${unsupported ? 'title="Server is running older Python than this page — restart it."' : ""}>
      <div class="icon">${g.icon}</div>
      <h3>${g.title}</h3>
      <p>${g.desc}</p>
      <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:10px;">
        <span class="tag">${g.tag}${g.exercise ? " · " + g.exercise.split("-")[0].trim() : ""}</span>
        ${g.plane ? `<span class="tag plane-tag">${g.plane}</span>` : ""}
        ${unsupported ? `<span class="tag tag-warn">⚠ restart server</span>` : ""}
      </div>
    </div>`;
}
function buildGameCards() {
  // 10 exercise games + any hand-pointer games
  const shown = GAMES.concat(typeof HAND_GAMES !== "undefined" ? HAND_GAMES : []);
  $("game-cards").innerHTML = shown.map(cardHTML).join("");
  $("game-cards").querySelectorAll(".game-card").forEach(card =>
    card.onclick = () => openGame(shown.find(g => g.id === card.dataset.id)));
  const hubCount = document.querySelector(".hub-title .hub-count");
  if (hubCount) hubCount.textContent = shown.length;
}

let gameScore = 0;
let countingDown = false;
let sessionLenMode = "free";     // "free" | "180" (3 min countdown)
let sessionStartT = 0;
let arcadeInst = null;      // instance for arcade-style games (game.arcade + game.make())

function openGame(game) {
  currentGame = game;
  // Sync difficulty BEFORE init() so the game builds its first targets at the
  // right size/count/speed rather than at defaults for one frame.
  GameDiff.sync($("difficulty-select") ? $("difficulty-select").value : "Medium", 1);
  // Render THIS game's own settings into the ⚙ panel before init(), so the
  // game reads its stored values on the first build rather than one frame late.
  renderGameSettings(game);
  if (!game.arcade) game.init();
  $("game-hub").classList.add("hidden");
  $("game-screen").classList.remove("hidden");
  $("game-overlay").classList.add("hidden");
  $("game-title").innerHTML =
    `<h2>${game.icon} ${game.title}</h2><span>${game.exercise || game.tag + " · full-body tracking"}</span>`;
  const ex = game.exercise ? exercises.find(e => e.name === game.exercise) : null;
  $("game-side").parentElement.style.display = ex && ex.usesSide ? "" : "none";
  // Bilateral hold games (Scarecrow) need Both sides measured.
  if (game.preferBoth && $("game-side")) $("game-side").value = "Both";
  $("hud-m1-label").textContent = "REPS";
  $("hud-m2-label").textContent = "ANGLE";
  $("hud-m1").textContent = "0";
  $("hud-m2").textContent = "--";
  Level.level = 1; Level.score = 0;
  $("hud-level").textContent = $("difficulty-select") ? $("difficulty-select").value : "Medium";
  $("hud-score").textContent = "0";
  gameScore = 0;
  $("ctl-play").textContent = "▶";
  const blocked = gameBlockedReason(game);
  $("game-feedback").textContent = blocked ? "⚠ " + blocked : "Press ▶ when you are in position.";
  $("game-feedback").style.color = blocked ? "#dc2626" : "";
}
$("game-back").onclick = async () => {
  if (sessionActive) await stopGameSession(false);
  currentGame = null;
  $("game-screen").classList.add("hidden");
  $("game-hub").classList.remove("hidden");
};

/* ---- control bar: play/pause ---- */
$("ctl-play").onclick = async () => {
  if (!sessionActive && !countingDown) await startGameSession();
  else if (sessionActive) await stopGameSession(true);
};

/** Human-readable, actionable reason this game can't start — or null if it can. */
function gameBlockedReason(game) {
  if (!game) return null;
  if (!exercises || !exercises.length)
    return "Not connected to the engine. Is the server running?";
  if (!exercises.some(e => e.name === game.exercise))
    return `This server build doesn't know the exercise "${game.exercise}". ` +
           `It's running older Python than the page you're viewing — ` +
           `restart the server (python src/game_server.py) and reload.`;
  return null;
}

function refuseToStart(reason) {
  // Never use alert(): it blocks the render loop and looks like a browser
  // crash on a clinic touchscreen. Surface it in-app instead.
  showBanner("CAN'T START", true);
  const fb = $("game-feedback");
  fb.textContent = "⚠ " + reason;
  fb.style.color = "#dc2626";
  $("ctl-play").textContent = "▶";
  $("countdown-overlay").classList.add("hidden");
  countingDown = false;
  sessionActive = false;
  Sound.miss();
}

async function startGameSession() {
  // Fail BEFORE the countdown. Previously the 3-2-1-GO played first and the
  // error only appeared afterwards, so a failed session looked like a
  // successful start.
  const blocked = gameBlockedReason(currentGame);
  if (blocked) return refuseToStart(blocked);

  countingDown = true;
  const overlay = $("countdown-overlay");
  overlay.classList.remove("hidden");
  for (const n of [3, 2, 1]) {
    overlay.textContent = n; Sound.countdown();
    await new Promise(r => setTimeout(r, 700));
  }
  overlay.textContent = "GO!"; Sound.go();
  await new Promise(r => setTimeout(r, 350));
  overlay.classList.add("hidden");
  countingDown = false;

  const ex = exercises.find(e => e.name === currentGame.exercise);
  const diffVal = ($("difficulty-select") ? $("difficulty-select").value : "Medium").toLowerCase();
  const r = await api.post("/api/session", {
    action: "start",
    exercise: currentGame.exercise,
    side: $("game-side").value,
    difficulty: diffVal,
    target: ex ? ex.target : undefined,
    patientId: parseInt($("patient-select").value) || null,
  });
  if (r.error) return refuseToStart(r.error);
  sessionActive = true;
  sessionStartT = performance.now();
  GameDiff.sync(diffVal.charAt(0).toUpperCase() + diffVal.slice(1), 1);
  if (currentGame.arcade) arcadeInst = currentGame.make();
  else currentGame.init();
  gameScore = 0; Level.level = 1; Level.score = 0;
  $("ctl-play").textContent = "⏸";
}

async function stopGameSession(showOverlay) {
  const payload = { action: "stop", game: currentGame ? currentGame.title : "" };
  if (currentGame && currentGame.arcade && arcadeInst)
    payload.metrics = arcadeInst.metrics();
  else if (currentGame && typeof currentGame.metrics === "function")
    payload.metrics = currentGame.metrics();
  const sum = await api.post("/api/session", payload);
  sessionActive = false;
  $("ctl-play").textContent = "▶";
  if (showOverlay && !sum.error) {
    const gm = sum.game_metrics || {};
    const mm = sum.motion_metrics || {};
    let rows;
    const isActivity = currentGame && (
      currentGame.arcade ||
      typeof currentGame.metrics === "function" &&
      ["Free Movement", "Endless Runner", "Balance Control", "Jump Training"]
        .includes(currentGame.exercise)
    );
    if (isActivity || (gm.hits != null && !(sum.reps_count > 0))) {
      rows = `
        <div>Score</div><div><b>${sum.score}</b></div>
        <div>Level reached</div><div><b>${Level.level}</b></div>
        <div>Successes</div><div><b>${gm.hits ?? sum.reps_count ?? 0}</b></div>
        <div>Accuracy</div><div><b>${((gm.accuracy ?? (sum.success_rate || 0) / 100) * 100).toFixed(0)}%</b></div>
        <div>Arm symmetry</div><div><b>${mm.arm_symmetry ?? "-"}</b></div>
        <div>CoM sway (ML)</div><div><b>${mm.com_sway_ml_cm ?? "-"} cm</b></div>
        <div>Hand path L / R</div><div><b>${mm.hand_path_left_m ?? 0} / ${mm.hand_path_right_m ?? 0} m</b></div>`;
    } else {
      rows = `
        <div>Score</div><div><b>${sum.score}</b></div>
        <div>Level reached</div><div><b>${Level.level}</b></div>
        <div>Repetitions</div><div><b>${sum.reps_count}</b></div>
        <div>Range of motion</div><div><b>${Number(sum.rom).toFixed(1)}°</b></div>
        <div>Smoothness</div><div><b>${Number(sum.smoothness).toFixed(2)}</b></div>
        <div>Discarded (wrong moves)</div><div><b>${sum.discarded_reps}</b></div>`;
    }
    // Offer the clinical report immediately — the therapist is most likely to
    // want it right after the set, not later from the history table.
    if (sum.session_report_html) {
      const csv = sum.exercise_csv;
      rows += `<div>Clinical report</div><div>
        <a class="rep-link" href="/reports/${sum.session_report_html}" target="_blank" rel="noopener">📄 Open report</a>
        ${csv ? `<a class="rep-link ghost" href="/reports/${csv}">⬇ Data</a>` : ""}
      </div>`;
    }
    rows += `<div>Files</div><div><b>reports/${sum.report_csv}</b></div>`;
    $("overlay-stats").innerHTML = rows;
    $("game-overlay").classList.remove("hidden");
  }
}
$("overlay-close").onclick = () => $("game-overlay").classList.add("hidden");

/* ---- control bar: sound / timer / difficulty / camera / fullscreen ---- */
$("ctl-sound").onclick = () => {
  Sound.on = !Sound.on;
  $("ctl-sound").classList.toggle("active", Sound.on);
  $("ctl-sound").textContent = Sound.on ? "🔊" : "🔇";
};
/* Timeline + session-length timer removed from the control bar — sessions now
   run as free play (no fixed 3-minute countdown). sessionLenMode stays "free". */
$("ctl-settings").onclick = () => $("settings-pop").classList.toggle("hidden");

/* ---- per-game settings ----
   Draws the current game's own controls under the global ones. Changing any of
   them re-runs init() so the change is visible immediately rather than at the
   next game open — a therapist adjusting a target count wants to see it now.
   Arcade games manage their own instance, so they are re-opened instead. */
function renderGameSettings(game) {
  const host = $("game-settings");
  if (!host || typeof GameSettings === "undefined") return;
  if (!game) { host.innerHTML = ""; return; }
  GameSettings.render(game, host, () => {
    try {
      if (!game.arcade && typeof game.init === "function") game.init();
      showBanner("SETTING APPLIED", false, "info");
    } catch (e) {
      console.error("re-init after settings change failed", e);
    }
  });
  // Flag a non-default setup so nobody wonders why this station behaves
  // differently from the one next to it.
  const btn = $("ctl-settings");
  if (btn) btn.classList.toggle("customised", GameSettings.isCustomised(game));
}

/* ---- mirror + gesture sensitivity ----
   Mirror is client-side (it only affects how motion is DRAWN). Sensitivity is
   server-side, because the engine owns gesture thresholds and must stay the
   single source of truth for what counts as a movement. */
Mirror.load();
if ($("mirror-select")) {
  $("mirror-select").value = Mirror.on ? "1" : "0";
  $("mirror-select").onchange = (e) => {
    Mirror.set(e.target.value === "1");
    showBanner(Mirror.on ? "MIRROR VIEW" : "CAMERA VIEW", false, "info");
  };
}
async function pushSensitivity(v) {
  try { await api.post("/api/gesture-settings", { sensitivity: parseFloat(v) }); }
  catch (e) { /* older server build — thresholds stay at their defaults */ }
}
if ($("sensitivity-select")) {
  const saved = (() => { try { return localStorage.getItem("rehab.sensitivity"); } catch (e) { return null; } })();
  if (saved) $("sensitivity-select").value = saved;
  $("sensitivity-select").onchange = (e) => {
    try { localStorage.setItem("rehab.sensitivity", e.target.value); } catch (err) {}
    pushSensitivity(e.target.value);
    showBanner("SENSITIVITY: " + e.target.selectedOptions[0].textContent.split("—")[0].trim(),
               false, "info");
  };
  pushSensitivity($("sensitivity-select").value);
}
$("ctl-camera").onclick = () => {
  const on = $("ctl-camera").classList.toggle("active");
  $("camera-inset").classList.toggle("hidden", !on);
};
$("ctl-fullscreen").onclick = () => {
  const el = $("game-stage-wrap");
  if (!document.fullscreenElement) el.requestFullscreen?.();
  else document.exitFullscreen?.();
};
document.addEventListener("click", (e) => {
  if (!e.target.closest("#ctl-settings") && !e.target.closest("#settings-pop"))
    $("settings-pop").classList.add("hidden");
});

/* ---- progress normalization (mirrors the engine's direction model) ---- */
function progressOf(s) {
  if (s.angle == null || !s.target) return 0;
  const dir = s.direction;
  if (dir === "decrease") {
    const start = 175;
    return Math.max(0, Math.min(1, (start - s.angle) / (start - s.target)));
  }
  if (dir === "bidirectional" || dir === "sweep")
    return Math.max(-1, Math.min(1, s.angle / s.target));
  return Math.max(0, Math.min(1, s.angle / s.target));
}

/* ---- banners on engine events ---- */
let bannerTimer = null;
function showBanner(text, bad, kind) {
  const b = $("game-banner");
  b.textContent = text;
  b.className = "game-banner" + (bad ? " bad" : kind === "info" ? " info" : "");
  clearTimeout(bannerTimer);
  bannerTimer = setTimeout(() => b.classList.add("hidden"), 1400);
  b.classList.remove("hidden");
}
function handleEvents() {
  if (!S.events || !S.events.length) return;
  for (const ev of S.events) {
    if (ev.type === "rep") {
      if (currentGame && !currentGame.arcade) {
        currentGame.onRep(fx);
        gameScore += ev.valid ? 10 : 4;
        showBanner(ev.valid ? `REP ${ev.n} ✔` : `REP ${ev.n} (check form)`, !ev.valid);
        (ev.valid ? Sound.hit() : Sound.miss());
      }
    } else if (ev.type === "discarded" && currentGame && !currentGame.arcade) {
      showBanner("WRONG MOVEMENT — not counted!", true);
      Sound.miss();
    }
  }
}

/* ---- main game render loop ---- */
function gameLoop(t) {
  requestAnimationFrame(gameLoop);
  if (!currentGame || $("page-games").classList.contains("hidden")) return;
  const c = $("game-canvas");
  if (c.clientWidth === 0) return;
  if (c.width !== GAME_W) { c.width = GAME_W; c.height = GAME_H; }
  const ctx = c.getContext("2d");
  ctx.clearRect(0, 0, GAME_W, GAME_H);

  // camera inset (mini live skeleton) + session status text
  if (!$("camera-inset").classList.contains("hidden")) drawSkeletonInto("inset-canvas", 14);
  const st = $("ctl-status");
  if (st) {
    if (sessionActive) {
      const elapsed = (performance.now() - sessionStartT) / 1000;
      st.textContent = "Recording · " + mmss(elapsed);
    } else {
      st.textContent = "Ready";
    }
  }

  const tracked = !!(S.joints && Object.keys(S.joints).length);

  if (currentGame.arcade && arcadeInst) {
    const inp = bodyInput(S);
    if (sessionActive && tracked) {
      arcadeInst.update(ctx, S, fx, t, inp);
    } else {
      groundScene(ctx, "#93c5fd", "#bfdbfe", "#93c5fd");
      label(ctx, tracked ? "Press ▶ to begin" : "Stand 2–3 m from the Kinect so your body is tracked",
            GAME_W / 2, GAME_H / 2, 30, "#1e293b");
    }
    fx.draw(ctx);
    const m = arcadeInst.m;
    $("hud-m1").textContent = m.hits;
    $("hud-m2").textContent = m.hits + m.misses > 0 ? Math.round(m.hits / (m.hits + m.misses) * 100) + "%" : "--";
    updateLevel(arcadeInst.score || 0);
    $("game-feedback").textContent = sessionActive
      ? "Session recording — every joint is being logged."
      : "Press ▶ when you are in position.";
    $("game-feedback").style.color = "";
    return;
  }

  if (!(sessionActive && tracked)) {
    groundScene(ctx, "#93c5fd", "#bfdbfe", "#93c5fd");
    label(ctx, tracked ? "Press ▶ to begin" : "Stand 2–3 m from the Kinect so your body is tracked",
          GAME_W / 2, GAME_H / 2, 30, "#1e293b");
    fx.draw(ctx);
    return;
  }

  const s = {
    ...S,
    p: progressOf(S),
    target: S.target || (exercises.find(e => e.name === currentGame.exercise) || {}).target || 90,
  };
  currentGame.draw(ctx, s, fx, t);
  fx.draw(ctx);
  // One difficulty badge for every game, drawn centrally so each game doesn't
  // have to remember to add it.
  GameDiff.badge(ctx);

  $("hud-m1").textContent = S.reps ?? 0;
  $("hud-m2").textContent = S.angle == null ? "--" : S.angle.toFixed(0) + "°";
  updateLevel(gameScore);
  $("game-feedback").textContent =
    S.warning ? "⚠ " + S.warning : (S.feedback || "");
  $("game-feedback").style.color = S.warning ? "#dc2626" : "";
}
requestAnimationFrame(gameLoop);

function mmss(sec) {
  sec = Math.max(0, Math.floor(sec));
  return String(Math.floor(sec / 60)).padStart(2, "0") + ":" + String(sec % 60).padStart(2, "0");
}

/* ---------------- reports ---------------- */
/** Pull "Report: report_xxx.html" back out of the session notes. */
function reportFromNotes(notes) {
  const m = /Report:\s*(report_[\w-]+\.html)/.exec(notes || "");
  return m ? m[1] : null;
}

async function loadSessions() {
  const rows = await api.get("/api/sessions");
  $("sessions-table").querySelector("tbody").innerHTML = rows.map(s => {
    const rep = reportFromNotes(s.notes);
    const csv = rep ? rep.replace(/^report_/, "exercise_").replace(/\.html$/, ".csv") : null;
    // Strip the machine-readable report token out of the human notes column.
    const notes = (s.notes || "").replace(/\s*\|\s*Report:\s*report_[\w-]+\.html/, "");
    return `
    <tr>
      <td>${s.date_time}</td><td>${s.patient || ""}</td><td>${s.exercise_name}</td>
      <td>${s.reps_count}</td><td>${s.rom != null ? Number(s.rom).toFixed(0) : "-"}</td>
      <td>${Number(s.success_rate).toFixed(0)}%</td>
      <td>${rep
        ? `<a class="rep-link" href="/reports/${rep}" target="_blank" rel="noopener">📄 Report</a>
           <a class="rep-link ghost" href="/reports/${csv}">⬇ Data</a>`
        : `<span style="color:#94a3b8">—</span>`}</td>
      <td>${notes}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="8" style="color:#94a3b8">No sessions yet.</td></tr>`;

  loadReportFiles();
}

/** Every report on disk, so older or unlinked ones are still reachable. */
async function loadReportFiles() {
  const host = $("report-files");
  if (!host) return;
  try {
    const files = await api.get("/api/session-reports");
    if (!files.length) {
      host.innerHTML = `<p style="color:#94a3b8;margin:0">
        No reports yet — finish a session and one is generated automatically.</p>`;
      return;
    }
    host.innerHTML = files.map(f => {
      const s = f.stamp;                       // YYYYMMDD_HHMMSS
      const when = `${s.slice(0,4)}-${s.slice(4,6)}-${s.slice(6,8)} ` +
                   `${s.slice(9,11)}:${s.slice(11,13)}`;
      return `<div class="report-row">
        <span class="when">${when}</span>
        <a class="rep-link" href="/reports/${f.html}" target="_blank" rel="noopener">📄 Report</a>
        ${f.csv ? `<a class="rep-link ghost" href="/reports/${f.csv}">⬇ Data (CSV)</a>` : ""}
      </div>`;
    }).join("");
  } catch (e) {
    host.innerHTML = `<p style="color:#94a3b8;margin:0">
      Could not list reports — is the server running the current build?</p>`;
  }
}

/* ---------------- stale-server detection ----------------
   Python never re-reads an edited module, but the browser DOES pick up edited
   JS on reload — so the page can silently race ahead of the engine. The server
   fingerprints its own source at import and tells us if the files on disk have
   changed since. Poll it so an edit made while the app is open is caught. */
function showStaleBanner(info) {
  let el = $("stale-banner");
  if (!el) {
    el = document.createElement("div");
    el.id = "stale-banner";
    document.body.appendChild(el);
  }
  const files = (info.changed_files || []).join(", ");
  el.innerHTML =
    `<b>⚠ The server is running older code than these files.</b>
     Changed on disk since it started: <code>${files || "(source files)"}</code>.
     Stop it and run <code>python src/game_server.py</code> again, then reload.
     <button onclick="this.parentElement.remove()">Dismiss</button>`;
}

async function checkServerVersion() {
  try {
    const v = await api.get("/api/version");
    if (v && v.stale) showStaleBanner(v);
    else { const b = $("stale-banner"); if (b) b.remove(); }
  } catch (e) { /* server down — the stream indicator already covers that */ }
}

/* ---------------- boot ---------------- */
buildGameCards();
loadSetup();
connectStream();
checkServerVersion();
setInterval(checkServerVersion, 10000);

