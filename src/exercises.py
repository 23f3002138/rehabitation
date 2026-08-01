"""
exercises.py
============
Mathematical models and configuration for the 10 Kinect rehabilitation exercises.

Families:
  1. Single-Vertex Angle      : Elbow Flexion, Knee Flexion
  2. Segment-vs-Body Frame    : Shoulder Flex/Abd, Hip Flex/Abd, Neck Flex, Neck Lateral
  3. Rotation About an Axis   : Hip Int/Ext Rotation (shank method), Neck Rotation (quaternion yaw)

All angles are computed with atan2(||A x B||, A . B) (unsigned) or the signed
projected-angle equation theta = atan2(n . (R_perp x U_perp), R_perp . U_perp).
"""

import math
import numpy as np

# ---------------------------------------------------------------------------
# Kinect V2 JointType indices
# ---------------------------------------------------------------------------
SPINE_BASE = 0
SPINE_MID = 1
NECK = 2
HEAD = 3
SHOULDER_LEFT = 4
ELBOW_LEFT = 5
WRIST_LEFT = 6
HAND_LEFT = 7
SHOULDER_RIGHT = 8
ELBOW_RIGHT = 9
WRIST_RIGHT = 10
HAND_RIGHT = 11
HIP_LEFT = 12
KNEE_LEFT = 13
ANKLE_LEFT = 14
FOOT_LEFT = 15
HIP_RIGHT = 16
KNEE_RIGHT = 17
ANKLE_RIGHT = 18
FOOT_RIGHT = 19
SPINE_SHOULDER = 20

HEAD_QUAT = -1  # special key in the joints dict: (w, x, y, z) head orientation
NECK_QUAT = -2  # neck joint orientation (fallback: Kinect V2 gives zero for leaf joints)


# ---------------------------------------------------------------------------
# Core vector math
# ---------------------------------------------------------------------------
def _v(p):
    return np.asarray(p, dtype=float)


def vertex_angle(p_a, p_vertex, p_b):
    """Unsigned angle (deg) at p_vertex between (p_a - p_vertex) and (p_b - p_vertex).

    theta = atan2(||A x B||, A . B), range 0..180.
    Used for hinge joints (elbow, knee).
    """
    a = _v(p_a) - _v(p_vertex)
    b = _v(p_b) - _v(p_vertex)
    cross = np.cross(a, b)
    return math.degrees(math.atan2(np.linalg.norm(cross), float(np.dot(a, b))))


def body_frame(joints):
    """Patient body coordinate frame from Kinect 3D joints.

    y_hat : SpineBase -> SpineShoulder (up)
    x_hat : LeftShoulder -> RightShoulder, orthogonalized against y_hat (patient's right)
    z_hat : y_hat x x_hat (patient's FORWARD - toward the Kinect, since the
            patient faces the sensor and Kinect Z grows away from the sensor)

    Returns (x_hat, y_hat, z_hat) or None if joints missing / degenerate.
    """
    needed = (SPINE_BASE, SPINE_SHOULDER, SHOULDER_LEFT, SHOULDER_RIGHT)
    if any(j not in joints for j in needed):
        return None
    y = _v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])
    ny = np.linalg.norm(y)
    if ny < 1e-9:
        return None
    y = y / ny
    m = _v(joints[SHOULDER_RIGHT]) - _v(joints[SHOULDER_LEFT])
    x = m - np.dot(m, y) * y
    nx = np.linalg.norm(x)
    if nx < 1e-9:
        return None
    x = x / nx
    z = np.cross(y, x)
    return x, y, z


def signed_projected_angle(u, ref, normal):
    """Signed angle (deg) from ref to u after projecting both onto the plane
    perpendicular to `normal`.

    theta = atan2(normal . (R_perp x U_perp), R_perp . U_perp)
    """
    u = _v(u)
    ref = _v(ref)
    n = _v(normal)
    u_p = u - np.dot(u, n) * n
    r_p = ref - np.dot(ref, n) * n
    if np.linalg.norm(u_p) < 1e-9 or np.linalg.norm(r_p) < 1e-9:
        return 0.0
    return math.degrees(math.atan2(float(np.dot(n, np.cross(r_p, u_p))),
                                   float(np.dot(r_p, u_p))))


