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
/**
 * Session-over-session ROM trend, with the joint's MINIMAL DETECTABLE CHANGE
 * drawn as a shaded band around the first session.
 *
 * The band is the whole point. Without it a clinician sees a rising line and
 * concludes the patient improved, when the rise may be entirely inside
 * goniometric measurement error (5-10 deg depending on the joint). Anything
 * that stays inside the grey band is NOT a demonstrable change.
 */
function sparkline(series, mdc) {
  const roms = series.map(s => s.rom);
  if (roms.length < 2) return "";
  const w = 420, h = 132, L = 40, R = 12, T = 12, B = 26;
  const pw = w - L - R, ph = h - T - B;

  const base = roms[0];
  const band = mdc || 8;
  let mn = Math.min(...roms, base - band * 1.3);
  let mx = Math.max(...roms, base + band * 1.3);
  const rng = (mx - mn) || 1;
  const X = i => L + pw * (i / (series.length - 1));
  const Y = v => T + ph * (1 - (v - mn) / rng);

  const pts = series.map((s, i) => `${X(i).toFixed(1)},${Y(s.rom).toFixed(1)}`).join(" ");
  const last = series[series.length - 1];
  const delta = +(last.rom - base).toFixed(1);
  const real = Math.abs(delta) >= band;

  return `<svg class="spark" width="${w}" height="${h}" role="img"
      aria-label="Range of motion per session">
    <rect x="${L}" y="${T}" width="${pw}" height="${ph}" fill="#fbfdff" stroke="#dbe4ef"/>
    <!-- measurement-error band around the first session -->
    <rect x="${L}" y="${Y(base + band).toFixed(1)}" width="${pw}"
          height="${(Y(base - band) - Y(base + band)).toFixed(1)}"
          fill="#94a3b8" fill-opacity=".16"/>
    <line x1="${L}" y1="${Y(base).toFixed(1)}" x2="${L + pw}" y2="${Y(base).toFixed(1)}"
          stroke="#94a3b8" stroke-dasharray="5 4"/>
    <text x="${L + pw - 4}" y="${(Y(base + band) - 4).toFixed(1)}" text-anchor="end"
          style="font-size:9px;fill:#64748b">measurement error ±${band}°</text>
    <polyline fill="none" stroke="#0e7490" stroke-width="2.5" points="${pts}"/>
    ${series.map((s, i) => `<circle cx="${X(i).toFixed(1)}" cy="${Y(s.rom).toFixed(1)}" r="3.5"
        fill="${Math.abs(s.rom - base) >= band ? "#0e7490" : "#94a3b8"}"/>`).join("")}
    <text x="${L - 6}" y="${Y(mx).toFixed(1)}" text-anchor="end" style="font-size:9px;fill:#94a3b8">${mx.toFixed(0)}°</text>
    <text x="${L - 6}" y="${Y(mn).toFixed(1)}" text-anchor="end" style="font-size:9px;fill:#94a3b8">${mn.toFixed(0)}°</text>
    <text x="${L}" y="${h - 8}" style="font-size:9px;fill:#94a3b8">first</text>
    <text x="${L + pw}" y="${h - 8}" text-anchor="end" style="font-size:9px;fill:#94a3b8">latest</text>
  </svg>
  <div style="font-size:11px;color:#5b6b7c">
    ROM per session — latest <b>${last.rom}°</b>, change ${delta >= 0 ? "+" : ""}${delta}°.
    <b style="color:${real ? "#158a4f" : "#8a6d1f"}">
      ${real ? "Exceeds" : "Within"} the ±${band}° measurement error${real ? "" : " — not a demonstrable change"}.</b>
  </div>`;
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
    ${sparkline(e.series, e.mdc_deg)}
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
