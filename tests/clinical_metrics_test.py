"""Validation of the published movement-quality metrics.

These numbers go to a clinician, so they are checked against signals whose
smoothness is known analytically rather than only for "does it run".
"""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import clinical_metrics as CM

FS = 30.0


def min_jerk(duration=2.0, amplitude=100.0, fs=FS):
    """The textbook smooth reaching profile — the smoothest a human reach gets."""
    t = np.arange(0, duration, 1.0 / fs)
    x = t / duration
    return amplitude * (10 * x ** 3 - 15 * x ** 4 + 6 * x ** 5), t


def sub_movements(n=4, duration=2.0, amplitude=100.0, fs=FS):
    """The same displacement performed as n jerky sub-movements."""
    t = np.arange(0, duration, 1.0 / fs)
    sig = np.zeros_like(t)
    seg = duration / n
    for k in range(n):
        m = (t >= k * seg) & (t < (k + 1) * seg)
        if m.any():
            u = (t[m] - k * seg) / seg
            sig[m] = (amplitude / n) * (k + 10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5)
    sig[t >= duration - 1e-9] = amplitude
    return sig, t


class TestSmoothnessBehaviour(unittest.TestCase):
    def test_ideal_reach_scores_near_published_healthy_value(self):
        """Healthy planar reaching sits near SPARC -1.4 in the literature."""
        sig, t = min_jerk()
        r = CM.smoothness(sig, t, FS)
        self.assertIsNotNone(r["sparc"])
        self.assertLess(abs(r["sparc"] - (-1.4)), 0.4,
                        f"ideal reach should be ~-1.4, got {r['sparc']}")

    def test_jerky_movement_scores_worse_than_smooth(self):
        smooth, ts = min_jerk()
        jerky, tj = sub_movements(4)
        a = CM.smoothness(smooth, ts, FS)["sparc"]
        b = CM.smoothness(jerky, tj, FS)["sparc"]
        self.assertGreater(a, b, "smooth must score closer to zero than jerky")
        self.assertLess(b, -2.0, "4 sub-movements should read clearly unsmooth")

    def test_more_submovements_is_progressively_worse(self):
        vals = []
        for n in (1, 2, 4, 6):
            sig, t = sub_movements(n)
            vals.append(CM.smoothness(sig, t, FS)["sparc"])
        for earlier, later in zip(vals, vals[1:]):
            self.assertGreaterEqual(earlier + 0.05, later)

    def test_sparc_is_duration_independent(self):
        """The defining property: moving the same way but slower must NOT be
        scored as less smooth. A patient who moves slowly is not less
        coordinated, and penalising them would be clinically wrong."""
        fast, tf = min_jerk(duration=1.5)
        slow, ts = min_jerk(duration=3.0)
        a = CM.smoothness(fast, tf, FS)["sparc"]
        b = CM.smoothness(slow, ts, FS)["sparc"]
        self.assertLess(abs(a - b), 0.4, f"SPARC drifted with duration: {a} vs {b}")

    def test_ldlj_does_respond_to_duration(self):
        """LDLJ is duration-sensitive by construction; the two metrics answer
        different questions and that is why both are reported."""
        fast, tf = min_jerk(duration=1.5)
        slow, ts = min_jerk(duration=3.0)
        a = CM.smoothness(fast, tf, FS)["ldlj"]
        b = CM.smoothness(slow, ts, FS)["ldlj"]
        self.assertGreater(abs(a - b), 0.3)

    def test_sensor_noise_does_not_masquerade_as_tremor(self):
        """High-frequency sensor noise must be rejected by the cut-off, or
        every session would look pathological."""
        np.random.seed(5)
        sig, t = min_jerk()
        clean = CM.smoothness(sig, t, FS)["sparc"]
        noisy = CM.smoothness(sig + np.random.normal(0, 0.4, sig.size), t, FS)["sparc"]
        self.assertLess(abs(clean - noisy), 0.4)

    def test_real_tremor_is_detected(self):
        """A 6 Hz oscillation is inside the movement band and must count."""
        sig, t = min_jerk()
        tremor = sig + 3.0 * np.sin(2 * math.pi * 6 * t)
        self.assertLess(CM.smoothness(tremor, t, FS)["sparc"],
                        CM.smoothness(sig, t, FS)["sparc"] - 0.5)

    def test_both_metrics_are_negative(self):
        sig, t = min_jerk()
        r = CM.smoothness(sig, t, FS)
        self.assertLess(r["sparc"], 0)
        self.assertLess(r["ldlj"], 0)

    def test_degenerate_input_returns_none_not_a_wrong_number(self):
        for vals, times in (([], []), ([1.0], [0.0]), ([5.0] * 40, list(np.arange(40) / FS))):
            r = CM.smoothness(vals, times, FS)
            self.assertIn("sparc", r)
            if len(vals) < 8:
                self.assertIsNone(r["sparc"])

    def test_banding_is_monotonic(self):
        self.assertEqual(CM.sparc_band(-1.4)[0], "good")
        self.assertEqual(CM.sparc_band(-2.2)[0], "fair")
        self.assertEqual(CM.sparc_band(-4.0)[0], "poor")
        self.assertEqual(CM.sparc_band(None)[0], "unknown")