def quaternion_yaw(q):
    """Yaw (deg) from a Kinect JointOrientation quaternion q = (w, x, y, z).

    Yaw = atan2(2(wz + xy), 1 - 2(y^2 + z^2))
    """
    w, x, y, z = q
    return math.degrees(math.atan2(2.0 * (w * z + x * y),
                                   1.0 - 2.0 * (y * y + z * z)))


def quat_conjugate(q):
    w, x, y, z = q
    return (w, -x, -y, -z)


def quat_multiply(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)


def quat_relative_angles(q, q0):
    """Yaw / pitch / roll (deg) of orientation q RELATIVE to calibration q0.

    yaw   : rotation about the vertical axis  (head turning left/right)
    pitch : rotation about the lateral axis   (head nodding forward/back)
    roll  : rotation about the forward axis   (head tilting to a shoulder)

    Extracted from the rotated forward/up vectors of q_rel = q * conj(q0),
    which is robust to the Kinect bone-orientation reference frame.
    """
    w, x, y, z = quat_multiply(q, quat_conjugate(q0))
    # Rotated forward vector (third column of the rotation matrix)
    fx = 2.0 * (x * z + w * y)
    fy = 2.0 * (y * z - w * x)
    fz = 1.0 - 2.0 * (x * x + y * y)
    # Rotated up vector (second column)
    ux = 2.0 * (x * y - w * z)
    uy = 1.0 - 2.0 * (x * x + z * z)
    yaw = math.degrees(math.atan2(fx, fz))
    pitch = math.degrees(math.atan2(-fy, math.hypot(fx, fz)))
    roll = math.degrees(math.atan2(-ux, uy))
    return yaw, pitch, roll


def get_head_orientation(joints):
    """Best available head/neck orientation quaternion, or None.

    Kinect V2 reports a ZERO quaternion for leaf joints (the Head joint), so
    the Neck joint orientation is used as fallback - it twists with head yaw.
    """
    for key in (HEAD_QUAT, NECK_QUAT):
        q = joints.get(key)
        if q is not None:
            w, x, y, z = q
            if (w * w + x * x + y * y + z * z) > 0.25:   # non-degenerate
                return q
    return None


def unsigned_angle_between(v1, v2):
    """Unsigned angle (deg) between two free vectors (used for compensation checks)."""
    v1 = _v(v1)
    v2 = _v(v2)
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    cross = np.cross(v1, v2)
    return math.degrees(math.atan2(np.linalg.norm(cross), float(np.dot(v1, v2))))


# ---------------------------------------------------------------------------
# Signal processing: smoothing, kinematics, smoothness
# ---------------------------------------------------------------------------
def moving_average(values, window=5):
    """Simple moving-average smoothing filter for the live angle signal."""
    if len(values) == 0:
        return []
    w = max(1, min(window, len(values)))
    kernel = np.ones(w) / w
    return np.convolve(np.asarray(values, dtype=float), kernel, mode="same").tolist()


def central_velocity(angles, times):
    """Angular velocity (deg/s) via central difference:
    w_t ~= (theta[t+1] - theta[t-1]) / (2 * dt)."""
    n = len(angles)
    if n < 3:
        return [0.0] * n
    out = [0.0] * n
    for i in range(1, n - 1):
        dt = (times[i + 1] - times[i - 1])
        out[i] = (angles[i + 1] - angles[i - 1]) / dt if dt > 1e-9 else out[i - 1]
    out[0], out[-1] = out[1], out[-2]
    return out


def central_acceleration(angles, times):
    """Angular acceleration (deg/s^2):
    a_t ~= (theta[t+1] - 2*theta[t] + theta[t-1]) / dt^2."""
    n = len(angles)
    if n < 3:
        return [0.0] * n
    out = [0.0] * n
    for i in range(1, n - 1):
        dt = (times[i + 1] - times[i - 1]) / 2.0
        out[i] = (angles[i + 1] - 2.0 * angles[i] + angles[i - 1]) / (dt * dt) if dt > 1e-9 else out[i - 1]
    out[0], out[-1] = out[1], out[-2]
    return out


