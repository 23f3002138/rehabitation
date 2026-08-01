"""Unit tests for exercises.py — verified against the worked examples in the
exercise specification document (Exercises 1-10)."""

import math
import sys
import os
import unittest

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'src'))

import exercises as EX


def make_body(joints_extra=None):
    """Neutral standing skeleton facing the sensor (+x = patient's right, +y up, +z forward)."""
    j = {
        EX.SPINE_BASE: (0.0, 0.0, 2.0),
        EX.SPINE_MID: (0.0, 0.25, 2.0),
        EX.SPINE_SHOULDER: (0.0, 0.5, 2.0),
        EX.NECK: (0.0, 0.6, 2.0),
        EX.HEAD: (0.0, 0.76, 2.0),
        EX.SHOULDER_LEFT: (-0.2, 0.5, 2.0),
        EX.SHOULDER_RIGHT: (0.2, 0.5, 2.0),
        EX.ELBOW_RIGHT: (0.2, 0.2, 2.0),
        EX.WRIST_RIGHT: (0.2, -0.1, 2.0),
        EX.ELBOW_LEFT: (-0.2, 0.2, 2.0),
        EX.WRIST_LEFT: (-0.2, -0.1, 2.0),
        EX.HIP_LEFT: (-0.1, 0.0, 2.0),
        EX.HIP_RIGHT: (0.1, 0.0, 2.0),
        EX.KNEE_RIGHT: (0.1, -0.45, 2.0),
        EX.ANKLE_RIGHT: (0.1, -0.9, 2.0),
        EX.KNEE_LEFT: (-0.1, -0.45, 2.0),
        EX.ANKLE_LEFT: (-0.1, -0.9, 2.0),
    }
    if joints_extra:
        j.update(joints_extra)
    return j


class TestSpecWorkedExamples(unittest.TestCase):
    # --- Exercise 1: Elbow Flexion (Section 5 example coordinates) ---
    def test_elbow_example_nearly_extended(self):
        theta = EX.vertex_angle((0.30, 1.20, 2.00), (0.40, 1.00, 2.00), (0.55, 0.85, 2.00))
        # Exact math for these coordinates: atan2(0.015, -0.045) = 161.57 deg (nearly extended)
        self.assertAlmostEqual(theta, 161.57, delta=0.1)

    def test_elbow_atan2_master_equation(self):
        # Spec example: A.B = -0.0525, ||AxB|| = 0.0075 -> theta = 171 deg
        theta = math.degrees(math.atan2(0.0075, -0.0525))
        self.assertAlmostEqual(theta, 171.87, delta=1.0)

    # --- Exercise 2: Knee Flexion (Section 5 example coordinates) ---
    def test_knee_example_nearly_extended(self):
        theta = EX.vertex_angle((0.30, 0.95, 2.10), (0.35, 0.60, 2.05), (0.40, 0.25, 2.00))
        self.assertGreater(theta, 170.0)  # nearly fully extended

    # --- Exercise 10: Neck Rotation quaternion yaw (Section 5 example) ---
    def test_quaternion_yaw_45(self):
        yaw = EX.quaternion_yaw((0.9239, 0.0, 0.0, 0.3827))
        self.assertAlmostEqual(yaw, 45.0, delta=0.05)

    # --- Section 7: Angular velocity, central difference ---
    def test_central_velocity(self):
        dt = 1.0 / 30.0
        angles = [170.0, 165.0, 160.0]
        times = [0.0, dt, 2 * dt]
        vel = EX.central_velocity(angles, times)
        # omega = (160 - 170) / (2 * dt) = -150 deg/s (spec: -151.5 with dt rounded to 0.033)
        self.assertAlmostEqual(vel[1], -150.0, delta=0.5)

    # --- Section 8: Angular acceleration ---
    def test_central_acceleration(self):
        dt = 1.0 / 30.0
        angles = [170.0, 165.0, 158.0]
        times = [0.0, dt, 2 * dt]
        acc = EX.central_acceleration(angles, times)
        # alpha = (158 - 330 + 170) / dt^2 = -1800 deg/s^2 (spec: -1837 with rounding)
        self.assertAlmostEqual(acc[1], -1800.0, delta=5.0)


