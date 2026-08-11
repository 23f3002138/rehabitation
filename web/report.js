/* report.js — renders the clinician progress report from /api/report/<id>. */
const $ = (id) => document.getElementById(id);
const api = (p) => fetch(p).then(r => r.json());
let currentId = null;

async function loadPatients() {
  let ps = [];
  try { ps = await api("/api/patients"); } catch (e) {}
  $("patient").innerHTML = '<option value="">— choose —</option>' +
    (ps || []).map(p => `<option value="${p.patient_id}">${p.first_name} ${p.last_name}</option>`).join("");
  // deep-link ?patient=ID
  const q = new URLSearchParams(location.search).get("patient");
  if (q) { $("patient").value = q; load(q); }
}

function badge(trend) {
  return `<span class="badge b-${trend}">${trend}</span>`;
}
function sparkline(series) {
  const roms = series.map(s => s.rom);
  if (roms.length < 2) return "";
  const w = 260, h = 44, pad = 4;
  const mn = Math.min(...roms), mx = Math.max(...roms), rng = (mx - mn) || 1;
  const pts = series.map((s, i) => {
    const x = pad + (w - 2 * pad) * (i / (series.length - 1));
    const y = h - pad - (h - 2 * pad) * ((s.rom - mn) / rng);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  const last = series[series.length - 1];
  return `<svg class="spark" width="${w}" height="${h}">
    <polyline fill="none" stroke="#0e7490" stroke-width="2" points="${pts}"/>
    ${series.map((s,i)=>{const x=pad+(w-2*pad)*(i/(series.length-1));const y=h-pad-(h-2*pad)*((s.rom-mn)/rng);return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.5" fill="#0e7490"/>`;}).join("")}
  </svg><div style="font-size:11px;color:#5b6b7c">ROM per session (° ) — latest ${last.rom}°</div>`;
}

function exerciseCard(e) {
  const sym = e.symmetry
    ? `<div class="chip"><div class="k">L/R SYMMETRY</div><div class="v" style="color:${e.symmetry.symmetric ? "#158a4f" : "#c02b3a"}">${e.symmetry.lsi}%</div></div>`
    : "";
  const normPct = e.pct_of_norm != null ? e.pct_of_norm : 0;
  return `<div class="ex">
    <h3>${e.exercise} ${badge(e.trend)} <span class="side">· primary: ${e.primary_side} · ${e.sessions} session(s)</span></h3>
    <div class="chips">
      <div class="chip"><div class="k">ROM NOW</div><div class="v">${e.rom_last}°</div></div>
      <div class="chip"><div class="k">CHANGE</div><div class="v">${e.rom_delta >= 0 ? "+" : ""}${e.rom_delta}°</div></div>
      <div class="chip"><div class="k">BEST</div><div class="v">${e.rom_best}°</div></div>
      <div class="chip"><div class="k">% OF NORM (${e.normative_rom}°)</div><div class="v">${normPct}%</div>
        <div class="normbar"><i style="width:${Math.min(100, normPct)}%"></i></div></div>
      <div class="chip"><div class="k">REPS</div><div class="v">${e.reps_last}</div></div>
      <div class="chip"><div class="k">VALID</div><div class="v">${e.valid_pct_last}%</div></div>
      <div class="chip"><div class="k">DIFFICULTY</div><div class="v" style="font-size:14px">${e.difficulty_last}</div></div>
      ${sym}
    </div>
    ${sparkline(e.series)}
    <p class="interp">${e.interpretation}</p>
  </div>`;
}

async function load(id) {
  currentId = id;
  if (!id) { $("sheet").innerHTML = '<p style="color:#5b6b7c">Select a patient.</p>'; return; }
  const r = await api("/api/report/" + id);
  if (r.error) { $("sheet").innerHTML = `<p>${r.error}</p>`; return; }
  const range = r.date_range ? `${r.date_range[0]} → ${r.date_range[1]}` : "—";
  $("sheet").innerHTML = `
    <div class="rep-head">
      <div><h2>${r.patient}</h2><div class="side">Physical rehabilitation · progress report</div></div>
      <div class="meta">Generated ${r.generated}<br>Sessions: ${r.session_count}<br>${range}</div>
    </div>
    <div class="overall"><b>Summary.</b> ${r.overall}</div>
    ${r.exercises.map(exerciseCard).join("") || '<p style="color:#5b6b7c">No exercise sessions recorded yet.</p>'}
    <div class="foot">${r.disclaimer} Normative ROM: AAOS. Symmetry target: Limb Symmetry Index ≥ 90%.</div>`;
}

$("patient").addEventListener("change", (e) => load(e.target.value));
$("print").addEventListener("click", () => window.print());
$("csv").addEventListener("click", () => { if (currentId) location.href = "/api/report/" + currentId + "/csv"; });
window.addEventListener("DOMContentLoaded", loadPatients);