def movement_smoothness(angles, times):
    """Smoothness score in [0, 1] based on dimensionless normalized jerk.
    1.0 = perfectly smooth. Lower = jerkier movement."""
    n = len(angles)
    if n < 5:
        return 1.0
    duration = times[-1] - times[0]
    amplitude = max(angles) - min(angles)
    if duration <= 0 or amplitude < 1e-6:
        return 1.0
    vel = central_velocity(angles, times)
    acc = central_acceleration(angles, times)
    # jerk via central difference of acceleration
    jerk_sq_sum = 0.0
    for i in range(1, n - 1):
        dt = (times[i + 1] - times[i - 1]) / 2.0
        if dt > 1e-9:
            j = (acc[i + 1] - acc[i - 1]) / (2.0 * dt) if 0 < i < n - 2 else 0.0
            jerk_sq_sum += j * j * dt
    # dimensionless jerk (Hogan): sqrt( integral(j^2) * T^5 / A^2 )
    dj = math.sqrt(jerk_sq_sum * duration ** 5 / (amplitude ** 2)) if jerk_sq_sum > 0 else 0.0
    # map to 0..1 (empirical scale)
    return 1.0 / (1.0 + dj / 1e6)


# ---------------------------------------------------------------------------
# Per-exercise angle functions
# joints: dict {joint_id: (x, y, z), HEAD_QUAT: (w,x,y,z)}
# side: "Right" or "Left"
# Each returns angle in degrees, or None if required joints are missing.
# ---------------------------------------------------------------------------
def _side_ids(side):
    if side == "Left":
        return dict(shoulder=SHOULDER_LEFT, elbow=ELBOW_LEFT, wrist=WRIST_LEFT,
                    hip=HIP_LEFT, knee=KNEE_LEFT, ankle=ANKLE_LEFT)
    return dict(shoulder=SHOULDER_RIGHT, elbow=ELBOW_RIGHT, wrist=WRIST_RIGHT,
                hip=HIP_RIGHT, knee=KNEE_RIGHT, ankle=ANKLE_RIGHT)


def angle_elbow_flexion(joints, side):
    s = _side_ids(side)
    if any(j not in joints for j in (s["shoulder"], s["elbow"], s["wrist"])):
        return None
    return vertex_angle(joints[s["shoulder"]], joints[s["elbow"]], joints[s["wrist"]])


def angle_knee_flexion(joints, side):
    s = _side_ids(side)
    if any(j not in joints for j in (s["hip"], s["knee"], s["ankle"])):
        return None
    return vertex_angle(joints[s["hip"]], joints[s["knee"]], joints[s["ankle"]])


def angle_shoulder_flexion(joints, side):
    """Sagittal plane. Positive = forward flexion, negative = extension."""
    frame = body_frame(joints)
    s = _side_ids(side)
    if frame is None or any(j not in joints for j in (s["shoulder"], s["elbow"])):
        return None
    x, y, z = frame
    u = _v(joints[s["elbow"]]) - _v(joints[s["shoulder"]])
    # With z_hat = y_hat x x_hat (patient forward), forward flexion is positive
    return signed_projected_angle(u, -y, x)


def angle_shoulder_abduction(joints, side):
    """Frontal plane. Positive = abduction (away from body)."""
    frame = body_frame(joints)
    s = _side_ids(side)
    if frame is None or any(j not in joints for j in (s["shoulder"], s["elbow"])):
        return None
    x, y, z = frame
    u = _v(joints[s["elbow"]]) - _v(joints[s["shoulder"]])
    theta = signed_projected_angle(u, -y, z)
    # abduction (arm away from the body midline) is positive on both sides
    return -theta if side == "Right" else theta


def angle_hip_flexion(joints, side):
    """Sagittal plane. Positive = flexion (thigh forward)."""
    frame = body_frame(joints)
    s = _side_ids(side)
    if frame is None or any(j not in joints for j in (s["hip"], s["knee"])):
        return None
    x, y, z = frame
    t = _v(joints[s["knee"]]) - _v(joints[s["hip"]])
    return signed_projected_angle(t, -y, x)


def angle_hip_abduction(joints, side):
    """Frontal plane. Positive = abduction."""
    frame = body_frame(joints)
    s = _side_ids(side)
    if frame is None or any(j not in joints for j in (s["hip"], s["knee"])):
        return None
    x, y, z = frame
    t = _v(joints[s["knee"]]) - _v(joints[s["hip"]])
    theta = signed_projected_angle(t, -y, z)
    return -theta if side == "Right" else theta