class TestSignedBodyFrameAngles(unittest.TestCase):
    def test_shoulder_flexion_90_forward(self):
        # Right arm horizontal forward (toward sensor = -z, patient faces the Kinect)
        j = make_body({EX.ELBOW_RIGHT: (0.2, 0.5, 1.7)})
        self.assertAlmostEqual(EX.angle_shoulder_flexion(j, "Right"), 90.0, delta=0.5)

    def test_shoulder_extension_negative(self):
        # Right arm backward (away from sensor = +z)
        j = make_body({EX.ELBOW_RIGHT: (0.2, 0.35, 2.2)})
        self.assertLess(EX.angle_shoulder_flexion(j, "Right"), 0.0)

    def test_shoulder_abduction_90(self):
        # Spec Ex-4 example: shoulder (0.40,1.30,2.00), elbow (0.70,1.30,2.00) -> 90 deg
        j = make_body({EX.SHOULDER_RIGHT: (0.40, 1.30, 2.00), EX.ELBOW_RIGHT: (0.70, 1.30, 2.00)})
        self.assertAlmostEqual(EX.angle_shoulder_abduction(j, "Right"), 90.0, delta=0.5)

    def test_shoulder_abduction_left_side(self):
        j = make_body({EX.ELBOW_LEFT: (-0.5, 0.5, 2.0)})  # left arm out sideways
        self.assertAlmostEqual(EX.angle_shoulder_abduction(j, "Left"), 90.0, delta=0.5)

    def test_hip_flexion_90(self):
        # Thigh horizontal forward (toward sensor)
        j = make_body({EX.KNEE_RIGHT: (0.1, 0.0, 1.55)})
        self.assertAlmostEqual(EX.angle_hip_flexion(j, "Right"), 90.0, delta=0.5)

    def test_hip_abduction_45(self):
        L = 0.45
        j = make_body({EX.KNEE_RIGHT: (0.1 + L * math.sin(math.radians(45)),
                                       0.0 - L * math.cos(math.radians(45)), 2.0)})
        self.assertAlmostEqual(EX.angle_hip_abduction(j, "Right"), 45.0, delta=0.5)

    def test_hip_rotation_30(self):
        # Seated: shank swings 30 deg sideways (thigh forward toward sensor)
        L = 0.42
        kn = (0.1, 0.0, 1.55)
        j = make_body({EX.KNEE_RIGHT: kn,
                       EX.ANKLE_RIGHT: (kn[0] + L * math.sin(math.radians(30)),
                                        kn[1] - L * math.cos(math.radians(30)), kn[2])})
        self.assertAlmostEqual(EX.angle_hip_rotation(j, "Right"), 30.0, delta=0.5)

    def test_neck_flexion_45(self):
        # Chin toward chest = head tilts toward the sensor (-z)
        hl = 0.16
        j = make_body({EX.HEAD: (0.0, 0.6 + hl * math.cos(math.radians(45)),
                                 2.0 - hl * math.sin(math.radians(45)))})
        self.assertAlmostEqual(EX.angle_neck_flexion(j), 45.0, delta=0.5)

    def test_neck_extension_negative(self):
        j = make_body({EX.HEAD: (0.0, 0.72, 2.1)})  # head tilted back (away from sensor)
        self.assertLess(EX.angle_neck_flexion(j), 0.0)

    def test_neck_lateral_right_30(self):
        hl = 0.16
        j = make_body({EX.HEAD: (0.0 + hl * math.sin(math.radians(30)),
                                 0.6 + hl * math.cos(math.radians(30)), 2.0)})
        self.assertAlmostEqual(EX.angle_neck_lateral(j), 30.0, delta=0.5)

    def test_neck_rotation_via_quaternion(self):
        # Yaw about the vertical axis, relative to the session calibration
        yaw = math.radians(45.0)
        calib = {"head_quat0": (1.0, 0.0, 0.0, 0.0)}
        j = make_body({EX.HEAD_QUAT: (math.cos(yaw / 2), 0.0, math.sin(yaw / 2), 0.0)})
        self.assertAlmostEqual(EX.angle_neck_rotation(j, calib=calib), 45.0, delta=0.1)

    def test_neck_rotation_with_odd_calibration(self):
        # Kinect bone orientations have arbitrary reference frames - the
        # relative-quaternion method must still return the turn angle.
        q0 = (0.9914, 0.1045, 0.0, -0.0698)  # odd resting orientation
        yaw = math.radians(50.0)
        qy = (math.cos(yaw / 2), 0.0, math.sin(yaw / 2), 0.0)
        # q = qy * q0 (turn 50 deg from the odd rest pose)
        q = EX.quat_multiply(qy, q0)
        calib = {"head_quat0": q0}
        j = make_body({EX.HEAD_QUAT: q})
        self.assertAlmostEqual(EX.angle_neck_rotation(j, calib=calib), 50.0, delta=1.0)

    def test_neck_rotation_none_without_quaternion(self):
        j = make_body()  # no orientation available
        self.assertIsNone(EX.angle_neck_rotation(j, calib={}))

    def test_neck_flexion_quaternion_fallback(self):
        # Without the Head position joint, flexion falls back to quaternion pitch
        pitch = math.radians(30.0)
        calib = {"head_quat0": (1.0, 0.0, 0.0, 0.0)}
        j = make_body({EX.HEAD_QUAT: (math.cos(pitch / 2), math.sin(pitch / 2), 0.0, 0.0)})
        del j[EX.HEAD]
        self.assertAlmostEqual(EX.angle_neck_flexion(j, calib=calib), 30.0, delta=0.1)

    def test_neck_lateral_quaternion_fallback(self):
        roll = math.radians(-25.0)
        calib = {"head_quat0": (1.0, 0.0, 0.0, 0.0)}
        j = make_body({EX.HEAD_QUAT: (math.cos(roll / 2), 0.0, 0.0, math.sin(roll / 2))})
        del j[EX.HEAD]
        self.assertAlmostEqual(EX.angle_neck_lateral(j, calib=calib), -25.0, delta=0.1)

    def test_zero_head_quat_falls_back_to_neck_quat(self):
        yaw = math.radians(40.0)
        calib = {"head_quat0": (1.0, 0.0, 0.0, 0.0)}
        j = make_body({EX.HEAD_QUAT: (0.0, 0.0, 0.0, 0.0),   # Kinect leaf joint = zero
                       EX.NECK_QUAT: (math.cos(yaw / 2), 0.0, math.sin(yaw / 2), 0.0)})
        self.assertAlmostEqual(EX.angle_neck_rotation(j, calib=calib), 40.0, delta=0.1)


