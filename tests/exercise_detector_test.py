import unittest
import time
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.exercise_detector import ExerciseDetector

class TestExerciseDetector(unittest.TestCase):
    def test_shoulder_flexion_success_rep(self):
        # Target angle = 120, Start angle = 20
        detector = ExerciseDetector(exercise_name="Shoulder Flexion", target_angle=120.0, start_angle=20.0)
        
        # 1. State should start as "START"
        self.assertEqual(detector.state, "START")
        
        # 2. Return to start position (e.g. 15 degrees) -> State transitions to "READY"
        res = detector.process_frame(primary_angle=15.0, secondary_angle=170.0)
        self.assertEqual(detector.state, "READY")
        self.assertEqual(res["rep_count"], 0)
        
        # 3. Start lifting arm -> "MOVING_UP"
        res = detector.process_frame(primary_angle=45.0, secondary_angle=170.0)
        self.assertEqual(detector.state, "MOVING_UP")
        
        # 4. Cross target (e.g. 125 degrees) -> "TARGET_REACHED"
        res = detector.process_frame(primary_angle=125.0, secondary_angle=170.0)
        self.assertEqual(detector.state, "TARGET_REACHED")
        
        # 5. Start lowering arm -> "MOVING_DOWN"
        res = detector.process_frame(primary_angle=95.0, secondary_angle=170.0)
        self.assertEqual(detector.state, "MOVING_DOWN")
        
        # 6. Return back to start (e.g. 15 degrees) -> Rep counts increments, state goes back to "READY"
        res = detector.process_frame(primary_angle=15.0, secondary_angle=170.0)
        self.assertEqual(detector.state, "READY")
        self.assertEqual(res["rep_count"], 1)
        self.assertEqual(res["success_rate"], 100.0)

    def test_shoulder_flexion_form_error_rep(self):
        # Detect compensation: bending elbow (secondary angle < 140) during shoulder flexion
        detector = ExerciseDetector(exercise_name="Shoulder Flexion", target_angle=120.0, start_angle=20.0)
        
        detector.process_frame(primary_angle=15.0, secondary_angle=170.0) # READY
        detector.process_frame(primary_angle=45.0, secondary_angle=170.0) # MOVING_UP
        
        # Cheating: bending elbow (elbow = 120) while lifting arm
        detector.process_frame(primary_angle=80.0, secondary_angle=120.0) # MOVING_UP + error flagged
        
        detector.process_frame(primary_angle=125.0, secondary_angle=170.0) # TARGET_REACHED
        detector.process_frame(primary_angle=80.0, secondary_angle=170.0) # MOVING_DOWN
        res = detector.process_frame(primary_angle=15.0, secondary_angle=170.0) # READY + Rep completed
        
        self.assertEqual(res["rep_count"], 1)
        self.assertEqual(res["success_rate"], 0.0) # Not successful due to "Bent Elbow" error
        self.assertIn("Bent Elbow", detector.rep_history[0]["errors"])

if __name__ == '__main__':
    unittest.main()
