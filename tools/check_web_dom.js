#!/usr/bin/env node
/* check_web_dom.js - load the real web app in a headless DOM and assert the
 * shell actually comes up.
 *
 * Catches the class of bug that check_web_bundle.js cannot: a script that
 * parses fine and has no name collision, but throws at load time (a missing
 * global, a bad selector, a typo in an init path). The symptom in the browser
 * is always the same and always looks like a backend problem - empty Patient
 * and Exercise dropdowns, sensor status stuck on "connecting...", blank
 * canvases - while the Python server is perfectly healthy.
 *
 *     npm install jsdom          # one-off, dev only
 *     node tools/check_web_dom.js
 *
 * Stubs the network, canvas, audio and SSE, so it needs no server and no
 * sensor. Exit 0 = the shell initialises, 1 = it does not.
 */
let JSDOM;
try { ({ JSDOM } = require("jsdom")); }
catch (e) {
  console.log("  [skip] jsdom not installed - run: npm install jsdom");
  process.exit(0);
}
const fs = require("fs"), path = require("path");
const WEB = path.join(__dirname, "..", "web");

const EXERCISES = [
  {name:"Elbow Flexion-Extension", usesSide:true, target:50, direction:"decrease"},
  {name:"Knee Flexion-Extension",  usesSide:true, target:90, direction:"decrease"},
  {name:"Free Movement", usesSide:false, target:0},
  {name:"Endless Runner", usesSide:false, target:0},
  {name:"Jump Training", usesSide:false, target:0},
  {name:"Balance Control", usesSide:false, target:0},
  {name:"Shoulder Abduction-Adduction",usesSide:true,target:120,direction:"increase"},
  {name:"Shoulder Flexion-Extension",usesSide:true,target:120,direction:"increase"},
  {name:"Hip Flexion-Extension",usesSide:true,target:80,direction:"increase"},
  {name:"Hip Abduction-Adduction",usesSide:true,target:45,direction:"increase"},
  {name:"Neck Flexion-Extension",usesSide:false,target:35,direction:"bidirectional"},
  {name:"Neck Lateral Flexion",usesSide:false,target:30,direction:"bidirectional"},
  {name:"Neck Rotation",usesSide:false,target:55,direction:"sweep"},
  {name:"Sit-to-Stand",usesSide:false,target:160,direction:"increase"},
  {name:"Trunk Flexion (Sit-Up)",usesSide:false,target:60,direction:"increase"},
];
const routes = {
  "/api/exercises": EXERCISES,   // the real endpoint returns a bare array
  "/api/patients":  [{patient_id:1, first_name:"Test", last_name:"Patient"}],
  "/api/sessions":  [],
  "/api/sources":   [{id:"simulated", label:"Simulator (built-in)"}],
  "/api/session-reports": [],
  "/api/intended-use": { banner:"INVESTIGATIONAL USE", short:"x" },
};

const dom = new JSDOM(fs.readFileSync(path.join(WEB,"index.html"),"utf8"), {
  runScripts: "dangerously", resources: undefined, pretendToBeVisual: true,
  url: "http://localhost:8765/",
  beforeParse(w) {
    w.EventSource = class { constructor(){ this.readyState=0; } close(){} };
    w.fetch = (u, o) => {
      const p = String(u).split("?")[0];
      const body = routes[p] !== undefined ? routes[p] : {ok:true};
      return Promise.resolve({ ok:true, status:200, json:()=>Promise.resolve(body), text:()=>Promise.resolve(JSON.stringify(body)) });
    };
    w.requestAnimationFrame = (cb) => setTimeout(()=>cb(performance.now()), 16);
    w.HTMLCanvasElement.prototype.getContext = () => new Proxy({}, {
      get: (t,k) => (k==="canvas" ? {width:1280,height:720}
                   : k==="createRadialGradient"||k==="createLinearGradient"
                     ? () => ({addColorStop(){}})
                   : k==="measureText" ? () => ({width:10})
                   : k==="getImageData" ? () => ({data:new Uint8ClampedArray(4)})
                   : () => {}),
      set: () => true,
    });
    w.AudioContext = w.webkitAudioContext = class { constructor(){this.destination={};this.currentTime=0;}
      createOscillator(){return {connect(){},start(){},stop(){},frequency:{setValueAtTime(){},value:0},type:""};}
      createGain(){return {connect(){},gain:{setValueAtTime(){},exponentialRampToValueAtTime(){},linearRampToValueAtTime(){},value:0}};} };
  },
});

