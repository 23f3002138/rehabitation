"""
exercise_detector.py
====================
Generalized repetition state machine for all 10 rehabilitation exercises.

Directions (from exercises.EXERCISES config):
  'decrease'      : hinge joints - angle starts ~180 and decreases (elbow, knee)
  'increase'      : angle starts ~0 and increases (shoulder/hip flexion & abduction)
  'bidirectional' : |angle| grows either side of 0 (rotations, neck movements)

Per frame it tracks angle, angular velocity (central difference), angular
acceleration, smoothness, and compensation; per rep it validates and logs
ROM, peaks, and errors.
"""

import time

try:
    from exercises import EXERCISES, central_velocity, central_acceleration, movement_smoothness
except ImportError:  # pragma: no cover
    from src.exercises import EXERCISES, central_velocity, central_acceleration, movement_smoothness


# Legacy exercise names (kept for backward compatibility with older sessions/tests)
LEGACY_CONFIG = {
    "Shoulder Flexion": {"direction": "increase", "start_angle": 20.0},
    "Shoulder Abduction": {"direction": "increase", "start_angle": 20.0},
    "Elbow Flexion": {"direction": "decrease", "start_angle": 140.0},
}


class ExerciseDetector:
    def __init__(self, exercise_name, target_angle=120.0, start_angle=None):
        """
        exercise_name: any key of exercises.EXERCISES (or a legacy name)
        target_angle : prescribed angle to achieve (degrees)
        start_angle  : resting/neutral threshold; defaults from exercise config
        """
        self.exercise_name = exercise_name
        self.target_angle = float(target_angle)

        cfg = EXERCISES.get(exercise_name)
        legacy = LEGACY_CONFIG.get(exercise_name)
        if cfg is not None:
            self.direction = cfg["direction"]
            default_start = cfg["start_angle"]
        elif legacy is not None:
            self.direction = legacy["direction"]
            default_start = legacy["start_angle"]
        else:
            self.direction = "increase"
            default_start = 20.0
        self.start_angle = float(start_angle) if start_angle is not None else default_start
        self.is_legacy = cfg is None

        self.reset_session()
        self.feedback = "Return to starting position to begin."

    # ------------------------------------------------------------------
    def reset_session(self):
        self.state = "START"
        self.rep_count = 0
        self.success_count = 0
        self.compensated_count = 0
        self.discarded_count = 0

        self.session_angles = []
        self.session_timestamps = []
        self.rep_angles = []
        self.rep_times = []
        self.session_start_time = time.time()

        self.current_rep_max_angle = -1e9
        self.current_rep_min_angle = 1e9
        self.current_rep_errors = set()

        self.rep_history = []
        self.current_velocity = 0.0
        self.current_acceleration = 0.0
        self.sweep_side = None   # for 'sweep' exercises: last side reached (+1/-1)
        self.feedback = "Ready. Start your exercise."

    # ------------------------------------------------------------------
    def _progress(self, angle):
        """Distance travelled toward the target, in a direction-independent scale."""
        if self.direction == "decrease":
            return self.start_angle - angle          # grows as joint bends
        if self.direction == "bidirectional":
            return abs(angle)                        # grows either side of 0
        return angle                                 # 'increase'

    def _is_at_start(self, angle):
        if self.direction == "decrease":
            return angle >= self.start_angle
        if self.direction == "bidirectional":
            return abs(angle) <= self.start_angle
        return angle <= self.start_angle

    def _is_at_target(self, angle):
        if self.direction == "decrease":
            return angle <= self.target_angle
        if self.direction == "bidirectional":
            return abs(angle) >= self.target_angle
        return angle >= self.target_angle

    def _is_moving(self, angle):
        margin = 15.0 if self.direction != "bidirectional" else 5.0
        if self.direction == "decrease":
            return angle < (self.start_angle - (20.0 if self.is_legacy else margin))
        if self.direction == "bidirectional":
            return abs(angle) > self.start_angle + margin
        return angle > self.start_angle + margin

    def _left_target(self, angle):
        if self.direction == "decrease":
            return angle > self.target_angle + 10.0
        if self.direction == "bidirectional":
            return abs(angle) < self.target_angle - 10.0
        return angle < self.target_angle - 10.0

    # ------------------------------------------------------------------
    def process_frame(self, primary_angle, secondary_angle=None,
                      compensated=False, comp_message=""):
        """Processes one frame.

        primary_angle   : the exercise's live joint angle (deg)
        secondary_angle : legacy form-check angle (elbow/shoulder pairing)
        compensated     : True if the compensation detector flagged this frame
        comp_message    : human-readable compensation description
        """
        timestamp = time.time() - self.session_start_time
        self.session_angles.append(primary_angle)
        self.session_timestamps.append(timestamp)
        self.rep_angles.append(primary_angle)
        self.rep_times.append(timestamp)

        # --- live kinematics (central difference over the last 3 frames) ---
        if len(self.session_angles) >= 3:
            a = self.session_angles[-3:]
            t = self.session_timestamps[-3:]
            dt2 = t[2] - t[0]
            dt = dt2 / 2.0
            if dt2 > 1e-9:
                self.current_velocity = (a[2] - a[0]) / dt2
                self.current_acceleration = (a[2] - 2.0 * a[1] + a[0]) / (dt * dt)

        form_warning = ""

        # --- Compensation (new-style, joint-vector based) ---
        if compensated and self.state in ("READY", "MOVING_UP", "TARGET_REACHED", "MOVING_DOWN"):
            self.current_rep_errors.add("Compensated")
            form_warning = comp_message or "Compensation detected!"

        # --- Legacy paired-joint form checks ---
        if self.is_legacy:
            if self.exercise_name in ("Shoulder Flexion", "Shoulder Abduction"):
                if secondary_angle is not None and secondary_angle < 140.0:
                    self.current_rep_errors.add("Bent Elbow")
                    form_warning = "Keep your elbow straight!"
            elif self.exercise_name == "Elbow Flexion":
                if secondary_angle is not None and secondary_angle > 35.0:
                    self.current_rep_errors.add("Shoulder Movement")
                    form_warning = "Keep your upper arm still at your side!"

        # --- Track rep min/max ---
        self.current_rep_max_angle = max(self.current_rep_max_angle, primary_angle)
        self.current_rep_min_angle = min(self.current_rep_min_angle, primary_angle)

        # --- 'sweep' exercises (Neck Rotation): one rep = full side-to-side ---
        if self.direction == "sweep":
            self._process_sweep(primary_angle, timestamp)
            return self._build_result(primary_angle, form_warning)

        at_start = self._is_at_start(primary_angle)
        at_target = self._is_at_target(primary_angle)
        moving = self._is_moving(primary_angle)

        # --- State machine ---
        if self.state == "START":
            if at_start:
                self.state = "READY"
                self.feedback = "Starting position detected. Perform exercise!"
                self._begin_rep(primary_angle)
            else:
                self.feedback = "Please return to the starting position."

        elif self.state == "READY":
            if moving:
                self.state = "MOVING_UP"
                self.feedback = "Good, keep going!"

        elif self.state == "MOVING_UP":
            if at_target:
                self.state = "TARGET_REACHED"
                self.feedback = "Target reached! Now return slowly."
            elif len(self.rep_angles) > 5:
                # premature reversal (insufficient ROM)
                prog = [self._progress(a) for a in self.rep_angles]
                if self._progress(primary_angle) < max(prog) - 10.0:
                    self.state = "MOVING_DOWN"
                    self.current_rep_errors.add("Insufficient ROM")
                    self.feedback = "Incomplete repetition. Move fully to the target next time."

        elif self.state == "TARGET_REACHED":
            if self._left_target(primary_angle):
                self.state = "MOVING_DOWN"
                self.feedback = "Returning to start position."

        elif self.state == "MOVING_DOWN":
            if at_start:
                self._complete_rep(timestamp, primary_angle)

        return self._build_result(primary_angle, form_warning)

    # ------------------------------------------------------------------
    def _process_sweep(self, angle, timestamp):
        """Neck Rotation: a repetition = rotating the head fully from one side
        (>= target) across to the OTHER side (>= target). Reaching only one
        side and returning to center does not count."""
        at_pos = angle >= self.target_angle
        at_neg = angle <= -self.target_angle

        if self.state == "START":
            if abs(angle) <= self.start_angle:
                self.state = "READY"
                self.sweep_side = None
                self._begin_rep(angle)
                self.feedback = "Face forward... now rotate your head fully to one side."
            else:
                self.feedback = "Return your head to face forward to begin."
            return

        if at_pos or at_neg:
            side = 1 if at_pos else -1
            if self.sweep_side is None:
                self.sweep_side = side
                self.state = "SIDE_REACHED"
                self.feedback = "Good! Now rotate all the way to the OTHER side."
            elif side != self.sweep_side:
                self.sweep_side = side
                self._complete_rep(timestamp, angle)
                self.state = "SIDE_REACHED"
                self.feedback = (f"Rep {self.rep_count} complete (full sweep)! "
                                 f"Rotate back to the other side for the next rep.")
        elif self.state == "SIDE_REACHED" and abs(angle) < self.start_angle:
            self.feedback = "Keep rotating to the other side - all the way across!"

    def _build_result(self, primary_angle, form_warning):
        success_rate = (self.success_count / self.rep_count * 100.0) if self.rep_count > 0 else 100.0

        return {
            "state": self.state,
            "rep_count": self.rep_count,
            "success_rate": success_rate,
            "feedback": self.feedback,
            "form_warning": form_warning,
            "current_angle": primary_angle,
            "velocity": self.current_velocity,
            "acceleration": self.current_acceleration,
            "max_angle": max(self.session_angles) if self.session_angles else 0.0,
            "min_angle": min(self.session_angles) if self.session_angles else 0.0,
            "rom": (max(self.session_angles) - min(self.session_angles)) if self.session_angles else 0.0,
        }

    # ------------------------------------------------------------------
    def abort_current_rep(self, reason="Wrong movement"):
        """Hard-aborts the repetition in progress. The rep is DISCARDED - it is
        never counted, valid or invalid. The patient must return to the neutral
        starting position before a new repetition can begin."""
        was_mid_rep = self.state in ("MOVING_UP", "TARGET_REACHED", "MOVING_DOWN")
        if was_mid_rep:
            self.discarded_count += 1
        if self.state != "START":
            self.state = "START"
            self._begin_rep(self.session_angles[-1] if self.session_angles else 0.0)
        self.sweep_side = None
        self.feedback = f"{reason} - repetition DISCARDED. Return to starting position."

    # ------------------------------------------------------------------
    def _begin_rep(self, angle):
        self.current_rep_max_angle = angle
        self.current_rep_min_angle = angle
        self.current_rep_errors = set()
        self.rep_angles = []
        self.rep_times = []

    def _complete_rep(self, timestamp, angle):
        self.rep_count += 1
        is_success = len(self.current_rep_errors) == 0
        if is_success:
            self.success_count += 1
            self.feedback = f"Rep {self.rep_count} complete! Perfect form!"
        else:
            if "Compensated" in self.current_rep_errors:
                self.compensated_count += 1
            err_str = ", ".join(sorted(self.current_rep_errors))
            self.feedback = f"Rep {self.rep_count} complete. Errors: {err_str}"

        # Per-rep kinematics
        vel = central_velocity(self.rep_angles, self.rep_times) if len(self.rep_angles) >= 3 else [0.0]
        acc = central_acceleration(self.rep_angles, self.rep_times) if len(self.rep_angles) >= 3 else [0.0]
        smooth = movement_smoothness(self.rep_angles, self.rep_times) if len(self.rep_angles) >= 5 else 1.0

        # Published movement-smoothness metrics, computed per repetition.
        # Per-rep rather than per-session because a session contains rests
        # between reps, and those gaps are not part of the movement.
        try:
            import clinical_metrics as CM
            qual = CM.smoothness(self.rep_angles, self.rep_times)
        except Exception:
            qual = {"sparc": None, "ldlj": None}

        self.rep_history.append({
            "rep_number": self.rep_count,
            "max_angle": self.current_rep_max_angle,
            "min_angle": self.current_rep_min_angle,
            "rom": self.current_rep_max_angle - self.current_rep_min_angle,
            "peak_velocity": max((abs(v) for v in vel), default=0.0),
            "peak_acceleration": max((abs(a) for a in acc), default=0.0),
            "smoothness": smooth,
            "sparc": qual.get("sparc"),
            "ldlj": qual.get("ldlj"),
            "errors": list(self.current_rep_errors),
            "is_successful": is_success,
            "is_compensated": "Compensated" in self.current_rep_errors,
            "timestamp": timestamp,
        })

        self.state = "READY"
        self._begin_rep(angle)

    # ------------------------------------------------------------------
    def get_session_summary(self):
        """Accumulated statistics for the completed session."""
        duration = time.time() - self.session_start_time
        max_ang = max(self.session_angles) if self.session_angles else 0.0
        min_ang = min(self.session_angles) if self.session_angles else 0.0
        success_rate = (self.success_count / self.rep_count * 100.0) if self.rep_count > 0 else 0.0
        avg_rep_duration = duration / len(self.rep_history) if self.rep_history else 0.0

        vel = central_velocity(self.session_angles, self.session_timestamps) if len(self.session_angles) >= 3 else [0.0]
        acc = central_acceleration(self.session_angles, self.session_timestamps) if len(self.session_angles) >= 3 else [0.0]
        smooth = movement_smoothness(self.session_angles, self.session_timestamps) if len(self.session_angles) >= 5 else 1.0

        return {
            "exercise_name": self.exercise_name,
            "reps_count": self.rep_count,
            "max_angle": max_ang,
            "min_angle": min_ang,
            "rom": max_ang - min_ang,
            "avg_duration": avg_rep_duration,
            "success_rate": success_rate,
            "compensated_reps": self.compensated_count,
            "discarded_reps": self.discarded_count,
            "peak_velocity": max((abs(v) for v in vel), default=0.0),
            "peak_acceleration": max((abs(a) for a in acc), default=0.0),
            "smoothness": smooth,
            "duration": duration,
            "rep_history": self.rep_history,
            "raw_trajectory": list(zip(self.session_timestamps, self.session_angles)),
        }
