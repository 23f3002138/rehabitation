"""Tracking must survive the Kinect flickering individual joints.

The sensor drops single joints constantly — occlusion, fast motion, the edge
of the depth frustum. Before these behaviours existed, one missed frame on any
required joint deleted it outright and compute_angle() returned None, so the
app reported "not tracked" while the patient was standing there exercising.
"""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import exercises as EX
from kinect_reader import JointFrameReader


def clean_skeleton(t=0.0):
    """A full skeleton mid shoulder-abduction."""
    inten = 0.5 - 0.5 * math.cos(t)
    th = math.radians(5 + inten * 130)
    j = {0: (0, 0, 2), 1: (0, .25, 2), 20: (0, .5, 2), 2: (0, .6, 2), 3: (0, .76, 2),
         4: (-.2, .5, 2), 8: (.2, .5, 2), 12: (-.1, 0, 2), 16: (.1, 0, 2),
         13: (-.1, -.45, 2), 17: (.1, -.45, 2), 14: (-.1, -.9, 2), 18: (.1, -.9, 2),
         5: (-.2, .2, 2), 6: (-.2, -.1, 2)}
    sh = j[8]
    j[9] = (sh[0] + .30 * math.sin(th), sh[1] - .30 * math.cos(th), sh[2])
    j[10] = (sh[0] + .60 * math.sin(th), sh[1] - .60 * math.cos(th), sh[2])
    return j


class TestJointHold(unittest.TestCase):
    def setUp(self):
        self.r = JointFrameReader(mode="simulated")

    def _feed(self, joints):
        return self.r._apply_joint_smoothing(joints, {k: 2 for k in joints})

    def test_a_single_dropped_frame_does_not_lose_the_joint(self):
        full = clean_skeleton()
        self._feed(full)
        without = {k: v for k, v in full.items() if k != 8}   # R.Shoulder blinks
        out = self._feed(without)
        self.assertIn(8, out, "one missed frame must not delete a joint")

    def test_joint_is_dropped_once_the_hold_window_expires(self):
        full = clean_skeleton()
        self._feed(full)
        without = {k: v for k, v in full.items() if k != 8}
        for _ in range(self.r.HOLD_FRAMES + 2):
            out = self._feed(without)
        self.assertNotIn(8, out, "a genuinely absent joint must eventually go")

    def test_priority_joints_are_held_longer(self):
        self.r.set_priority_joints([8])
        full = clean_skeleton()
        self._feed(full)
        without = {k: v for k, v in full.items() if k != 8}
        for _ in range(self.r.HOLD_FRAMES + 2):
            out = self._feed(without)
        self.assertIn(8, out, "the exercise's own joints get a longer window")

    def test_held_position_is_the_last_known_one(self):
        full = clean_skeleton()
        for _ in range(20):
            self._feed(full)          # let the EMA settle
        settled = self._feed(full)[8]
        out = self._feed({k: v for k, v in full.items() if k != 8})
        self.assertEqual(out[8], settled)

    def test_recovery_clears_the_missing_counter(self):
        full = clean_skeleton()
        self._feed(full)
        without = {k: v for k, v in full.items() if k != 8}
        for _ in range(self.r.HOLD_FRAMES - 1):
            self._feed(without)
        self._feed(full)                       # joint comes back
        for _ in range(self.r.HOLD_FRAMES - 1):
            out = self._feed(without)          # ...and can drop out again
        self.assertIn(8, out)

    def test_held_joints_are_reported(self):
        full = clean_skeleton()
        self._feed(full)
        self._feed({k: v for k, v in full.items() if k != 8})
        self.assertIn(8, self.r.held_joints())