class TestCompensation(unittest.TestCase):
    def test_trunk_lean_detected(self):
        j = make_body()
        calib = EX.capture_calibration(j, "Right")
        # Lean trunk forward ~22 deg
        j2 = make_body({EX.SPINE_SHOULDER: (0.0, 0.46, 2.2)})
        bad, msg = EX.comp_trunk_lean(j2, "Right", calib)
        self.assertTrue(bad)

    def test_no_compensation_when_still(self):
        j = make_body()
        calib = EX.capture_calibration(j, "Right")
        bad, _ = EX.comp_trunk_lean(j, "Right", calib)
        self.assertFalse(bad)

    def test_shoulder_hiking_detected(self):
        j = make_body()
        calib = EX.capture_calibration(j, "Right")
        j2 = make_body({EX.SHOULDER_RIGHT: (0.2, 0.58, 2.0)})  # +8 cm elevation
        bad, msg = EX.comp_trunk_and_hiking(j2, "Right", calib)
        self.assertTrue(bad)


class TestMovementPlaneGate(unittest.TestCase):
    """Each exercise must only count motion in its own anatomical plane."""

    def test_forward_raise_rejected_by_abduction(self):
        # Arm raised forward (flexion movement) while doing Shoulder Abduction
        j = make_body({EX.ELBOW_RIGHT: (0.2, 0.5, 1.7)})  # forward, horizontal
        ok, msg = EX.check_movement_plane("Shoulder Abduction-Adduction", j, "Right")
        self.assertFalse(ok)

    def test_side_raise_rejected_by_flexion(self):
        # Arm raised sideways (abduction movement) while doing Shoulder Flexion
        j = make_body({EX.ELBOW_RIGHT: (0.5, 0.5, 2.0)})  # sideways, horizontal
        ok, msg = EX.check_movement_plane("Shoulder Flexion-Extension", j, "Right")
        self.assertFalse(ok)

    def test_forward_raise_accepted_by_flexion(self):
        j = make_body({EX.ELBOW_RIGHT: (0.2, 0.5, 1.7)})
        ok, _ = EX.check_movement_plane("Shoulder Flexion-Extension", j, "Right")
        self.assertTrue(ok)

    def test_side_raise_accepted_by_abduction(self):
        j = make_body({EX.ELBOW_RIGHT: (0.5, 0.5, 2.0)})
        ok, _ = EX.check_movement_plane("Shoulder Abduction-Adduction", j, "Right")
        self.assertTrue(ok)

    def test_neutral_position_always_ok(self):
        j = make_body()  # arm hanging down
        for ex in ("Shoulder Flexion-Extension", "Shoulder Abduction-Adduction"):
            ok, _ = EX.check_movement_plane(ex, j, "Right")
            self.assertTrue(ok)

    def test_hip_forward_kick_rejected_by_abduction(self):
        j = make_body({EX.KNEE_RIGHT: (0.1, 0.0, 1.55)})  # thigh forward
        ok, _ = EX.check_movement_plane("Hip Abduction-Adduction", j, "Right")
        self.assertFalse(ok)

    def test_hip_rotation_rejects_forward_kick(self):
        # Shank kicked forward (knee extending) instead of swinging sideways
        kn = (0.1, 0.0, 1.55)
        j = make_body({EX.KNEE_RIGHT: kn, EX.ANKLE_RIGHT: (0.1, -0.1, 1.15)})
        ok, _ = EX.check_movement_plane("Hip Internal-External Rotation", j, "Right")
        self.assertFalse(ok)

    def test_neck_side_tilt_rejected_by_flexion(self):
        hl = 0.16
        j = make_body({EX.HEAD: (0.0 + hl * math.sin(math.radians(40)),
                                 0.6 + hl * math.cos(math.radians(40)), 2.0)})
        ok, _ = EX.check_movement_plane("Neck Flexion-Extension", j, "Right")
        self.assertFalse(ok)

    def test_elbow_knee_not_gated(self):
        j = make_body()
        ok, _ = EX.check_movement_plane("Elbow Flexion-Extension", j, "Right")
        self.assertTrue(ok)


