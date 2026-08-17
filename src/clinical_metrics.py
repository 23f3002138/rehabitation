"""
clinical_metrics.py — published, citable movement-quality measures.

The suite previously reported a home-grown "smoothness" score on a 0-1 scale.
A clinician cannot act on a number that has no literature behind it: there is
no normative range, no reliability figure, and no way to compare it with
anything published. This module replaces it with the two smoothness metrics
that a 2024 systematic evaluation found to be the only ones with EXCELLENT
reliability (ICC > 0.9) and low measurement error (CV < 10%) for upper-limb
reaching in subacute stroke:

  * SPARC — spectral arc length (Balasubramanian et al.)
      Frequency-domain. Responsive to movement STRAIGHTNESS, and largely
      insensitive to how long the movement took. That independence from
      duration is why it is preferred: a patient who simply moves slower does
      not get a falsely worse score.

  * LDLJ — log dimensionless jerk
      Time-domain. Also reliable, but responsive to movement DURATION, so it
      and SPARC answer different questions and are reported together.

Both are dimensionless and NEGATIVE, and closer to zero means smoother.

Also here: minimal detectable change (MDC) per joint. MDC is the smallest
change that exceeds measurement error — below it, a difference between two
sessions is noise. Reporting a 3 degree "improvement" at the shoulder as real
progress is clinically misleading, because goniometric measurement error alone
is 5-10 degrees.

References
  Balasubramanian S, Melendez-Calderon A, Roby-Brami A, Burdet E. "On the
    analysis of movement smoothness." J NeuroEng Rehabil, 2015 — SPARC.
  Melendez-Calderon A, Shirota C, Balasubramanian S. "Estimating movement
    smoothness from inertial measurement units." — LDLJ formulation.
  Saes M. et al. "Measurement properties of movement smoothness metrics for
    upper limb reaching movements in people with moderate to severe subacute
    stroke." J NeuroEng Rehabil, 2024 — reliability comparison (SPARC and LDLJ
    ICC > 0.9, CV < 10%).
  Goniometric reliability / MDC: see MDC_DEG below for per-joint sources.
"""
from __future__ import annotations

import math

import numpy as np

# ---------------------------------------------------------------------------
# Minimal detectable change (degrees).
#
# The suite used to treat any change >= 5 degrees as "meaningful" for every
# joint. That is not what the literature says: MDC is joint- and
# motion-specific, and for several movements 5 degrees is well inside the
# noise floor.
#
# Values below are the commonly reported clinical figures. They are a
# measurement-error floor, NOT a treatment goal, and Kinect-derived angles are
# expected to be at least as noisy as a hand-held goniometer, so treating
# these as a lower bound is the conservative reading.
# ---------------------------------------------------------------------------
MDC_DEG = {
    # Shoulder: >= 8 deg needed to be confident a change is not subject
    # variability or measurement error.
    "Shoulder Flexion-Extension": 8.0,
    "Shoulder Abduction-Adduction": 8.0,
    # Knee: flexion 6.3 deg, extension 2.72 deg (smartphone goniometry).
    # The flexion figure is used, being the movement these games train.
    "Knee Flexion-Extension": 6.3,
    # No joint-specific figure located; the general goniometry band is
    # 5-10 deg, so the conservative end of that band is used.
    "Elbow Flexion-Extension": 5.0,
    "Hip Flexion-Extension": 6.0,
    "Hip Abduction-Adduction": 5.0,
    "Hip Internal-External Rotation": 5.0,
    # Cervical range is measured over a smaller arc and with more soft-tissue
    # movement; the upper end of the general band is used.
    "Neck Flexion-Extension": 7.0,
    "Neck Lateral Flexion": 7.0,
    "Neck Rotation": 8.0,
    "Trunk Flexion (Sit-Up)": 8.0,
    "Sit-to-Stand": 6.3,          # driven by knee extension
}
DEFAULT_MDC_DEG = 8.0             # conservative when the joint is unknown


def mdc_for(exercise_name):
    """Minimal detectable change (deg) for this exercise."""
    return MDC_DEG.get(exercise_name, DEFAULT_MDC_DEG)


def exceeds_mdc(delta_deg, exercise_name):
    """Is a between-session change larger than measurement error?"""
    return abs(float(delta_deg)) >= mdc_for(exercise_name)


# ---------------------------------------------------------------------------
# Smoothness
# ---------------------------------------------------------------------------
def _resample_uniform(values, times, fs=30.0):
    """Uniformly resample a signal — the FFT in SPARC assumes even spacing,
    and Kinect frame times jitter."""
    if len(values) < 4:
        return None, fs
    t0, t1 = times[0], times[-1]
    dur = t1 - t0
    if dur <= 1e-6:
        return None, fs
    n = max(8, int(dur * fs))
    grid = np.linspace(t0, t1, n)
    return np.interp(grid, times, values), fs