const w = dom.window;
const errors = [];
w.addEventListener("error", e => errors.push("window.error: " + (e.error?.message || e.message)));
const origErr = w.console.error;
w.console.error = (...a) => { errors.push("console.error: " + a.join(" ")); origErr(...a); };

// Manually inject the scripts (jsdom doesn't fetch local src= without a resource loader)
const order = [...fs.readFileSync(path.join(WEB,"index.html"),"utf8")
  .matchAll(/<script\s+src="([^"]+)"><\/script>/g)].map(m => m[1]);
// Inject as REAL <script> elements. w.eval() is not equivalent: indirect eval
// scopes let/const to the eval call, so cross-file references break and the
// harness reports failures the browser would never see.
for (const f of order) {
  const el = w.document.createElement("script");
  el.textContent = fs.readFileSync(path.join(WEB, f), "utf8");
  try { w.document.body.appendChild(el); }
  catch (e) { errors.push(`LOAD FAILED ${f}: ${e.name}: ${e.message}`); }
}
w.document.dispatchEvent(new w.Event("DOMContentLoaded", {bubbles:true}));

const G = () => w.eval("typeof GAMES !== \"undefined\" ? GAMES : []");
setTimeout(() => {
  const $ = id => w.document.getElementById(id);
  const val = el => el ? el.options.length : -1;
  console.log("scripts loaded   :", order.join(", "));
  console.log("load errors      :", errors.length ? errors : "none");
  console.log("GAMES registered :", G().length);
  console.log("GameSettings     :", w.eval("typeof GameSettings"), "| GS alias:", w.eval("typeof GS"));
  console.log("exercise options :", val($("exercise-select")));
  console.log("patient options  :", val($("patient-select")));
  console.log("game cards       :", $("game-cards") ? $("game-cards").children.length : "MISSING");
  console.log("#game-settings   :", $("game-settings") ? "present" : "MISSING");

  // exercise every game's init() + a draw, the way openGame would

  const ctx = w.document.createElement("canvas").getContext("2d");
  let bad = [];
  for (const g of G()) {
    try { if (!g.arcade && g.init) g.init(); } catch (e) { bad.push(`${g.id}.init: ${e.message}`); }
  }
  console.log("game init() fails:", bad.length ? bad : "none");

  // per-game settings render for the two wired games
  for (const id of ["balloon_pop","runner"]) {
    const g = G().find(x=>x.id===id);
    const host = $("game-settings");
    try {
      const n = w.eval("GameSettings").render(g, host, ()=>{});
      console.log(`settings ${id.padEnd(12)}: ${n} controls, ${host.children.length} nodes`);
    } catch (e) { console.log(`settings ${id}: FAILED ${e.message}`); }
  }
  const games = G().length, opts = val($("exercise-select")), cards = $("game-cards").children.length;
  const problems = [];
  if (errors.length) problems.push(`${errors.length} load error(s)`);
  if (games < 20) problems.push(`only ${games} games registered`);
  if (opts < 5) problems.push(`exercise dropdown has ${opts} options (backend list did not populate)`);
  if (cards < 20) problems.push(`only ${cards} game cards rendered`);
  if (bad.length) problems.push(`${bad.length} game init() failure(s)`);
  if (problems.length) {
    console.error("\n  [FAIL] " + problems.join("; "));
    process.exit(1);
  }
  console.log("\n  [ok]  shell initialises: " + games + " games, " + opts +
              " exercises, " + cards + " cards, no load errors.");
  process.exit(0);
}, 400);
