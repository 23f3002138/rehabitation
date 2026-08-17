"""Tests for sensor-agnostic motion_features.MotionTracker."""
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from motion_features import MotionTracker, HOLD_READY_SEC, SCARECROW_ABD_DEG  # noqa: E402
import exercises as EX  # noqa: E402


def _base_joints():
    """Neutral standing T-pose-ish skeleton in metres (Kinect ids)."""
    J = {}
    # spine
    J[0] = (0.0, 0.0, 2.5)       # SpineBase
    J[1] = (0.0, 0.25, 2.5)      # SpineMid
    J[20] = (0.0, 0.50, 2.5)     # SpineShoulder
    J[2] = (0.0, 0.60, 2.5)      # Neck
    J[3] = (0.0, 0.76, 2.5)      # Head
    # shoulders / arms down
    for sh, el, wr, ha, tip, th, xo in (
            (4, 5, 6, 7, 21, 22, -0.20),
            (8, 9, 10, 11, 23, 24, 0.20)):
        J[sh] = (xo, 0.50, 2.5)
        J[el] = (xo, 0.20, 2.5)
        J[wr] = (xo, -0.05, 2.5)
        J[ha] = (xo, -0.12, 2.5)
        J[tip] = (xo, -0.20, 2.5)
        J[th] = (xo + 0.04 * (1 if xo > 0 else -1), -0.10, 2.5)
    # legs
    for hip, kn, an, fo, xo in (
            (12, 13, 14, 15, -0.10),
            (16, 17, 18, 19, 0.10)):
        J[hip] = (xo, 0.0, 2.5)
        J[kn] = (xo, -0.45, 2.5)
        J[an] = (xo, -0.90, 2.5)
        J[fo] = (xo, -0.95, 2.45)
    return J


class MotionTrackerTest(unittest.TestCase):
    def test_empty_joints_safe(self):
        mt = MotionTracker()
        out = mt.update({})
        self.assertFalse(out["tracked"])
        self.assertFalse(out["jumpEdge"])

    def test_jump_edge_fires_once(self):
        mt = MotionTracker()
        J = _base_joints()
        calib = EX.posture_baseline(J) if hasattr(EX, "posture_baseline") else {
            "torso_len": 0.5, "hip_y": 0.0, "spine": (0.0, 1.0, 0.0)
        }
        # First frame — calibrate-ish standing
        a = mt.update(J, calib, dt=1 / 30)
        self.assertTrue(a["tracked"])
        self.assertFalse(a["jumpEdge"])

        # Raise hips enough for a jump
        J2 = dict(J)
        for k in list(J2):
            x, y, z = J2[k]
            J2[k] = (x, y + 0.12, z)  # whole body hop (~24% of 0.5 torso)
        # Only hips/spine matter for jumpRise; bump SpineBase
        J2[0] = (0.0, 0.12, 2.5)
        b = mt.update(J2, calib, dt=1 / 30)
        self.assertTrue(b["jump"] or b["jumpRise"] >= 0.10)
        # Rising edge may fire here
        edge1 = b["jumpEdge"]
        c = mt.update(J2, calib, dt=1 / 30)
        self.assertFalse(c["jumpEdge"], "held jump must not re-fire edge")
        self.assertTrue(edge1 or b["jump"], "jump should be detected")

    def test_scarecrow_hold_ready(self):
        mt = MotionTracker()
        J = _base_joints()
        calib = {"torso_len": 0.5, "hip_y": 0.0, "spine": (0.0, 1.0, 0.0)}
        # Arms abducted to ~90° (elbows out to the side at shoulder height)
        J[5] = (-0.50, 0.50, 2.5)   # L elbow
        J[9] = (0.50, 0.50, 2.5)    # R elbow
        J[6] = (-0.75, 0.50, 2.5)
        J[10] = (0.75, 0.50, 2.5)
        J[7] = (-0.82, 0.50, 2.5)
        J[11] = (0.82, 0.50, 2.5)

        ready = False
        for _ in range(int(HOLD_READY_SEC * 30) + 5):
            out = mt.update(J, calib, dt=1 / 30)
            if out["scarecrowReady"]:
                ready = True
                break
        self.assertTrue(out["scarecrow"] or (out["abdL"] and out["abdL"] >= SCARECROW_ABD_DEG * 0.5))
        self.assertTrue(ready, "scarecrowReady should fire after hold duration")

    def test_hold_ready_on_angle_target(self):
        mt = MotionTracker()
        J = _base_joints()
        calib = {"torso_len": 0.5, "hip_y": 0.0, "spine": (0.0, 1.0, 0.0)}
        ready = False
        for _ in range(40):
            out = mt.update(J, calib, angle=60.0, target=55.0,
                            direction="sweep", dt=1 / 30)
            if out["holdReady"]:
                ready = True
                break
        self.assertTrue(ready)
        # Still holding — no second edge
        out2 = mt.update(J, calib, angle=60.0, target=55.0,
                         direction="sweep", dt=1 / 30)
        self.assertFalse(out2["holdReady"])


if __name__ == "__main__":
    unittest.main()
