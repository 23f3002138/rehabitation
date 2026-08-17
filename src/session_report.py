"""
session_report.py — per-session clinical report.

Turns one recorded session into a document a doctor or physiotherapist can
actually read and act on. Where report.py answers "is this patient improving
across weeks?", this answers "what exactly happened in this session, and can I
trust the measurement?"

Everything is derived from data the engine recorded live:
  * frame_log  — per frame: timestamp, measured angle, rep count, detector
                 phase, compensation warning, and how many of THIS exercise's
                 required joints were visible
  * joint_log  — per frame per joint: 3D coordinates in metres
  * rep_history— per repetition: peak angle, ROM, velocity, smoothness, errors

Only the joints that actually measure the exercise are reported. A knee report
does not show the neck. That mapping comes from exercises.measurement_joints().

Output is a single self-contained HTML file (no CDN, no JS libraries, no
images) with an inline SVG chart, so it opens on any clinic PC, prints
correctly, and can be saved to PDF from the browser.

Clinical references
  * Normative active ROM per joint: AAOS.
  * Tracking-quality thresholds below are engineering confidence bands for the
    Kinect skeleton, not a clinical standard - they qualify the measurement,
    they do not diagnose.
"""
from __future__ import annotations

import csv
import html
import math
import os
from datetime import datetime

import exercises as EX
import intended_use as IU

# AAOS normative active range of motion (degrees).
NORMATIVE_ROM = {
    "Elbow Flexion-Extension": 150, "Knee Flexion-Extension": 135,
    "Shoulder Flexion-Extension": 180, "Shoulder Abduction-Adduction": 180,
    "Hip Flexion-Extension": 120, "Hip Abduction-Adduction": 45,
    "Hip Internal-External Rotation": 45, "Neck Flexion-Extension": 45,
    "Neck Lateral Flexion": 45, "Neck Rotation": 60,
    "Trunk Flexion (Sit-Up)": 90,
    # Full knee extension when standing tall.
    "Sit-to-Stand": 180,
}

# What the normative value should be compared AGAINST, per exercise.
#
#   "rom"  - the active range travelled. Right for ROM exercises, where the
#            question is how much movement the joint has.
#   "peak" - the extreme reached. Right for functional transfers, where the
#            question is whether the patient got all the way there.
#
# Sit-to-Stand is the case that forced this. The knee travels ~90 deg (about
# 90 seated to about 180 standing), so scoring its ROM against a 180 deg knee
# norm reports ~49% and flags a perfectly normal chair rise as a red failure.
# The clinically meaningful question is whether the knee reached full
# extension at the top, which is a peak comparison.
NORM_BASIS_BY_EXERCISE = {
    "Sit-to-Stand": "peak",
}

# Functional full knee extension standing, rather than the 180 deg anatomical
# maximum, so a normal stand reads as ~100% instead of always falling short.
NORMATIVE_ROM["Sit-to-Stand"] = 175

# Fraction of frames a joint must be visible before we trust the measurement.
TRACK_GOOD = 0.95
TRACK_FAIR = 0.80

# Games with no measurable joint angle — reported on activity, not ROM.
WHOLE_BODY_EXERCISES = (
    "Free Movement", "Endless Runner", "Balance Control", "Jump Training",
)


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def _frames_by_seq(joint_log):
    """joint_log rows -> {seq: {joint_name: (x, y, z)}}"""
    frames = {}
    for seq, ts, name, x, y, z in joint_log:
        frames.setdefault(seq, {})[name] = (x, y, z)
    return frames


def joint_tracking_quality(joint_log, exercise, side):
    """Per-joint visibility over the session, for THIS exercise's joints only.

    A joint that dropped out for a third of the session makes the angle
    unreliable, and the clinician needs to see that rather than trust a clean
    looking number.
    """
    primary, supporting = EX.measurement_joint_names(exercise, side)
    # (stream_name, display_name, role) — the stream name is what the log uses.
    wanted = ([(s, d, "primary") for s, d in primary] +
              [(s, d, "supporting") for s, d in supporting])
    if not wanted:
        return []

    frames = _frames_by_seq(joint_log)
    total = len(frames) or 1
    seen = {sn: 0 for sn, _, _ in wanted}
    for f in frames.values():
        for sn, _, _ in wanted:
            if sn in f:
                seen[sn] += 1

    out = []
    for sn, disp, role in wanted:
        pct = seen[sn] / total
        grade = "good" if pct >= TRACK_GOOD else "fair" if pct >= TRACK_FAIR else "poor"
        out.append({"joint": disp, "role": role,
                    "tracked_pct": round(pct * 100, 1), "grade": grade})
    return out


def angle_series(frame_log):
    """(times, angles) with untracked frames dropped."""
    ts, ang = [], []
    for r in frame_log:
        if r.get("angle") is not None:
            ts.append(r["t"])
            ang.append(r["angle"])
    return ts, ang


def rep_markers(frame_log):
    """Timestamps at which the rep counter incremented."""
    marks, last = [], 0
    for r in frame_log:
        n = r.get("reps", 0)
        if n > last:
            marks.append({"t": r["t"], "n": n})
            last = n
    return marks


def compensation_events(frame_log, min_gap=1.0):
    """Distinct compensation//form warnings with the time they started.

    Consecutive frames carrying the same warning are collapsed into one event
    so a 2-second lean does not appear as sixty separate incidents.
    """
    events, prev_msg, prev_t = [], "", -99.0
    for r in frame_log:
        msg = (r.get("warning") or "").strip()
        if not msg:
            prev_msg = ""
            continue
        if msg != prev_msg or (r["t"] - prev_t) > min_gap:
            events.append({"t": r["t"], "message": msg, "frames": 1})
        else:
            events[-1]["frames"] += 1
        prev_msg, prev_t = msg, r["t"]
    for e in events:
        e["duration_s"] = round(e["frames"] / 30.0, 1)
    return events


def tracking_gaps(frame_log):
    """Fraction of frames where the exercise's required joints were incomplete."""
    if not frame_log:
        return 0.0, 0
    bad = sum(1 for r in frame_log
              if r.get("req_total", 0) and r.get("req_tracked", 0) < r["req_total"])
    return round(bad / len(frame_log) * 100, 1), bad


