#!/usr/bin/env python3
"""
validate_accuracy.py — measure this system's own angle error.

WHY THIS EXISTS
---------------
The reports quote minimal-detectable-change figures (about 8 deg at the
shoulder, 6.3 deg for knee flexion) taken from the GONIOMETRY literature.
Those describe the error of a hand-held goniometer. They do NOT describe the
error of this Kinect pipeline, which has never been measured and is plausibly
larger.

Until someone runs this, every accuracy claim the software makes is borrowed.
That is the single biggest gap between this and a product you could put in
front of a clinician.

WHAT IT DOES
------------
Two modes.

1. `synthetic` — no hardware needed. Feeds poses with mathematically known
   angles through the real angle functions and reports the error of the MATHS
   alone. This isolates algorithm error from sensor error: it should be
   essentially zero, and if it is not, the bug is in exercises.py, not the
   Kinect.

2. `live` — the real validation. You position a patient/volunteer at a series
   of angles measured with a goniometer, and the tool records what the system
   reports at each. It then computes bias, 95% limits of agreement, standard
   error of measurement and MDC95 — the standard Bland-Altman comparison used
   to validate a new measurement device against an accepted one.

USAGE
    python tools/validate_accuracy.py synthetic
    python tools/validate_accuracy.py live --exercise "Knee Flexion-Extension" \
                                           --side Right --angles 0,30,60,90,120

PROTOCOL for `live` (follow it exactly or the numbers mean nothing)
    * Same room, lighting and sensor mounting you will use clinically.
    * Subject 2.0-3.0 m from the sensor, squarely facing it.
    * For each target angle: an experienced assessor sets and holds the joint,
      measures it with a goniometer, and enters that reading when prompted.
    * Repeat the whole series on at least 10 subjects before quoting a result.
    * Report the limits of agreement, not just the mean error. A device can
      have near-zero bias and still be unusable if the spread is wide.
"""
from __future__ import annotations

import argparse
import math
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import exercises as EX  # noqa: E402


# ---------------------------------------------------------------------------
# Synthetic: is the MATHS right?
# ---------------------------------------------------------------------------
def pose_for_knee(deg):
    """Body with the knee at a known angle (hip-knee-ankle vertex)."""
    th = math.radians(180.0 - deg)
    j = {EX.SPINE_BASE: (0, 0, 2), EX.SPINE_SHOULDER: (0, .5, 2),
         EX.SHOULDER_LEFT: (-.2, .5, 2), EX.SHOULDER_RIGHT: (.2, .5, 2),
         EX.HIP_LEFT: (-.1, 0, 2), EX.HIP_RIGHT: (.1, 0, 2)}
    kn = (.1, -.45, 2)
    j[EX.KNEE_RIGHT] = kn
    j[EX.ANKLE_RIGHT] = (kn[0], kn[1] - .45 * math.cos(th), kn[2] + .45 * math.sin(th))
    j[EX.KNEE_LEFT] = (-.1, -.45, 2)
    j[EX.ANKLE_LEFT] = (-.1, -.90, 2)
    return j


def pose_for_elbow(deg):
    th = math.radians(180.0 - deg)
    j = {EX.SPINE_BASE: (0, 0, 2), EX.SPINE_SHOULDER: (0, .5, 2),
         EX.SHOULDER_LEFT: (-.2, .5, 2), EX.SHOULDER_RIGHT: (.2, .5, 2)}
    el = (.2, .2, 2)
    j[EX.ELBOW_RIGHT] = el
    j[EX.WRIST_RIGHT] = (el[0], el[1] - .3 * math.cos(th), el[2] - .3 * math.sin(th))
    return j


def pose_for_shoulder_abduction(deg):
    th = math.radians(deg)
    j = {EX.SPINE_BASE: (0, 0, 2), EX.SPINE_MID: (0, .25, 2), EX.SPINE_SHOULDER: (0, .5, 2),
         EX.SHOULDER_LEFT: (-.2, .5, 2), EX.SHOULDER_RIGHT: (.2, .5, 2)}
    sh = j[EX.SHOULDER_RIGHT]
    j[EX.ELBOW_RIGHT] = (sh[0] + .3 * math.sin(th), sh[1] - .3 * math.cos(th), sh[2])
    return j


SYNTHETIC = {
    "Knee Flexion-Extension": (pose_for_knee, [0, 30, 60, 90, 120, 150]),
    "Elbow Flexion-Extension": (pose_for_elbow, [30, 60, 90, 120, 150, 180]),
    "Shoulder Abduction-Adduction": (pose_for_shoulder_abduction, [0, 30, 60, 90, 120, 150]),
}