def angle_hip_rotation(joints, side):
    """Seated, knee bent 90 deg. Shank swings like a clock hand in the
    transverse view; measured as signed side-swing of the shank in the frontal
    projection. Positive/negative = internal/external (per calibration)."""
    frame = body_frame(joints)
    s = _side_ids(side)
    if frame is None or any(j not in joints for j in (s["knee"], s["ankle"])):
        return None
    x, y, z = frame
    shank = _v(joints[s["ankle"]]) - _v(joints[s["knee"]])
    theta = signed_projected_angle(shank, -y, z)
    return -theta if side == "Right" else theta


def _neck_quat_angle(joints, calib, component):
    """Relative quaternion angle (yaw/pitch/roll) vs the session calibration.
    Returns None when no usable orientation quaternion is available."""
    q = get_head_orientation(joints)
    if q is None:
        return None
    q0 = calib.get("head_quat0") if calib else None
    if q0 is None:
        return 0.0  # calibration not captured yet - treat as neutral
    yaw, pitch, roll = quat_relative_angles(q, q0)
    return {"yaw": yaw, "pitch": pitch, "roll": roll}[component]


def angle_neck_flexion(joints, side=None, calib=None):
    """Sagittal plane. Positive = flexion (chin to chest), negative = extension.
    Uses the 3D Head-Neck position vector (robust on real Kinect - the head
    center visibly tilts when nodding); quaternion pitch as fallback."""
    frame = body_frame(joints)
    if frame is not None and NECK in joints and HEAD in joints:
        x, y, z = frame
        h = _v(joints[HEAD]) - _v(joints[NECK])
        return -signed_projected_angle(h, y, x)
    return _neck_quat_angle(joints, calib, "pitch")


def angle_neck_lateral(joints, side=None, calib=None):
    """Frontal plane. Positive = right lateral flexion, negative = left.
    3D Head-Neck vector primary; quaternion roll as fallback."""
    frame = body_frame(joints)
    if frame is not None and NECK in joints and HEAD in joints:
        x, y, z = frame
        h = _v(joints[HEAD]) - _v(joints[NECK])
        return signed_projected_angle(h, y, z)
    return _neck_quat_angle(joints, calib, "roll")


def angle_neck_rotation(joints, side=None, calib=None):
    """Transverse plane. Head turn left/right measured as the relative yaw of
    the head/neck orientation quaternion vs the session-start calibration.
    (The Head-Neck position vector barely moves during pure rotation, and the
    Kinect Head joint quaternion is zero, so the Neck orientation is used.)"""
    return _neck_quat_angle(joints, calib, "yaw")


# ---------------------------------------------------------------------------
# Compensation checks
# Each takes (joints, side, calib) where calib is a dict of vectors captured
# at session start. Returns (compensated: bool, message: str).
# calib keys used: 'spine', 'upper_arm', 'thigh', 'shoulder_line', 'pelvis',
#                  'shoulder_y_l', 'shoulder_y_r'
# ---------------------------------------------------------------------------
def capture_calibration(joints, side):
    """Snapshot of reference vectors in the neutral position."""
    s = _side_ids(side)
    calib = {}
    if SPINE_SHOULDER in joints and SPINE_BASE in joints:
        calib["spine"] = _v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])
    if s["shoulder"] in joints and s["elbow"] in joints:
        calib["upper_arm"] = _v(joints[s["shoulder"]]) - _v(joints[s["elbow"]])
    if s["hip"] in joints and s["knee"] in joints:
        calib["thigh"] = _v(joints[s["hip"]]) - _v(joints[s["knee"]])
    if SHOULDER_LEFT in joints and SHOULDER_RIGHT in joints:
        calib["shoulder_line"] = _v(joints[SHOULDER_RIGHT]) - _v(joints[SHOULDER_LEFT])
        calib["shoulder_y_l"] = joints[SHOULDER_LEFT][1]
        calib["shoulder_y_r"] = joints[SHOULDER_RIGHT][1]
    if HIP_LEFT in joints and HIP_RIGHT in joints:
        calib["pelvis"] = _v(joints[HIP_RIGHT]) - _v(joints[HIP_LEFT])
    q = get_head_orientation(joints)
    if q is not None:
        calib["head_quat0"] = q
    return calib


def _vector_drift(joints, j_from, j_to, calib, key, threshold, message):
    if key not in calib or j_from not in joints or j_to not in joints:
        return False, ""
    current = _v(joints[j_to]) - _v(joints[j_from])
    if unsigned_angle_between(current, calib[key]) > threshold:
        return True, message
    return False, ""


