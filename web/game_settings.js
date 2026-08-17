/* game_settings.js — per-game settings.
 *
 * The ⚙ panel used to be one fixed list (difficulty / side / view / sensitivity)
 * shown identically for all 27 games, so a knob that only meant something for
 * Balloon Popping sat in front of someone playing Owl Watch, and a game with a
 * genuinely useful option had nowhere to put it.
 *
 * Now a game declares its own controls and the panel composes:
 *
 *     GLOBAL      difficulty, side, view, motion sensitivity   (clinical, all games)
 *     THIS GAME   whatever the game object declares            (gameplay, one game)
 *
 * A game opts in by adding a `settings` array. Nothing else changes; a game
 * with no `settings` key behaves exactly as before.
 *
 *   const balloonPopGame = {
 *     id: "balloon_pop",
 *     settings: [
 *       { key: "count",  label: "Balloons on screen", type: "range",
 *         min: 1, max: 12, step: 1, def: null,
 *         help: "Blank follows the difficulty band." },
 *       { key: "drift",  label: "Balloon drift", type: "select", def: "up",
 *         options: [["up", "Float up"], ["side", "Drift sideways"]] },
 *       { key: "sound",  label: "Pop sound", type: "toggle", def: true },
 *     ],
 *     init() {
 *       this.n = GS.get(this, "count") ?? Math.round(GameDiff.targetCount);
 *     },
 *   };
 *
 * Types: "range" (number), "select" ([value,label] pairs), "toggle" (boolean).
 * `def: null` on a range means "follow the difficulty band" — get() returns
 * null and the game falls back to its GameDiff value, so difficulty keeps
 * working until a therapist deliberately overrides it.
 *
 * Values persist per game in localStorage, so a clinic's preferred setup for
 * one game survives a reload without leaking into any other game.
 */
