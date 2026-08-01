import unittest
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'src'))

from database import RehabDatabase

class TestRehabDatabase(unittest.TestCase):
    def setUp(self):
        self.db_path = "test_rehab_system.db"
        # Clean up in case a previous run crashed
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except Exception:
                pass
        self.db = RehabDatabase(db_path=self.db_path)

    def tearDown(self):
        # Clean up database file after test execution
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except Exception:
                pass

    def test_patient_crud(self):
        # Add patient
        p_id = self.db.add_patient("Jane", "Doe", "1992-05-15", "Torn rotator cuff")
        self.assertIsNotNone(p_id)
        
        # Get patient
        patient = self.db.get_patient_by_id(p_id)
        self.assertEqual(patient["first_name"], "Jane")
        self.assertEqual(patient["last_name"], "Doe")
        self.assertEqual(patient["date_of_birth"], "1992-05-15")
        self.assertEqual(patient["notes"], "Torn rotator cuff")
        
        # Get all
        all_patients = self.db.get_all_patients()
        self.assertEqual(len(all_patients), 1)
        self.assertEqual(all_patients[0]["patient_id"], p_id)
        
        # Update
        self.db.update_patient(p_id, "Jane", "Smith", "1992-05-15", "Recovered rotator cuff")
        patient_updated = self.db.get_patient_by_id(p_id)
        self.assertEqual(patient_updated["last_name"], "Smith")
        self.assertEqual(patient_updated["notes"], "Recovered rotator cuff")
        
        # Delete
        self.db.delete_patient(p_id)
        self.assertIsNone(self.db.get_patient_by_id(p_id))
        self.assertEqual(len(self.db.get_all_patients()), 0)

    def test_session_logging(self):
        p_id = self.db.add_patient("John", "Doe")
        
        # Save a session with raw trajectory details
        raw_trajectory = [(0.0, 15.0), (1.0, 45.0), (2.0, 90.0), (3.0, 120.0), (4.0, 15.0)]
        session_id = self.db.save_session(
            patient_id=p_id,
            exercise_name="Shoulder Flexion",
            reps_count=1,
            max_angle=120.0,
            min_angle=15.0,
            avg_duration=4.0,
            success_rate=100.0,
            notes="Excellent ROM",
            raw_angles=raw_trajectory
        )
        self.assertIsNotNone(session_id)
        
        # Verify sessions query
        sessions = self.db.get_patient_sessions(p_id)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["reps_count"], 1)
        self.assertEqual(sessions[0]["max_angle"], 120.0)
        self.assertEqual(sessions[0]["success_rate"], 100.0)
        
        # Verify detailed session details with raw trajectory
        details = self.db.get_session_details(session_id)
        self.assertEqual(details["patient_id"], p_id)
        self.assertEqual(details["exercise_name"], "Shoulder Flexion")
        self.assertEqual(len(details["raw_data"]), 5)
        self.assertAlmostEqual(details["raw_data"][2]["angle"], 90.0)
        
        # Verify exercise progress queries for dashboard graphs
        progress = self.db.get_exercise_progress(p_id, "Shoulder Flexion")
        self.assertEqual(len(progress), 1)
        self.assertEqual(progress[0]["max_angle"], 120.0)

if __name__ == '__main__':
    unittest.main()