def analyse(session, frame_log, joint_log, rep_history):
    """Everything the report needs, computed once."""
    exercise = session.get("exercise", "")
    side = session.get("side", "Right")
    target = float(session.get("target") or 0)

    ts, ang = angle_series(frame_log)
    reps = rep_markers(frame_log)
    comps = compensation_events(frame_log)
    quality = joint_tracking_quality(joint_log, exercise, side)
    gap_pct, gap_frames = tracking_gaps(frame_log)

    peak = max(ang) if ang else 0.0
    trough = min(ang) if ang else 0.0
    rom = peak - trough
    norm = NORMATIVE_ROM.get(exercise)

    # ---- direction-aware "what did the patient actually achieve" ----------
    # This must NOT be a naive max(). For a 'decrease' exercise such as elbow
    # or knee flexion the angle STARTS at ~180 deg (limb straight) and the
    # achievement is how far it came DOWN. Reporting the maximum there would
    # tell a clinician the patient hit 180 deg and "exceeded" a 50 deg target,
    # when 180 deg is simply the resting position and nothing was achieved.
    cfg = EX.EXERCISES.get(exercise, {})
    direction = cfg.get("direction", "increase")
    start_angle = float(cfg.get("start_angle") or 0)

    # `excursion` is the observed active range of motion (max - min). That is
    # precisely what the AAOS normative figures describe, and unlike measuring
    # from the configured start_angle it does not depend on an arbitrary
    # detector threshold.
    if direction == "decrease":
        achieved = trough                              # deepest flexion reached
        achieved_label = "Deepest flexion angle"
        excursion = rom
        excursion_label = "Active range of motion"
        met_target = bool(target) and trough <= target
        norm_basis = excursion                         # compare the full range
    elif direction in ("bidirectional", "sweep"):
        achieved = max(abs(peak), abs(trough))
        achieved_label = "Largest deviation (per side)"
        excursion = rom
        excursion_label = "Total excursion (both sides)"
        met_target = bool(target) and peak >= target and -trough >= target
        # AAOS neck values are quoted PER SIDE (60 deg of rotation means 60 deg
        # each way), so the both-sides total must not be compared against them —
        # that reads as ~200% and looks like superhuman range.
        norm_basis = achieved
    else:                                              # 'increase'
        achieved = peak
        achieved_label = "Peak angle reached"
        excursion = rom
        excursion_label = "Active range of motion"
        met_target = bool(target) and peak >= target
        norm_basis = excursion

    # Functional transfers are scored on reaching the end position, not on how
    # much range they happened to travel (see NORM_BASIS_BY_EXERCISE).
    norm_note = ("per side" if direction in ("bidirectional", "sweep")
                 else "full range")
    if NORM_BASIS_BY_EXERCISE.get(exercise) == "peak":
        norm_basis = achieved
        norm_note = "full extension"
    pct_norm = round(norm_basis / norm * 100, 1) if norm else None

    # For sweep/bidirectional exercises each side is clinically separate.
    side_detail = None
    if direction in ("bidirectional", "sweep"):
        side_detail = {"positive": round(peak, 1), "negative": round(trough, 1)}

    valid = sum(1 for r in rep_history if r.get("is_successful"))
    compensated = sum(1 for r in rep_history if r.get("is_compensated"))

    worst = min((q["tracked_pct"] for q in quality), default=100.0)

    # Published movement-quality metrics, aggregated across repetitions.
    try:
        import clinical_metrics as CM
        quality_metrics = CM.summarise_reps(rep_history)
        mdc = CM.mdc_for(exercise)
    except Exception:
        quality_metrics, mdc = {}, 8.0

    # Bilateral summary, when the session recorded per-side angles.
    bilateral = None
    lefts = [r["angleLeft"] for r in frame_log if r.get("angleLeft") is not None]
    rights = [r["angleRight"] for r in frame_log if r.get("angleRight") is not None]
    if lefts and rights:
        # "Peak" means furthest through the movement, which for a decrease
        # exercise is the MINIMUM angle.
        pick = min if EX.EXERCISES.get(exercise, {}).get("direction") == "decrease" else max
        lp, rp = pick(lefts), pick(rights)
        hi, lo = max(abs(lp), abs(rp)), min(abs(lp), abs(rp))
        bilateral = {
            "left_peak": round(lp, 1), "right_peak": round(rp, 1),
            "symmetry_pct": round(lo / hi * 100, 1) if hi > 1e-6 else 100.0,
        }

    return {
        "exercise": exercise, "side": side, "target": target,
        "definition": EX.angle_definition(exercise, side),
        "times": ts, "angles": ang, "reps": reps,
        "compensations": comps, "quality": quality,
        "gap_pct": gap_pct, "gap_frames": gap_frames,
        "peak": round(peak, 1), "trough": round(trough, 1), "rom": round(rom, 1),
        "direction": direction, "start_angle": start_angle,
        "achieved": round(achieved, 1), "achieved_label": achieved_label,
        "excursion": round(excursion, 1), "excursion_label": excursion_label,
        "met_target": met_target, "side_detail": side_detail,
        "norm_basis": round(norm_basis, 1), "norm_note": norm_note,
        "bilateral": bilateral,
        "quality_metrics": quality_metrics, "mdc": mdc,
        "normative": norm, "pct_normative": pct_norm,
        "n_reps": len(rep_history), "valid_reps": valid,
        "compensated_reps": compensated,
        "rep_history": rep_history,
        "duration": round(ts[-1], 1) if ts else 0.0,
        "frames": len(frame_log),
        "worst_tracking": worst,
    }


# ---------------------------------------------------------------------------
# Whole-body sessions (Free Movement / Endless Runner)
#
# These games have no single joint angle, so the angle-based report above would
# render an empty chart and conclude "nothing measurable" — technically true
# and clinically useless. They DO measure real things: how far and how
# symmetrically the patient reached, how much they swayed, and (for the runner)
# how many trunk-lean / jump / squat movements they performed.
# ---------------------------------------------------------------------------
LSI_TARGET = 90.0        # Limb Symmetry Index >= 90% is the common threshold


def _path_and_envelope(frames, name):
    """(path length in m, {w,h,d} bounding box in m) for one joint."""
    pts = [f[name] for f in frames if name in f]
    if len(pts) < 2:
        return 0.0, None
    path = 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if d < 0.30:                       # ignore tracking jumps
            path += d
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; zs = [p[2] for p in pts]
    return path, {"w": max(xs) - min(xs), "h": max(ys) - min(ys),
                  "d": max(zs) - min(zs)}