def comp_shoulder_movement(joints, side, calib):
    """Elbow exercise: upper arm (Shoulder - Elbow) must stay still (<15 deg)."""
    s = _side_ids(side)
    return _vector_drift(joints, s["elbow"], s["shoulder"], calib, "upper_arm",
                         15.0, "Shoulder movement detected - keep upper arm still!")


def comp_hip_movement(joints, side, calib):
    """Knee exercise: thigh (Hip - Knee) must stay still (<15 deg)."""
    s = _side_ids(side)
    return _vector_drift(joints, s["knee"], s["hip"], calib, "thigh",
                         15.0, "Hip movement detected - keep thigh still!")


def comp_trunk_lean(joints, side, calib, threshold=12.0):
    """Spine vector drift vs calibration."""
    return _vector_drift(joints, SPINE_BASE, SPINE_SHOULDER, calib, "spine",
                         threshold, "Trunk lean detected - keep your back upright!")


def comp_trunk_and_hiking(joints, side, calib):
    """Shoulder abduction: trunk side-lean + shoulder hiking."""
    bad, msg = comp_trunk_lean(joints, side, calib)
    if bad:
        return bad, msg
    s = _side_ids(side)
    key = "shoulder_y_l" if side == "Left" else "shoulder_y_r"
    if key in calib and s["shoulder"] in joints:
        if joints[s["shoulder"]][1] - calib[key] > 0.05:  # >5 cm elevation
            return True, "Shoulder hiking detected - relax your shoulder!"
    return False, ""


def comp_pelvic_tilt(joints, side, calib, threshold=10.0):
    """Hip abduction / rotation: pelvis line drift vs calibration."""
    return _vector_drift(joints, HIP_LEFT, HIP_RIGHT, calib, "pelvis",
                         threshold, "Pelvic tilt/rotation detected - keep hips level!")


def comp_pelvis_or_trunk(joints, side, calib):
    bad, msg = comp_pelvic_tilt(joints, side, calib)
    if bad:
        return bad, msg
    return comp_trunk_lean(joints, side, calib, threshold=10.0)


def comp_trunk_and_shoulder_elev(joints, side, calib):
    """Neck exercises: trunk lean + shoulder elevation (either side)."""
    bad, msg = comp_trunk_lean(joints, side, calib)
    if bad:
        return bad, msg
    for key, j_id in (("shoulder_y_l", SHOULDER_LEFT), ("shoulder_y_r", SHOULDER_RIGHT)):
        if key in calib and j_id in joints and joints[j_id][1] - calib[key] > 0.04:
            return True, "Shoulder elevation detected - relax your shoulders!"
    return False, ""


def comp_shoulder_rotation(joints, side, calib):
    """Neck rotation: shoulder line must not rotate (>12 deg)."""
    bad, msg = _vector_drift(joints, SHOULDER_LEFT, SHOULDER_RIGHT, calib,
                             "shoulder_line", 12.0,
                             "Shoulder rotation detected - turn only your head!")
    if bad:
        return bad, msg
    return comp_trunk_lean(joints, side, calib)


