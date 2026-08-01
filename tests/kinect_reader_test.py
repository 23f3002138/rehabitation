import unittest
import math
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "src"))
from kinect_reader import JointFrameReader


class MockJoint:
    def __init__(self, x, y, z, state=2):
        self.Position = type("Point", (), {"x": x, "y": y, "z": z})()
        self.TrackingState = state


class MockBody:
    def __init__(self, tracking_id, is_tracked=True, spine_z=2.0):
        self.tracking_id = tracking_id
        self.is_tracked = is_tracked
        # Populate minimum required joint dict
        self.joints = {
            0: MockJoint(0.0, 0.0, spine_z, 2),        # SpineBase
            1: MockJoint(0.0, 0.25, spine_z, 2),       # SpineMid
            2: MockJoint(0.0, 0.60, spine_z, 2),       # Neck
            3: MockJoint(0.0, 0.76, spine_z, 2),       # Head
        }
        for j in range(4, 25):
            self.joints[j] = MockJoint(0.0, 0.0, spine_z, 2)
        self.joint_orientations = {
            3: type("Quat", (), {"Orientation": type("Q", (), {"w": 1.0, "x": 0.0, "y": 0.0, "z": 0.0})()})(),
            2: type("Quat", (), {"Orientation": type("Q", (), {"w": 1.0, "x": 0.0, "y": 0.0, "z": 0.0})()})(),
        }


class MockBodyFrameData:
    def __init__(self, bodies):
        self.bodies = bodies


class TestKinectReaderStability(unittest.TestCase):
    def setUp(self):
        self.reader = JointFrameReader(mode="simulated")

    def test_target_body_lock_on_and_retention(self):
        body_far = MockBody(tracking_id=101, is_tracked=True, spine_z=3.5)
        body_close = MockBody(tracking_id=202, is_tracked=True, spine_z=1.8)

        frame1 = MockBodyFrameData([body_far, body_close])
        selected1 = self.reader._select_target_body(frame1)
        self.assertIsNotNone(selected1)
        self.assertEqual(selected1.tracking_id, 202, "Should pick closest body to camera")
        self.assertEqual(self.reader.locked_tracking_id, 202)

        # In frame2, swap order in array
        frame2 = MockBodyFrameData([body_close, body_far])
        selected2 = self.reader._select_target_body(frame2)
        self.assertEqual(selected2.tracking_id, 202, "Should retain lock on tracking_id 202")

    def test_joint_smoothing_reduces_jitter(self):
        raw1 = {0: (1.0, 0.0, 2.0), 1: (1.0, 0.25, 2.0)}
        states = {0: 2, 1: 2}

        sm1 = self.reader._apply_joint_smoothing(raw1, states)
        self.assertAlmostEqual(sm1[0][0], 1.0)

        # Introduce high-frequency noise (+0.10 m jitter)
        raw2 = {0: (1.10, 0.0, 2.0), 1: (1.0, 0.25, 2.0)}
        sm2 = self.reader._apply_joint_smoothing(raw2, states)

        # Smoothed X should be blend (1.0 + 0.4 * 0.10 = 1.04), suppressing jitter
        self.assertLess(sm2[0][0], 1.09)
        self.assertGreater(sm2[0][0], 1.01)

    def test_outlier_jump_clamping(self):
        raw1 = {0: (0.0, 0.0, 2.0)}
        states = {0: 2}
        self.reader._apply_joint_smoothing(raw1, states)

        # Sudden 2.0 meter spike (impossible in 1 frame)
        raw_spike = {0: (2.0, 0.0, 2.0)}
        sm = self.reader._apply_joint_smoothing(raw_spike, states)
        self.assertLess(sm[0][0], 0.3)  # Clamped to max jump step before EMA

    def test_dropout_hold_and_reset(self):
        self.reader.locked_tracking_id = 55
        self.reader.smoothed_joints = {0: (0.5, 0.5, 2.0)}
        self.reader.lost_frames_count = 0

        # Reset tracking
        self.reader.reset_tracking()
        self.assertIsNone(self.reader.locked_tracking_id)
        self.assertEqual(len(self.reader.smoothed_joints), 0)


if __name__ == "__main__":
    unittest.main()
