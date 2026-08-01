import unittest
import numpy as np
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.angle_calculator import (
    make_vector,
    get_length,
    angle_between_vectors,
    calculate_elbow_angle,
    calculate_shoulder_angle,
    calculate_shoulder_flexion_abduction_split
)

class TestAngleCalculator(unittest.TestCase):
    def test_vectors(self):
        p1 = (0, 0, 0)
        p2 = (3, 4, 0)
        v = make_vector(p1, p2)
        np.testing.assert_array_equal(v, np.array([3, 4, 0]))
        self.assertEqual(get_length(v), 5.0)

    def test_angle_between(self):
        v1 = (1, 0, 0)
        v2 = (0, 1, 0)
        self.assertAlmostEqual(angle_between_vectors(v1, v2), 90.0)
        
        v3 = (1, 0, 0)
        v4 = (-1, 0, 0)
        self.assertAlmostEqual(angle_between_vectors(v3, v4), 180.0)

    def test_elbow_angle(self):
        # Straight elbow
        shoulder = (0, 0, 0)
        elbow = (0, -1, 0)
        wrist = (0, -2, 0)
        ang = calculate_elbow_angle(shoulder, elbow, wrist)
        self.assertAlmostEqual(ang, 180.0)
        
        # 90 degrees bent elbow
        wrist_bent = (1, -1, 0)
        ang_bent = calculate_elbow_angle(shoulder, elbow, wrist_bent)
        self.assertAlmostEqual(ang_bent, 90.0)

    def test_shoulder_angle(self):
        # Torso vertical axis is downward (from spine_shoulder to spine_mid)
        # SpineShoulder = (0, 0.4, 0), SpineMid = (0, 0.0, 0) -> vertical torso vector is (0, -0.4, 0)
        spine_sh = (0, 0.4, 0)
        spine_mid = (0, 0.0, 0)
        
        # Arm down at side
        shoulder = (0.2, 0.4, 0)
        elbow_down = (0.2, 0.0, 0)
        ang_down = calculate_shoulder_angle(shoulder, elbow_down, spine_sh, spine_mid)
        self.assertAlmostEqual(ang_down, 0.0, places=4)
        
        # Arm horizontal (90 degrees raised)
        elbow_horizontal = (0.6, 0.4, 0)
        ang_horizontal = calculate_shoulder_angle(shoulder, elbow_horizontal, spine_sh, spine_mid)
        self.assertAlmostEqual(ang_horizontal, 90.0, places=4)

    def test_flexion_abduction_split(self):
        # Setup static torso references
        spine_sh = (0.0, 0.4, 2.0)
        spine_mid = (0.0, 0.0, 2.0)
        sh_left = (-0.2, 0.4, 2.0)
        sh_right = (0.2, 0.4, 2.0)
        
        # Arm raised forward (Flexion) -> points along positive Z (depth)
        elbow_forward = (0.2, 0.4, 2.4)
        total_angle, is_forward = calculate_shoulder_flexion_abduction_split(
            sh_right, elbow_forward, spine_sh, spine_mid, sh_left, sh_right
        )
        self.assertTrue(is_forward)
        self.assertAlmostEqual(total_angle, 90.0, places=4)
        
        # Arm raised sideways (Abduction) -> points along positive X (right)
        elbow_sideways = (0.6, 0.4, 2.0)
        total_angle_abd, is_forward_abd = calculate_shoulder_flexion_abduction_split(
            sh_right, elbow_sideways, spine_sh, spine_mid, sh_left, sh_right
        )
        self.assertFalse(is_forward_abd)
        self.assertAlmostEqual(total_angle_abd, 90.0, places=4)

if __name__ == '__main__':
    unittest.main()