def analyse_wholebody(session, frame_log, joint_log):
    """Metrics for a game with no joint angle."""
    exercise = session.get("exercise", "")
    frames_by_seq = _frames_by_seq(joint_log)
    seqs = sorted(frames_by_seq)
    frames = [frames_by_seq[q] for q in seqs]

    pathL, envL = _path_and_envelope(frames, "WristLeft")
    pathR, envR = _path_and_envelope(frames, "WristRight")

    # Limb Symmetry Index on distance travelled by each hand.
    lsi = None
    if pathL > 0.05 and pathR > 0.05:
        lsi = round(min(pathL, pathR) / max(pathL, pathR) * 100, 1)

    # Medio-lateral sway of an approximate centre of mass.
    COM_W = {"SpineBase": 0.30, "SpineMid": 0.25, "SpineShoulder": 0.15,
             "HipLeft": 0.15, "HipRight": 0.15}
    com_x = []
    for f in frames:
        num = tot = 0.0
        for n, w in COM_W.items():
            if n in f:
                num += f[n][0] * w; tot += w
        if tot:
            com_x.append(num / tot)
    sway_cm = round((max(com_x) - min(com_x)) * 100, 1) if len(com_x) > 5 else 0.0

    # Gesture activity — prefer rising-edge flags logged by MotionTracker
    # (accurate for Plus games); fall back to level-edge counting for older logs.
    jumps = crouches = lane_changes = holds = scarecrows = 0
    prev_j = prev_c = False
    prev_lane = 0
    leans = []
    for r in frame_log:
        if "jumpEdge" in r or "crouchEdge" in r:
            if r.get("jumpEdge"):
                jumps += 1
            if r.get("crouchEdge"):
                crouches += 1
        else:
            j, c = bool(r.get("jump")), bool(r.get("crouch"))
            if j and not prev_j:
                jumps += 1
            if c and not prev_c:
                crouches += 1
            prev_j, prev_c = j, c
        if r.get("holdReady"):
            holds += 1
        if r.get("scarecrowReady"):
            scarecrows += 1
        ln = r.get("lane", 0)
        if ln != prev_lane:
            lane_changes += 1
            prev_lane = ln
        if r.get("lean") is not None:
            leans.append(r["lean"])

    times = [r["t"] for r in frame_log]
    gap_pct, _ = tracking_gaps(frame_log)
    quality = joint_tracking_quality(joint_log, exercise, session.get("side", "Right"))
    gm = session.get("game_metrics") or {}

    return {
        "whole_body": True,
        "exercise": exercise, "side": session.get("side", "Right"),
        "game": session.get("game") or "",
        "game_metrics": gm,
        "definition": EX.angle_definition(exercise, session.get("side", "Right")),
        "frames": len(frame_log),
        "duration": round(times[-1], 1) if times else 0.0,
        "path_left_m": round(pathL, 2), "path_right_m": round(pathR, 2),
        "env_left": envL, "env_right": envR,
        "lsi": lsi, "sway_cm": sway_cm,
        "jumps": jumps, "crouches": crouches, "lane_changes": lane_changes,
        "holds": holds, "scarecrows": scarecrows,
        "lean_min": round(min(leans), 1) if leans else None,
        "lean_max": round(max(leans), 1) if leans else None,
        "leans": leans, "times": times,
        "quality": quality, "gap_pct": gap_pct,
        "worst_tracking": min((q["tracked_pct"] for q in quality), default=100.0),
        "overhead_left": _overhead_fraction(frames, "WristLeft"),
        "overhead_right": _overhead_fraction(frames, "WristRight"),
    }


def _overhead_fraction(frames, wrist):
    n = tot = 0
    for f in frames:
        if wrist in f and "SpineShoulder" in f:
            tot += 1
            if f[wrist][1] > f["SpineShoulder"][1]:
                n += 1
    return round(n / tot * 100, 1) if tot else 0.0


def interpret_wholebody(a):
    out = []
    if not a["frames"]:
        return [("warn", "No motion was recorded for this session.")]

    if a["lsi"] is not None:
        band = "good" if a["lsi"] >= LSI_TARGET else "warn" if a["lsi"] >= 75 else "bad"
        out.append((band, f"Limb Symmetry Index {a['lsi']}% "
                          f"(left hand travelled {a['path_left_m']} m, right "
                          f"{a['path_right_m']} m). The usual symmetry threshold "
                          f"is {LSI_TARGET:.0f}%."))
    elif a["path_left_m"] or a["path_right_m"]:
        moved = "left" if a["path_left_m"] > a["path_right_m"] else "right"
        out.append(("warn", f"Only the {moved} hand moved meaningfully — the other "
                            f"side was not used, so no symmetry index can be given."))

    for side, env, key in (("Left", a["env_left"], "overhead_left"),
                           ("Right", a["env_right"], "overhead_right")):
        if env:
            out.append(("good", f"{side} hand explored a workspace of "
                                f"{env['w']:.2f} m across x {env['h']:.2f} m high, "
                                f"with {a[key]:.0f}% of frames above shoulder height."))

    if a["sway_cm"]:
        band = "good" if a["sway_cm"] < 12 else "warn" if a["sway_cm"] < 25 else "bad"
        out.append((band, f"Medio-lateral centre-of-mass sway was {a['sway_cm']} cm "
                          f"over the session — an indication of postural stability "
                          f"during the task, not a balance test."))

    if a["jumps"] or a["crouches"] or a["lane_changes"] or a.get("holds") or a.get("scarecrows"):
        out.append(("good", f"Whole-body movements performed: {a['jumps']} jumps, "
                            f"{a['crouches']} squats, {a['lane_changes']} trunk "
                            f"lean transitions"
                            + (f", {a['holds']} end-range holds" if a.get("holds") else "")
                            + (f", {a['scarecrows']} bilateral holds" if a.get("scarecrows") else "")
                            + "."))
    if a["lean_min"] is not None:
        out.append(("good", f"Lateral trunk lean ranged {a['lean_min']}° to "
                            f"{a['lean_max']}° (negative = left, positive = right)."))

    gm = a.get("game_metrics") or {}
    if gm:
        hits = gm.get("hits")
        acc = gm.get("accuracy")
        kind = gm.get("score_kind") or "task successes"
        if hits is not None:
            msg = f"Game task '{kind}': {hits} successes"
            if acc is not None:
                msg += f" ({acc * 100:.0f}% accuracy)"
            if gm.get("falls") is not None:
                msg += f", {gm['falls']} balance losses"
            if gm.get("distance_m") is not None:
                msg += f", distance {gm['distance_m']} m"
            if gm.get("altitude_m") is not None:
                msg += f", altitude {gm['altitude_m']} m"
            out.append(("good", msg + "."))

    if a["worst_tracking"] < TRACK_FAIR * 100:
        out.append(("bad", f"Measurement confidence is LOW: a required joint was "
                           f"visible for only {a['worst_tracking']}% of frames."))
    else:
        out.append(("good", "Joint tracking was complete enough to trust these "
                            "measurements."))

    out.append(("warn", "This is a whole-body activity session. It has no single "
                        "joint angle and therefore no range-of-motion or "
                        "repetition-quality figures — use a targeted exercise "
                        "game for ROM assessment."))
    return out


