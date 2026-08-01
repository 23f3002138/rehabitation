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
try:
    from pykinect2 import PyKinectV2
    from pykinect2 import PyKinectRuntime
    import ctypes
    KINECT_AVAILABLE = True
except Exception:
    KINECT_AVAILABLE = False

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
        self.max_lost_frames = 15          # ~0.5s grace period for short occlusions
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
        # Special key for Head JointOrientation quaternion (w, x, y, z)
        self.HEAD_QUAT_KEY = -1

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
        """Sets which body side the simulator animates (Left/Right)."""
        if side in ("Left", "Right"):
            with self.lock:
                self.side = side
                self.sim_t = 0.0   # restart with a fresh neutral settle

    def get_frame(self):
        """Retrieves the latest skeleton joints, video frame, and sensor status."""
        with self.lock:
            return self.latest_joints.copy(), self.latest_frame, self.status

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

        # 2. Otherwise pick closest body to camera (min SpineBase depth z)
        best_body = None
        best_dist = float("inf")
        for b in active_bodies:
            try:
                sp = b.joints[PyKinectV2.JointType_SpineBase].Position
                dist = math.sqrt(sp.x * sp.x + sp.y * sp.y + sp.z * sp.z)
                if dist < best_dist:
                    best_dist = dist
                    best_body = b
            except Exception:
                if best_body is None:
                    best_body = b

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

        # Remove joints that are no longer tracked
        for j_id in list(self.smoothed_joints.keys()):
            if j_id not in raw_joints:
                del self.smoothed_joints[j_id]

        return self.smoothed_joints.copy()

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
                            # Kinect V2 reports ZERO for the Head (leaf) joint, so the
                            # Neck orientation is captured as well and used as fallback.
                            try:
                                orientations = tracked_body.joint_orientations
                                head_or = orientations[PyKinectV2.JointType_Head].Orientation
                                temp_joints[self.HEAD_QUAT_KEY] = self._apply_orientation_smoothing(
                                    self.HEAD_QUAT_KEY, (head_or.w, head_or.x, head_or.y, head_or.z))
                                neck_or = orientations[PyKinectV2.JointType_Neck].Orientation
                                temp_joints[-2] = self._apply_orientation_smoothing(
                                    -2, (neck_or.w, neck_or.x, neck_or.y, neck_or.z))
                            except Exception:
                                pass

                            with self.lock:
                                self.latest_joints = temp_joints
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
            # Legacy names
            "Shoulder Flexion": "shoulder_flexion",
            "Shoulder Abduction": "shoulder_abduction",
            "Elbow Flexion": "elbow",
        }

        while self.running:
            with self.lock:
                ex = self.exercise_name
                side = self.side
            pattern = SIM_PATTERNS.get(ex, "rest")
            # side-specific joint indices so Left is animated when Left is chosen
            SH, EL, WR, HA = (8, 9, 10, 11) if side == "Right" else (4, 5, 6, 7)
            HIP, KNE, ANK, FOO = (16, 17, 18, 19) if side == "Right" else (12, 13, 14, 15)
            sgn = 1.0 if side == "Right" else -1.0   # +x = patient right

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
                el = np.array(joints[EL])
                elbow_angle = math.radians(180.0 - intensity * 135.0)
                fl = 0.30
                ang = math.pi - elbow_angle  # forearm angle vs downward vertical
                # forward = toward the sensor = -z
                joints[WR] = (el[0], el[1] - fl * math.cos(ang), el[2] - fl * math.sin(ang))
                joints[HA] = (el[0], el[1] - (fl + 0.1) * math.cos(ang), el[2] - (fl + 0.1) * math.sin(ang))

            elif pattern == "knee":
                # Knee angle 180 (fully straight) -> 60 deg, shank swings backward
                kn = np.array(joints[KNE])
                knee_angle = math.radians(180.0 - intensity * 120.0)
                sl = 0.45
                ang = math.pi - knee_angle
                # shank swings backward = away from sensor = +z
                joints[ANK] = (kn[0], kn[1] - sl * math.cos(ang), kn[2] + sl * math.sin(ang))
                joints[FOO] = (kn[0], kn[1] - (sl + 0.05) * math.cos(ang), kn[2] + (sl + 0.05) * math.sin(ang))

            elif pattern == "shoulder_flexion":
                # Arm raises forward 5 -> 135 deg (straight elbow)
                self._animate_arm(joints, math.radians(5.0 + intensity * 130.0), plane="sagittal", side=side)

            elif pattern == "shoulder_abduction":
                # Arm raises sideways 5 -> 135 deg
                self._animate_arm(joints, math.radians(5.0 + intensity * 130.0), plane="frontal", side=side)

            elif pattern == "hip_flexion":
                # Thigh raises forward 0 -> 95 deg
                hp = np.array(joints[HIP])
                th = math.radians(intensity * 95.0)
                tl, sl = 0.45, 0.45
                kn = (hp[0], hp[1] - tl * math.cos(th), hp[2] - tl * math.sin(th))
                joints[KNE] = kn
                joints[ANK] = (kn[0], kn[1] - sl, kn[2])           # shank hangs vertical
                joints[FOO] = (kn[0], kn[1] - sl - 0.05, kn[2] - 0.05)

            elif pattern == "hip_abduction":
                # Leg raises sideways 0 -> 40 deg toward that side (straight knee)
                hp = np.array(joints[HIP])
                th = math.radians(intensity * 40.0)
                ll = 0.9
                joints[KNE] = (hp[0] + sgn * 0.5 * ll * math.sin(th), hp[1] - 0.5 * ll * math.cos(th), hp[2])
                joints[ANK] = (hp[0] + sgn * ll * math.sin(th), hp[1] - ll * math.cos(th), hp[2])
                joints[FOO] = (hp[0] + sgn * ll * math.sin(th), hp[1] - ll * math.cos(th) - 0.05, hp[2] + 0.05)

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

            # Keep the 25-joint fingertips/thumbs attached to their hand, so they
            # follow along whenever an arm pattern has moved the hand joint.
            for wrist_id, hand_id, tip_id, thumb_id, sgn in (
                    (6, 7, 21, 22, -1.0),      # left  wrist, hand, tip, thumb
                    (10, 11, 23, 24, 1.0)):    # right wrist, hand, tip, thumb
                if hand_id in joints and wrist_id in joints:
                    hx, hy, hz = joints[hand_id]
                    wx, wy, wz = joints[wrist_id]
                    dx, dy, dz = hx - wx, hy - wy, hz - wz
                    n = math.sqrt(dx*dx + dy*dy + dz*dz) or 1.0
                    ux, uy, uz = dx/n, dy/n, dz/n
                    joints[tip_id] = (hx + ux*0.08, hy + uy*0.08, hz + uz*0.08)
                    joints[thumb_id] = (hx + sgn*0.04, hy + 0.03, hz)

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
        SH, EL, WR, HA = (8, 9, 10, 11) if side == "Right" else (4, 5, 6, 7)
        sgn = 1.0 if side == "Right" else -1.0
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
     