class TestDetectorAllDirections(unittest.TestCase):
    def _run_angles(self, det, angle_seq):
        res = None
        for a in angle_seq:
            res = det.process_frame(a)
        return res

    def test_decrease_direction_elbow_rep(self):
        from exercise_detector import ExerciseDetector
        det = ExerciseDetector("Elbow Flexion-Extension", target_angle=50.0)
        seq = [175, 170, 150, 120, 90, 60, 48, 45, 60, 100, 140, 165, 175]
        res = self._run_angles(det, seq)
        self.assertEqual(res["rep_count"], 1)

    def test_increase_direction_shoulder_rep(self):
        from exercise_detector import ExerciseDetector
        det = ExerciseDetector("Shoulder Flexion-Extension", target_angle=120.0)
        seq = [5, 10, 40, 70, 100, 125, 130, 100, 60, 30, 10, 5]
        res = self._run_angles(det, seq)
        self.assertEqual(res["rep_count"], 1)

    def test_abort_discards_rep_completely(self):
        from exercise_detector import ExerciseDetector
        det = ExerciseDetector("Shoulder Flexion-Extension", target_angle=120.0)
        # Start a rep, get past target...
        for a in [5, 10, 40, 70, 100, 125]:
            det.process_frame(a)
        self.assertEqual(det.state, "TARGET_REACHED")
        # ...then wrong-plane movement detected -> abort
        det.abort_current_rep("Wrong movement direction")
        # Finish the motion back to start: must NOT count
        for a in [100, 60, 30, 10, 5]:
            res = det.process_frame(a)
        self.assertEqual(res["rep_count"], 0)
        self.assertEqual(det.discarded_count, 1)
        # A clean rep afterwards still counts
        for a in [10, 40, 70, 100, 125, 130, 100, 60, 30, 10, 5]:
            res = det.process_frame(a)
        self.assertEqual(res["rep_count"], 1)

    def test_neck_rotation_sweep_counts_side_to_side(self):
        from exercise_detector import ExerciseDetector
        det = ExerciseDetector("Neck Rotation", target_angle=60.0)
        # Full sweep right -> left = 1 rep; sweeping back left -> right = 2 reps
        seq = [0, 20, 40, 65, 70, 40, 0, -40, -65, -70, -40, 0, 40, 65, 70]
        res = self._run_angles(det, seq)
        self.assertEqual(res["rep_count"], 2)

    def test_neck_rotation_one_side_only_does_not_count(self):
        from exercise_detector import ExerciseDetector
        det = ExerciseDetector("Neck Rotation", target_angle=60.0)
        # Turning to one side and returning to center repeatedly: NOT a sweep
        seq = [0, 30, 65, 70, 30, 0, 30, 65, 70, 30, 0]
        res = self._run_angles(det, seq)
        self.assertEqual(res["rep_count"], 0)

    def test_hip_rotation_still_bidirectional(self):
        from exercise_detector import ExerciseDetector
        det = ExerciseDetector("Hip Internal-External Rotation", target_angle=30.0)
        # Each direction excursion counts (out to one side and back)
        seq = [0, 10, 25, 35, 25, 10, 4, -10, -25, -35, -25, -10, 4]
        res = self._run_angles(det, seq)
        self.assertEqual(res["rep_count"], 2)

    def test_elbow_monitor_flags_arm_raise_allows_still_arm(self):
        mon = EX.HingeStillnessMonitor.for_exercise("Elbow Flexion-Extension")
        dt = 1.0 / 30.0
        t = 0.0
        # Phase 1: arm held still (any posture), wrist moving = pure elbow bend -> OK
        ok = True
        for i in range(30):
            j = make_body({EX.WRIST_RIGHT: (0.2, -0.1 + 0.01 * i, 2.0 - 0.005 * i)})
            ok, _ = mon.check(j, "Right", now=t)
            t += dt
        self.assertTrue(ok)
        # Phase 2: whole arm raising forward at ~240 deg/s -> flagged
        flagged = False
        for i in range(30):
            th = math.radians(8.0 * i)  # 8 deg per frame = 240 deg/s
            el = (0.2, 0.5 - 0.3 * math.cos(th), 2.0 - 0.3 * math.sin(th))
            wr = (0.2, 0.5 - 0.6 * math.cos(th), 2.0 - 0.6 * math.sin(th))  # rigid full arm, elbow not bending
            j = make_body({EX.ELBOW_RIGHT: el, EX.WRIST_RIGHT: wr})
            ok, msg = mon.check(j, "Right", now=t)
            t += dt
            if not ok:
                flagged = True
        self.assertTrue(flagged)
        # Phase 3: arm settles in the raised position -> gate releases, elbow
        # flexion "in the air" is allowed again
        el_raised = (0.2, 0.5, 1.7)
        released = False
        for i in range(60):
            j = make_body({EX.ELBOW_RIGHT: el_raised})
            ok, _ = mon.check(j, "Right", now=t)
            t += dt
            if ok:
                released = True
        self.assertTrue(released)

    def test_knee_monitor_allows_natural_thigh_drift(self):
        mon = EX.HingeStillnessMonitor.for_exercise("Knee Flexion-Extension")
        dt = 1.0 / 30.0
        t = 0.0
        # Thigh drifting slowly forward (~12 deg/s) during a genuine knee bend -> OK
        ok = True
        for i in range(45):
            th = math.radians(0.4 * i)  # 0.4 deg/frame = 12 deg/s
            kn = (0.1, 0.0 - 0.45 * math.cos(th), 2.0 - 0.45 * math.sin(th))
            j = make_body({EX.KNEE_RIGHT: kn})
            ok, _ = mon.check(j, "Right", now=t)
            t += dt
        self.assertTrue(ok)


if __name__ == '__main__':
    unittest.main()