class TestBodyFrameResilience(unittest.TestCase):
    """body_frame() is needed by every segment-vs-body exercise. Returning None
    whenever one of four joints flickered meant a dropout on the patient's LEFT
    shoulder stopped measuring the RIGHT arm they were exercising."""

    FULL = {EX.SPINE_BASE: (0, 0, 2), EX.SPINE_SHOULDER: (0, .5, 2),
            EX.NECK: (0, .6, 2),
            EX.SHOULDER_LEFT: (-.2, .5, 2), EX.SHOULDER_RIGHT: (.2, .5, 2),
            EX.HIP_LEFT: (-.1, 0, 2), EX.HIP_RIGHT: (.1, 0, 2)}

    def _without(self, *ids):
        return {k: v for k, v in self.FULL.items() if k not in ids}

    def test_resolves_with_everything_present(self):
        self.assertIsNotNone(EX.body_frame(self.FULL))

    def test_survives_one_missing_shoulder(self):
        for missing in (EX.SHOULDER_LEFT, EX.SHOULDER_RIGHT):
            self.assertIsNotNone(EX.body_frame(self._without(missing)))

    def test_survives_both_shoulders_missing(self):
        """Falls back to the pelvis for the lateral axis."""
        self.assertIsNotNone(
            EX.body_frame(self._without(EX.SHOULDER_LEFT, EX.SHOULDER_RIGHT)))

    def test_survives_missing_spine_shoulder(self):
        """Falls back to Neck for the vertical axis."""
        self.assertIsNotNone(EX.body_frame(self._without(EX.SPINE_SHOULDER)))

    def test_axes_stay_orthonormal_on_every_fallback(self):
        import numpy as np
        for missing in ((), (EX.SHOULDER_LEFT,), (EX.SPINE_SHOULDER,),
                        (EX.SHOULDER_LEFT, EX.SHOULDER_RIGHT)):
            f = EX.body_frame(self._without(*missing))
            self.assertIsNotNone(f, f"missing={missing}")
            x, y, z = f
            for v in (x, y, z):
                self.assertAlmostEqual(float(np.linalg.norm(v)), 1.0, places=5)
            self.assertAlmostEqual(float(np.dot(x, y)), 0.0, places=5)
            self.assertAlmostEqual(float(np.dot(y, z)), 0.0, places=5)

    def test_lateral_axis_points_the_same_way_on_the_pelvis_fallback(self):
        """The hip fallback must not silently invert left/right."""
        import numpy as np
        full = EX.body_frame(self.FULL)[0]
        hips = EX.body_frame(self._without(EX.SHOULDER_LEFT, EX.SHOULDER_RIGHT))[0]
        self.assertGreater(float(np.dot(full, hips)), 0.9)

    def test_returns_none_only_when_nothing_is_usable(self):
        self.assertIsNone(EX.body_frame({EX.SPINE_BASE: (0, 0, 2)}))


class TestMeasurementSurvivesFlicker(unittest.TestCase):
    EXERCISE, SIDE = "Shoulder Abduction-Adduction", "Right"

    def _loss_rate(self, flicker, hold):
        random.seed(11)
        r = JointFrameReader(mode="simulated")
        if not hold:
            r.HOLD_FRAMES = 0
            r.PRIORITY_HOLD_FRAMES = 0
        r.set_priority_joints(EX.required_joints(self.EXERCISE, self.SIDE))
        calib, lost, total = None, 0, 0
        for i in range(600):
            clean = clean_skeleton(i * 0.04)
            seen = {k: v for k, v in clean.items() if random.random() > flicker}
            joints = r._apply_joint_smoothing(seen, {k: 2 for k in seen})
            if calib is None and i > 40:
                calib = EX.capture_calibration(joints, self.SIDE)
            if calib:
                total += 1
                if EX.compute_angle(self.EXERCISE, joints, self.SIDE, calib) is None:
                    lost += 1
        return lost / max(1, total)

    def test_realistic_flicker_no_longer_breaks_measurement(self):
        """10% per-joint dropout is ordinary for a Kinect at 2-3 m."""
        self.assertLess(self._loss_rate(0.10, hold=True), 0.02)

    def test_hold_is_what_makes_the_difference(self):
        without = self._loss_rate(0.10, hold=False)
        with_hold = self._loss_rate(0.10, hold=True)
        self.assertGreater(without, 0.1, "sanity: flicker should break the old path")
        self.assertLess(with_hold, without / 5)

    def test_survives_heavy_flicker(self):
        self.assertLess(self._loss_rate(0.20, hold=True), 0.05)

    def test_clean_input_is_never_lost(self):
        self.assertEqual(self._loss_rate(0.0, hold=True), 0.0)