class TestMDC(unittest.TestCase):
    def test_per_joint_values_differ(self):
        """A single flat threshold for every joint was the bug."""
        shoulder = CM.mdc_for("Shoulder Abduction-Adduction")
        knee = CM.mdc_for("Knee Flexion-Extension")
        elbow = CM.mdc_for("Elbow Flexion-Extension")
        self.assertNotEqual(shoulder, knee)
        self.assertNotEqual(knee, elbow)
        self.assertGreater(shoulder, elbow)

    def test_shoulder_matches_the_published_figure(self):
        self.assertAlmostEqual(CM.mdc_for("Shoulder Abduction-Adduction"), 8.0, places=1)

    def test_knee_matches_the_published_figure(self):
        self.assertAlmostEqual(CM.mdc_for("Knee Flexion-Extension"), 6.3, places=1)

    def test_unknown_exercise_gets_a_conservative_default(self):
        self.assertGreaterEqual(CM.mdc_for("Something Unmeasured"), 5.0)

    def test_sub_mdc_change_is_not_called_real(self):
        self.assertFalse(CM.exceeds_mdc(5.0, "Shoulder Abduction-Adduction"))
        self.assertTrue(CM.exceeds_mdc(9.0, "Shoulder Abduction-Adduction"))

    def test_direction_does_not_matter(self):
        self.assertEqual(CM.exceeds_mdc(9.0, "Neck Rotation"),
                         CM.exceeds_mdc(-9.0, "Neck Rotation"))

    def test_trend_labels_respect_mdc(self):
        import report as R
        self.assertEqual(R._trend(5.0, "Shoulder Abduction-Adduction"), "stable")
        self.assertEqual(R._trend(9.0, "Shoulder Abduction-Adduction"), "improving")
        self.assertEqual(R._trend(-9.0, "Shoulder Abduction-Adduction"), "declining")
        # the same 5 deg IS meaningful at the elbow
        self.assertEqual(R._trend(5.0, "Elbow Flexion-Extension"), "improving")


class TestRepAggregation(unittest.TestCase):
    def test_summarise_skips_missing_values(self):
        reps = [{"sparc": -1.5, "ldlj": -5.0}, {"sparc": None, "ldlj": None},
                {"sparc": -2.5, "ldlj": -6.0}]
        s = CM.summarise_reps(reps)
        self.assertEqual(s["n_reps_assessed"], 2)
        self.assertAlmostEqual(s["sparc_mean"], -2.0, places=3)
        self.assertAlmostEqual(s["sparc_worst"], -2.5, places=3)

    def test_empty_history_is_safe(self):
        s = CM.summarise_reps([])
        self.assertIsNone(s["sparc_mean"])
        self.assertEqual(s["n_reps_assessed"], 0)

    def test_detector_records_the_metrics_per_rep(self):
        """The report can only show these if the detector stores them."""
        from exercise_detector import ExerciseDetector
        det = ExerciseDetector("Elbow Flexion-Extension", target_angle=50)
        sig, t = min_jerk(duration=2.0, amplitude=130)
        for a, _ in zip(180 - sig, t):
            det.process_frame(float(a))
        for a in np.linspace(50, 180, 60):
            det.process_frame(float(a))
        if det.rep_history:
            self.assertIn("sparc", det.rep_history[0])
            self.assertIn("ldlj", det.rep_history[0])


if __name__ == "__main__":
    unittest.main()
