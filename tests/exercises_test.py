"""Unit tests for exercises.py — verified against the worked examples in the
exercise specification document (Exercises 1-10)."""

import math
import sys
import os
import inspect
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


class TestTrunkFlexion(unittest.TestCase):
    """Regression cover for angle_trunk_flexion.

    The original implementation measured the spine against body_frame()'s
    y_hat, which is DEFINED as the normalized spine vector — so it returned
    0.0 for every pose and the Sit-Up Booster game could never register a rep.
    These tests pin the real angle down.
    """

    @staticmethod
    def _folded(deg):
        """Body with the torso folded `deg` forward (toward the sensor, -z)."""
        th = math.radians(deg)
        L = 0.5
        return {
            EX.SPINE_BASE: (0.0, 0.0, 2.0),
            EX.SPINE_SHOULDER: (0.0, L * math.cos(th), 2.0 - L * math.sin(th)),
            EX.SHOULDER_LEFT: (-0.2, 0.5, 2.0),
            EX.SHOULDER_RIGHT: (0.2, 0.5, 2.0),
            EX.HIP_LEFT: (-0.1, 0.0, 2.0),
            EX.HIP_RIGHT: (0.1, 0.0, 2.0),
        }

    def test_upright_is_zero(self):
        self.assertAlmostEqual(EX.angle_trunk_flexion(self._folded(0)), 0.0, places=3)

    def test_tracks_known_folds(self):
        for deg in (15, 30, 45, 60, 75, 90):
            with self.subTest(deg=deg):
                self.assertAlmostEqual(
                    EX.angle_trunk_flexion(self._folded(deg)), deg, places=3)

    def test_not_pinned_to_zero(self):
        """The exact failure mode of the old implementation."""
        angles = [EX.angle_trunk_flexion(self._folded(d)) for d in (0, 20, 40, 60)]
        self.assertGreater(max(angles) - min(angles), 50.0,
                           "trunk flexion must vary with the fold, not return a constant")

    def test_extension_is_negative(self):
        """Leaning BACK past neutral must read negative, not positive."""
        th = math.radians(20)
        j = self._folded(0)
        j[EX.SPINE_SHOULDER] = (0.0, 0.5 * math.cos(th), 2.0 + 0.5 * math.sin(th))
        self.assertAlmostEqual(EX.angle_trunk_flexion(j), -20.0, places=3)

    def test_uses_calibrated_neutral_when_available(self):
        """A patient who starts slightly slouched should still read ~0 at rest."""
        slouch = self._folded(12)
        calib = EX.capture_calibration(slouch, "Right")
        self.assertAlmostEqual(EX.angle_trunk_flexion(slouch, None, calib), 0.0, places=3)
        # ...and a 45 deg fold from that slouched neutral reads as 33 deg of travel
        self.assertAlmostEqual(
            EX.angle_trunk_flexion(self._folded(45), None, calib), 33.0, places=3)

    def test_missing_joints_returns_none(self):
        self.assertIsNone(EX.angle_trunk_flexion({EX.SPINE_BASE: (0.0, 0.0, 2.0)}))

    def test_registered_in_simulator_patterns(self):
        """Sit-Up Booster was dead because this key was absent from SIM_PATTERNS."""
        import kinect_reader
        src = inspect.getsource(kinect_reader.JointFrameReader._simulator_loop)
        self.assertIn('"Trunk Flexion (Sit-Up)"', src)
        self.assertIn('"Free Movement"', src)