class TestGraspConfidence(unittest.TestCase):
    """An inferred fingertip is placed on the hand joint, so the raw distance
    is ~0 and the hand reads CLOSED forever — which made Monster Blaster fire
    continuously and never release."""

    HAND = {11: (0.4, 0.1, 1.75)}

    def test_inferred_tip_collapsed_on_hand_is_not_a_fist(self):
        j = dict(self.HAND); j[23] = (0.4, 0.1, 1.75)
        r = EX.compute_hand_grasp(j, "Right", {23: EX.TRACK_INFERRED})
        self.assertEqual(r["state"], "unknown")
        self.assertFalse(r["closed"])

    def test_inferred_tip_is_not_trusted_even_when_offset(self):
        j = dict(self.HAND); j[23] = (0.44, 0.1, 1.75)
        r = EX.compute_hand_grasp(j, "Right", {23: EX.TRACK_INFERRED})
        self.assertEqual(r["state"], "unknown")

    def test_tracked_tip_is_trusted(self):
        j = dict(self.HAND); j[23] = (0.44, 0.1, 1.75)
        self.assertEqual(
            EX.compute_hand_grasp(j, "Right", {23: EX.TRACK_TRACKED})["state"], "closed")
        j[23] = (0.58, 0.1, 1.75)
        self.assertEqual(
            EX.compute_hand_grasp(j, "Right", {23: EX.TRACK_TRACKED})["state"], "open")

    def test_sensor_hand_state_wins(self):
        for val, want in ((EX.HANDSTATE_CLOSED, "closed"),
                          (EX.HANDSTATE_OPEN, "open"),
                          (EX.HANDSTATE_LASSO, "open")):
            j = dict(self.HAND); j[EX.HAND_STATE_RIGHT] = (val, 1)
            r = EX.compute_hand_grasp(j, "Right", {})
            self.assertEqual(r["state"], want)
            self.assertEqual(r["source"], "sensor")

    def test_untracked_hand_state_falls_through_to_unknown(self):
        j = dict(self.HAND); j[EX.HAND_STATE_RIGHT] = (EX.HANDSTATE_NOTTRACKED, 0)
        self.assertEqual(EX.compute_hand_grasp(j, "Right", {})["state"], "unknown")


class TestHeadOrientationFallback(unittest.TestCase):
    """Kinect V2 reports a ZERO quaternion for the Head leaf joint, so without
    a fallback chain Neck Rotation (Owl Watch) has nothing to measure."""

    @staticmethod
    def _yaw_q(deg):
        y = math.radians(deg)
        return (math.cos(y / 2), 0.0, math.sin(y / 2), 0.0)

    def test_falls_back_to_neck_when_head_is_zero(self):
        j = {EX.HEAD_QUAT: (0, 0, 0, 0), EX.NECK_QUAT: self._yaw_q(40)}
        self.assertIsNotNone(EX.get_head_orientation(j))
        self.assertEqual(EX.head_orientation_source(j), "Neck")

    def test_falls_back_to_spine_shoulder(self):
        j = {EX.HEAD_QUAT: (0, 0, 0, 0), EX.NECK_QUAT: (0, 0, 0, 0),
             EX.SPINE_QUAT: self._yaw_q(40)}
        self.assertIsNotNone(EX.get_head_orientation(j))
        self.assertEqual(EX.head_orientation_source(j), "SpineShoulder")

    def test_reports_none_when_nothing_is_usable(self):
        j = {EX.HEAD_QUAT: (0, 0, 0, 0)}
        self.assertIsNone(EX.get_head_orientation(j))
        self.assertIsNone(EX.head_orientation_source(j))

    def test_neck_rotation_measures_through_the_fallback(self):
        calib = {"head_quat0": self._yaw_q(0)}
        j = {EX.HEAD_QUAT: (0, 0, 0, 0), EX.NECK_QUAT: self._yaw_q(35)}
        a = EX.angle_neck_rotation(j, None, calib)
        self.assertIsNotNone(a)
        self.assertAlmostEqual(abs(a), 35, delta=2)


if __name__ == "__main__":
    unittest.main()