# ---------------------------------------------------------------------------
# Exercise registry
# direction:
#   'decrease'      : angle starts high (~180) and decreases toward target (elbow, knee)
#   'increase'      : angle starts ~0 and increases toward target
#   'bidirectional' : |angle| increases toward target on either side of 0
# ---------------------------------------------------------------------------
EXERCISES = {
    "Elbow Flexion-Extension": {
        "family": "Single-Vertex Angle",
        "angle_fn": angle_elbow_flexion,
        "comp_fn": comp_shoulder_movement,
        "direction": "decrease",
        "default_target": 50.0,
        "start_angle": 160.0,     # arm considered "straight enough" to start
        "uses_side": True,
        "sim": "elbow",
    },
    "Knee Flexion-Extension": {
        "family": "Single-Vertex Angle",
        "angle_fn": angle_knee_flexion,
        "comp_fn": comp_hip_movement,
        "direction": "decrease",
        # 90 deg = realistic standing knee-bend target (deep flexion like 60
        # deg is only reachable seated/prone - therapist can adjust in the GUI)
        "default_target": 90.0,
        "start_angle": 160.0,
        "uses_side": True,
        "sim": "knee",
    },
    "Shoulder Flexion-Extension": {
        "family": "Segment-vs-Body Frame",
        "angle_fn": angle_shoulder_flexion,
        "comp_fn": comp_trunk_lean,
        "direction": "increase",
        "default_target": 120.0,
        "start_angle": 20.0,
        "uses_side": True,
        "sim": "shoulder_flexion",
    },
    "Shoulder Abduction-Adduction": {
        "family": "Segment-vs-Body Frame",
        "angle_fn": angle_shoulder_abduction,
        "comp_fn": comp_trunk_and_hiking,
        "direction": "increase",
        "default_target": 120.0,
        "start_angle": 20.0,
        "uses_side": True,
        "sim": "shoulder_abduction",
    },
    "Hip Flexion-Extension": {
        "family": "Segment-vs-Body Frame",
        "angle_fn": angle_hip_flexion,
        "comp_fn": comp_trunk_lean,
        "direction": "increase",
        "default_target": 80.0,
        "start_angle": 15.0,
        "uses_side": True,
        "sim": "hip_flexion",
    },
    "Hip Abduction-Adduction": {
        "family": "Segment-vs-Body Frame",
        "angle_fn": angle_hip_abduction,
        "comp_fn": comp_pelvic_tilt,
        "direction": "increase",
        "default_target": 35.0,
        "start_angle": 8.0,
        "uses_side": True,
        "sim": "hip_abduction",
    },
    "Hip Internal-External Rotation": {
        "family": "Rotation About an Axis",
        "angle_fn": angle_hip_rotation,
        "comp_fn": comp_pelvis_or_trunk,
        "direction": "bidirectional",
        "default_target": 30.0,
        "start_angle": 8.0,
        "uses_side": True,
        "sim": "hip_rotation",
    },
    "Neck Flexion-Extension": {
        "family": "Segment-vs-Body Frame",
        "angle_fn": angle_neck_flexion,
        "comp_fn": comp_trunk_and_shoulder_elev,
        "direction": "bidirectional",
        "default_target": 35.0,
        "start_angle": 8.0,
        "uses_side": False,
        "sim": "neck_flexion",
    },
    "Neck Lateral Flexion": {
        "family": "Segment-vs-Body Frame",
        "angle_fn": angle_neck_lateral,
        "comp_fn": comp_trunk_and_shoulder_elev,
        "direction": "bidirectional",
        "default_target": 30.0,
        "start_angle": 8.0,
        "uses_side": False,
        "sim": "neck_lateral",
    },
    "Neck Rotation": {
        "family": "Rotation About an Axis",
        "angle_fn": angle_neck_rotation,
        "comp_fn": comp_shoulder_rotation,
        # 'sweep': one repetition = rotate the head fully from one side to the
        # other side (must reach the target angle on BOTH sides)
        "direction": "sweep",
        "default_target": 55.0,
        "start_angle": 10.0,
        "uses_side": False,
        "sim": "neck_rotation",
    },
}

EXERCISE_NAMES = list(EXERCISES.keys())


# ---------------------------------------------------------------------------
# Movement-plane gate
# Ensures each exercise only counts motion performed in its own anatomical
# plane. Example: raising the arm FORWARD (flexion) must not advance the
# Shoulder Abduction counter, even though its frontal-plane projection grows.
# For each gated exercise: (segment, plane-normal axis, wrong-plane message)
# Deviation = asin(|u . n| / ||u||)  -> how far the segment tilts out of plane.
# ---------------------------------------------------------------------------
PLANE_GATES = {
    "Shoulder Flexion-Extension": ("arm", "x",
        "Wrong plane: raise the arm straight FORWARD, not out to the side!"),
    "Shoulder Abduction-Adduction": ("arm", "z",
        "Wrong plane: raise the arm out to the SIDE, not forward/backward!"),
    "Hip Flexion-Extension": ("thigh", "x",
        "Wrong plane: raise the thigh straight FORWARD, not sideways!"),
    "Hip Abduction-Adduction": ("thigh", "z",
        "Wrong plane: move the leg out to the SIDE, not forward/backward!"),
    "Hip Internal-External Rotation": ("shank", "z",
        "Keep the knee bent 90° - swing the foot SIDEWAYS only, don't kick forward!"),
    "Neck Flexion-Extension": ("head", "x",
        "Wrong plane: nod FORWARD/BACKWARD, don't tilt sideways!"),
    "Neck Lateral Flexion": ("head", "z",
        "Wrong plane: tilt the head SIDEWAYS, don't nod forward/backward!"),
}