class TestSideSelection(unittest.TestCase):
    """Left / Right / Both must each measure the limb they claim to.

    'Both' previously fell through to Right in _side_ids, in set_side and in
    the simulator's limb patterns, so a bilateral session silently reported
    right-side-only data. For a clinical tool that is a correctness bug, not a
    cosmetic one.
    """

    @staticmethod
    def _arms(left_deg, right_deg):
        """Body with each elbow at a specified angle."""
        j = {EX.SPINE_BASE: (0.0, 0.0, 2.0), EX.SPINE_SHOULDER: (0.0, 0.5, 2.0),
             EX.SHOULDER_LEFT: (-0.2, 0.5, 2.0), EX.SHOULDER_RIGHT: (0.2, 0.5, 2.0)}
        for sd, (S, E, W), xo, deg in (
                ("Left", (EX.SHOULDER_LEFT, EX.ELBOW_LEFT, EX.WRIST_LEFT), -0.2, left_deg),
                ("Right", (EX.SHOULDER_RIGHT, EX.ELBOW_RIGHT, EX.WRIST_RIGHT), 0.2, right_deg)):
            el = (xo, 0.2, 2.0)
            j[E] = el
            th = math.radians(180.0 - deg)
            j[W] = (xo, el[1] - 0.3 * math.cos(th), el[2] - 0.3 * math.sin(th))
        return j

    def test_left_and_right_measure_different_limbs(self):
        j = self._arms(left_deg=90, right_deg=170)
        self.assertAlmostEqual(EX.compute_angle("Elbow Flexion-Extension", j, "Left"), 90, delta=2)
        self.assertAlmostEqual(EX.compute_angle("Elbow Flexion-Extension", j, "Right"), 170, delta=2)

    def test_bilateral_reports_both_sides(self):
        j = self._arms(left_deg=90, right_deg=170)
        b = EX.compute_angle_bilateral("Elbow Flexion-Extension", j)
        self.assertAlmostEqual(b["left"], 90, delta=2)
        self.assertAlmostEqual(b["right"], 170, delta=2)
        self.assertIsNotNone(b["symmetry"])

    def test_bilateral_validates_on_the_limiting_side(self):
        """Elbow flexion is a 'decrease' exercise, so the LARGER angle is the
        limb that has travelled less. A rep must not count off the good arm."""
        j = self._arms(left_deg=60, right_deg=170)     # right lags badly
        b = EX.compute_angle_bilateral("Elbow Flexion-Extension", j)
        self.assertEqual(b["limiting"], "Right")
        self.assertAlmostEqual(b["used"], 170, delta=2)

    def test_limiting_side_flips_for_increase_exercises(self):
        """For an 'increase' exercise the SMALLER angle is the lagging limb."""
        j = {EX.SPINE_BASE: (0, 0, 2), EX.SPINE_MID: (0, .25, 2),
             EX.SPINE_SHOULDER: (0, .5, 2),
             EX.SHOULDER_LEFT: (-.2, .5, 2), EX.SHOULDER_RIGHT: (.2, .5, 2),
             EX.ELBOW_LEFT: (-.55, .5, 2),      # left arm well abducted
             EX.ELBOW_RIGHT: (.25, .25, 2)}     # right barely lifted
        b = EX.compute_angle_bilateral("Shoulder Abduction-Adduction", j)
        self.assertEqual(b["limiting"], "Right")
        self.assertLess(b["used"], b["left"])

    def test_symmetry_is_1_when_sides_match(self):
        b = EX.compute_angle_bilateral("Elbow Flexion-Extension",
                                       self._arms(left_deg=120, right_deg=120))
        self.assertAlmostEqual(b["symmetry"], 1.0, places=2)

    def test_symmetry_drops_when_sides_differ(self):
        b = EX.compute_angle_bilateral("Elbow Flexion-Extension",
                                       self._arms(left_deg=90, right_deg=180))
        self.assertLess(b["symmetry"], 0.6)

    def test_one_untracked_limb_degrades_gracefully(self):
        j = self._arms(left_deg=90, right_deg=170)
        del j[EX.WRIST_LEFT]                       # left arm not tracked
        b = EX.compute_angle_bilateral("Elbow Flexion-Extension", j)
        self.assertIsNone(b["left"])
        self.assertIsNotNone(b["right"])
        self.assertEqual(b["limiting"], "Right")

    def test_simulator_accepts_both(self):
        """set_side('Both') was silently ignored, leaving the previous side."""
        from kinect_reader import JointFrameReader
        r = JointFrameReader(mode="simulated", exercise_name="Elbow Flexion-Extension")
        r.set_side("Left")
        r.set_side("Both")
        self.assertEqual(r.side, "Both")

    def test_simulator_patterns_expand_both(self):
        import kinect_reader
        src = inspect.getsource(kinect_reader.JointFrameReader._simulator_loop)
        self.assertIn("anim_sides", src)
        self.assertIn('["Right", "Left"] if side == "Both"', src)


