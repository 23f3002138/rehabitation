#!/usr/bin/env node
/* check_web_bundle.js - catch cross-file collisions between the web scripts.
 *
 * Why this exists
 * ---------------
 * index.html loads five classic <script> tags. Classic scripts do NOT get their
 * own scope: every top-level `const`/`let`/`class` in any of them lands in the
 * SAME global lexical environment. So if two files declare the same top-level
 * name, the second one fails to load with
 *
 *     SyntaxError: Identifier 'X' has already been declared
 *
 * and every line in it never runs. That is a whole-app outage, not a warning:
 * when game_settings.js declared `const S` while app.js already had `let S`
 * (the live engine packet), app.js died before its first statement - no
 * exercise dropdown, no patient dropdown, no SSE, sensor status stuck on
 * "connecting...", blank canvases. The server was completely healthy.
 *
 * `node --check file.js` CANNOT catch this: each file is individually valid.
 * The collision only exists once they share a scope. This tool concatenates
 * them in load order and compiles the result, which reproduces exactly that.
 *
 *     node tools/check_web_bundle.js
 *
 * Exit code 0 = safe to load, 1 = the app will break in the browser.
 */
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");

const WEB = path.join(__dirname, "..", "web");
const INDEX = path.join(WEB, "index.html");

/** Script filenames in the exact order index.html loads them. */
function loadOrder() {
  const html = fs.readFileSync(INDEX, "utf8");
  const out = [];
  const re = /<script\s+src="([^"]+)"><\/script>/g;
  let m;
  while ((m = re.exec(html)) !== null) out.push(m[1]);
  return out;
}

/** Top-level lexical declarations (const / let / class) in one file.
 *  Deliberately conservative: only column-0 declarations, which is what a
 *  top-level declaration in these files looks like. Indented ones are inside
 *  a function or block and cannot collide globally. */
function topLevelNames(src) {
  const names = [];
  const re = /^(?:const|let|class)\s+([A-Za-z_$][\w$]*)/gm;
  let m;
  while ((m = re.exec(src)) !== null) {
    const lineStart = src.lastIndexOf("\n", m.index) + 1;
    if (m.index === lineStart) names.push(m[1]);   // column 0 only
  }
  return names;
}

function main() {
  const files = loadOrder();
  if (!files.length) {
    console.error("could not find any <script src=...> in index.html");
    process.exit(1);
  }

  console.log("Load order from index.html:");
  files.forEach((f, i) => console.log(`  ${i + 1}. ${f}`));

  // ---- 1. report collisions by name, so the message names both files -----
  const owner = new Map();
  const clashes = [];
  const sources = [];

  for (const f of files) {
    const p = path.join(WEB, f);
    if (!fs.existsSync(p)) {
      console.error(`\n  [FAIL] ${f} is referenced by index.html but does not exist.`);
      process.exit(1);
    }
    const src = fs.readFileSync(p, "utf8");
    sources.push(`/* ==== ${f} ==== */\n${src}`);
    for (const n of topLevelNames(src)) {
      if (owner.has(n)) clashes.push({ name: n, first: owner.get(n), second: f });
      else owner.set(n, f);
    }
  }

  if (clashes.length) {
    console.error("\n  [FAIL] top-level name collisions - the second file will NOT load:\n");
    for (const c of clashes) {
      console.error(`    '${c.name}'  declared in ${c.first}  AND  ${c.second}`);
      console.error(`        -> ${c.second} dies with "Identifier '${c.name}' has already been declared"`);
      console.error(`           and every line in it never runs.\n`);
    }
    console.error("  Rename one of them. Classic <script> tags share one global scope.");
    process.exit(1);
  }

  // ---- 2. compile them together, catching anything the regex missed ------
  try {
    new vm.Script(sources.join("\n"), { filename: "web-bundle.js" });
  } catch (e) {
    console.error(`\n  [FAIL] the scripts do not compile together: ${e.message}`);
    process.exit(1);
  }

  console.log(`\n  [ok]  ${files.length} scripts, ${owner.size} top-level names, no collisions.`);
}

main();