def wholebody_chart_svg(a, w=980, h=300):
    """The chart must match the task.

    Endless Runner / Balance Control are trunk-control tasks → lean trace.
    Jump Training → lean is incidental; show jump/crouch event markers on a
    simple activity timeline when lean data is sparse.
    Reaching games → reach envelopes.
    """
    is_lean_task = a["exercise"] in ("Endless Runner", "Balance Control")
    if is_lean_task and a["leans"] and len(a["leans"]) > 5:
        ts, vals = a["times"][:len(a["leans"])], a["leans"]
        L, R, T, B = 62, 22, 22, 40
        pw, ph = w - L - R, h - T - B
        t0, t1 = ts[0], ts[-1]; span = (t1 - t0) or 1
        lim = max(30.0, max(abs(min(vals)), abs(max(vals))) * 1.15)
        X = lambda t: L + (t - t0) / span * pw
        Y = lambda v: T + (lim - v) / (2 * lim) * ph
        p = [f'<svg viewBox="0 0 {w} {h}" class="chart" '
             f'xmlns="http://www.w3.org/2000/svg" role="img" '
             f'aria-label="Trunk lean over time">']
        p.append(f'<rect x="{L}" y="{T}" width="{pw}" height="{ph}" '
                 f'fill="#fbfdff" stroke="#dbe4ef"/>')
        for v in (-lim, -lim / 2, 0, lim / 2, lim):
            y = Y(v)
            p.append(f'<line x1="{L}" y1="{y:.1f}" x2="{L+pw}" y2="{y:.1f}" '
                     f'stroke="{"#cbd5e1" if v == 0 else "#eef3f9"}"/>')
            p.append(f'<text x="{L-10}" y="{y+4:.1f}" text-anchor="end" '
                     f'class="ax">{v:.0f}°</text>')
        # lane thresholds
        for v, lbl in ((12, "lean right"), (-12, "lean left")):
            if abs(v) < lim:
                y = Y(v)
                p.append(f'<line x1="{L}" y1="{y:.1f}" x2="{L+pw}" y2="{y:.1f}" '
                         f'stroke="#f59e0b" stroke-width="1.6" stroke-dasharray="6 5"/>')
                p.append(f'<text x="{L+pw-6}" y="{y-6:.1f}" text-anchor="end" '
                         f'class="tgt">{lbl}</text>')
        pts = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in zip(ts, vals))
        p.append(f'<polyline points="{pts}" fill="none" stroke="#2563eb" '
                 f'stroke-width="2"/>')
        p.append(f'<text x="16" y="{T+ph/2:.0f}" class="axt" '
                 f'transform="rotate(-90 16 {T+ph/2:.0f})">trunk lean (deg)</text>')
        p.append("</svg>")
        return "".join(p)

    # No lean trace (reaching games): show the two reach envelopes to scale.
    if not (a["env_left"] or a["env_right"]):
        return '<div class="empty">No hand movement was recorded.</div>'
    scale = 260
    cx, cy = w / 2, h / 2 + 20
    p = [f'<svg viewBox="0 0 {w} {h}" class="chart" '
         f'xmlns="http://www.w3.org/2000/svg" role="img" '
         f'aria-label="Reach envelope per hand">']
    p.append(f'<line x1="{cx}" y1="{T if (T:=20) else 20}" x2="{cx}" y2="{h-16}" '
             f'stroke="#cbd5e1" stroke-dasharray="4 4"/>')
    for env, col, lbl, sign in ((a["env_left"], "#2563eb", "LEFT", -1),
                                (a["env_right"], "#dc2626", "RIGHT", 1)):
        if not env:
            continue
        bw, bh = env["w"] * scale, env["h"] * scale
        x = cx + (sign * 14) - (bw / 2 if sign < 0 else 0) + (sign < 0 and -bw / 2 or 0)
        x = cx + sign * 18 + (0 if sign > 0 else -bw)
        y = cy - bh / 2
        p.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
                 f'fill="{col}" fill-opacity=".10" stroke="{col}" stroke-width="2"/>')
        p.append(f'<text x="{x + bw/2:.1f}" y="{y-8:.1f}" text-anchor="middle" '
                 f'class="pk" fill="{col}">{lbl} {env["w"]:.2f}×{env["h"]:.2f} m</text>')
    p.append(f'<text x="{cx:.0f}" y="{h-4}" text-anchor="middle" class="ax">'
             f'reach envelope explored by each hand (to scale)</text>')
    p.append("</svg>")
    return "".join(p)


def render_wholebody_html(session, a, notes):
    ex = _esc(a["exercise"])
    when = session.get("date_time") or datetime.now().strftime("%Y-%m-%d %H:%M")
    patient = session.get("patient") or "(not recorded)"
    band = ("bad" if a["worst_tracking"] < TRACK_FAIR * 100 else
            "warn" if a["gap_pct"] > 10 else "good")
    gm = a.get("game_metrics") or {}
    game_lbl = _esc(a.get("game") or a["exercise"])

    kpi = [
        ("Hand path L / R", f"{a['path_left_m']:.1f} / {a['path_right_m']:.1f} m"),
        ("Limb symmetry", f"{a['lsi']:.0f}%" if a["lsi"] is not None else "—"),
        ("CoM sway (ML)", f"{a['sway_cm']:.0f} cm"),
        ("Whole-body moves",
         f"{a['jumps'] + a['crouches'] + a['lane_changes'] + a.get('holds', 0)}"),
        ("Duration", f"{a['duration']:.0f}s"),
    ]
    if gm.get("hits") is not None:
        kpi.insert(0, ("Task successes", str(gm["hits"])))
    if gm.get("accuracy") is not None:
        kpi.insert(1, ("Task accuracy", f"{float(gm['accuracy']) * 100:.0f}%"))

    q_rows = "".join(
        f"<tr><td>{_esc(q['joint'])}</td>"
        f"<td><span class='pill p-{q['role']}'>{q['role']}</span></td>"
        f"<td class='num'>{q['tracked_pct']:.1f}%</td>"
        f"<td><span class='pill p-{q['grade']}'>{q['grade'].upper()}</span></td></tr>"
        for q in a["quality"]) or "<tr><td colspan='4'>—</td></tr>"

    act_rows = "".join(
        f"<tr><td>{k}</td><td class='num'>{v}</td></tr>" for k, v in [
            ("Jumps (hip rise)", a["jumps"]),
            ("Squats / crouches", a["crouches"]),
            ("Trunk-lean transitions", a["lane_changes"]),
            ("End-range holds", a.get("holds", 0)),
            ("Bilateral holds", a.get("scarecrows", 0)),
            ("Lean range", f"{a['lean_min']}° to {a['lean_max']}°"
                           if a["lean_min"] is not None else "—"),
            ("Left hand above shoulder", f"{a['overhead_left']:.0f}% of frames"),
            ("Right hand above shoulder", f"{a['overhead_right']:.0f}% of frames"),
        ])

    gm_rows = ""
    if gm:
        pairs = [(k, v) for k, v in gm.items()
                 if k != "score_kind" and v is not None]
        if pairs:
            gm_rows = (
                "<h2>Game task metrics</h2><table>"
                "<thead><tr><th>Measure</th><th class='num'>Value</th></tr></thead>"
                "<tbody>"
                + "".join(
                    f"<tr><td>{_esc(k)}</td><td class='num'>{_esc(v)}</td></tr>"
                    for k, v in pairs)
                + "</tbody></table>")

    notes_html = "".join(f"<div class='note {k}'>{_esc(t)}</div>" for k, t in notes)

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Session Report — {ex} — {_esc(when)}</title><style>{CSS}</style></head>
<body>
<div class="tools">
  <button class="pri" onclick="window.print()">🖨 Print / Save as PDF</button>
  <button onclick="history.back()">← Back</button>