class TestSitToStand(unittest.TestCase):
    """Chair rise — a functional transfer, not a sit-up."""

    @staticmethod
    def _legs(knee_deg, side="Right", other=None):
        """Body with a given knee angle; `other` sets the opposite knee."""
        j = {EX.SPINE_BASE: (0.0, 0.0, 2.0), EX.SPINE_SHOULDER: (0.0, 0.5, 2.0),
             EX.SHOULDER_LEFT: (-0.2, 0.5, 2.0), EX.SHOULDER_RIGHT: (0.2, 0.5, 2.0)}
        for sd, (H, K, A), xo in (("Right", (EX.HIP_RIGHT, EX.KNEE_RIGHT, EX.ANKLE_RIGHT), 0.1),
                                  ("Left", (EX.HIP_LEFT, EX.KNEE_LEFT, EX.ANKLE_LEFT), -0.1)):
            deg = knee_deg if sd == side else (other if other is not None else knee_deg)
            th = math.radians(180.0 - deg)
            kn = (xo, 0.0, 2.0)
            j[K] = kn
            j[H] = (xo, kn[1] + 0.45, kn[2])                       # thigh straight up
            j[A] = (xo, kn[1] - 0.45 * math.cos(th), kn[2] + 0.45 * math.sin(th))
        return j

    def test_registered_as_an_exercise(self):
        self.assertIn("Sit-to-Stand", EX.EXERCISES)
        cfg = EX.EXERCISES["Sit-to-Stand"]
        self.assertEqual(cfg["direction"], "increase")
        self.assertGreater(cfg["default_target"], cfg["start_angle"])

    def test_seated_reads_near_90_standing_near_180(self):
        self.assertAlmostEqual(EX.angle_sit_to_stand(self._legs(90), "Right"), 90, delta=1)
        self.assertAlmostEqual(EX.angle_sit_to_stand(self._legs(175), "Right"), 175, delta=1)

    def test_angle_increases_as_the_patient_stands(self):
        vals = [EX.angle_sit_to_stand(self._legs(d), "Right") for d in (90, 110, 140, 175)]
        self.assertEqual(vals, sorted(vals), "knee angle must grow through the rise")

    def test_missing_joints_returns_none(self):
        self.assertIsNone(EX.angle_sit_to_stand({EX.HIP_RIGHT: (0, 0, 2)}, "Right"))

    def test_phases_follow_the_movement(self):
        calib = EX.capture_calibration(self._legs(90), "Right")
        self.assertEqual(EX.sts_phase(self._legs(90), "Right", calib), "seated")
        self.assertEqual(EX.sts_phase(self._legs(130), "Right", calib), "rising")
        self.assertEqual(EX.sts_phase(self._legs(175), "Right", calib), "standing")

    def test_lean_forward_phase_detected(self):
        """Leaning the trunk forward while still seated is its own phase — it is
        the momentum transfer, and skipping it is the classic compensation."""
        calib = EX.capture_calibration(self._legs(90), "Right")
        leaned = self._legs(90)
        th = math.radians(30)
        leaned[EX.SPINE_SHOULDER] = (0.0, 0.5 * math.cos(th), 2.0 - 0.5 * math.sin(th))
        self.assertEqual(EX.sts_phase(leaned, "Right", calib), "lean forward")

    def test_uneven_push_off_is_flagged(self):
        bad = self._legs(160, side="Right", other=100)   # 60 deg apart
        comp, msg = EX.comp_sit_to_stand(bad, "Right", None)
        self.assertTrue(comp)
        self.assertIn("leg", msg.lower())

    def test_even_rise_is_not_flagged(self):
        ok = self._legs(150, side="Right", other=150)
        comp, _ = EX.comp_sit_to_stand(ok, "Right", None)
        self.assertFalse(comp)

    def test_reports_both_legs_and_the_trunk(self):
        primary, supporting = EX.measurement_joint_names("Sit-to-Stand", "Right")
        prim = {d for _s, d in primary}
        supp = {d for _s, d in supporting}
        self.assertEqual(prim, {"R.Hip", "R.Knee", "R.Ankle"})
        # the opposite leg matters — asymmetric push-off is the key compensation
        self.assertTrue({"L.Knee", "L.Ankle"} <= supp)

    def test_registered_in_simulator(self):
        import kinect_reader
        src = inspect.getsource(kinect_reader.JointFrameReader._simulator_loop)
        self.assertIn('"Sit-to-Stand"', src)
        self.assertIn("sit_to_stand", src)