class HingeStillnessMonitor:
    """Motion-based gate for hinge exercises (elbow, knee).

    The parent segment (upper arm / thigh) may be held in ANY posture - at the
    side, raised in the air, seated - but it must be quasi-STATIC while the
    hinge bends. What gets flagged is the segment ROTATING (raising the whole
    arm, swinging the leg): its smoothed angular speed exceeding the threshold.

    This allows the natural slight forward drift of the thigh during a real
    standing knee bend (slow), while rejecting arm raises / leg swings (fast).
    """

    # (parent_key, proximal_key, distal_key, seg_speed_threshold, message)
    CONFIG = {
        "Elbow Flexion-Extension": ("elbow", "shoulder", "wrist", 60.0,
            "Whole arm is moving! Hold the upper arm steady - bend ONLY the elbow."),
        "Knee Flexion-Extension": ("knee", "hip", "ankle", 80.0,
            "Whole leg is swinging! Keep the thigh steady - bend ONLY the knee."),
    }
    # If the hinge angle itself is changing faster than this, the joint is
    # ACTIVELY bending, so a moving parent segment is fine (you may move your
    # whole arm while bending the elbow). We only reject a rotating parent when
    # the hinge is essentially locked (a rigid arm-raise / leg-swing).
    HINGE_ACTIVE_DEG_S = 22.0

    @classmethod
    def for_exercise(cls, exercise_name):
        return cls(exercise_name) if exercise_name in cls.CONFIG else None

    def __init__(self, exercise_name):
        self.hinge_key, self.prox_key, self.dist_key, self.speed_threshold, self.message = \
            self.CONFIG[exercise_name]
        self.smooth_v = None
        self.prev_v = None
        self.prev_t = None
        self.speed_ema = 0.0
        self.prev_hinge = None
        self.hinge_rate_ema = 0.0

    def check(self, joints, side="Right", now=None):
        """Returns (ok, message). ok=False only when the parent segment is
        rotating AND the hinge is not actively bending."""
        import time as _time
        if now is None:
            now = _time.time()
        s = _side_ids(side)
        hinge, prox, dist = s[self.hinge_key], s[self.prox_key], s[self.dist_key]
        if hinge not in joints or prox not in joints:
            return True, ""
        # parent segment direction (proximal -> hinge), for whole-limb rotation
        v = _v(joints[hinge]) - _v(joints[prox])
        n = np.linalg.norm(v)
        if n < 1e-9:
            return True, ""
        v = v / n
        # hinge (joint) angle, to know if the joint is actively bending
        hinge_ang = None
        if dist in joints:
            hinge_ang = vertex_angle(_v(joints[prox]), _v(joints[hinge]), _v(joints[dist]))

        if self.smooth_v is None:
            self.smooth_v = v
            self.prev_v = v
            self.prev_t = now
            self.prev_hinge = hinge_ang
            return True, ""

        sv = 0.7 * self.smooth_v + 0.3 * v
        sv = sv / np.linalg.norm(sv)
        self.smooth_v = sv
        dt = now - self.prev_t
        if dt > 1e-3:
            inst_speed = unsigned_angle_between(sv, self.prev_v) / dt   # deg/s
            self.speed_ema = 0.8 * self.speed_ema + 0.2 * inst_speed
            if hinge_ang is not None and self.prev_hinge is not None:
                inst_hinge = abs(hinge_ang - self.prev_hinge) / dt
                self.hinge_rate_ema = 0.7 * self.hinge_rate_ema + 0.3 * inst_hinge
            self.prev_v = sv.copy()
            self.prev_t = now
            self.prev_hinge = hinge_ang

        # Only flag a rotating parent segment when the hinge is basically locked.
        if self.speed_ema > self.speed_threshold and self.hinge_rate_ema < self.HINGE_ACTIVE_DEG_S:
            return False, self.message
        return True, ""