</div>
<div class="sheet">
  {f'<div class="scope">{_esc(IU.BANNER)}</div>' if IU.BANNER else ''}
  <h1>Whole-Body Activity Report</h1>
  <p class="sub">{game_lbl} · {ex} · {_esc(when)}</p>

  <div class="meta">
    <div><div class="k">Patient</div><div class="v">{_esc(patient)}</div></div>
    <div><div class="k">Activity</div><div class="v" style="font-size:14px">{ex}</div></div>
    <div><div class="k">Frames recorded</div><div class="v">{a['frames']}</div></div>
    <div><div class="k">Duration</div><div class="v">{a['duration']:.0f}s</div></div>
  </div>

  <div class="note {band}"><b>Whole-body activity session</b> — this task has no
    single joint angle, so it is reported on movement volume, symmetry and
    postural control rather than range of motion. Task successes come from the
    game; path / sway / gesture counts are computed from the joint log and
    cannot be faked by the client.</div>

  <h2>What was measured</h2>
  <p style="margin:0;color:#475569">{_esc(a['definition'])}</p>

  <h2>Key results</h2>
  <div class="kpi">
    {''.join(f"<div><div class='v'>{v}</div><div class='k'>{k}</div></div>" for k, v in kpi)}
  </div>

  <h2>Movement profile</h2>
  {wholebody_chart_svg(a)}

  {gm_rows}

  <h2>Activity breakdown</h2>
  <table><thead><tr><th>Measure</th><th class="num">Value</th></tr></thead>
    <tbody>{act_rows}</tbody></table>

  <h2>Joint tracking quality</h2>
  <table><thead><tr><th>Joint</th><th>Role</th><th class="num">Frames tracked</th>
    <th>Confidence</th></tr></thead><tbody>{q_rows}</tbody></table>

  <h2>Interpretation</h2>
  {notes_html}

  <div class="foot">
    Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} from {a['frames']}
    recorded frames by the Kinect Rehabilitation Suite. Limb Symmetry Index
    threshold (≥{LSI_TARGET:.0f}%) is a common clinical reference, not a
    diagnosis.
    {f'<div class="scope-foot">{_esc(IU.REPORT_FOOTER)}</div>' if IU.REPORT_FOOTER else ''}
  </div>
