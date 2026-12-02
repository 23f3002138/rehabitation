import os
import threading
import time
import math
import numpy as np
import cv2

# Compatibility shim: pykinect2 uses deprecated numpy aliases (np.object etc.)
# that were removed in NumPy 1.24+. Restore them before pykinect2 loads.
import warnings
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    for _alias, _type in (("object", object), ("bool", bool), ("int", int),
                          ("float", float), ("str", str)):
        try:
            getattr(np, _alias)
        except AttributeError:
            setattr(np, _alias, _type)

# Try to import PyKinect2 and comtypes; fail silently if dll is not present
KINECT_AVAILABLE = False
KINECT_IMPORT_ERROR = None  # why the Kinect path is unavailable, for diagnostics
try:
    from pykinect2 import PyKinectV2
    from pykinect2 import PyKinectRuntime
    import ctypes
    KINECT_AVAILABLE = True
except Exception as _e:
    KINECT_AVAILABLE = False
    KINECT_IMPORT_ERROR = f"{type(_e).__name__}: {_e}"

class JointFrameReader:
    def __init__(self, mode="simulated", exercise_name="Shoulder Flexion"):
        """
        mode: 'kinect' (3D sensor) or 'simulated' (synthetic 3D skeleton)
        exercise_name: current exercise (used in simulator to decide movement)
        """
        self.mode = mode
        self.exercise_name = exercise_name
        self.side = "Right"          # which body side the simulator should animate
        self.running = False
        self.thread = None
        
        # Latest frame buffers
        self.latest_joints = {}
        self.latest_frame = None  # RGB image for display
        self.status = "Disconnected"
        
        # Thread locks
        self.lock = threading.Lock()

        # Kinect specific members
        self.kinect = None

        # Person lock-on and joint smoothing state
        self.locked_tracking_id = None
        self.lost_frames_count = 0
        # Whole-body loss grace. 15 frames (~0.5 s) was short enough that a
        # normal turn or a passing occlusion dropped the lock and reset the
        # session; 45 (~1.5 s) rides those out.
        self.max_lost_frames = 45
        # Per-joint dropout tolerance (frames at ~30 fps).
        self.HOLD_FRAMES = 10              # ~0.33 s for any joint
        self.PRIORITY_HOLD_FRAMES = 30     # ~1.0 s for the exercise's own joints
        self.joint_missing_frames = {}
        self.priority_joints = set()
        self.smoothed_joints = {}
        self.smoothed_orientations = {}
        self.enable_smoothing = True

        # Simulator state variables
        self.sim_t = 0.0

        # Joint definitions (standard names corresponding to PyKinectV2 indices)
        self.JOINT_NAMES = {
            0: "SpineBase",
            1: "SpineMid",
            2: "Neck",
            3: "Head",
            4: "ShoulderLeft",
            5: "ElbowLeft",
            6: "WristLeft",
            7: "HandLeft",
            8: "ShoulderRight",
            9: "ElbowRight",
            10: "WristRight",
            11: "HandRight",
            12: "HipLeft",
            13: "KneeLeft",
            14: "AnkleLeft",
            15: "FootLeft",
            16: "HipRight",
            17: "KneeRight",
            18: "AnkleRight",
            19: "FootRight",
            20: "SpineShoulder",
            # Kinect V2 tracks 25 joints — these last 4 are the fingertip/thumb
            # joints used for hand-open/close and fine grasp detection.
            21: "HandTipLeft",
            22: "ThumbLeft",
            23: "HandTipRight",
            24: "ThumbRight",
        }
        # Special negative keys carry non-positional data alongside the joints.
        self.HEAD_QUAT_KEY = -1    # Head orientation quaternion (w, x, y, z)
        self.NECK_QUAT_KEY = -2    # Neck orientation (Head is zero on Kinect V2)
        self.SPINE_QUAT_KEY = -5   # SpineShoulder orientation, last-resort yaw
        # Kinect's own hand classifier: (HandState, confidence)
        self.HAND_STATE_LEFT = -3
        self.HAND_STATE_RIGHT = -4
        # Per-joint TrackingState from the most recent frame
        self.latest_tracking_states = {}

    def set_exercise(self, exercise_name):
        """Set active exercise for simulator movement generation."""
        if exercise_name:
            self.exercise_name = exercise_name

    def set_side(self, side):
        """Set active side ('Right', 'Left', 'Both') for simulator movement."""
        if side:
            self.side = side

    def reset_tracking(self):
        """Resets target person lock-on and joint smoothing state."""
        with self.lock:
            self.locked_tracking_id = None
            self.lost_frames_count = 0
            self.smoothed_joints = {}
            self.smoothed_orientations = {}

    def start(self):
        """Starts the background tracking thread."""
        if self.running:
            return
        
        self.running = True
        self.thread = threading.Thread(target=self._update_loop, daemon=True)
        self.thread.start()

    def stop(self):
        """Stops the background tracking thread and releases camera/sensor resources."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)
            self.thread = None
            
        self._release_resources()
        self.reset_tracking()
        self.status = "Disconnected"

    def set_mode(self, mode):
        """Changes the reader mode dynamically."""
        if self.mode != mode:
            was_running = self.running
            if was_running:
                self.stop()
            self.mode = mode
            self.reset_tracking()
            if was_running:
                self.start()

    def set_exercise(self, exercise_name):
        """Changes the active exercise (used primarily by the simulator).
        Resets the simulator clock so it holds a NEUTRAL pose for the first
        couple of seconds — mirroring a real patient holding still during the
        'get in position / face forward' calibration window. Without this the
        synthetic body is mid-swing when calibration is captured, which throws
        off angle-relative exercises (e.g. Neck Rotation) and prevents reps
        from counting in the simulator."""
        with self.lock:
            self.exercise_name = exercise_name
            self.sim_t = 0.0

    def set_side(self, side):
        """Sets which body side the simulator animates.

        "Both" must be accepted here. Rejecting it (the previous behaviour)
        left self.side on whatever was set before, so choosing bilateral in
        the UI silently animated — and therefore measured — one limb only.
        """
        if side in ("Left", "Right", "Both"):
            with self.lock:
                self.side = side
                self.sim_t = 0.0   # restart with a fresh neutral settle

    def get_frame(self):
        """Retrieves the latest skeleton joints, video frame, and sensor status."""
        with self.lock:
            return self.latest_joints.copy(), self.latest_frame, self.status

    def get_tracking_states(self):
        """{joint_id: TrackingState} for the latest frame.

        2 = Tracked (measured), 1 = Inferred (guessed by the SDK), absent =
        NotTracked. Inferred joints were previously indistinguishable from
        measured ones, so guessed positions silently drove clinical angles.
        """
        with self.lock:
            return dict(self.latest_tracking_states)

    def _release_resources(self):
        """Closes sensor references and camera streams."""
        if self.kinect:
            try:
                self.kinect.close()
            except Exception:
                pass
            self.kinect = None

    def _update_loop(self):
        """Central loop dispatched to background thread."""
        if self.mode == "kinect":
            self._kinect_loop()
        else:
            self._simulator_loop()

    def _select_target_body(self, bodies):
        """Selects target body using tracking ID lock-on and distance heuristic."""
        if bodies is None or not hasattr(bodies, "bodies"):
            return None

        active_bodies = []
        max_bodies = getattr(self.kinect, "max_body_count", 6) if self.kinect else 6
        for i in range(0, max_bodies):
            try:
                body = bodies.bodies[i]
                if body is not None and getattr(body, "is_tracked", False):
                    active_bodies.append(body)
            except Exception:
                pass

        if not active_bodies:
            return None

        # 1. If locked body ID exists, search for it in active bodies
        if self.locked_tracking_id is not None:
            for b in active_bodies:
                if getattr(b, "tracking_id", None) == self.locked_tracking_id:
                    self.lost_frames_count = 0
                    return b

        # 2. Otherwise pick the body CLOSEST to the sensor — the patient stands
        #    in front; anyone else in the room is further away.
        #
        #    SpineBase is index 0 in the Kinect joint enumeration. The literal
        #    is used rather than PyKinectV2.JointType_SpineBase on purpose: the
        #    symbol only exists when pykinect2 imported successfully, and the
        #    previous code wrapped the lookup in a bare `except` that fell back
        #    to "whichever body came first". That fallback is dangerous — a
        #    single unexpected exception silently locks tracking onto a
        #    BYSTANDER instead of the patient, and the session then records
        #    someone else's movement with no indication anything is wrong.
        SPINE_BASE_INDEX = 0

        def depth_of(body):
            """Distance from the sensor, or None if it cannot be determined."""
            try:
                sp = body.joints[SPINE_BASE_INDEX].Position
                return math.sqrt(sp.x * sp.x + sp.y * sp.y + sp.z * sp.z)
            except Exception:
                return None

        measured = [(d, b) for b in active_bodies
                    for d in (depth_of(b),) if d is not None]

        if measured:
            best_dist, best_body = min(measured, key=lambda pair: pair[0])
        elif len(active_bodies) == 1:
            # Only one candidate, so there is no ambiguity to get wrong.
            best_body = active_bodies[0]
        else:
            # Several bodies and no usable depth for any of them: refuse to
            # guess. Picking arbitrarily risks attributing a whole session to
            # the wrong person, which is worse than reporting no tracking.
            with self.lock:
                self.status = ("Multiple people detected but depth is "
                               "unavailable — cannot identify the patient. "
                               "Ensure only the patient is in view.")
            return None

        if best_body is not None:
            self.locked_tracking_id = getattr(best_body, "tracking_id", None)
            self.lost_frames_count = 0

        return best_body

    def _apply_joint_smoothing(self, raw_joints, tracking_states):
        """Applies adaptive Exponential Moving Average (EMA) and outlier jump filtering."""
        if not self.enable_smoothing:
            return raw_joints.copy()

        MAX_JUMP = 0.5  # meters per frame outlier jump threshold

        for j_id, raw_pos in raw_joints.items():
            state = tracking_states.get(j_id, 2)  # 2: Tracked, 1: Inferred
            alpha = 0.40 if state == 2 else 0.15   # heavier smoothing for inferred joints

            if j_id in self.smoothed_joints:
                prev_pos = self.smoothed_joints[j_id]
                dx = raw_pos[0] - prev_pos[0]
                dy = raw_pos[1] - prev_pos[1]
                dz = raw_pos[2] - prev_pos[2]
                jump = math.sqrt(dx * dx + dy * dy + dz * dz)

                if jump > MAX_JUMP:
                    scale = MAX_JUMP / jump
                    clamped_raw = (prev_pos[0] + dx * scale, prev_pos[1] + dy * scale, prev_pos[2] + dz * scale)
                    sm_x = prev_pos[0] + alpha * (clamped_raw[0] - prev_pos[0])
                    sm_y = prev_pos[1] + alpha * (clamped_raw[1] - prev_pos[1])
                    sm_z = prev_pos[2] + alpha * (clamped_raw[2] - prev_pos[2])
                else:
                    sm_x = prev_pos[0] + alpha * dx
                    sm_y = prev_pos[1] + alpha * dy
                    sm_z = prev_pos[2] + alpha * dz

                self.smoothed_joints[j_id] = (sm_x, sm_y, sm_z)
            else:
                self.smoothed_joints[j_id] = raw_pos

        # ---- HOLD joints through brief dropouts --------------------------
        #
        # Previously a joint was deleted the instant it missed a single frame.
        # The Kinect flickers individual joints constantly — occlusion, fast
        # motion, the edge of the depth frustum — and because compute_angle()
        # needs EVERY required joint, one dropped frame on any of them aborted
        # the measurement and the app reported "not tracked" while the patient
        # was standing right there exercising.
        #
        # A joint now keeps its last known position for a short window. The
        # joints the ACTIVE EXERCISE depends on get a longer window, because
        # losing those is what actually breaks the session.
        for j_id in list(self.smoothed_joints.keys()):
            if j_id in raw_joints:
                self.joint_missing_frames[j_id] = 0
                continue
            missed = self.joint_missing_frames.get(j_id, 0) + 1
            self.joint_missing_frames[j_id] = missed
            limit = (self.PRIORITY_HOLD_FRAMES
                     if j_id in self.priority_joints else self.HOLD_FRAMES)
            if missed > limit:
                del self.smoothed_joints[j_id]
                self.joint_missing_frames.pop(j_id, None)

        return self.smoothed_joints.copy()

    def held_joints(self):
        """Joint ids currently being held from a previous frame rather than
        measured this frame — so the report can distinguish them."""
        return {j for j, n in self.joint_missing_frames.items() if n > 0}

    def set_priority_joints(self, joint_ids):
        """Joints the active exercise depends on.

        These get a longer hold window: a dropout on the limb being measured
        is what ends a session, whereas a flicker on an unrelated joint should
        never have mattered in the first place.
        """
        with self.lock:
            self.priority_joints = set(joint_ids or ())

    def _apply_orientation_smoothing(self, key, raw_q):
        """Applies EMA smoothing to quaternions (w, x, y, z) with antipodal sign alignment."""
        if not self.enable_smoothing:
            return raw_q

        alpha = 0.30
        w, x, y, z = raw_q

        if key in self.smoothed_orientations:
            pw, px, py, pz = self.smoothed_orientations[key]
            dot = pw * w + px * x + py * y + pz * z
            if dot < 0.0:
                w, x, y, z = -w, -x, -y, -z

            nw = pw + alpha * (w - pw)
            nx = px + alpha * (x - px)
            ny = py + alpha * (y - py)
            nz = pz + alpha * (z - pz)
        else:
            nw, nx, ny, nz = w, x, y, z

        norm = math.sqrt(nw * nw + nx * nx + ny * ny + nz * nz) or 1.0
        sm_q = (nw / norm, nx / norm, ny / norm, nz / norm)
        self.smoothed_orientations[key] = sm_q
        return sm_q

    def _kinect_loop(self):
        if not KINECT_AVAILABLE:
            self.status = "Kinect V2 libraries not loaded/supported on this platform."
            self.running = False
            return
            
        self.status = "Initializing Kinect V2..."
        try:
            # Initialize Kinect runtime for Body tracking
            self.kinect = PyKinectRuntime.PyKinectRuntime(PyKinectV2.FrameSourceTypes_Body | PyKinectV2.FrameSourceTypes_Color)
        except Exception as e:
            self.status = f"Kinect Init Error: {str(e)}"
            self.running = False
            return

        # NOTE: PyKinectRuntime(...) succeeds even with NO sensor plugged in — it
        # just creates the runtime object. So "runtime created" != "sensor present".
        # We must confirm real hardware. The most robust, version-independent signal
        # is COLOR-FRAME ARRIVAL: a connected Kinect streams colour continuously
        # (even with nobody in view), while an unplugged/powered-off one delivers
        # nothing. We also try the IKinectSensor.IsAvailable flag as a fast path.
        import ctypes

        def _is_available_flag():
            try:
                avail = ctypes.c_int(0)
                self.kinect._sensor.get_IsAvailable(ctypes.byref(avail))
                return bool(avail.value)
            except Exception:
                return None  # flag not usable on this build -> rely on frames

        last_frame_t = 0.0            # last time any real sensor data arrived
        started_t = time.time()
        SENSOR_TIMEOUT = 2.5          # s without frames -> treat as disconnected
        GRACE = 4.0                   # s at startup before we declare "no sensor"

        self.status = "Waiting for Kinect sensor…"
        while self.running:
            try:
                # refresh the "sensor is alive" timestamp from colour frames
                try:
                    if self.kinect.has_new_color_frame():
                        last_frame_t = time.time()
                except Exception:
                    pass
                flag = _is_available_flag()
                now = time.time()
                if flag is True:
                    last_frame_t = now
                frames_recent = (now - last_frame_t) < SENSOR_TIMEOUT
                available = frames_recent if flag is None else (flag or frames_recent)

                if not available and (now - started_t) > GRACE:
                    # No physical sensor (or unplugged mid-session).
                    with self.lock:
                        self.latest_joints = {}
                        self.status = "No Kinect sensor detected — plug in the Kinect V2 and check power/USB 3.0."
                    time.sleep(0.3)
                    continue
                # 1. Update Skeleton / Body coordinates
                bodies = None
                if self.kinect.has_new_body_frame():
                    bodies = self.kinect.get_last_body_frame()
                else:
                    # Fallback: poll the body frame reader COM interface directly.
                    # pykinect2's internal event thread fails to deliver body frames
                    # on newer Python versions (color still works), so we acquire
                    # the latest body frame ourselves.
                    body_frame = None
                    try:
                        body_frame = self.kinect._body_frame_reader.AcquireLatestFrame()
                    except Exception:
                        body_frame = None  # no new frame yet (E_PENDING)
                    if body_frame is not None:
                        try:
                            bodies = PyKinectRuntime.KinectBodyFrameData(
                                body_frame, None, self.kinect.max_body_count)
                        except Exception:
                            bodies = None
                        finally:
                            body_frame = None

                if True:
                    if bodies is not None:
                        tracked_body = self._select_target_body(bodies)
                                
                        if tracked_body is not None:
                            joints = tracked_body.joints
                            temp_joints = {}
                            tracking_states = {}
                            for j_id, j_name in self.JOINT_NAMES.items():
                                joint = joints[j_id]
                                # check tracking state
                                if joint.TrackingState != PyKinectV2.TrackingState_NotTracked:
                                    # Coordinates are in meters relative to sensor
                                    temp_joints[j_id] = (joint.Position.x, joint.Position.y, joint.Position.z)
                                    tracking_states[j_id] = joint.TrackingState

                            # Joint coordinate temporal smoothing
                            temp_joints = self._apply_joint_smoothing(temp_joints, tracking_states)

                            # Joint orientation quaternions for the neck exercises.
                            # Kinect V2 reports ZERO for the Head (leaf) joint, so
                            # Neck — and SpineShoulder as a last resort — are also
                            # captured. Without at least one of these, Neck Rotation
                            # (Owl Watch) has nothing to measure and the game is dead.
                            try:
                                orientations = tracked_body.joint_orientations
                                for key, jt in ((self.HEAD_QUAT_KEY, PyKinectV2.JointType_Head),
                                                (self.NECK_QUAT_KEY, PyKinectV2.JointType_Neck),
                                                (self.SPINE_QUAT_KEY, PyKinectV2.JointType_SpineShoulder)):
                                    o = orientations[jt].Orientation
                                    q = (o.w, o.x, o.y, o.z)
                                    # Skip degenerate/zero quaternions rather than
                                    # storing them — a zero quaternion looks present
                                    # but carries no orientation.
                                    if (q[0]*q[0] + q[1]*q[1] + q[2]*q[2] + q[3]*q[3]) > 0.25:
                                        temp_joints[key] = self._apply_orientation_smoothing(key, q)
                            except Exception:
                                pass

                            # ---- HAND STATE ------------------------------------
                            # Read the Kinect's OWN hand classifier. Deriving grasp
                            # from the HandTip/Thumb distance does not work on real
                            # hardware: those joints are almost always Inferred, and
                            # an inferred tip is placed on top of the hand joint, so
                            # the distance is ~0 and the hand reads CLOSED forever
                            # (which made Monster Blaster fire non-stop).
                            try:
                                temp_joints[self.HAND_STATE_LEFT] = (
                                    int(tracked_body.hand_left_state),
                                    int(getattr(tracked_body, "hand_left_confidence", 1)))
                                temp_joints[self.HAND_STATE_RIGHT] = (
                                    int(tracked_body.hand_right_state),
                                    int(getattr(tracked_body, "hand_right_confidence", 1)))
                            except Exception:
                                pass

                            with self.lock:
                                self.latest_joints = temp_joints
                                # Per-joint confidence, so downstream code can tell
                                # a measured joint from a guessed one.
                                self.latest_tracking_states = tracking_states
                                self.status = "Tracking Patient"
                        else:
                            # Hold last pose during brief dropout window
                            if self.locked_tracking_id is not None and self.smoothed_joints and self.lost_frames_count < self.max_lost_frames:
                                self.lost_frames_count += 1
                                with self.lock:
                                    self.latest_joints = self.smoothed_joints.copy()
                                    self.status = "Tracking Patient (Holding pose)"
                            else:
                                self.reset_tracking()
                                with self.lock:
                                    self.status = "Kinect connected. No body in frame."
                                
                # 2. Get RGB camera frame
                if self.kinect.has_new_color_frame():
                    color_frame = self.kinect.get_last_color_frame()
                    # Reshape from raw 1D BGRA array to 1080x1920 image
                    h, w = 1080, 1920
                    color_img = color_frame.reshape((h, w, 4))
                    # Resize color frame to match GUI viewport
                    color_img = cv2.resize(color_img, (640, 360))
                    color_img = cv2.cvtColor(color_img, cv2.COLOR_BGRA2RGB)
                    with self.lock:
                        self.latest_frame = color_img
                        
            except Exception as e:
                with self.lock:
                    self.status = f"Kinect Frame Error: {str(e)}"
            time.sleep(0.01)

    def _simulator_loop(self):
        """Generates a full-body synthetic skeleton animating any of the 10 exercises."""
        self.status = "Simulator Active"
        self.sim_t = 0.0

        # Simulator exercise pattern lookup (matches EXERCISES[...]["sim"] keys)
        SIM_PATTERNS = {
            "Elbow Flexion-Extension": "elbow",
            "Knee Flexion-Extension": "knee",
            "Shoulder Flexion-Extension": "shoulder_flexion",
            "Shoulder Abduction-Adduction": "shoulder_abduction",
            "Hip Flexion-Extension": "hip_flexion",
            "Hip Abduction-Adduction": "hip_abduction",
            "Hip Internal-External Rotation": "hip_rotation",
            "Neck Flexion-Extension": "neck_flexion",
            "Neck Lateral Flexion": "neck_lateral",
            "Neck Rotation": "neck_rotation",
            # Core / trunk — was missing, so Sit-Up Booster never animated.
            "Trunk Flexion (Sit-Up)": "trunk_flexion",
            "Sit-to-Stand": "sit_to_stand",
            # Whole-body arcade games (Balloon Popping, Goalkeeper, Monster
            # Blaster). These have no rep detector, so the simulator sweeps both
            # arms across the reachable workspace and cycles the hand grasp,
            # making every free-movement game demoable with no Kinect attached.
            "Free Movement": "free_reach",
            # Endless Runner drives its own full-body gesture script.
            "Endless Runner": "endless_runner",
            # Plus-suite free-movement sessions (Ice Skater / Duck & Cover /
            # Launch Pad). Same joint contract as Kinect/webcam — only the
            # synthetic animation differs so demos work offline.
            "Balance Control": "balance_sway",
            "Jump Training": "jump_squat",
            # Legacy names
            "Shoulder Flexion": "shoulder_flexion",
            "Shoulder Abduction": "shoulder_abduction",
            "Elbow Flexion": "elbow",
            "Trunk Flexion": "trunk_flexion",
            "Sit-Up": "trunk_flexion",
        }

        while self.running:
            with self.lock:
                ex = self.exercise_name
                side = self.side
            pattern = SIM_PATTERNS.get(ex, "rest")
            # Which limbs this frame animates. "Both" must expand to two sides;
            # treating it as a single side is what made bilateral sessions
            # silently one-sided.
            anim_sides = ["Right", "Left"] if side == "Both" else [side]

            # Primary side indices, kept for the single-side patterns below.
            SH, EL, WR, HA = (8, 9, 10, 11) if side != "Left" else (4, 5, 6, 7)
            HIP, KNE, ANK, FOO = (16, 17, 18, 19) if side != "Left" else (12, 13, 14, 15)
            sgn = 1.0 if side != "Left" else -1.0   # +x = patient right

            def limb_ids(sd):
                """(shoulder, elbow, wrist, hand, hip, knee, ankle, foot, sign)"""
                if sd == "Left":
                    return 4, 5, 6, 7, 12, 13, 14, 15, -1.0
                return 8, 9, 10, 11, 16, 17, 18, 19, 1.0

            # One repetition cycle every 6 seconds, after a 2 s neutral "settle"
            # window so the calibration snapshot is taken on a still, forward pose.
            self.sim_t += 0.04
            SETTLE = 2.0
            if self.sim_t < SETTLE:
                intensity = 0.0                           # hold neutral for calibration
                swing = 0.0
            else:
                phase = ((self.sim_t - SETTLE) / 6.0) * 2.0 * math.pi
                intensity = 0.5 - 0.5 * math.cos(phase)   # 0..1 (one-directional reps)
                swing = math.sin(phase)                   # -1..1 (bidirectional reps)

            joints = self._base_skeleton()

            if pattern == "elbow":
                # Elbow angle 180 (fully straight) -> 45 deg, forearm in sagittal plane
                for _sd in anim_sides:
                    _SH, _EL, _WR, _HA, *_ = limb_ids(_sd)
                    el = np.array(joints[_EL])
                    elbow_angle = math.radians(180.0 - intensity * 135.0)
                    fl = 0.30
                    ang = math.pi - elbow_angle  # forearm angle vs downward vertical
                    # forward = toward the sensor = -z
                    joints[_WR] = (el[0], el[1] - fl * math.cos(ang), el[2] - fl * math.sin(ang))
                    joints[_HA] = (el[0], el[1] - (fl + 0.1) * math.cos(ang), el[2] - (fl + 0.1) * math.sin(ang))

            elif pattern == "knee":
                # Knee angle 180 (fully straight) -> 60 deg, shank swings backward
                for _sd in anim_sides:
                    *_a, _HIP, _KNE, _ANK, _FOO, _sg = limb_ids(_sd)
                    kn = np.array(joints[_KNE])
                    knee_angle = math.radians(180.0 - intensity * 120.0)
                    sl = 0.45
                    ang = math.pi - knee_angle
                    # shank swings backward = away from sensor = +z
                    joints[_ANK] = (kn[0], kn[1] - sl * math.cos(ang), kn[2] + sl * math.sin(ang))
                    joints[_FOO] = (kn[0], kn[1] - (sl + 0.05) * math.cos(ang), kn[2] + (sl + 0.05) * math.sin(ang))

            elif pattern == "shoulder_flexion":
                # Arm raises forward 5 -> 135 deg (straight elbow)
                self._animate_arm(joints, math.radians(5.0 + intensity * 130.0), plane="sagittal", side=side)

            elif pattern == "shoulder_abduction":
                # Arm raises sideways 5 -> 135 deg
                self._animate_arm(joints, math.radians(5.0 + intensity * 130.0), plane="frontal", side=side)

            elif pattern == "hip_flexion":
                # Thigh raises forward 0 -> 95 deg
                for _sd in anim_sides:
                    *_a, _HIP, _KNE, _ANK, _FOO, _sg = limb_ids(_sd)
                    hp = np.array(joints[_HIP])
                    th = math.radians(intensity * 95.0)
                    tl, sl = 0.45, 0.45
                    kn = (hp[0], hp[1] - tl * math.cos(th), hp[2] - tl * math.sin(th))
                    joints[_KNE] = kn
                    joints[_ANK] = (kn[0], kn[1] - sl, kn[2])       # shank hangs vertical
                    joints[_FOO] = (kn[0], kn[1] - sl - 0.05, kn[2] - 0.05)

            elif pattern == "hip_abduction":
                # Leg raises sideways 0 -> 40 deg toward that side (straight knee)
                for _sd in anim_sides:
                    *_a, _HIP, _KNE, _ANK, _FOO, _sg = limb_ids(_sd)
                    hp = np.array(joints[_HIP])
                    th = math.radians(intensity * 40.0)
                    ll = 0.9
                    joints[_KNE] = (hp[0] + _sg * 0.5 * ll * math.sin(th), hp[1] - 0.5 * ll * math.cos(th), hp[2])
                    joints[_ANK] = (hp[0] + _sg * ll * math.sin(th), hp[1] - ll * math.cos(th), hp[2])
                    joints[_FOO] = (hp[0] + _sg * ll * math.sin(th), hp[1] - ll * math.cos(th) - 0.05, hp[2] + 0.05)

            elif pattern == "hip_rotation":
                # Seated: thigh horizontal forward, shank swings sideways +/-35 deg
                hp = np.array(joints[HIP])
                tl, sl = 0.45, 0.42
                kn = (hp[0], hp[1], hp[2] - tl)                    # thigh forward (toward sensor)
                joints[KNE] = kn
                th = math.radians(35.0 * swing)
                joints[ANK] = (kn[0] + sl * math.sin(th), kn[1] - sl * math.cos(th), kn[2])
                joints[FOO] = (kn[0] + sl * math.sin(th), kn[1] - sl * math.cos(th) - 0.05, kn[2] - 0.05)
                # Other leg seated too
                oHIP, oKNE, oANK = (12, 13, 14) if side == "Right" else (16, 17, 18)
                hp_o = np.array(joints[oHIP])
                joints[oKNE] = (hp_o[0], hp_o[1], hp_o[2] - tl)
                joints[oANK] = (hp_o[0], hp_o[1] - sl, hp_o[2] - tl)

            elif pattern == "neck_flexion":
                # Head nods forward/back: +42 .. -42 deg (pitch quaternion about x)
                nk = np.array(joints[2])
                th = math.radians(42.0 * swing)
                hl = 0.16
                # flexion = head tilts toward the sensor = -z
                joints[3] = (nk[0], nk[1] + hl * math.cos(th), nk[2] - hl * math.sin(th))
                joints[self.HEAD_QUAT_KEY] = (math.cos(th / 2.0), math.sin(th / 2.0), 0.0, 0.0)

            elif pattern == "neck_lateral":
                # Head bends sideways +/-35 deg (roll quaternion about z)
                nk = np.array(joints[2])
                th = math.radians(35.0 * swing)
                hl = 0.16
                joints[3] = (nk[0] + hl * math.sin(th), nk[1] + hl * math.cos(th), nk[2])
                joints[self.HEAD_QUAT_KEY] = (math.cos(th / 2.0), 0.0, 0.0, math.sin(th / 2.0))

            elif pattern == "neck_rotation":
                # Head turns left/right +/-70 deg (yaw quaternion about vertical y)
                yaw = math.radians(70.0 * swing)
                joints[self.HEAD_QUAT_KEY] = (math.cos(yaw / 2.0), 0.0, math.sin(yaw / 2.0), 0.0)

            elif pattern == "trunk_flexion":
                # Sit-up / trunk bending forward 0 -> 75 deg.
                # Amplitude must OVERSHOOT the prescribed target (60 deg at
                # Medium, 69 deg at Hard) the way every other sim pattern does.
                # At exactly 60 deg the detector sits on the knife-edge of
                # `angle >= target` and flags "Insufficient ROM" on every rep.
                th = math.radians(intensity * 75.0)
                sb = np.array(joints[0])
                sl = 0.50
                sp_sho = (sb[0], sb[1] + sl * math.cos(th), sb[2] - sl * math.sin(th))
                joints[20] = sp_sho
                joints[2] = (sp_sho[0], sp_sho[1] + 0.10 * math.cos(th), sp_sho[2] - 0.10 * math.sin(th))
                joints[3] = (sp_sho[0], sp_sho[1] + 0.26 * math.cos(th), sp_sho[2] - 0.26 * math.sin(th))

            elif pattern == "free_reach":
                # Whole-body arcade sweep: both arms trace wide, out-of-phase
                # ellipses through the frontal reach envelope so free-movement
                # games (balloons, goalkeeper, blaster) have something to track.
                # The trunk also sways gently so the projector's spine anchor
                # is exercised the way a real patient's would be.
                sweep_t = self.sim_t * 0.9
                for s_name, (SHi, ELi, WRi, HAi), s_sgn, phase in (
                        ("Left",  (4, 5, 6, 7),    -1.0, 0.0),
                        ("Right", (8, 9, 10, 11),   1.0, math.pi * 0.75)):
                    sh = np.array(joints[SHi])
                    # ellipse in the frontal plane, biased outward from the body
                    ax = 0.34 * math.sin(sweep_t + phase)          # lateral
                    ay = 0.30 * math.sin(sweep_t * 1.4 + phase)    # vertical
                    ul, fl = 0.30, 0.30
                    # unit direction from shoulder toward the reach point
                    dx = s_sgn * (0.45 + ax * 0.9)
                    dy = -0.25 + ay * 1.6
                    dz = -0.30 - 0.18 * math.cos(sweep_t + phase)  # toward sensor
                    n = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
                    dx, dy, dz = dx / n, dy / n, dz / n
                    joints[ELi] = (sh[0] + ul * dx, sh[1] + ul * dy, sh[2] + ul * dz)
                    joints[WRi] = (sh[0] + (ul + fl) * dx, sh[1] + (ul + fl) * dy, sh[2] + (ul + fl) * dz)
                    joints[HAi] = (sh[0] + (ul + fl + 0.09) * dx,
                                   sh[1] + (ul + fl + 0.09) * dy,
                                   sh[2] + (ul + fl + 0.09) * dz)
                    # Gentle whole-body lateral weight shift. Applied to EVERY joint
                # so limb lengths stay rigid (shifting only the spine would
                # visibly stretch the shoulder bones).
                shift = 0.06 * math.sin(sweep_t * 0.55)
                for j_id in list(joints.keys()):
                    if j_id < 0:            # skip orientation quaternion keys
                        continue
                    x, y, z = joints[j_id]
                    joints[j_id] = (x + shift, y, z)

            elif pattern == "sit_to_stand":
                # Chair rise. Feet stay planted; the hip travels forward-and-up
                # from the seat while the knees extend, and the trunk leans
                # forward first to transfer momentum before straightening.
                #
                # Phases (matching how the movement is actually performed):
                #   0.00-0.30  trunk flexes forward, hips still on the seat
                #   0.30-0.75  hips lift and travel up, knees extend
                #   0.75-1.00  trunk returns upright, knees finish extending
                r = intensity                      # 0 = seated, 1 = standing
                THIGH, SHANK, TORSO = 0.45, 0.45, 0.50
                ankle_y = -0.90                    # feet on the floor
                ankle_z = 2.0

                # Trunk lean is a hump: forward, then back upright.
                lean = math.sin(math.pi * min(1.0, r / 0.85)) * 0.60

                # Hip travels from over/behind the seat to above the ankles.
                rise = 0.0 if r < 0.22 else (r - 0.22) / 0.78
                rise = rise * rise * (3 - 2 * rise)          # smoothstep
                seat_y, seat_z = ankle_y + SHANK, ankle_z - THIGH * 0.92
                stand_y, stand_z = ankle_y + SHANK + THIGH, ankle_z
                hip_y = seat_y + (stand_y - seat_y) * rise
                hip_z = seat_z + (stand_z - seat_z) * rise

                for hip_id, knee_id, ank_id, foot_id, xo in (
                        (12, 13, 14, 15, -0.10), (16, 17, 18, 19, 0.10)):
                    ax, ay, az = xo, ankle_y, ankle_z
                    hx, hy, hz = xo, hip_y, hip_z
                    joints[hip_id] = (hx, hy, hz)
                    joints[ank_id] = (ax, ay, az)
                    joints[foot_id] = (ax, ay - 0.05, az - 0.10)
                    # Knee by 2-bone IK in the sagittal (y/z) plane, bending
                    # FORWARD (toward the sensor, -z) so the knee leads.
                    dy, dz = hy - ay, hz - az
                    d = math.hypot(dy, dz)
                    d = max(abs(THIGH - SHANK) + 1e-3, min(d, THIGH + SHANK - 1e-3))
                    a_cos = max(-1.0, min(1.0, (SHANK*SHANK + d*d - THIGH*THIGH) / (2*SHANK*d)))
                    base = math.atan2(dz, dy)
                    ang = base - math.acos(a_cos)     # knee forward of the line
                    joints[knee_id] = (xo,
                                       ay + SHANK * math.cos(ang),
                                       az + SHANK * math.sin(ang))

                # Trunk from the hip, leaning forward (-z) then upright.
                sb = (0.0, hip_y, hip_z)
                joints[0] = sb
                for jid, frac in ((1, 0.5), (20, 1.0)):
                    joints[jid] = (0.0,
                                   sb[1] + TORSO * frac * math.cos(lean),
                                   sb[2] - TORSO * frac * math.sin(lean))
                ss = joints[20]
                joints[2] = (0.0, ss[1] + 0.10 * math.cos(lean), ss[2] - 0.10 * math.sin(lean))
                joints[3] = (0.0, ss[1] + 0.26 * math.cos(lean), ss[2] - 0.26 * math.sin(lean))
                for sh_id, off in ((4, -0.20), (8, 0.20)):
                    joints[sh_id] = (off, ss[1], ss[2])
                    # arms hang forward of the body during the rise
                    joints[sh_id + 1] = (off, ss[1] - 0.30, ss[2] - 0.10 * (1 - r))
                    joints[sh_id + 2] = (off, ss[1] - 0.58, ss[2] - 0.18 * (1 - r))
                    joints[sh_id + 3] = (off, ss[1] - 0.68, ss[2] - 0.20 * (1 - r))

            elif pattern == "endless_runner":
                # Full-body control scheme for the Endless Runner game:
                # lean left/right to steer, hop to jump, squat to duck.
                # Runs a 12 s script so all three gestures are exercised in
                # order and the game is fully demoable with no Kinect attached.
                cycle = (self.sim_t - SETTLE) % 12.0
                lean_deg, hop, squat = 0.0, 0.0, 0.0
                if cycle < 2.0:                      # lean right
                    lean_deg = 22.0 * math.sin(cycle / 2.0 * math.pi)
                elif cycle < 4.0:                    # lean left
                    lean_deg = -22.0 * math.sin((cycle - 2.0) / 2.0 * math.pi)
                elif cycle < 6.0:                    # two jumps
                    hop = 0.16 * max(0.0, math.sin((cycle - 4.0) / 1.0 * math.pi))
                elif cycle < 8.0:                    # deep squat
                    squat = 0.16 * max(0.0, math.sin((cycle - 6.0) / 2.0 * math.pi))
                elif cycle < 10.0:                   # lean right + jump together
                    lean_deg = 20.0
                    hop = 0.15 * max(0.0, math.sin((cycle - 8.0) / 2.0 * math.pi))
                # else: 10..12 s neutral run

                th = math.radians(lean_deg)
                dy = hop - squat
                sb = np.array(joints[0])
                hip_y = sb[1] + dy

                # Torso leans about the hips in the frontal plane (x/y).
                torso = 0.50
                sp_sho = (sb[0] + torso * math.sin(th), hip_y + torso * math.cos(th), sb[2])
                joints[0] = (sb[0], hip_y, sb[2])
                joints[1] = (sb[0] + 0.5 * torso * math.sin(th),
                             hip_y + 0.5 * torso * math.cos(th), sb[2])
                joints[20] = sp_sho
                joints[2] = (sp_sho[0] + 0.10 * math.sin(th), sp_sho[1] + 0.10 * math.cos(th), sp_sho[2])
                joints[3] = (sp_sho[0] + 0.26 * math.sin(th), sp_sho[1] + 0.26 * math.cos(th), sp_sho[2])
                for sh_id, off in ((4, -0.20), (8, 0.20)):
                    joints[sh_id] = (sp_sho[0] + off, sp_sho[1], sp_sho[2])
                    joints[sh_id + 1] = (sp_sho[0] + off * 1.1, sp_sho[1] - 0.30, sp_sho[2])
                    joints[sh_id + 2] = (sp_sho[0] + off * 1.2, sp_sho[1] - 0.58, sp_sho[2])
                    joints[sh_id + 3] = (sp_sho[0] + off * 1.2, sp_sho[1] - 0.68, sp_sho[2])
                # Hips follow the pelvis; knees bend when squatting so the
                # knee-angle branch of the crouch test fires too.
                knee_bend = math.radians(60.0 * (squat / 0.16)) if squat > 0 else 0.0
                for hip_id, knee_id, ank_id, foot_id, xo in (
                        (12, 13, 14, 15, -0.10), (16, 17, 18, 19, 0.10)):
                    hx = sb[0] + xo
                    joints[hip_id] = (hx, hip_y, sb[2])
                    kx, ky = hx, hip_y - 0.45 * math.cos(knee_bend)
                    joints[knee_id] = (kx, ky, sb[2] - 0.45 * math.sin(knee_bend))
                    joints[ank_id] = (kx, ky - 0.45 + hop * 0.4, sb[2])
                    joints[foot_id] = (kx, ky - 0.50 + hop * 0.4, sb[2] - 0.05)

            elif pattern == "balance_sway":
                # Controlled lateral weight-shift for Ice Skater. Overshoots
                # the lean enter threshold (±12°) then recentres.
                cycle = (self.sim_t - SETTLE) % 5.0
                lean_deg = 20.0 * math.sin(cycle / 5.0 * 2.0 * math.pi)
                th = math.radians(lean_deg)
                sb = np.array(joints[0])
                torso = 0.50
                sp_sho = (sb[0] + torso * math.sin(th), sb[1] + torso * math.cos(th), sb[2])
                joints[1] = (sb[0] + 0.5 * torso * math.sin(th),
                             sb[1] + 0.5 * torso * math.cos(th), sb[2])
                joints[20] = sp_sho
                joints[2] = (sp_sho[0] + 0.10 * math.sin(th), sp_sho[1] + 0.10, sp_sho[2])
                joints[3] = (sp_sho[0] + 0.26 * math.sin(th), sp_sho[1] + 0.26, sp_sho[2])
                for sh_id, off in ((4, -0.20), (8, 0.20)):
                    joints[sh_id] = (sp_sho[0] + off, sp_sho[1], sp_sho[2])
                    joints[sh_id + 1] = (sp_sho[0] + off * 1.05, sp_sho[1] - 0.30, sp_sho[2])
                    joints[sh_id + 2] = (sp_sho[0] + off * 1.1, sp_sho[1] - 0.58, sp_sho[2])
                    joints[sh_id + 3] = (sp_sho[0] + off * 1.1, sp_sho[1] - 0.68, sp_sho[2])

            elif pattern == "jump_squat":
                # Alternating hop / squat for Launch Pad + Duck & Cover.
                cycle = (self.sim_t - SETTLE) % 6.0
                hop = squat = 0.0
                if cycle < 2.5:
                    hop = 0.18 * max(0.0, math.sin(cycle / 2.5 * math.pi))
                elif cycle < 5.0:
                    squat = 0.17 * max(0.0, math.sin((cycle - 2.5) / 2.5 * math.pi))
                dy = hop - squat
                sb = np.array(joints[0])
                hip_y = sb[1] + dy
                joints[0] = (sb[0], hip_y, sb[2])
                joints[1] = (sb[0], hip_y + 0.25, sb[2])
                joints[20] = (sb[0], hip_y + 0.50, sb[2])
                joints[2] = (sb[0], hip_y + 0.60, sb[2])
                joints[3] = (sb[0], hip_y + 0.76, sb[2])
                for sh_id, off in ((4, -0.20), (8, 0.20)):
                    joints[sh_id] = (sb[0] + off, hip_y + 0.50, sb[2])
                    joints[sh_id + 1] = (sb[0] + off * 1.1, hip_y + 0.20, sb[2])
                    joints[sh_id + 2] = (sb[0] + off * 1.2, hip_y - 0.08, sb[2])
                    joints[sh_id + 3] = (sb[0] + off * 1.2, hip_y - 0.18, sb[2])
                knee_bend = math.radians(70.0 * (squat / 0.17)) if squat > 0 else 0.0
                for hip_id, knee_id, ank_id, foot_id, xo in (
                        (12, 13, 14, 15, -0.10), (16, 17, 18, 19, 0.10)):
                    hx = sb[0] + xo
                    joints[hip_id] = (hx, hip_y, sb[2])
                    kx, ky = hx, hip_y - 0.45 * math.cos(knee_bend)
                    joints[knee_id] = (kx, ky, sb[2] - 0.45 * math.sin(knee_bend))
                    joints[ank_id] = (kx, ky - 0.45 + hop * 0.4, sb[2])
                    joints[foot_id] = (kx, ky - 0.50 + hop * 0.4, sb[2] - 0.05)

            # Keep the 25-joint fingertips/thumbs attached to their hand, so they
            # follow along whenever an arm pattern has moved the hand joint.
            #
            # `grasp_offset` is what compute_hand_grasp() thresholds to decide
            # open vs closed. For grasp-driven games we drive it as a slow, full
            # open->close cycle (well past the ~0.10 m threshold in both
            # directions) so the fist visibly opens and closes; each hand runs on
            # its own phase so left and right don't fire simultaneously.
            grasp_cycle = pattern in ("free_reach", "hand_grasp", "balance_sway", "jump_squat")
            for wrist_id, hand_id, tip_id, thumb_id, sgn, gphase in (
                    (6, 7, 21, 22, -1.0, 0.0),          # left  wrist, hand, tip, thumb
                    (10, 11, 23, 24, 1.0, math.pi)):    # right wrist, hand, tip, thumb
                if hand_id in joints and wrist_id in joints:
                    hx, hy, hz = joints[hand_id]
                    wx, wy, wz = joints[wrist_id]
                    dx, dy, dz = hx - wx, hy - wy, hz - wz
                    n = math.sqrt(dx*dx + dy*dy + dz*dz) or 1.0
                    ux, uy, uz = dx/n, dy/n, dz/n
                    if grasp_cycle:
                        # 0.03 m (fist closed) .. 0.17 m (fingers extended)
                        grasp_offset = 0.10 + 0.07 * math.sin(self.sim_t * 1.1 + gphase)
                    else:
                        grasp_offset = 0.05 + 0.10 * (0.5 + 0.5 * math.sin(self.sim_t * 1.5))
                    joints[tip_id] = (hx + ux*grasp_offset, hy + uy*grasp_offset, hz + uz*grasp_offset)
                    joints[thumb_id] = (hx + sgn*grasp_offset*0.5, hy + 0.03, hz)

            # Neutral quaternion if not set
            if self.HEAD_QUAT_KEY not in joints:
                joints[self.HEAD_QUAT_KEY] = (1.0, 0.0, 0.0, 0.0)

            with self.lock:
                self.latest_joints = joints
                self.latest_frame = self._render_sim_frame(joints, ex)

            time.sleep(0.033)  # ~30 FPS (matches Kinect rate)

    def _base_skeleton(self):
        """Neutral standing full-body skeleton (meters, facing sensor at z=2).
        Convention: +x = patient's right, +y = up, +z = patient's forward."""
        return {
            0: (0.0, 0.00, 2.0),    # SpineBase
            1: (0.0, 0.25, 2.0),    # SpineMid
            20: (0.0, 0.50, 2.0),   # SpineShoulder
            2: (0.0, 0.60, 2.0),    # Neck
            3: (0.0, 0.76, 2.0),    # Head
            4: (-0.20, 0.50, 2.0),  # ShoulderLeft
            5: (-0.20, 0.20, 2.0),  # ElbowLeft
            6: (-0.20, -0.10, 2.0), # WristLeft
            7: (-0.20, -0.20, 2.0), # HandLeft
            8: (0.20, 0.50, 2.0),   # ShoulderRight
            9: (0.20, 0.20, 2.0),   # ElbowRight
            10: (0.20, -0.10, 2.0), # WristRight
            11: (0.20, -0.20, 2.0), # HandRight
            12: (-0.10, 0.00, 2.0), # HipLeft
            13: (-0.10, -0.45, 2.0),# KneeLeft
            14: (-0.10, -0.90, 2.0),# AnkleLeft
            15: (-0.10, -0.95, 1.9),# FootLeft
            16: (0.10, 0.00, 2.0),  # HipRight
            17: (0.10, -0.45, 2.0), # KneeRight
            18: (0.10, -0.90, 2.0), # AnkleRight
            19: (0.10, -0.95, 1.9), # FootRight
            # 25-joint hand detail (fingertips just beyond the hand, thumbs to the side)
            21: (-0.20, -0.28, 2.0),  # HandTipLeft
            22: (-0.16, -0.22, 2.0),  # ThumbLeft
            23: (0.20, -0.28, 2.0),   # HandTipRight
            24: (0.16, -0.22, 2.0),   # ThumbRight
        }

    def _animate_arm(self, joints, angle_rad, plane="sagittal", side="Right"):
        """Rotates the straight arm up in the sagittal (forward) or frontal
        (sideways) plane, on the requested body side. For frontal abduction the
        arm swings toward that side (right arm -> +x, left arm -> -x)."""
        sides = ["Right", "Left"] if side == "Both" else [side]
        for s in sides:
            SH, EL, WR, HA = (8, 9, 10, 11) if s == "Right" else (4, 5, 6, 7)
            sgn = 1.0 if s == "Right" else -1.0
            sh = np.array(joints[SH])
            ul, fl = 0.30, 0.30
            if plane == "sagittal":
                # forward = toward the sensor = -z (same for both sides)
                dx, dy, dz = 0.0, -math.cos(angle_rad), -math.sin(angle_rad)
            else:
                dx, dy, dz = sgn * math.sin(angle_rad), -math.cos(angle_rad), 0.0
            joints[EL] = (sh[0] + ul * dx, sh[1] + ul * dy, sh[2] + ul * dz)
            joints[WR] = (sh[0] + (ul + fl) * dx, sh[1] + (ul + fl) * dy, sh[2] + (ul + fl) * dz)
            joints[HA] = (sh[0] + (ul + fl + 0.1) * dx, sh[1] + (ul + fl + 0.1) * dy, sh[2] + (ul + fl + 0.1) * dz)

    def _render_sim_frame(self, joints, ex_name):
        """Renders a placeholder video frame with the simulated skeleton drawn on it."""
        img = np.zeros((360, 640, 3), dtype=np.uint8)
     