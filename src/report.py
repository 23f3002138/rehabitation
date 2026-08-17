"""report.py — clinician-oriented progress reports.

Turns the raw session records into the kind of objective summary a doctor or
physiotherapist reads: active range of motion (AROM) vs the normative value for
the joint, session-to-session progress, left/right symmetry, movement quality
(speed, smoothness), adherence, and compensation — each with a plain-language
interpretation. It supports, but does not replace, clinical judgement.

Clinical references:
  * Normative AROM per joint: AAOS (American Academy of Orthopaedic Surgeons).
  * Limb Symmetry Index (LSI) >= 90% is the common "symmetric" threshold; it is
    one input, not a verdict.
  * Trend labels are gated on the joint's MINIMAL DETECTABLE CHANGE (see
    clinical_metrics.MDC_DEG), not a flat threshold: a difference smaller than
    MDC cannot be distinguished from measurement error.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime

try:
    from intended_use import REPORT_FOOTER as _SCOPE_FOOTER, BANNER as _SCOPE_BANNER
except Exception:                                   # pragma: no cover
    _SCOPE_FOOTER = _SCOPE_BANNER = ""

# AAOS normative active range of motion (degrees) per exercise.
NORMATIVE_ROM = {
    "Elbow Flexion-Extension": 150, "Knee Flexion-Extension": 135,
    "Shoulder Flexion-Extension": 180, "Shoulder Abduction-Adduction": 180,
    "Hip Flexion-Extension": 120, "Hip Abduction-Adduction": 45,
    "Hip Internal-External Rotation": 45, "Neck Flexion-Extension": 45,
    "Neck Lateral Flexion": 45, "Neck Rotation": 60,
}
# Below the joint's minimal detectable change a difference is measurement
# error, not progress. A single flat 5 deg rule for every joint was wrong:
# real MDC is joint- and motion-specific (about 8 deg at the shoulder, 6.3 deg
# for knee flexion), and calling a 5 deg shoulder change "improving" tells a
# clinician something the measurement cannot support.
try:
    from clinical_metrics import mdc_for as _mdc_for
except Exception:                                  # pragma: no cover
    def _mdc_for(_name):
        return 8.0
MEANINGFUL_ROM_DELTA = 5.0   # retained only as a legacy fallback
LSI_TARGET = 90.0            # percent


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _side_of(s):
    if s.get("side"):
        return s["side"]
    note = (s.get("notes") or "")
    if "Side: Left" in note:
        return "Left"
    if "Side: Right" in note:
        return "Right"
    return "Right"


def _trend(delta, exercise_name=None):
    """Trend label, gated on the joint's minimal detectable change.

    Anything inside +/- MDC is reported as stable, because the measurement
    cannot distinguish it from noise.
    """
    mdc = _mdc_for(exercise_name) if exercise_name else MEANINGFUL_ROM_DELTA
    if delta >= mdc:
        return "improving"
    if delta <= -mdc:
        return "declining"
    return "stable"


def _exercise_block(name, sessions):
    """sessions: chronological (oldest first) list of session dicts for one exercise."""
    norm = NORMATIVE_ROM.get(name)
    best = max((_num(s.get("rom")) for s in sessions), default=0.0)
    # Compute the trend on the dominant side so L/R sessions aren't mixed.
    side_counts = {}
    for s in sessions:
        side_counts[_side_of(s)] = side_counts.get(_side_of(s), 0) + 1
    primary = max(side_counts, key=side_counts.get)
    prim = [s for s in sessions if _side_of(s) == primary]
    first, last = prim[0], prim[-1]
    first_rom, last_rom = _num(first.get("rom")), _num(last.get("rom"))
    delta = round(last_rom - first_rom, 1)
    pct_change = round((delta / first_rom * 100.0), 1) if first_rom else 0.0
    pct_norm = round(last_rom / norm * 100.0, 0) if norm else None

    # per-side ROM for symmetry
    by_side = {}
    for s in sessions:
        by_side.setdefault(_side_of(s), []).append(_num(s.get("rom")))
    symmetry = None
    if "Left" in by_side and "Right" in by_side:
        l = max(by_side["Left"]); r = max(by_side["Right"])
        if max(l, r) > 0:
            lsi = round(min(l, r) / max(l, r) * 100.0, 0)
            symmetry = {"lsi": lsi, "left_best": round(l, 1), "right_best": round(r, 1),
                        "symmetric": lsi >= LSI_TARGET}

    valid_pct = round(_num(last.get("success_rate")), 0)
    comp = sum(int(_num(s.get("compensated_reps"))) for s in sessions)

    trend = _trend(delta, name)
    parts = [f"AROM {trend} — {first_rom:.0f}° to {last_rom:.0f}° "
             f"({'+' if delta >= 0 else ''}{delta:.0f}°"
             + (f", {'+' if pct_change >= 0 else ''}{pct_change:.0f}%" if first_rom else "")
             + f") over {len(sessions)} session(s)."]
    if pct_norm is not None:
        parts.append(f"Now {pct_norm:.0f}% of the {norm}° norm.")
    if symmetry:
        parts.append(f"L/R symmetry {symmetry['lsi']:.0f}% "
                     + ("(within target)." if symmetry["symmetric"]
                        else f"(below the {LSI_TARGET:.0f}% target — monitor the weaker side)."))
    if valid_pct < 80:
        parts.append(f"Only {valid_pct:.0f}% of reps met form/ROM — consider an easier difficulty.")
    if comp > 0:
        parts.append(f"{comp} compensated rep(s) logged (trunk lean / hiking).")

    return {
        "exercise": name,
        "primary_side": primary,
        "sessions": len(sessions),
        "date_first": first.get("date_time"), "date_last": last.get("date_time"),
        "normative_rom": norm,
        "rom_first": round(first_rom, 1), "rom_last": round(last_rom, 1),
        "rom_best": round(best, 1), "rom_delta": delta, "rom_pct_change": pct_change,
        "pct_of_norm": pct_norm,
        "reps_last": int(_num(last.get("reps_count"))),
        "valid_pct_last": valid_pct,
        "peak_velocity_last": round(_num(last.get("peak_velocity")), 1),
        "smoothness_last": round(_num(last.get("smoothness")), 2),
        "difficulty_last": last.get("difficulty") or "-",
        "compensated_total": comp,
        "symmetry": symmetry,
        "trend": trend,
        "mdc_deg": round(_mdc_for(name), 1),
        "interpretation": " ".join(parts),
        "series": [{"date": s.get("date_time"), "rom": round(_num(s.get("rom")), 1),
                    "reps": int(_num(s.get("reps_count"))),
                    "valid_pct": round(_num(s.get("success_rate")), 0),
                    "difficulty": s.get("difficulty") or "-",
                    "side": _side_of(s)} for s in sessions],
    }


def build_patient_report(db, patient_id):
    patient = next((p for p in db.get_all_patients()
                    if p["patient_id"] == patient_id), None)
    sessions = sorted(db.get_patient_sessions(patient_id),
                      key=lambda s: s.get("session_id", 0))  # chronological

    by_ex = {}
    for s in sessions:
        # Whole-body arcade sessions have no single joint angle, so they carry
        # no ROM/trend data and are excluded from the per-exercise blocks.
        if s.get("exercise_name") in ("Free Movement", "Endless Runner"):
            continue
        by_ex.setdefault(s["exercise_name"], []).append(s)

    exercises = [_exercise_block(name, ss) for name, ss in sorted(by_ex.items())]

    total_reps = sum(int(_num(s.get("reps_count"))) for s in sessions)
    improving = sum(1 for e in exercises if e["trend"] == "improving")
    dates = [s.get("date_time") for s in sessions if s.get("date_time")]
    overall = "No exercise sessions recorded yet."
    if exercises:
        overall = (f"{len(exercises)} exercise(s) across {len(sessions)} session(s); "
                   f"{improving} improving. Total {total_reps} reps logged.")

    return {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "patient": (f"{patient['first_name']} {patient['last_name']}" if patient else f"Patient {patient_id}"),
        "patient_id": patient_id,
        "session_count": len(sessions),
        "date_range": [dates[0], dates[-1]] if dates else None,
        "overall": overall,
        "exercises": exercises,
        "disclaimer": _SCOPE_FOOTER or "Objective data to support — not replace — clinical judgement.",
        "scope_banner": _SCOPE_BANNER,
    }


def report_to_csv(report):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Clinical progress report"])
    w.writerow(["Patient", report["patient"]])
    w.writerow(["Generated", report["generated"]])
    w.writerow(["Sessions", report["session_count"]])
    w.writerow(["Summary", report["overall"]])
    w.writerow([])
    w.writerow(["Exercise", "Sessions", "ROM first", "ROM last", "ROM best",
                "Change deg", "Change %", "% of norm", "Norm", "Trend",
                "Reps last", "Valid % last", "Peak vel", "Smoothness",
                "Difficulty", "L/R symmetry %", "Interpretation"])
    for e in report["exercises"]:
        w.writerow([e["exercise"], e["sessions"], e["rom_first"], e["rom_last"],
                    e["rom_best"], e["rom_delta"], e["rom_pct_change"],
                    e["pct_of_norm"], e["normative_rom"], e["trend"],
                    e["reps_last"], e["valid_pct_last"], e["peak_velocity_last"],
                    e["smoothness_last"], e["difficulty_last"],
                    (e["symmetry"]["lsi"] if e["symmetry"] else ""), e["interpretation"]])
    return out.getvalue()