</div></body></html>"""


# ---------------------------------------------------------------------------
# Interpretation — plain language, hedged, never diagnostic
# ---------------------------------------------------------------------------
def interpret(a):
    """Short factual statements a clinician can scan. Deliberately avoids
    verdicts: it reports what was measured and how much to trust it."""
    out = []

    if not a["angles"]:
        out.append(("warn", "No angle was measurable during this session. The "
                            "required joints were never all visible, so no "
                            "range-of-motion conclusion can be drawn."))
        return out

    # Achievement vs prescribed target — direction-aware.
    if a["target"]:
        d = a["direction"]
        if a["met_target"]:
            if d == "decrease":
                out.append(("good", f"Reached {a['achieved']}° at deepest flexion, "
                                    f"meeting the prescribed {a['target']:.0f}° "
                                    f"target (smaller is better for this movement)."))
            elif d in ("bidirectional", "sweep"):
                sd = a["side_detail"] or {}
                out.append(("good", f"Reached the ±{a['target']:.0f}° target on both "
                                    f"sides (+{sd.get('positive',0)}° / "
                                    f"{sd.get('negative',0)}°)."))
            else:
                out.append(("good", f"Peak angle {a['achieved']}° met the prescribed "
                                    f"{a['target']:.0f}° target."))
        else:
            if d == "decrease":
                short = a["achieved"] - a["target"]
                out.append(("warn", f"Deepest flexion was {a['achieved']}°, which is "
                                    f"{short:.0f}° short of the prescribed "
                                    f"{a['target']:.0f}° target."))
            elif d in ("bidirectional", "sweep"):
                sd = a["side_detail"] or {}
                out.append(("warn", f"The ±{a['target']:.0f}° target was not reached on "
                                    f"both sides (+{sd.get('positive',0)}° / "
                                    f"{sd.get('negative',0)}°). For this movement one "
                                    f"repetition requires BOTH directions."))
            else:
                short = a["target"] - a["achieved"]
                out.append(("warn", f"Peak angle {a['achieved']}° fell {short:.0f}° "
                                    f"short of the prescribed {a['target']:.0f}° target."))

    # Movement performed vs AAOS normative — judged on excursion, not raw angle.
    if a["pct_normative"] is not None:
        band = ("good" if a["pct_normative"] >= 90 else
                "warn" if a["pct_normative"] >= 70 else "bad")
        basis = ("Largest per-side deviation" if a["norm_note"] == "per side"
                 else "Peak extension reached" if a["norm_note"] == "full extension"
                 else a["excursion_label"])
        out.append((band, f"{basis} was {a['norm_basis']}°, {a['pct_normative']}% of "
                          f"the AAOS normative value ({a['normative']}° "
                          f"{a['norm_note']}) for this joint."))

    # repetition quality
    if a["n_reps"]:
        pct = a["valid_reps"] / a["n_reps"] * 100
        band = "good" if pct >= 80 else "warn" if pct >= 50 else "bad"
        out.append((band, f"{a['valid_reps']} of {a['n_reps']} repetitions were "
                          f"completed with acceptable form ({pct:.0f}%)."))
    else:
        out.append(("warn", "No complete repetitions were recorded."))

    # Sit-to-Stand is scored clinically on RATE, not just range, so give the
    # therapist the number the standard chair-stand tests actually use.
    if a["exercise"] == "Sit-to-Stand" and a["valid_reps"] and a["duration"] > 3:
        per30 = a["valid_reps"] / a["duration"] * 30.0
        out.append(("good", f"{a['valid_reps']} stands in {a['duration']:.0f}s "
                            f"(~{per30:.0f} in 30 seconds). The 30-second chair "
                            f"stand test and the five-times sit-to-stand are the "
                            f"usual scored forms of this movement — compare against "
                            f"the age- and sex-matched norms for your protocol."))

    # Bilateral sessions: left vs right is the whole reason to run one.
    if a.get("bilateral"):
        b = a["bilateral"]
        band = ("good" if b["symmetry_pct"] >= 90 else
                "warn" if b["symmetry_pct"] >= 75 else "bad")
        out.append((band,
                    f"Bilateral session — left peaked at {b['left_peak']}°, right at "
                    f"{b['right_peak']}° (symmetry {b['symmetry_pct']}%). "
                    f"Repetitions were validated on whichever side was lagging, so "
                    f"a rep only counted when BOTH limbs reached the target."))
        if b["symmetry_pct"] < 90:
            weak = "left" if b["left_peak"] < b["right_peak"] else "right"
            out.append(("warn", f"The {weak} side is the limiting limb in this "
                                f"session. Below ~90% symmetry is commonly treated "
                                f"as a meaningful side-to-side difference."))

    # Movement quality, from the published metrics rather than an ad-hoc score.
    qm = a.get("quality_metrics") or {}
    if qm.get("sparc_mean") is not None:
        try:
            import clinical_metrics as CM
            band, detail = CM.interpret_smoothness(qm["sparc_mean"], qm.get("ldlj_mean"))
        except Exception:
            band, detail = "warn", ""
        lvl = {"good": "good", "fair": "warn", "poor": "bad"}.get(band, "warn")
        out.append((lvl, f"Movement quality across {qm.get('n_reps_assessed', 0)} "
                         f"repetitions: {detail}. SPARC is duration-independent, so "
                         f"a slower performance is not penalised; compare it against "
                         f"this patient's own previous sessions."))

    # The measurement-error floor. Stating this stops a sub-MDC difference
    # between sessions being read as progress.
    if a.get("mdc"):
        out.append(("warn", f"Measurement-error floor for this joint is about "
                            f"±{a['mdc']:.1f}°. A change smaller than that between "
                            f"sessions is within measurement error and should not "
                            f"be interpreted as improvement or decline."))

    # compensation
    if a["compensated_reps"]:
        out.append(("warn", f"{a['compensated_reps']} repetition(s) showed "
                            f"compensatory movement (e.g. trunk lean or "
                            f"shoulder hiking). Consider cueing or reducing load."))
    elif a["n_reps"]:
        out.append(("good", "No compensatory movement was flagged."))

    # consistency across the set — fatigue check
    peaks = [r.get("max_angle", 0) for r in a["rep_history"]]
    if len(peaks) >= 4:
        first, last = peaks[:2], peaks[-2:]
        drop = (sum(first) / 2) - (sum(last) / 2)
        if drop >= 10:
            out.append(("warn", f"Peak angle declined about {drop:.0f}° from the "
                                f"start to the end of the set, which is "
                                f"consistent with fatigue."))
        elif drop <= -10:
            out.append(("good", f"Peak angle increased about {abs(drop):.0f}° "
                                f"across the set, consistent with warming up."))

    # measurement trust
    if a["worst_tracking"] < TRACK_FAIR * 100:
        out.append(("bad", f"Measurement confidence is LOW: at least one required "
                           f"joint was visible for only {a['worst_tracking']}% of "
                           f"frames. Re-position the sensor and repeat before "
                           f"acting on these numbers."))
    elif a["gap_pct"] > 10:
        out.append(("warn", f"{a['gap_pct']}% of frames were missing at least one "
                            f"required joint. Values remain indicative."))
    else:
        out.append(("good", "Joint tracking was complete enough to trust the "
                            "measurement."))

    return out


# ---------------------------------------------------------------------------
# SVG chart — inline, dependency-free
# ---------------------------------------------------------------------------
def angle_chart_svg(a, w=980, h=340):
    """Angle-vs-time trace with repetitions and the prescribed target marked."""
    ts, ang = a["times"], a["angles"]
    if len(ts) < 2:
        return ('<div class="empty">No angle trace was recorded for this '
                'session.</div>')

    L, R, T, B = 62, 22, 22, 44
    pw, ph = w - L - R, h - T - B
    t0, t1 = ts[0], ts[-1]
    span = (t1 - t0) or 1.0

    lo, hi = min(ang), max(ang)
    if a["target"]:
        lo, hi = min(lo, 0, a["target"]), max(hi, a["target"])
    pad = (hi - lo) * 0.12 or 5
    lo, hi = lo - pad, hi + pad
    yspan = (hi - lo) or 1.0

    X = lambda t: L + (t - t0) / span * pw
    Y = lambda v: T + (hi - v) / yspan * ph

    p = [f'<svg viewBox="0 0 {w} {h}" class="chart" '
         f'xmlns="http://www.w3.org/2000/svg" role="img" '
         f'aria-label="Joint angle over time">']
    p.append(f'<rect x="{L}" y="{T}" width="{pw}" height="{ph}" fill="#fbfdff" '
             f'stroke="#dbe4ef"/>')

    # y grid + labels
    for i in range(6):
        v = lo + (hi - lo) * i / 5
        y = Y(v)
        p.append(f'<line x1="{L}" y1="{y:.1f}" x2="{L+pw}" y2="{y:.1f}" '
                 f'stroke="#eef3f9"/>')
        p.append(f'<text x="{L-10}" y="{y+4:.1f}" text-anchor="end" '
                 f'class="ax">{v:.0f}°</text>')

    # x grid + labels. Short sessions need decimals: at whole-second precision
    # a 4-second run renders 0s,1s,1s,2s,3s,3s,4s, which reads as a glitch.
    tdp = 0 if span >= 12 else 1 if span >= 3 else 2
    for i in range(7):
        t = t0 + span * i / 6
        x = X(t)
        p.append(f'<line x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{T+ph}" '
                 f'stroke="#eef3f9"/>')
        p.append(f'<text x="{x:.1f}" y="{T+ph+18}" text-anchor="middle" '
                 f'class="ax">{t:.{tdp}f}s</text>')

    # prescribed target line
    if a["target"]:
        y = Y(a["target"])
        p.append(f'<line x1="{L}" y1="{y:.1f}" x2="{L+pw}" y2="{y:.1f}" '
                 f'stroke="#f59e0b" stroke-width="2" stroke-dasharray="7 5"/>')
        p.append(f'<text x="{L+pw-6}" y="{y-7:.1f}" text-anchor="end" '
                 f'class="tgt">TARGET {a["target"]:.0f}°</text>')

    # repetition markers
    for m in a["reps"]:
        x = X(m["t"])
        p.append(f'<line x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{T+ph}" '
                 f'stroke="#22c55e" stroke-width="1.4" opacity=".55"/>')
        p.append(f'<text x="{x:.1f}" y="{T-7}" text-anchor="middle" '
                 f'class="rep">{m["n"]}</text>')

    # the trace itself
    pts = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in zip(ts, ang))
    p.append(f'<polyline points="{pts}" fill="none" stroke="#2563eb" '
             f'stroke-width="2" stroke-linejoin="round"/>')

    # peak marker
    if ang:
        pi = ang.index(max(ang))
        px, py = X(ts[pi]), Y(ang[pi])
        p.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="#dc2626"/>')
        anchor = "end" if px > L + pw * 0.8 else "start"
        dx = -9 if anchor == "end" else 9
        p.append(f'<text x="{px+dx:.1f}" y="{py-9:.1f}" text-anchor="{anchor}" '
                 f'class="pk">peak {max(ang):.0f}°</text>')

    p.append(f'<text x="16" y="{T+ph/2:.0f}" class="axt" '
             f'transform="rotate(-90 16 {T+ph/2:.0f})">joint angle (deg)</text>')
    p.append("</svg>")
    return "".join(p)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
CSS = """
*{box-sizing:border-box}
body{font:14px/1.55 "Segoe UI",system-ui,sans-serif;color:#0f172a;background:#eef2f7;margin:0;padding:26px}
.sheet{max-width:1060px;margin:0 auto;background:#fff;padding:38px 44px;
       box-shadow:0 2px 18px rgba(15,23,42,.10);border-radius:6px}
h1{font-size:23px;margin:0 0 2px}
h2{font-size:15px;margin:30px 0 10px;padding-bottom:6px;border-bottom:2px solid #e2e8f0;
   text-transform:uppercase;letter-spacing:.06em;color:#334155}
.sub{color:#64748b;font-size:13px;margin:0 0 20px}
.meta{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0 4px}
.meta div{background:#f8fafc;border:1px solid #e8eef6;border-radius:6px;padding:10px 12px}
.meta .k{font-size:10px;letter-spacing:.08em;color:#64748b;text-transform:uppercase}
.meta .v{font-size:17px;font-weight:700;margin-top:3px}
.kpi{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:6px 0 4px}
.kpi div{border:1px solid #e8eef6;border-radius:6px;padding:12px;text-align:center}
.kpi .v{font-size:24px;font-weight:800}
.kpi .k{font-size:10px;letter-spacing:.07em;color:#64748b;text-transform:uppercase;margin-top:2px}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:6px}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid #eef2f7}
th{background:#f8fafc;font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:#475569}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.chart{width:100%;height:auto}
.ax{font-size:11px;fill:#94a3b8}.axt{font-size:11px;fill:#64748b}
.rep{font-size:10px;fill:#16a34a;font-weight:700}
.tgt{font-size:10px;fill:#b45309;font-weight:700}
.pk{font-size:11px;fill:#dc2626;font-weight:700}
.note{border-left:4px solid;padding:9px 13px;margin:7px 0;border-radius:0 5px 5px 0;font-size:13px}
.good{border-color:#22c55e;background:#f0fdf4}
.warn{border-color:#f59e0b;background:#fffbeb}
.bad{border-color:#ef4444;background:#fef2f2}
.pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700}
.p-good{background:#dcfce7;color:#166534}.p-fair{background:#fef3c7;color:#92400e}
.p-poor{background:#fee2e2;color:#991b1b}
.p-primary{background:#dbeafe;color:#1e40af}.p-supporting{background:#f1f5f9;color:#475569}
.empty{padding:26px;text-align:center;color:#94a3b8;background:#f8fafc;border-radius:6px}
.foot{margin-top:30px;padding-top:14px;border-top:1px solid #e2e8f0;color:#94a3b8;font-size:11px}
.scope{background:#7f1d1d;color:#fee2e2;font-weight:800;font-size:12px;letter-spacing:.02em;
       padding:10px 14px;border-radius:6px;margin:0 0 18px;line-height:1.45}
.scope-foot{margin-top:10px;padding:9px 12px;background:#fef2f2;border-left:4px solid #dc2626;
            color:#7f1d1d;border-radius:0 4px 4px 0;font-size:10.5px;line-height:1.5}
.tools{max-width:1060px;margin:0 auto 14px;display:flex;gap:9px}
button{font:inherit;font-weight:700;padding:9px 18px;border-radius:7px;border:1px solid #cbd5e1;
       background:#fff;cursor:pointer}
button.pri{background:#2563eb;color:#fff;border-color:#2563eb}
@media print{body{background:#fff;padding:0}.sheet{box-shadow:none;max-width:none;padding:0}
             .tools{display:none}h2{break-after:avoid}table{break-inside:auto}}
"""


def _esc(v):
    return html.escape(str(v))


def render_html(session, a, notes):
    """Self-contained printable HTML."""
    ex = _esc(a["exercise"])
    when = session.get("date_time") or datetime.now().strftime("%Y-%m-%d %H:%M")
    patient = session.get("patient") or "(not recorded)"

    # measurement-quality banner
    band = ("bad" if a["worst_tracking"] < TRACK_FAIR * 100 else
            "warn" if a["gap_pct"] > 10 else "good")
    band_txt = {"good": "Measurement quality: GOOD",
                "warn": "Measurement quality: ACCEPTABLE — some dropped frames",
                "bad": "Measurement quality: LOW — interpret with caution"}[band]

    kpi = [
        (a["achieved_label"], f"{a['achieved']:.0f}°"),
        (a["excursion_label"], f"{a['excursion']:.0f}°"),
        ("Repetitions", f"{a['valid_reps']}/{a['n_reps']}"),
        ("% of normative", f"{a['pct_normative']:.0f}%" if a["pct_normative"] is not None else "—"),
        ("Duration", f"{a['duration']:.0f}s"),
    ]
    # For a 'decrease' exercise the raw numbers invert, so say so explicitly
    # rather than leaving the clinician to infer it from the chart.
    dir_note = {
        "decrease": "For this movement the angle <b>decreases</b> as the joint "
                    "bends: the resting position is near "
                    f"{a['start_angle']:.0f}° and <b>lower is better</b>.",
        "increase": "For this movement the angle <b>increases</b> from a resting "
                    f"position near {a['start_angle']:.0f}°: <b>higher is better</b>.",
        "bidirectional": "This movement is measured <b>either side of neutral</b>; "
                         "both directions are clinically relevant.",
        "sweep": "One repetition requires reaching the target on <b>both</b> "
                 "sides; the sign indicates direction.",
    }.get(a["direction"], "")

    q_rows = "".join(
        f"<tr><td>{_esc(q['joint'])}</td>"
        f"<td><span class='pill p-{q['role']}'>{q['role']}</span></td>"
        f"<td class='num'>{q['tracked_pct']:.1f}%</td>"
        f"<td><span class='pill p-{q['grade']}'>{q['grade'].upper()}</span></td></tr>"
        for q in a["quality"]) or \
        "<tr><td colspan='4' style='color:#94a3b8'>No joint mapping for this exercise.</td></tr>"

    def _sp(v):
        return "—" if v is None else f"{v:.2f}"
    rep_rows = "".join(
        f"<tr><td class='num'>{r.get('rep_number','')}</td>"
        f"<td class='num'>{r.get('max_angle',0):.1f}°</td>"
        f"<td class='num'>{r.get('rom',0):.1f}°</td>"
        f"<td class='num'>{r.get('peak_velocity',0):.0f}</td>"
        f"<td class='num'>{_sp(r.get('sparc'))}</td>"
        f"<td class='num'>{_sp(r.get('ldlj'))}</td>"
        f"<td>{'✔ clean' if r.get('is_successful') else _esc(', '.join(r.get('errors',[])) or 'flagged')}</td>"
        f"</tr>" for r in a["rep_history"]) or \
        "<tr><td colspan='7' style='color:#94a3b8'>No completed repetitions.</td></tr>"

    comp_rows = "".join(
        f"<tr><td class='num'>{c['t']:.1f}s</td>"
        f"<td class='num'>{c['duration_s']:.1f}s</td>"
        f"<td>{_esc(c['message'])}</td></tr>"
        for c in a["compensations"][:40]) or \
        "<tr><td colspan='3' style='color:#16a34a'>None detected.</td></tr>"

    notes_html = "".join(
        f"<div class='note {k}'>{_esc(t)}</div>" for k, t in notes)

    gm = session.get("game_metrics") or {}
    game_name = session.get("game") or ""
    gm_rows = ""
    if gm:
        pairs = [(k, v) for k, v in gm.items()
                 if k != "score_kind" and v is not None]
        if pairs:
            gm_rows = (
                "<h2>Game task metrics</h2>"
                "<p style='margin:0 0 8px;color:#64748b;font-size:12px'>"
                "Task counts from the game UI. Angle / ROM / reps above are "
                "engine-validated and are the clinical source of truth.</p>"
                "<table><thead><tr><th>Measure</th><th class='num'>Value</th></tr></thead><tbody>"
                + "".join(
                    f"<tr><td>{_esc(k)}</td><td class='num'>{_esc(v)}</td></tr>"
                    for k, v in pairs)
                + "</tbody></table>")
    sub = f"{ex} · {_esc(a['side'])} side · {_esc(when)}"
    if game_name:
        sub = f"{_esc(game_name)} · " + sub

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Session Report — {ex} — {_esc(when)}</title><style>{CSS}</style></head>
<body>
<div class="tools">
  <button class="pri" onclick="window.print()">🖨 Print / Save as PDF</button>
  <button onclick="history.back()">← Back</button>
</div>
<div class="sheet">
  {f'<div class="scope">{_esc(IU.BANNER)}</div>' if IU.BANNER else ''}
  <h1>Exercise Session Report</h1>
  <p class="sub">{sub}</p>

  <div class="meta">
    <div><div class="k">Patient</div><div class="v">{_esc(patient)}</div></div>
    <div><div class="k">Exercise</div><div class="v" style="font-size:14px">{ex}</div></div>
    <div><div class="k">Side</div><div class="v">{_esc(a['side'])}</div></div>
    <div><div class="k">Prescribed target</div><div class="v">{a['target']:.0f}°</div></div>
  </div>

  <div class="note {band}"><b>{band_txt}</b> — required joints complete on
    {100 - a['gap_pct']:.1f}% of {a['frames']} recorded frames.</div>

  <h2>What was measured</h2>
  <p style="margin:0;color:#475569">{_esc(a['definition'])}</p>
  <p style="margin:8px 0 0;color:#475569">{dir_note}</p>

  <h2>Key results</h2>
  <div class="kpi">
    {''.join(f"<div><div class='v'>{v}</div><div class='k'>{k}</div></div>" for k, v in kpi)}
  </div>

  <h2>Joint angle over time</h2>
  {angle_chart_svg(a)}
  <p style="color:#64748b;font-size:12px;margin-top:6px">
    Blue = measured angle. Green verticals = validated repetitions (numbered).
    Amber dashes = prescribed target. Red dot = session peak.</p>

  <h2>Joint tracking quality</h2>
  <p style="margin:0 0 8px;color:#64748b;font-size:12px">
    Only the joints that measure this exercise are listed. <b>Primary</b> joints
    form the angle itself; <b>supporting</b> joints build the body reference
    frame and detect compensation.</p>
  <table><thead><tr><th>Joint</th><th>Role</th><th class="num">Frames tracked</th>
    <th>Confidence</th></tr></thead><tbody>{q_rows}</tbody></table>

  <h2>Repetition breakdown</h2>
  <p style="margin:0 0 8px;color:#64748b;font-size:12px">
    SPARC and LDLJ are published movement-smoothness measures (both negative;
    closer to zero is smoother). SPARC is largely independent of how long the
    movement took, so a slower performance is not penalised.</p>
  <table><thead><tr><th class="num">#</th><th class="num">Peak</th>
    <th class="num">ROM</th><th class="num">Peak vel (°/s)</th>
    <th class="num">SPARC</th><th class="num">LDLJ</th><th>Form</th></tr></thead>
    <tbody>{rep_rows}</tbody></table>

  <h2>Compensation &amp; form events</h2>
  <table><thead><tr><th class="num">At</th><th class="num">Duration</th>
    <th>Event</th></tr></thead><tbody>{comp_rows}</tbody></table>

  {gm_rows}

  <h2>Interpretation</h2>
  {notes_html}

  <div class="foot">
    Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} from
    {a['frames']} recorded frames by the Kinect Rehabilitation Suite.
    Smoothness: SPARC (Balasubramanian et al., J NeuroEng Rehabil 2015) and
    log dimensionless jerk; both reported with excellent reliability
    (ICC &gt; 0.9) for reaching movements. Minimal detectable change for this
    joint: ±{a.get('mdc', 8):.1f}°.
    Normative range-of-motion reference: AAOS. Angles are derived from Kinect
    skeleton tracking and are subject to sensor error; tracking confidence is
    reported above.
    {f'<div class="scope-foot">{_esc(IU.REPORT_FOOTER)}</div>' if IU.REPORT_FOOTER else ''}
  </div>
</div></body></html>"""


# ---------------------------------------------------------------------------
# Per-exercise coordinate CSV
# ---------------------------------------------------------------------------
def write_exercise_csv(path, session, frame_log, joint_log):
    """One row per FRAME, carrying the angle and only this exercise's joints.

    The raw log is one row per joint per frame - 21 near-identical rows for
    every instant, no angle column, ~20k rows for a 30 second session. That
    shape cannot be read or plotted by a person. This is the analysable form:
    wide, one row per instant, angle first, irrelevant joints omitted.
    """
    exercise = session.get("exercise", "")
    side = session.get("side", "Right")
    primary, supporting = EX.measurement_joint_names(exercise, side)
    cols = primary + supporting          # list of (stream_name, display_name)

    frames = _frames_by_seq(joint_log)

    header = ["frame", "time_s", "angle_deg", "rep_no", "phase",
              "req_joints_tracked", "warning"]
    for _sn, disp in cols:
        header += [f"{disp}_x_m", f"{disp}_y_m", f"{disp}_z_m"]

    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([f"# Exercise: {exercise}  |  Side: {side}  |  "
                    f"Target: {session.get('target', 0)} deg"])
        w.writerow([f"# {EX.angle_definition(exercise, side)}"])
        w.writerow([f"# Primary joints (form the angle): "
                    f"{', '.join(d for _s, d in primary) or 'n/a'}"])
        w.writerow([f"# Supporting joints (reference frame / compensation): "
                    f"{', '.join(d for _s, d in supporting) or 'n/a'}"])
        w.writerow([])
        w.writerow(header)
        for r in frame_log:
            jf = frames.get(r["seq"], {})
            row = [r["seq"], r["t"],
                   "" if r.get("angle") is None else r["angle"],
                   r.get("reps", 0), r.get("state", ""),
                   f'{r.get("req_tracked", 0)}/{r.get("req_total", 0)}',
                   r.get("warning", "")]
            for sn, _disp in cols:
                p = jf.get(sn)
                row += ["", "", ""] if p is None else [p[0], p[1], p[2]]
            w.writerow(row)
    return path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def build(session, frame_log, joint_log, rep_history, reports_dir, stamp):
    """Analyse, render and write the report + per-exercise CSV.

    Returns {"html": filename, "csv": filename, "analysis": {...}}.
    """
    os.makedirs(reports_dir, exist_ok=True)

    # Games with no joint angle (Balloon Popping, Goalkeeper, Monster Blaster,
    # Rehab Runner) get a different report. Running them through the angle
    # report produces an empty chart and a "nothing measurable" conclusion,
    # which is worse than useless — it makes a valid session look like a
    # failed one.
    exercise = session.get("exercise", "")
    is_whole_body = (exercise in WHOLE_BODY_EXERCISES
                     or not EX.EXERCISES.get(exercise))

    if is_whole_body:
        a = analyse_wholebody(session, frame_log, joint_log)
        notes = interpret_wholebody(a)
        page = render_wholebody_html(session, a, notes)
    else:
        a = analyse(session, frame_log, joint_log, rep_history)
        notes = interpret(a)
        page = render_html(session, a, notes)

    html_name = f"report_{stamp}.html"
    with open(os.path.join(reports_dir, html_name), "w", encoding="utf-8") as f:
        f.write(page)

    csv_name = f"exercise_{stamp}.csv"
    write_exercise_csv(os.path.join(reports_dir, csv_name),
                       session, frame_log, joint_log)

    return {"html": html_name, "csv": csv_name, "analysis": a}