class TestPostureGestures(unittest.TestCase):
    """Full-body control scheme for the Endless Runner game."""

    @staticmethod
    def _body(lean_deg=0.0, dy=0.0, knee=180.0, scale=1.0):
        th = math.radians(lean_deg)
        L = 0.5 * scale
        hip = (0.0, 0.0 + dy, 2.0)
        ss = (hip[0] + L * math.sin(th), hip[1] + L * math.cos(th), hip[2])
        j = {
            EX.SPINE_BASE: hip, EX.SPINE_SHOULDER: ss,
            EX.SHOULDER_LEFT: (ss[0] - 0.2 * scale, ss[1], ss[2]),
            EX.SHOULDER_RIGHT: (ss[0] + 0.2 * scale, ss[1], ss[2]),
            EX.HIP_LEFT: (hip[0] - 0.1 * scale, hip[1], hip[2]),
            EX.HIP_RIGHT: (hip[0] + 0.1 * scale, hip[1], hip[2]),
        }
        a = math.radians(180.0 - knee)
        for H, K, A in ((EX.HIP_LEFT, EX.KNEE_LEFT, EX.ANKLE_LEFT),
                        (EX.HIP_RIGHT, EX.KNEE_RIGHT, EX.ANKLE_RIGHT)):
            hp = j[H]
            kn = (hp[0], hp[1] - 0.45 * scale, hp[2])
            j[K] = kn
            j[A] = (kn[0], kn[1] - 0.45 * scale * math.cos(a),
                    kn[2] + 0.45 * scale * math.sin(a))
        return j

    def setUp(self):
        self.calib = EX.capture_calibration(self._body(), "Right")

    # ---- calibration baseline ----
    def test_baseline_captured(self):
        for key in ("torso_len", "hip_y", "knee_neutral"):
            self.assertIn(key, self.calib)

    # ---- lateral lean -> lane ----
    def test_neutral_is_centre_lane(self):
        g = EX.compute_posture_gestures(self._body(), self.calib)
        self.assertEqual(g["lane"], 0)
        self.assertAlmostEqual(g["lean"], 0.0, places=1)

    def test_lean_right_is_positive_and_lane_1(self):
        g = EX.compute_posture_gestures(self._body(lean_deg=20), self.calib)
        self.assertGreater(g["lean"], 0, "leaning to the patient's right must read positive")
        self.assertEqual(g["lane"], 1)

    def test_lean_left_is_negative_and_lane_minus_1(self):
        g = EX.compute_posture_gestures(self._body(lean_deg=-20), self.calib)
        self.assertLess(g["lean"], 0)
        self.assertEqual(g["lane"], -1)

    def test_lane_hysteresis_holds_through_deadband(self):
        """Inside the dead-band the previous lane is held, so the player does
        not flicker between lanes while hovering on the threshold."""
        held = EX.compute_posture_gestures(self._body(lean_deg=9), self.calib, {"lane": 1})
        self.assertEqual(held["lane"], 1)
        # coming back below the exit threshold re-centres
        back = EX.compute_posture_gestures(self._body(lean_deg=5), self.calib, {"lane": 1})
        self.assertEqual(back["lane"], 0)

    def test_small_sway_does_not_change_lane(self):
        for deg in (-6, -3, 0, 3, 6):
            g = EX.compute_posture_gestures(self._body(lean_deg=deg), self.calib, {"lane": 0})
            self.assertEqual(g["lane"], 0, f"{deg} deg of sway should not steer")

    # ---- jump / crouch ----
    def test_jump_on_hip_rise(self):
        self.assertTrue(EX.compute_posture_gestures(self._body(dy=0.10), self.calib)["jump"])

    def test_no_jump_when_standing(self):
        self.assertFalse(EX.compute_posture_gestures(self._body(), self.calib)["jump"])

    def test_crouch_on_hip_drop(self):
        self.assertTrue(EX.compute_posture_gestures(self._body(dy=-0.12), self.calib)["crouch"])

    def test_crouch_on_knee_bend_alone(self):
        """A patient with limited squat depth still registers via the knees."""
        g = EX.compute_posture_gestures(self._body(knee=120), self.calib)
        self.assertTrue(g["crouch"])
        self.assertAlmostEqual(g["knee"], 120.0, places=0)

    def test_jump_and_crouch_are_mutually_exclusive(self):
        g = EX.compute_posture_gestures(self._body(dy=0.12, knee=120), self.calib)
        self.assertTrue(g["jump"])
        self.assertFalse(g["crouch"], "rising must win over the knee-bend crouch test")

    def test_lean_and_jump_combine(self):
        g = EX.compute_posture_gestures(self._body(lean_deg=20, dy=0.10), self.calib)
        self.assertEqual(g["lane"], 1)
        self.assertTrue(g["jump"])

    # ---- robustness ----
    def test_stature_independent(self):
        """Thresholds are torso-normalized, so a child triggers on a
        proportionally equal movement, not an absolute one."""
        small = EX.capture_calibration(self._body(scale=0.6), "Right")
        self.assertLess(small["torso_len"], self.calib["torso_len"])
        g = EX.compute_posture_gestures(self._body(dy=0.06, scale=0.6), small)
        self.assertTrue(g["jump"], "child jumping 20% of torso length must register")

    def test_measured_relative_to_calibrated_neutral(self):
        """A patient who habitually stands leaning still starts centred."""
        slouched = self._body(lean_deg=10)
        cal = EX.capture_calibration(slouched, "Right")
        g = EX.compute_posture_gestures(slouched, cal)
        self.assertEqual(g["lane"], 0)
        self.assertAlmostEqual(g["lean"], 0.0, places=1)

    def test_untracked_is_safe(self):
        for joints in ({}, {EX.SPINE_BASE: (0.0, 0.0, 2.0)}):
            g = EX.compute_posture_gestures(joints, self.calib)
            self.assertFalse(g["tracked"])
            self.assertEqual(g["lane"], 0)
            self.assertFalse(g["jump"])
            self.assertFalse(g["crouch"])

    def test_registered_in_simulator_patterns(self):
        import kinect_reader
        src = inspect.getsource(kinect_reader.JointFrameReader._simulator_loop)
        self.assertIn('"Endless Runner"', src)
        self.assertIn('endless_runner', src)

    # ---- sensitivity ----
    def test_sensitivity_changes_the_lean_required(self):
        def needed(sens):
            for d in [x * 0.5 for x in range(0, 80)]:
                if EX.compute_posture_gestures(self._body(lean_deg=d),
                                               self.calib, None, sens)["lane"] == 1:
                    return d
            return None
        high, normal, low = needed(1.6), needed(1.0), needed(0.7)
        self.assertLess(high, normal, "high sensitivity must need LESS lean")
        self.assertGreater(low, normal, "low sensitivity must need MORE lean")

    def test_sensitivity_is_clamped(self):
        for s in (0, -5, 99):
            g = EX.compute_posture_gestures(self._body(lean_deg=20), self.calib, None, s)
            self.assertIn(g["lane"], (-1, 0, 1))

    # ---- jump robustness ----
    def test_jump_fires_on_ankle_lift_when_hips_also_rise(self):
        """A jump that the spine estimate under-reads must still register."""
        j = self._body(dy=0.03)
        for A in (EX.ANKLE_LEFT, EX.ANKLE_RIGHT):
            x, y, z = j[A]
            j[A] = (x, y + 0.06, z)          # feet clearly off the floor
        self.assertTrue(EX.compute_posture_gestures(j, self.calib, None, 1.0)["jump"])

    def test_squat_is_never_read_as_a_jump(self):
        """Bending the knees lifts the ankles too. Without a hips-rising gate
        a squat registers as a jump — and a jump cancels a crouch, so the
        patient's squat would be scored as the opposite gesture."""
        for kw in (dict(knee=120), dict(dy=-0.08), dict(dy=-0.08, knee=110)):
            g = EX.compute_posture_gestures(self._body(**kw), self.calib, None, 1.0)
            self.assertFalse(g["jump"], f"{kw} must not be a jump")
            self.assertTrue(g["crouch"], f"{kw} must be a crouch")

    def test_take_off_velocity_catches_the_jump_early(self):
        """The peak of a hop is the worst-tracked instant, so take-off has to
        be enough on its own."""
        prev = EX.compute_posture_gestures(self._body(), self.calib, None, 1.0)
        g = EX.compute_posture_gestures(self._body(dy=0.028), self.calib, prev, 1.0)
        self.assertTrue(g["jump"])

    def test_standing_still_is_never_a_jump(self):
        prev = EX.compute_posture_gestures(self._body(), self.calib, None, 1.0)
        for _ in range(10):
            g = EX.compute_posture_gestures(self._body(), self.calib, prev, 1.0)
            self.assertFalse(g["jump"])
            self.assertFalse(g["crouch"])
            prev = g

    def test_calibration_records_a_foot_baseline(self):
        self.assertIn("ankle_y", self.calib)

    def test_runner_is_a_detectorless_session(self):
        import game_server
        self.assertIn("Endless Runner", game_server.FREE_MOVEMENT_EXERCISES)


if __name__ == '__main__':
    unittest.main()