def run_synthetic():
    print("SYNTHETIC VALIDATION — algorithm error only, no sensor involved.")
    print("Any error here is a bug in exercises.py, not the Kinect.\n")
    worst_overall = 0.0
    for name, (builder, angles) in SYNTHETIC.items():
        errs = []
        print(f"  {name}")
        print(f"    {'true':>8}{'measured':>10}{'error':>9}")
        for a in angles:
            joints = builder(a)
            calib = EX.capture_calibration(joints, "Right")
            got = EX.compute_angle(name, joints, "Right", calib)
            if got is None:
                print(f"    {a:>8}{'None':>10}{'--':>9}   NOT MEASURABLE")
                continue
            err = got - a
            errs.append(err)
            print(f"    {a:>8.1f}{got:>10.2f}{err:>+9.2f}")
        if errs:
            worst = max(abs(e) for e in errs)
            worst_overall = max(worst_overall, worst)
            verdict = "OK" if worst < 0.5 else "*** ALGORITHM ERROR ***"
            print(f"    worst |error| = {worst:.2f} deg   {verdict}\n")
    print(f"Overall worst algorithm error: {worst_overall:.2f} deg")
    print("\nNOTE: this says NOTHING about sensor accuracy. Run `live` for that.")
    return 0 if worst_overall < 0.5 else 1


# ---------------------------------------------------------------------------
# Live: how does it compare with a goniometer?
# ---------------------------------------------------------------------------
def bland_altman(reference, measured):
    """Bias, limits of agreement, SEM and MDC95 — the standard comparison of a
    new measurement device against an accepted one."""
    diffs = [m - r for r, m in zip(reference, measured)]
    n = len(diffs)
    if n < 2:
        return None
    bias = statistics.mean(diffs)
    sd = statistics.stdev(diffs)
    sem = sd / math.sqrt(2)             # SEM from a difference SD
    return {
        "n": n,
        "bias": round(bias, 2),
        "sd_of_differences": round(sd, 2),
        "loa_lower": round(bias - 1.96 * sd, 2),
        "loa_upper": round(bias + 1.96 * sd, 2),
        "sem": round(sem, 2),
        # MDC95 = 1.96 * sqrt(2) * SEM
        "mdc95": round(1.96 * math.sqrt(2) * sem, 2),
        "max_abs_error": round(max(abs(d) for d in diffs), 2),
    }


def run_live(exercise, side, angles):
    from kinect_reader import JointFrameReader

    print(f"LIVE VALIDATION — {exercise} ({side})")
    print(__doc__.split("PROTOCOL")[1].split("\n\n")[0])
    print()

    reader = JointFrameReader(mode="kinect")
    reader.start()
    print("Waiting for the sensor...")
    for _ in range(100):
        j, _f, status = reader.get_frame()
        if j:
            break
        time.sleep(0.1)
    else:
        print("No skeleton. Check the sensor and try again.")
        reader.stop()
        return 2

    calib = None
    reference, measured = [], []
    try:
        for target in angles:
            input(f"\n  Position the joint near {target} deg and hold. Press Enter...")
            samples = []
            t0 = time.time()
            while time.time() - t0 < 2.0:          # 2 s of held posture
                j, _f, _s = reader.get_frame()
                if j:
                    if calib is None:
                        calib = EX.capture_calibration(j, side)
                    a = EX.compute_angle(exercise, j, side, calib)
                    if a is not None:
                        samples.append(a)
                time.sleep(0.03)
            if not samples:
                print("    no measurable frames — skipped")
                continue
            got = statistics.median(samples)       # median resists dropouts
            spread = max(samples) - min(samples)
            raw = input(f"    system read {got:.1f} deg (spread {spread:.1f} over "
                        f"{len(samples)} frames).\n    Goniometer reading: ")
            try:
                ref = float(raw)
            except ValueError:
                print("    not a number — skipped")
                continue
            reference.append(ref)
            measured.append(got)
    except KeyboardInterrupt:
        print("\ninterrupted")
    finally:
        reader.stop()

    stats = bland_altman(reference, measured)
    if not stats:
        print("\nNot enough paired measurements.")
        return 2

    print("\n" + "=" * 60)
    print("AGREEMENT WITH GONIOMETER")
    print("=" * 60)
    for k, v in stats.items():
        print(f"  {k:<20}{v}")
    print()
    print(f"  Interpretation: on average this system reads {stats['bias']:+.1f} deg")
    print(f"  compared with the goniometer, and 95% of readings fall between")
    print(f"  {stats['loa_lower']:+.1f} and {stats['loa_upper']:+.1f} deg of it.")
    print()
    print(f"  MEASURED MDC95 = {stats['mdc95']:.1f} deg.")
    print(f"  If this exceeds the value in clinical_metrics.MDC_DEG for this")
    print(f"  exercise, UPDATE THAT TABLE — the reports are currently quoting a")
    print(f"  smaller error than this system actually has.")
    print()
    print("  One subject is not a validation. Repeat on >= 10 before quoting.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["synthetic", "live"])
    ap.add_argument("--exercise", default="Knee Flexion-Extension")
    ap.add_argument("--side", default="Right", choices=["Left", "Right"])
    ap.add_argument("--angles", default="0,30,60,90,120")
    a = ap.parse_args()

    if a.mode == "synthetic":
        return run_synthetic()
    angles = [float(x) for x in a.angles.split(",") if x.strip()]
    return run_live(a.exercise, a.side, angles)


if __name__ == "__main__":
    sys.exit(main())