def check_movement_plane(exercise_name, joints, side="Right", calib=None,
                         dev_threshold=25.0, min_elevation=12.0):
    """Returns (in_plane, message) for segment-vs-body exercises.

    in_plane=False means the limb left the exercise's anatomical plane by more
    than `dev_threshold` degrees while elevated beyond `min_elevation` degrees.
    Such frames must NOT advance the repetition state machine.
    (Hinge exercises are gated by HingeStillnessMonitor instead.)
    """
    gate = PLANE_GATES.get(exercise_name)
    if gate is None:
        return True, ""
    frame = body_frame(joints)
    if frame is None:
        return True, ""
    x, y, z = frame
    seg, axis, message = gate
    s = _side_ids(side)
    if seg == "arm":
        ids = (s["shoulder"], s["elbow"])
    elif seg == "thigh":
        ids = (s["hip"], s["knee"])
    elif seg == "shank":
        ids = (s["knee"], s["ankle"])
    else:  # head
        ids = (NECK, HEAD)
    if any(j not in joints for j in ids):
        return True, ""
    u = _v(joints[ids[1]]) - _v(joints[ids[0]])
    nu = np.linalg.norm(u)
    if nu < 1e-9:
        return True, ""
    # Elevation from the neutral (hanging/upright) direction
    ref = y if seg == "head" else -y
    if unsigned_angle_between(u, ref) < min_elevation:
        return True, ""  # near neutral position - nothing to gate
    # Out-of-plane deviation
    n = x if axis == "x" else z
    dev = math.degrees(math.asin(min(1.0, abs(float(np.dot(u, n))) / nu)))
    if dev > dev_threshold:
        return False, message
    return True, ""


JOINT_DISPLAY_NAMES = {
    SPINE_BASE: "SpineBase", SPINE_MID: "SpineMid", NECK: "Neck", HEAD: "Head",
    SHOULDER_LEFT: "L.Shoulder", ELBOW_LEFT: "L.Elbow", WRIST_LEFT: "L.Wrist",
    SHOULDER_RIGHT: "R.Shoulder", ELBOW_RIGHT: "R.Elbow", WRIST_RIGHT: "R.Wrist",
    HIP_LEFT: "L.Hip", KNEE_LEFT: "L.Knee", ANKLE_LEFT: "L.Ankle",
    HIP_RIGHT: "R.Hip", KNEE_RIGHT: "R.Knee", ANKLE_RIGHT: "R.Ankle",
    SPINE_SHOULDER: "SpineShoulder",
}

_BODY_FRAME_JOINTS = [SPINE_BASE, SPINE_SHOULDER, SHOULDER_LEFT, SHOULDER_RIGHT]


def required_joints(exercise_name, side="Right"):
    """List of joint ids the exercise needs."""
    s = _side_ids(side)
    table = {
        "Elbow Flexion-Extension": [s["shoulder"], s["elbow"], s["wrist"]],
        "Knee Flexion-Extension": [s["hip"], s["knee"], s["ankle"]],
        "Shoulder Flexion-Extension": _BODY_FRAME_JOINTS + [s["shoulder"], s["elbow"]],
        "Shoulder Abduction-Adduction": _BODY_FRAME_JOINTS + [s["shoulder"], s["elbow"]],
        "Hip Flexion-Extension": _BODY_FRAME_JOINTS + [s["hip"], s["knee"]],
        "Hip Abduction-Adduction": _BODY_FRAME_JOINTS + [s["hip"], s["knee"]],
        "Hip Internal-External Rotation": _BODY_FRAME_JOINTS + [s["knee"], s["ankle"]],
        "Neck Flexion-Extension": _BODY_FRAME_JOINTS + [NECK, HEAD],
        "Neck Lateral Flexion": _BODY_FRAME_JOINTS + [NECK, HEAD],
        "Neck Rotation": _BODY_FRAME_JOINTS + [NECK, HEAD],
    }
    return table.get(exercise_name, [])


def missing_joints(exercise_name, joints, side="Right"):
    """Human-readable names of required joints not currently tracked."""
    return [JOINT_DISPLAY_NAMES.get(j, str(j)) for j in required_joints(exercise_name, side)
            if j not in joints]


def compute_angle(exercise_name, joints, side="Right", calib=None):
    """Dispatch: returns the live angle for the given exercise, or None."""
    cfg = EXERCISES.get(exercise_name)
    if cfg is None:
        return None
    fn = cfg["angle_fn"]
    if exercise_name.startswith("Neck"):
        return fn(joints, side, calib)
    return fn(joints, side)


def check_compensation(exercise_name, joints, side, calib):
    """Dispatch: returns (compensated, message)."""
    cfg = EXERCISES.get(exercise_name)
    if cfg is None or not calib:
        return False, ""
    return cfg["comp_fn"](joints, side, calib)