def speed_profile(angles, times, fs=30.0):
    """Angular speed (|d(angle)/dt|) on a uniform grid.

    Both smoothness metrics are defined on a SPEED profile, not on position.
    """
    sig, fs = _resample_uniform(np.asarray(angles, dtype=float),
                                np.asarray(times, dtype=float), fs)
    if sig is None:
        return None, fs
    return np.abs(np.gradient(sig, 1.0 / fs)), fs


def sparc(speed, fs=30.0, pad_level=4, fc=10.0, amp_threshold=0.05):
    """Spectral arc length of a speed profile. Returns a negative float;
    closer to zero = smoother. None if the movement is too short to judge.

    fc is an upper frequency cut-off: voluntary human movement lives below
    ~10 Hz, so anything above it is sensor noise and must not be counted as
    "unsmooth".
    """
    speed = np.asarray(speed, dtype=float)
    if speed.size < 8 or not np.any(speed > 0):
        return None

    n = int(2 ** (math.ceil(math.log2(speed.size)) + pad_level))
    freq = np.arange(0, fs, fs / n)
    mag = np.abs(np.fft.fft(speed, n))
    peak = mag.max()
    if peak <= 0:
        return None
    mag = mag / peak

    keep = freq <= fc
    freq, mag = freq[keep], mag[keep]
    if freq.size < 3:
        return None

    # Restrict to the band where the spectrum is above the amplitude
    # threshold, so trailing noise does not lengthen the arc.
    above = np.nonzero(mag >= amp_threshold)[0]
    if above.size < 2:
        return None
    lo, hi = above[0], above[-1] + 1
    freq, mag = freq[lo:hi], mag[lo:hi]
    span = freq[-1] - freq[0]
    if span <= 1e-9 or freq.size < 2:
        return None

    return float(-np.sum(np.sqrt((np.diff(freq) / span) ** 2 + np.diff(mag) ** 2)))


def ldlj(speed, fs=30.0):
    """Log dimensionless jerk of a speed profile. Negative; closer to zero =
    smoother. None when undefined."""
    speed = np.asarray(speed, dtype=float)
    if speed.size < 8:
        return None
    dt = 1.0 / fs
    duration = speed.size * dt
    peak = float(np.max(np.abs(speed)))
    if peak <= 1e-9 or duration <= 1e-9:
        return None
    jerk = np.gradient(speed, dt)            # d(speed)/dt
    integral = float(np.trapezoid(jerk ** 2, dx=dt)) if hasattr(np, "trapezoid") \
        else float(np.trapz(jerk ** 2, dx=dt))
    if integral <= 0:
        return None
    dimensionless = (duration ** 3 / (peak ** 2)) * integral
    if dimensionless <= 0:
        return None
    return float(-math.log(dimensionless))


def smoothness(angles, times, fs=30.0):
    """Both metrics for one movement.

    Returns {"sparc", "ldlj", "n_samples", "duration_s"} with None where a
    metric could not be computed.
    """
    spd, fs = speed_profile(angles, times, fs)
    if spd is None:
        return {"sparc": None, "ldlj": None, "n_samples": 0, "duration_s": 0.0}
    return {
        "sparc": sparc(spd, fs),
        "ldlj": ldlj(spd, fs),
        "n_samples": int(spd.size),
        "duration_s": round(float(spd.size / fs), 2),
    }


# Qualitative banding.
#
# Deliberately coarse. Published normative SPARC values come from specific
# tasks (planar reaching) and specific hardware, so quoting a precise cut-off
# for a Kinect-tracked game angle would be false precision. These bands are
# for orientation only — the defensible use of these numbers is comparing a
# patient against THEMSELVES over time, which is what the trend view is for.
def sparc_band(value):
    if value is None:
        return ("unknown", "Not enough movement to assess.")
    if value >= -1.8:
        return ("good", "Smooth, well-coordinated movement.")
    if value >= -2.8:
        return ("fair", "Moderately smooth — some hesitation or correction.")
    return ("poor", "Fragmented movement with multiple corrections.")


def interpret_smoothness(sparc_value, ldlj_value):
    band, text = sparc_band(sparc_value)
    parts = [text]
    if sparc_value is not None:
        parts.append(f"SPARC {sparc_value:.2f}")
    if ldlj_value is not None:
        parts.append(f"LDLJ {ldlj_value:.2f}")
    detail = "  ·  ".join(parts)
    return band, detail


def summarise_reps(rep_history):
    """Aggregate smoothness across a session's repetitions.

    Per-rep values are averaged rather than computing one number over the
    whole session, because a session contains rests between repetitions and
    those gaps are not part of the movement being assessed.
    """
    sp = [r["sparc"] for r in rep_history if r.get("sparc") is not None]
    lj = [r["ldlj"] for r in rep_history if r.get("ldlj") is not None]
    return {
        "sparc_mean": round(float(np.mean(sp)), 3) if sp else None,
        "sparc_worst": round(float(np.min(sp)), 3) if sp else None,
        "ldlj_mean": round(float(np.mean(lj)), 3) if lj else None,
        "n_reps_assessed": len(sp),
    }
