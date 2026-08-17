#!/usr/bin/env node
/* check_pacing.js - assert the games stay playable for the people they are for.
 *
 * The patients are elderly or recovering from paralysis. Movement initiation
 * and reaction time are the limiting factors, so a game that speeds up without
 * bound stops being therapy and starts being a failure generator.
 *
 * That is not hypothetical. Levelling used to be `1 + floor(score / 80)` with
 * NO ceiling, and every level multiplied speed by a further 6%. A real session
 * reached LEVEL 84, where the ramp alone was ~6x and the game was unplayable
 * by anyone. Nobody chose those settings - they were reached by accumulation.
 * These assertions exist so that cannot happen again by accident.
 *
 *     node tools/check_pacing.js
 *
 * No dependencies. Exit 0 = pacing is safe, 1 = a limit was breached.
 */
"use strict";

const fs = require("fs");
const path = require("path");

const WEB = path.join(__dirname, "..", "web");

/* ---- limits. Change these deliberately, never incidentally. ---- */
const LIMITS = {
  MAX_LEVEL: 10,        // hard ceiling on levelling
  MAX_SPEED: 1.00,      // no band at any level may reach the old default pace
  MAX_RAMP: 1.20,       // total level-1 -> top-level speed-up
  MIN_TARGET_SCALE: 1.0,// targets never smaller than baseline
  MIN_TOLERANCE: 1.0,   // hit radius never tighter than baseline
  MAX_TARGET_COUNT: 5,  // visual load ceiling
  MAX_PACE: 1.00,       // balance-game pace multiplier stays sub-unity
};

function loadGameDiff() {
  const src = fs.readFileSync(path.join(WEB, "fx2.js"), "utf8");
  const start = src.indexOf("const GameDiff = {");
  if (start < 0) throw new Error("GameDiff not found in fx2.js");
  const end = src.indexOf("\n};", start) + 3;
  const sandbox = {};
  // eslint-disable-next-line no-eval
  eval(src.slice(start, end).replace("const GameDiff", "sandbox.GameDiff"));
  return sandbox.GameDiff;
}

function loadPace() {
  const src = fs.readFileSync(path.join(WEB, "games_plus.js"), "utf8");
  const m = src.match(/const PACE = (\{[^}]*\});/);
  if (!m) throw new Error("PACE not found in games_plus.js");
  // eslint-disable-next-line no-eval
  return eval("(" + m[1] + ")");
}

const fails = [];
const check = (ok, msg) => { if (!ok) fails.push(msg); };

function main() {
  const D = loadGameDiff();
  const PACE = loadPace();
  const BANDS = Object.keys(D.PRESETS);

  check(D.MAX_LEVEL <= LIMITS.MAX_LEVEL,
        `GameDiff.MAX_LEVEL is ${D.MAX_LEVEL}, limit ${LIMITS.MAX_LEVEL}`);

  // Levelling must saturate, including for absurd inputs.
  for (const lv of [D.MAX_LEVEL + 1, 84, 1000, 1e9]) {
    D.sync("Medium", lv);
    check(D.level === D.MAX_LEVEL,
          `level ${lv} produced effective level ${D.level}, expected ${D.MAX_LEVEL}`);
  }

  for (const band of BANDS) {
    D.sync(band, 1);
    const base = D.speed;
    // Probe past the cap. Bounded independently of MAX_LEVEL so that raising
    // the cap to something absurd does not also make this loop absurd.
    const probeTo = Math.min(D.MAX_LEVEL, LIMITS.MAX_LEVEL) + 5;
    for (let lv = 1; lv <= probeTo; lv++) {
      D.sync(band, lv);
      check(D.speed <= LIMITS.MAX_SPEED,
            `${band} L${lv}: speed ${D.speed.toFixed(3)} exceeds ${LIMITS.MAX_SPEED}`);
      check(D.speed / base <= LIMITS.MAX_RAMP + 1e-9,
            `${band} L${lv}: ramp ${(D.speed / base).toFixed(3)}x exceeds ${LIMITS.MAX_RAMP}x`);
      check(D.targetScale >= LIMITS.MIN_TARGET_SCALE,
            `${band} L${lv}: targetScale ${D.targetScale.toFixed(2)} below ${LIMITS.MIN_TARGET_SCALE} (targets too small)`);
      check(D.tolerance >= LIMITS.MIN_TOLERANCE,
            `${band} L${lv}: tolerance ${D.tolerance.toFixed(2)} below ${LIMITS.MIN_TOLERANCE} (hit radius too tight)`);
      check(D.targetCount <= LIMITS.MAX_TARGET_COUNT,
            `${band} L${lv}: ${D.targetCount} simultaneous targets exceeds ${LIMITS.MAX_TARGET_COUNT}`);
    }
  }

  for (const [name, v] of Object.entries(PACE)) {
    check(v <= LIMITS.MAX_PACE, `PACE.${name} is ${v}, limit ${LIMITS.MAX_PACE}`);
  }

  // ---- report ----
  console.log("Pacing (gameplay half of difficulty only - clinical ROM targets unaffected)\n");
  console.log("  band     L1 speed   top speed   ramp    size   tol    targets");
  for (const band of BANDS) {
    D.sync(band, 1); const lo = D.speed;
    D.sync(band, D.MAX_LEVEL); const hi = D.speed;
    console.log(`  ${band.padEnd(8)} ${lo.toFixed(3).padStart(8)} ${hi.toFixed(3).padStart(11)}` +
                `   ${(hi / lo).toFixed(2)}x  ${D.targetScale.toFixed(2)}  ${D.tolerance.toFixed(2)}   ${D.targetCount}`);
  }
  console.log(`\n  level cap: ${D.MAX_LEVEL}   balance pace: ` +
              Object.entries(PACE).map(([k, v]) => `${k} ${v}`).join(", "));

  if (fails.length) {
    // A missing level cap breaches a limit at EVERY level, so print a readable
    // sample rather than thousands of near-identical lines.
    const SHOW = 12;
    console.error(`\n  [FAIL] ${fails.length} pacing limit(s) breached:\n`);
    for (const f of fails.slice(0, SHOW)) console.error("    - " + f);
    if (fails.length > SHOW) console.error(`    ... and ${fails.length - SHOW} more`);
    console.error("\n  These games are for elderly and post-paralysis patients.");
    console.error("  If a limit genuinely needs to move, change LIMITS here on purpose.");
    process.exit(1);
  }
  console.log("\n  [ok]  all pacing limits respected.");
}

main();