const GameSettings = (() => {
  const NS = "rehab.gs";
  const mem = {};                        // fallback when localStorage is blocked

  const slot = (gameId, key) => `${NS}.${gameId}.${key}`;

  function readRaw(gameId, key) {
    const k = slot(gameId, key);
    try {
      const v = localStorage.getItem(k);
      return v === null ? (k in mem ? mem[k] : null) : v;
    } catch (e) {
      return k in mem ? mem[k] : null;    // private mode / storage disabled
    }
  }

  function writeRaw(gameId, key, value) {
    const k = slot(gameId, key);
    mem[k] = value;
    try { localStorage.setItem(k, value); } catch (e) { /* memory only */ }
  }

  function specOf(game, key) {
    return (game && game.settings || []).find(s => s.key === key) || null;
  }

  /** Current value of one setting: stored override, else the declared default.
   *  Returns null when the setting is declared as "follow difficulty" and has
   *  not been overridden, so callers can do:  GS.get(g,"count") ?? GameDiff.targetCount */
  function get(game, key) {
    const spec = specOf(game, key);
    if (!spec) return null;
    const raw = readRaw(game.id, key);
    if (raw === null || raw === "") return spec.def === undefined ? null : spec.def;
    if (spec.type === "toggle") return raw === "true";
    if (spec.type === "range") {
      const n = parseFloat(raw);
      return Number.isFinite(n) ? n : spec.def ?? null;
    }
    return raw;                            // select -> the option value
  }

  function set(game, key, value) {
    writeRaw(game.id, key, String(value));
  }

  function reset(game) {
    for (const s of game.settings || []) {
      const k = slot(game.id, s.key);
      delete mem[k];
      try { localStorage.removeItem(k); } catch (e) {}
    }
  }

  /** True if the therapist has overridden anything for this game. */
  function isCustomised(game) {
    return (game.settings || []).some(s => readRaw(game.id, s.key) !== null);
  }

  // ---- rendering ---------------------------------------------------------
  function control(game, spec, onChange) {
    const wrap = document.createElement("div");
    wrap.className = "gs-row";

    const lab = document.createElement("label");
    lab.textContent = spec.label || spec.key;
    if (spec.help) lab.title = spec.help;
    wrap.appendChild(lab);

    const cur = get(game, spec.key);
    let input;

    if (spec.type === "toggle") {
      input = document.createElement("input");
      input.type = "checkbox";
      input.checked = !!cur;
      input.onchange = () => { set(game, spec.key, input.checked); onChange(); };

    } else if (spec.type === "select") {
      input = document.createElement("select");
      for (const [value, text] of spec.options || []) {
        const o = document.createElement("option");
        o.value = value; o.textContent = text;
        input.appendChild(o);
      }
      if (cur !== null) input.value = cur;
      input.onchange = () => { set(game, spec.key, input.value); onChange(); };

    } else { // range
      input = document.createElement("input");
      input.type = "range";
      input.min = spec.min ?? 0;
      input.max = spec.max ?? 10;
      input.step = spec.step ?? 1;
      const readout = document.createElement("span");
      readout.className = "gs-val";

      // A range whose default is null means "follow the difficulty band".
      // Show that rather than silently parking the slider at its minimum.
      const fallback = spec.followsDifficulty !== false && spec.def === null;
      const shown = cur === null
        ? (fallback ? (spec.min ?? 0) : spec.def ?? 0)
        : cur;
      input.value = shown;
      readout.textContent = cur === null && fallback ? "auto" : String(shown);

      input.oninput = () => { readout.textContent = input.value; };
      input.onchange = () => { set(game, spec.key, input.value); onChange(); };
      wrap.appendChild(input);
      wrap.appendChild(readout);
      return wrap;
    }

    wrap.appendChild(input);
    return wrap;
  }

  /** Render this game's own settings into `host`. Returns the number rendered. */
  function render(game, host, onChange) {
    host.innerHTML = "";
    const specs = (game && game.settings) || [];
    if (!specs.length) return 0;

    const title = document.createElement("div");
    title.className = "gs-title";
    title.textContent = `${game.icon || ""} ${game.title || "This game"}`.trim();
    host.appendChild(title);

    for (const spec of specs) host.appendChild(control(game, spec, onChange));

    const rst = document.createElement("button");
    rst.className = "btn btn-ghost small gs-reset";
    rst.textContent = "Reset to difficulty defaults";
    rst.onclick = () => { reset(game); render(game, host, onChange); onChange(); };
    host.appendChild(rst);
    return specs.length;
  }

  // Self-contained styling, so this file drops in without touching app.css.
  const css = `
  #game-settings { margin-top: 10px; border-top: 1px solid rgba(148,163,184,.25); padding-top: 8px; }
  #game-settings .gs-title { font-size: 11px; letter-spacing: .08em; text-transform: uppercase;
      color: #94a3b8; margin: 2px 0 6px; }
  #game-settings .gs-row { display: grid; grid-template-columns: 1fr auto auto; align-items: center;
      gap: 6px; margin: 4px 0; }
  #game-settings .gs-row label { margin: 0; font-size: 12px; color: #cbd5e1; }
  #game-settings .gs-row select { min-width: 96px; }
  #game-settings .gs-row input[type=range] { width: 92px; }
  #game-settings .gs-val { font-size: 11px; color: #38bdf8; min-width: 30px; text-align: right;
      font-variant-numeric: tabular-nums; }
  #game-settings .gs-reset { margin-top: 6px; width: 100%; font-size: 11px; }
  #settings-pop .gs-global { font-size: 11px; letter-spacing: .08em; text-transform: uppercase;
      color: #94a3b8; margin-bottom: 4px; }`;
  if (typeof document !== "undefined" && !document.getElementById("gs-style")) {
    const st = document.createElement("style");
    st.id = "gs-style";
    st.textContent = css;
    document.head.appendChild(st);
  }

  return { get, set, reset, render, isCustomised, specOf };
})();

/* Short alias games use inside init(): GS.get(this, "count")
 *
 * NOT `S`. app.js already owns a top-level `let S = {}` for the live engine
 * packet, and this file loads first — so `const S` here made app.js fail to
 * parse with "Identifier 'S' has already been declared", killing the entire
 * shell: no exercise list, no patient list, no SSE, status stuck on
 * "connecting...". A top-level name in any of these files is shared by all of
 * them, so check for a collision before adding one. */
const GS = GameSettings;
