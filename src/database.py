import sqlite3
import os
from datetime import datetime

class RehabDatabase:
    def __init__(self, db_path="rehab_system.db"):
        self.db_path = db_path
        self._initialize_db()

    def _get_connection(self):
        return sqlite3.connect(self.db_path)

    def _initialize_db(self):
        """Creates the tables if they don't exist yet."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Create patients table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS patients (
                    patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    date_of_birth TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            
            # Create sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id INTEGER NOT NULL,
                    exercise_name TEXT NOT NULL,
                    date_time TEXT NOT NULL,
                    reps_count INTEGER NOT NULL,
                    max_angle REAL NOT NULL,
                    min_angle REAL NOT NULL,
                    avg_duration REAL NOT NULL,
                    success_rate REAL NOT NULL, -- Percentage of reps with correct form / ROM
                    notes TEXT,
                    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
                )
            """)

            # Extended kinematics columns (added for the 10-exercise system)
            for col, sql_type in [("rom", "REAL"), ("peak_velocity", "REAL"),
                                  ("peak_acceleration", "REAL"), ("smoothness", "REAL"),
                                  ("compensated_reps", "INTEGER"),
                                  ("difficulty", "TEXT"), ("side", "TEXT"),
                                  ("target_angle", "REAL")]:
                try:
                    cursor.execute(f"ALTER TABLE sessions ADD COLUMN {col} {sql_type}")
                except sqlite3.OperationalError:
                    pass  # column already exists

            # Create raw_data table for plotting detailed joint trajectories if needed
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS session_raw_data (
                    data_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    timestamp REAL NOT NULL,
                    angle REAL NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                )
            """)
            
            conn.commit()

    # --- Patient CRUD ---
    def add_patient(self, first_name, last_name, date_of_birth=None, notes=""):
        """Adds a new patient profile and returns the patient_id."""
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO patients (first_name, last_name, date_of_birth, notes, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (first_name, last_name, date_of_birth, notes, created_at))
            conn.commit()
            return cursor.lastrowid

    def get_all_patients(self):
        """Retrieves all patients from the database."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM patients ORDER BY last_name, first_name")
            return [dict(row) for row in cursor.fetchall()]

    def get_patient_by_id(self, patient_id):
        """Gets a single patient by ID."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM patients WHERE patient_id = ?", (patient_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def update_patient(self, patient_id, first_name, last_name, date_of_birth=None, notes=""):
        """Updates patient information."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE patients 
                SET first_name = ?, last_name = ?, date_of_birth = ?, notes = ?
                WHERE patient_id = ?
            """, (first_name, last_name, date_of_birth, notes, patient_id))
            conn.commit()

    def delete_patient(self, patient_id):
        """Deletes a patient and all their associated sessions."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM patients WHERE patient_id = ?", (patient_id,))
            conn.commit()

    # --- Session Tracking ---
    def save_session(self, patient_id, exercise_name, reps_count, max_angle, min_angle, avg_duration, success_rate, notes="", raw_angles=None,
                     rom=None, peak_velocity=None, peak_acceleration=None, smoothness=None, compensated_reps=None,
                     difficulty=None, side=None, target_angle=None):
        """Saves a rehabilitation session and its raw data points if provided."""
        date_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if rom is None:
            rom = max_angle - min_angle
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO sessions (patient_id, exercise_name, date_time, reps_count, max_angle, min_angle, avg_duration, success_rate, notes,
                                      rom, peak_velocity, peak_acceleration, smoothness, compensated_reps,
                                      difficulty, side, target_angle)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (patient_id, exercise_name, date_time, reps_count, max_angle, min_angle, avg_duration, success_rate, notes,
                  rom, peak_velocity, peak_acceleration, smoothness, compensated_reps,
                  difficulty, side, target_angle))
            session_id = cursor.lastrowid
            
            # Save raw angles for trajectory plotting if provided
            if raw_angles:
                # raw_angles is expected to be a list of tuples: (timestamp, angle)
                cursor.executemany("""
                    INSERT INTO session_raw_data (session_id, timestamp, angle)
                    VALUES (?, ?, ?)
                """, [(session_id, ts, ang) for ts, ang in raw_angles])
                
            conn.commit()
            return session_id

    def get_patient_sessions(self, patient_id, limit=None):
        """Gets all exercise sessions for a patient."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            query = "SELECT * FROM sessions WHERE patient_id = ? ORDER BY date_time DESC"
            params = [patient_id]
            if limit:
                query += " LIMIT ?"
                params.append(limit)
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_session_details(self, session_id):
        """Gets a session and its raw angle trajectory data."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,))
            session = cursor.fetchone()
            if not session:
                return None
            
            cursor.execute("SELECT timestamp, angle FROM session_raw_data WHERE session_id = ? ORDER BY timestamp", (session_id,))
            raw_data = [dict(row) for row in cursor.fetchall()]
            
            res = dict(session)
            res['raw_data'] = raw_data
            return res

    def get_exercise_progress(self, patient_id, exercise_name):
        """Gets progression of reps, max angles, and success rates for an exercise over time."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT session_id, date_time, reps_count, max_angle, min_angle, success_rate, avg_duration
                FROM sessions
                WHERE patient_id = ? AND exercise_name = ?
                ORDER BY date_time ASC
            """, (patient_id, exercise_name))
            return [dict(row) for row in cursor.fetchall()]
