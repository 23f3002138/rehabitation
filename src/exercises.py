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

    y_hat : up    (SpineBase -> SpineShoulder)
    x_hat : the patient's right (shoulder line, orthogonalized against y_hat)
    z_hat : y_hat x x_hat -> the patient's FORWARD, toward the sensor

    Returns (x_hat, y_hat, z_hat), or None only when nothing usable is left.

    This degrades gracefully instead of failing outright. Every exercise that
    measures a segment against the body needs this frame, and it used to
    require all four of SpineBase, SpineShoulder, ShoulderLeft and
    ShoulderRight. The Kinect flickers individual joints constantly, so a
    dropout on the patient's LEFT shoulder stopped measurement of the RIGHT
    arm they were exercising — the single largest source of spurious
    "not tracked" during real sessions.

    Vertical : SpineBase -> SpineShoulder, else Neck, else Head,
               else hip-midpoint -> shoulder-midpoint.
    Lateral  : the shoulder line, else the pelvis line.
    """
    # ---- vertical axis ----
    y = None
    if SPINE_BASE in joints:
        for top in (SPINE_SHOULDER, NECK, HEAD):
            if top in joints:
                v = _v(joints[top]) - _v(joints[SPINE_BASE])
                if np.linalg.norm(v) > 1e-6:
                    y = v
                    break
    if y is None and all(j in joints for j in
                         (HIP_LEFT, HIP_RIGHT, SHOULDER_LEFT, SHOULDER_RIGHT)):
        hip_mid = (_v(joints[HIP_LEFT]) + _v(joints[HIP_RIGHT])) / 2.0
        sh_mid = (_v(joints[SHOULDER_LEFT]) + _v(joints[SHOULDER_RIGHT])) / 2.0
        v = sh_mid - hip_mid
        if np.linalg.norm(v) > 1e-6:
            y = v
    if y is None:
        return None
    y = y / np.linalg.norm(y)

    # ---- lateral axis (patient's right) ----
    m = None
    if SHOULDER_LEFT in joints and SHOULDER_RIGHT in joints:
        m = _v(joints[SHOULDER_RIGHT]) - _v(joints[SHOULDER_LEFT])
    elif HIP_LEFT in joints and HIP_RIGHT in joints:
        # The pelvis is a valid lateral reference when a shoulder drops out.
        m = _v(joints[HIP_RIGHT]) - _v(joints[HIP_LEFT])
    if m is None or np.linalg.norm(m) < 1e-9:
        return None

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


SPINE_QUAT = -5   # SpineShoulder orientation, last-resort source for head yaw


def get_head_orientation(joints):
    """Best available head/neck orientation quaternion, or None.

    Kinect V2 reports a ZERO quaternion for leaf joints, and Head IS a leaf —
    so the Head orientation is essentially never usable on real hardware. Neck
    is the practical source, with SpineShoulder as a last resort.

    Neck Rotation (Owl Watch) has nothing to measure without one of these, so
    the fallback chain is the difference between that game working and being
    permanently dead.
    """
    for key in (HEAD_QUAT, NECK_QUAT, SPINE_QUAT):
        q = joints.get(key)
        if q is None:
            continue
        w, x, y, z = q
        if (w * w + x * x + y * y + z * z) > 0.25:   # non-degenerate
            return q
    return None


def head_orientation_source(joints):
    """Which joint the head orientation came from — for diagnostics, so a dead
    Neck Rotation session can be explained instead of silently reading zero."""
    for key, name in ((HEAD_QUAT, "Head"), (NECK_QUAT, "Neck"),
                      (SPINE_QUAT, "SpineShoulder")):
        q = joints.get(key)
        if q is not None:
            w, x, y, z = q
            if (w * w + x * x + y * y + z * z) > 0.25:
                return name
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


# Kinect V2 HandState enum, and the special joint keys carrying it.
HAND_STATE_LEFT = -3
HAND_STATE_RIGHT = -4
HANDSTATE_UNKNOWN, HANDSTATE_NOTTRACKED = 0, 1
HANDSTATE_OPEN, HANDSTATE_CLOSED, HANDSTATE_LASSO = 2, 3, 4
# Joint TrackingState
TRACK_NOT, TRACK_INFERRED, TRACK_TRACKED = 0, 1, 2

# Fingertip-to-hand distance below which a hand is considered closed, used only
# when the fingertip is genuinely TRACKED (see below).
GRASP_CLOSED_M = 0.10
# An inferred fingertip is frequently placed exactly on the hand joint. Any
# reading below this is not a fist, it is a missing measurement.
GRASP_DEGENERATE_M = 0.02


def compute_hand_grasp(joints, side="Right", tracking_states=None):
    """Open / closed state of one hand.

    Prefers the Kinect's OWN hand classifier (HandState), which is what the
    sensor is actually good at. The fingertip-distance heuristic is only a
    fallback, and only when the fingertip is genuinely Tracked.

    This ordering matters: HandTip and Thumb are almost always *Inferred* on
    real hardware, and the SDK places an inferred fingertip on top of the hand
    joint. The distance is then ~0, the hand reads CLOSED on every frame, and
    a grasp-triggered game fires continuously and can never be released.
    Reading the raw distance without checking confidence is the bug.

    Returns { closed, distance, state, source }, where state is
    'closed' | 'open' | 'unknown'. Callers must treat 'unknown' as "do not
    fire" rather than as open or closed.
    """
    if side == "Left":
        hand, tip, thumb, hs_key = 7, 21, 22, HAND_STATE_LEFT
    else:
        hand, tip, thumb, hs_key = 11, 23, 24, HAND_STATE_RIGHT

    # ---- 1. the sensor's own classifier ----
    hs = joints.get(hs_key)
    if hs is not None:
        state_val = hs[0] if isinstance(hs, (tuple, list)) else int(hs)
        conf = (hs[1] if isinstance(hs, (tuple, list)) and len(hs) > 1 else 1)
        if state_val == HANDSTATE_CLOSED:
            return {"closed": True, "distance": None, "state": "closed",
                    "source": "sensor", "confidence": conf}
        if state_val in (HANDSTATE_OPEN, HANDSTATE_LASSO):
            return {"closed": False, "distance": None, "state": "open",
                    "source": "sensor", "confidence": conf}
        # UNKNOWN / NOTTRACKED -> fall through to the geometric estimate

    if hand not in joints:
        return {"closed": False, "distance": None, "state": "unknown",
                "source": "none", "confidence": 0}

    # ---- 2. fingertip distance, but only if the fingertip is TRACKED ----
    ts = tracking_states or {}
    ref = None
    for cand in (tip, thumb):
        if cand not in joints:
            continue
        # With no tracking-state information (e.g. the simulator) we accept the
        # joint; on real hardware an Inferred tip is rejected.
        if ts and ts.get(cand, TRACK_NOT) != TRACK_TRACKED:
            continue
        ref = cand
        break
    if ref is None:
        return {"closed": False, "distance": None, "state": "unknown",
                "source": "none", "confidence": 0}

    hp = np.asarray(joints[hand], dtype=float)
    tp = np.asarray(joints[ref], dtype=float)
    dist = float(np.linalg.norm(tp - hp))

    if dist < GRASP_DEGENERATE_M:
        # Collapsed onto the hand: a missing measurement, not a fist.
        return {"closed": False, "distance": round(dist, 4), "state": "unknown",
                "source": "degenerate", "confidence": 0}

    closed = dist < GRASP_CLOSED_M
    return {"closed": closed, "distance": round(dist, 4),
            "state": "closed" if closed else "open",
            "source": "distance", "confidence": 1}


# ---------------------------------------------------------------------------
# Per-exercise angle functions
# joints: dict {joint_id: (x, y, z), HEAD_QUAT: (w,x,y,z)}
# side: "Right" or "Left"
# Each returns angle in degrees, or None if required joints are missing.
# ---------------------------------------------------------------------------
def _side_ids(side):
    """Joint ids for one body side.

    NOTE: "Both" resolves to Right here on purpose — it is the single-side
    fallback for callers that need *a* limb. Anything that must genuinely
    assess both sides has to go through compute_angle_bilateral() instead,
    which measures each side separately. Silently returning Right for "Both"
    was previously the whole bug: the UI said bilateral, the engine measured
    one arm.
    """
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


def angle_trunk_flexion(joints, side=None, calib=None):
    """Trunk Flexion (Sit-Up). Sagittal-plane tilt of the torso segment
    (SpineBase -> SpineShoulder) away from its neutral upright direction.
    Positive = flexion (curling forward, toward the sensor).

    NOTE: this must NOT be measured against body_frame()'s y_hat. That axis is
    itself defined as the normalized SpineBase->SpineShoulder vector, so
    projecting the spine against it is a tautology that returns 0.0 for every
    pose no matter how far the patient folds. The reference is instead the
    calibrated neutral spine (captured during the 'get in position' window),
    falling back to world vertical, and the projection normal is the patient's
    lateral axis so only sagittal motion is scored.
    """
    if any(j not in joints for j in (SPINE_BASE, SPINE_SHOULDER)):
        return None
    spine = _v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])
    if np.linalg.norm(spine) < 1e-9:
        return None

    # Lateral axis (patient's right): shoulder line, pelvis line, or world x.
    if SHOULDER_LEFT in joints and SHOULDER_RIGHT in joints:
        lateral = _v(joints[SHOULDER_RIGHT]) - _v(joints[SHOULDER_LEFT])
    elif HIP_LEFT in joints and HIP_RIGHT in joints:
        lateral = _v(joints[HIP_RIGHT]) - _v(joints[HIP_LEFT])
    else:
        lateral = np.array([1.0, 0.0, 0.0])
    nl = np.linalg.norm(lateral)
    if nl < 1e-9:
        lateral = np.array([1.0, 0.0, 0.0])
        nl = 1.0
    normal = lateral / nl

    # Neutral reference: the patient's own upright spine if we calibrated it.
    ref = None
    if calib is not None and "spine" in calib:
        ref = _v(calib["spine"])
        if np.linalg.norm(ref) < 1e-9:
            ref = None
    if ref is None:
        ref = np.array([0.0, 1.0, 0.0])

    # Negated so folding FORWARD (toward the sensor, -z) reads positive.
    return -signed_projected_angle(spine, ref, normal)


def angle_sit_to_stand(joints, side="Right", calib=None):
    """Sit-to-Stand (chair rise). Knee extension angle at the vertex knee.

    Seated with the feet flat the knee sits near 90 deg; standing tall it
    approaches 180 deg, so the movement is a straightforward increase. Knee
    extension is used as the primary measure because it is the most reliably
    tracked joint of the three involved and is what the standard chair-stand
    tests are scored on.

    Sit-to-Stand is a functional transfer, not an isolated joint exercise:
    hip extension and the forward trunk lean that transfers momentum are
    reported alongside it (see sts_phase / comp_sit_to_stand).
    """
    s = _side_ids(side)
    needed = (s["hip"], s["knee"], s["ankle"])
    if any(j not in joints for j in needed):
        return None
    return vertex_angle(joints[s["hip"]], joints[s["knee"]], joints[s["ankle"]])


def sts_phase(joints, side="Right", calib=None):
    """Which part of the chair rise the patient is in.

    The clinically interesting failure is skipping the forward trunk lean and
    trying to rise straight up, which loads the knees instead of using
    momentum. Naming the phases lets the game coach it and the report show it.
    """
    knee = angle_sit_to_stand(joints, side)
    if knee is None:
        return "unknown"
    frame = body_frame(joints)
    lean = 0.0
    if frame is not None and SPINE_BASE in joints and SPINE_SHOULDER in joints:
        x, y, z = frame
        spine = _v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])
        ref = _v(calib["spine"]) if (calib and "spine" in calib) else np.array([0.0, 1.0, 0.0])
        lean = abs(signed_projected_angle(spine, ref, x))
    if knee < 105:
        return "lean forward" if lean > 18 else "seated"
    if knee < 150:
        return "rising"
    return "standing"


def comp_sit_to_stand(joints, side="Right", calib=None):
    """Compensation for a chair rise.

    Flags asymmetric loading — pushing up through one leg — which is the most
    common and most clinically meaningful compensation in this transfer.
    """
    s_r, s_l = _side_ids("Right"), _side_ids("Left")
    kr = angle_sit_to_stand(joints, "Right")
    kl = angle_sit_to_stand(joints, "Left")
    if kr is not None and kl is not None and abs(kr - kl) > 25.0:
        heavier = "left" if kr > kl else "right"
        return True, f"Uneven push-off - loading the {heavier} leg. Rise evenly."
    # Excessive lateral trunk shift also indicates one-sided loading.
    if calib and "spine" in calib and SPINE_BASE in joints and SPINE_SHOULDER in joints:
        frame = body_frame(joints)
        if frame is not None:
            x, y, z = frame
            spine = _v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])
            if abs(signed_projected_angle(spine, _v(calib["spine"]), z)) > 20.0:
                return True, "Trunk shifting sideways - keep your weight centred."
    return False, ""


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
    # Neutral standing posture (hip height, torso length, resting knee angle)
    # for the full-body gesture reader used by the endless-runner game.
    calib.update(posture_baseline(joints))
    return calib


# ---------------------------------------------------------------------------
# Full-body posture gestures (endless-runner control scheme)
#
# Three whole-body movements, read straight off the skeleton:
#   lateral trunk lean  -> steer left / centre / right
#   hip rise            -> jump
#   hip drop + knee bend-> crouch / squat
#
# Everything is normalized by the patient's own torso length, so the same
# thresholds work for a child and a tall adult without re-tuning. All measures
# are taken RELATIVE to the calibration snapshot captured during the "get in
# position" window, so a patient who naturally stands slightly asymmetric or
# soft-kneed still starts from a neutral reading.
# ---------------------------------------------------------------------------

# Fractions of torso length. Chosen so a deliberate movement triggers but
# normal postural sway does not.
LEAN_ENTER_DEG = 12.0    # lean past this to change lane
LEAN_EXIT_DEG = 7.0      # ...and come back inside this to re-centre (hysteresis)
JUMP_RISE_FRAC = 0.10    # hips must rise 10% of torso length
CROUCH_DROP_FRAC = 0.13  # hips must drop 13% of torso length
CROUCH_KNEE_DEG = 148.0  # ...or knees bend past this


def posture_baseline(joints):
    """Neutral posture reference: hip height, torso length, knee angles.

    Stored in the calibration dict so gestures are measured as a CHANGE from
    how this particular patient actually stands.
    """
    out = {}
    if SPINE_BASE in joints and SPINE_SHOULDER in joints:
        torso = float(np.linalg.norm(_v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])))
        if torso > 1e-6:
            out["torso_len"] = torso
            out["hip_y"] = float(joints[SPINE_BASE][1])
    ankles = [joints[j][1] for j in (ANKLE_LEFT, ANKLE_RIGHT) if j in joints]
    if len(ankles) == 2:
        # Resting foot height, so a jump can be detected from the ankles when
        # the spine estimate degrades mid-air.
        out["ankle_y"] = float(sum(ankles) / 2.0)
    knees = []
    for side in ("Left", "Right"):
        a = angle_knee_flexion(joints, side)
        if a is not None:
            knees.append(a)
    if knees:
        out["knee_neutral"] = float(sum(knees) / len(knees))
    return out


def compute_posture_gestures(joints, calib=None, prev=None, sensitivity=1.0):
    """Lane / jump / crouch state for the endless-runner game.

    prev : the previous frame's returned dict, used for lane hysteresis so the
           player doesn't flicker between lanes while hovering on a threshold.
    sensitivity : >1 makes SMALLER movements register (thresholds divided by
           it), <1 demands a bigger movement. Patients with limited trunk
           control or a low-mounted sensor need this; the fixed thresholds
           asked for more lean than many could produce.

    Returns a dict:
      lane        -1 (left) | 0 (centre) | 1 (right)
      lean        signed lateral trunk lean in degrees (+ = patient's right)
      jump        bool      jumpRise   hip rise as a fraction of torso length
      crouch      bool      crouchDrop hip drop as a fraction of torso length
      knee        mean knee angle (deg) or None
      tracked     bool      whether there was enough skeleton to judge
    """
    out = {"lane": 0, "lean": 0.0, "jump": False, "crouch": False,
           "jumpRise": 0.0, "crouchDrop": 0.0, "knee": None, "tracked": False}

    if SPINE_BASE not in joints or SPINE_SHOULDER not in joints:
        return out

    spine = _v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])
    torso_now = float(np.linalg.norm(spine))
    if torso_now < 1e-6:
        return out
    out["tracked"] = True

    calib = calib or {}
    torso = float(calib.get("torso_len") or torso_now)
    if torso < 1e-6:
        torso = torso_now

    # ---- 1. lateral trunk lean (frontal plane) -> lane ----------------------
    # Frontal plane normal = the patient's forward axis, built from the
    # shoulder line crossed with world up. Using the shoulder line (rather than
    # world x) keeps the reading honest if the patient stands at an angle.
    if SHOULDER_LEFT in joints and SHOULDER_RIGHT in joints:
        lateral = _v(joints[SHOULDER_RIGHT]) - _v(joints[SHOULDER_LEFT])
    elif HIP_LEFT in joints and HIP_RIGHT in joints:
        lateral = _v(joints[HIP_RIGHT]) - _v(joints[HIP_LEFT])
    else:
        lateral = np.array([1.0, 0.0, 0.0])
    nl = np.linalg.norm(lateral)
    lateral = lateral / nl if nl > 1e-9 else np.array([1.0, 0.0, 0.0])

    world_up = np.array([0.0, 1.0, 0.0])
    forward = np.cross(lateral, world_up)
    nf = np.linalg.norm(forward)
    forward = forward / nf if nf > 1e-9 else np.array([0.0, 0.0, 1.0])

    ref = _v(calib["spine"]) if "spine" in calib else world_up
    if np.linalg.norm(ref) < 1e-9:
        ref = world_up

    lean = signed_projected_angle(spine, ref, forward)
    # Positive must mean the patient's RIGHT. Resolve the sign by asking which
    # way the torso actually displaced along the shoulder line.
    if float(np.dot(spine / torso_now, lateral)) < 0:
        lean = -abs(lean)
    else:
        lean = abs(lean)
    out["lean"] = round(float(lean), 2)

    sens = max(0.35, min(3.0, float(sensitivity or 1.0)))
    enter = LEAN_ENTER_DEG / sens
    exit_ = LEAN_EXIT_DEG / sens
    out["leanEnter"] = round(enter, 1)

    prev_lane = int((prev or {}).get("lane", 0))
    if abs(lean) >= enter:
        out["lane"] = 1 if lean > 0 else -1
    elif abs(lean) <= exit_:
        out["lane"] = 0
    else:
        out["lane"] = prev_lane          # inside the dead-band: hold

    # ---- 2. vertical travel -> jump / crouch -------------------------------
    hip_y = float(joints[SPINE_BASE][1])
    base_y = float(calib.get("hip_y", hip_y))
    dy = (hip_y - base_y) / torso

    out["jumpRise"] = round(max(0.0, dy), 4)
    out["crouchDrop"] = round(max(0.0, -dy), 4)

    # Jump detection needs THREE independent chances to fire.
    #
    # A hip-rise threshold alone misses a lot of real jumps: the Kinect
    # degrades badly at the top of a hop (the skeleton is briefly airborne and
    # partially out of the depth sweet spot), the spine estimate lags, and a
    # patient's jump may only lift the hips a few centimetres. Requiring one
    # noisy signal to cross one fixed line is why jumps "frequently don't
    # sense".
    #
    #   a) hip rise            — the clean case
    #   b) both ankles lifting — survives a bad spine estimate mid-air
    #   c) upward hip velocity — catches the take-off before the peak, which
    #                            matters because the peak is the worst-tracked
    #                            instant of the whole movement
    jump_thresh = JUMP_RISE_FRAC / sens
    jumped = dy >= jump_thresh

    ankles = [joints[j][1] for j in (ANKLE_LEFT, ANKLE_RIGHT) if j in joints]
    ankle_base = calib.get("ankle_y")
    if not jumped and ankle_base is not None and len(ankles) == 2:
        lift = (sum(ankles) / 2.0 - float(ankle_base)) / torso
        out["ankleLift"] = round(lift, 4)
        # The hips must be RISING, not merely "not dropping". Bending the
        # knees also lifts the ankles (the shank swings up behind), so a
        # knees-bent pose with static hips would otherwise read as a jump —
        # and since a jump cancels a crouch, squatting would register as the
        # opposite gesture. In a real jump the hips always travel upward, so
        # requiring that is both the fix and the physically correct rule.
        if lift >= (JUMP_RISE_FRAC * 0.6) / sens and dy >= JUMP_RISE_FRAC * 0.25:
            jumped = True

    prev_hip = (prev or {}).get("_hipY")
    if prev_hip is not None:
        vel = (hip_y - float(prev_hip)) / torso        # per frame, torso-normalised
        out["hipVel"] = round(vel, 4)
        if not jumped and vel >= (0.020 / sens) and dy >= (jump_thresh * 0.45):
            jumped = True
    out["_hipY"] = hip_y      # threaded to the next frame for the velocity test

    out["jump"] = jumped

    knees = [a for a in (angle_knee_flexion(joints, s) for s in ("Left", "Right"))
             if a is not None]
    if knees:
        out["knee"] = round(float(sum(knees) / len(knees)), 2)

    # Crouch fires on EITHER a hip drop or clear knee flexion — a patient in a
    # chair or with limited squat depth still registers via the knees.
    knee_bent = out["knee"] is not None and out["knee"] <= CROUCH_KNEE_DEG
    out["crouch"] = (-dy >= CROUCH_DROP_FRAC / sens) or knee_bent
    if out["jump"]:
        out["crouch"] = False            # can't be both; rising wins

    return out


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
    "Trunk Flexion (Sit-Up)": {
        "family": "Segment-vs-Body Frame",
        "angle_fn": angle_trunk_flexion,
        "comp_fn": comp_pelvic_tilt,
        "direction": "increase",
        "default_target": 60.0,
        "start_angle": 15.0,
        "uses_side": False,
        "sim": "trunk_flexion",
    },
    # Functional transfer, not an isolated joint movement. One of the most
    # widely used clinical measures of lower-limb function (30-second chair
    # stand test, five-times sit-to-stand).
    "Sit-to-Stand": {
        "family": "Single-Vertex Angle",
        "angle_fn": angle_sit_to_stand,
        "comp_fn": comp_sit_to_stand,
        "direction": "increase",
        "default_target": 160.0,   # knee extension when standing tall
        "start_angle": 100.0,      # seated with the feet flat
        "uses_side": True,
        "sim": "sit_to_stand",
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
    HAND_LEFT: "L.Hand", HAND_RIGHT: "R.Hand",
    FOOT_LEFT: "L.Foot", FOOT_RIGHT: "R.Foot",
}

# Names as they appear in the SSE packet and the coordinate log (JOINT_ORDER in
# game_server.py). These are NOT the display names above: the log says
# "ShoulderRight" where a clinician-facing table says "R.Shoulder". Reporting
# code must join on THESE, or every side-specific joint silently comes back
# empty while the spine columns appear to work.
JOINT_STREAM_NAMES = {
    SPINE_BASE: "SpineBase", SPINE_MID: "SpineMid", SPINE_SHOULDER: "SpineShoulder",
    NECK: "Neck", HEAD: "Head",
    SHOULDER_LEFT: "ShoulderLeft", ELBOW_LEFT: "ElbowLeft",
    WRIST_LEFT: "WristLeft", HAND_LEFT: "HandLeft",
    SHOULDER_RIGHT: "ShoulderRight", ELBOW_RIGHT: "ElbowRight",
    WRIST_RIGHT: "WristRight", HAND_RIGHT: "HandRight",
    HIP_LEFT: "HipLeft", KNEE_LEFT: "KneeLeft",
    ANKLE_LEFT: "AnkleLeft", FOOT_LEFT: "FootLeft",
    HIP_RIGHT: "HipRight", KNEE_RIGHT: "KneeRight",
    ANKLE_RIGHT: "AnkleRight", FOOT_RIGHT: "FootRight",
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
        "Trunk Flexion (Sit-Up)": _BODY_FRAME_JOINTS + [SPINE_MID, NECK],
        "Sit-to-Stand": _BODY_FRAME_JOINTS + [s["hip"], s["knee"], s["ankle"]],
    }
    return table.get(exercise_name, [])


# ---------------------------------------------------------------------------
# Reporting: which joints actually MEASURE each exercise
#
# required_joints() answers "can we compute this at all". For a clinical report
# we need a finer split, because a doctor reading a knee report does not want
# twenty-five columns of coordinates:
#
#   primary    : the joints that literally form the measured angle. These are
#                the ones plotted and exported.
#   supporting : joints used to build the body reference frame or to detect
#                compensation (trunk lean, shoulder hiking, pelvic tilt).
#
# Anything not in either list is irrelevant to that exercise and is excluded
# from the per-exercise export entirely.
# ---------------------------------------------------------------------------
def measurement_joints(exercise_name, side="Right"):
    """(primary, supporting) joint-id lists for reporting on this exercise."""
    s = _side_ids(side)
    trunk = [SPINE_BASE, SPINE_MID, SPINE_SHOULDER]
    shoulders = [SHOULDER_LEFT, SHOULDER_RIGHT]
    pelvis = [HIP_LEFT, HIP_RIGHT]

    table = {
        # hinge joints: the three points of the measured angle
        "Elbow Flexion-Extension": (
            [s["shoulder"], s["elbow"], s["wrist"]], trunk + shoulders),
        "Knee Flexion-Extension": (
            [s["hip"], s["knee"], s["ankle"]], trunk + pelvis),
        # segment-vs-body-frame: the moving segment + the frame it is measured against
        "Shoulder Flexion-Extension": (
            [s["shoulder"], s["elbow"]], trunk + shoulders),
        "Shoulder Abduction-Adduction": (
            [s["shoulder"], s["elbow"]], trunk + shoulders),
        "Hip Flexion-Extension": (
            [s["hip"], s["knee"]], trunk + pelvis),
        "Hip Abduction-Adduction": (
            [s["hip"], s["knee"], s["ankle"]], trunk + pelvis),
        "Hip Internal-External Rotation": (
            [s["knee"], s["ankle"]], trunk + pelvis),
        "Neck Flexion-Extension": ([NECK, HEAD], trunk + shoulders),
        "Neck Lateral Flexion": ([NECK, HEAD], trunk + shoulders),
        "Neck Rotation": ([NECK, HEAD], trunk + shoulders),
        "Trunk Flexion (Sit-Up)": (
            [SPINE_BASE, SPINE_MID, SPINE_SHOULDER], shoulders + pelvis),
        # Chair rise: the knee is the measured vertex, but both legs and the
        # trunk matter — asymmetric push-off is the key compensation.
        "Sit-to-Stand": (
            [s["hip"], s["knee"], s["ankle"]],
            trunk + pelvis + [KNEE_LEFT, KNEE_RIGHT, ANKLE_LEFT, ANKLE_RIGHT]),
        # whole-body games: no single measured angle, so report the limbs used
        "Free Movement": (
            [WRIST_LEFT, WRIST_RIGHT, HAND_LEFT, HAND_RIGHT],
            trunk + shoulders + pelvis),
        "Endless Runner": (
            trunk + [KNEE_LEFT, KNEE_RIGHT],
            shoulders + pelvis + [ANKLE_LEFT, ANKLE_RIGHT, HEAD]),
    }
    primary, supporting = table.get(exercise_name, ([], []))
    # never list a joint twice
    supporting = [j for j in supporting if j not in primary]
    return primary, supporting


def measurement_joint_names(exercise_name, side="Right"):
    """Same split as (stream_name, display_name) pairs.

    Both are returned together so callers cannot accidentally use the pretty
    name to look up log data (they differ: "ShoulderRight" vs "R.Shoulder").
    """
    primary, supporting = measurement_joints(exercise_name, side)
    pair = lambda j: (JOINT_STREAM_NAMES.get(j, str(j)),
                      JOINT_DISPLAY_NAMES.get(j, str(j)))
    return [pair(j) for j in primary], [pair(j) for j in supporting]


def angle_definition(exercise_name, side="Right"):
    """Plain-language description of exactly what the reported angle measures,
    so a clinician reading the report knows what the number is."""
    s = "the {} side".format(side.lower())
    return {
        "Elbow Flexion-Extension":
            "Angle at the elbow between the upper arm and the forearm "
            f"({s}). 180 deg = fully straight; smaller = more flexion.",
        "Knee Flexion-Extension":
            "Angle at the knee between the thigh and the shank "
            f"({s}). 180 deg = fully straight; smaller = more flexion.",
        "Shoulder Flexion-Extension":
            "Elevation of the upper arm in the sagittal (forward) plane, "
            f"measured against the trunk axis ({s}). 0 deg = arm at the side.",
        "Shoulder Abduction-Adduction":
            "Elevation of the upper arm in the frontal (sideways) plane, "
            f"measured against the trunk axis ({s}). 0 deg = arm at the side.",
        "Hip Flexion-Extension":
            "Thigh elevation forward relative to the trunk axis "
            f"({s}). 0 deg = standing upright.",
        "Hip Abduction-Adduction":
            f"Thigh movement away from the midline in the frontal plane ({s}).",
        "Hip Internal-External Rotation":
            "Rotation about the long axis of the femur, measured from the "
            f"shank direction with the knee flexed ({s}). Signed: + / - each way.",
        "Neck Flexion-Extension":
            "Head pitch in the sagittal plane. Positive = flexion (chin toward "
            "chest), negative = extension.",
        "Neck Lateral Flexion":
            "Head roll in the frontal plane (ear toward shoulder). "
            "Positive = right, negative = left.",
        "Neck Rotation":
            "Head yaw about the vertical axis, relative to the calibrated "
            "neutral. Positive = right, negative = left. One repetition "
            "requires reaching the target on BOTH sides.",
        "Trunk Flexion (Sit-Up)":
            "Sagittal tilt of the trunk segment (pelvis to upper spine) away "
            "from its calibrated upright neutral. Positive = curling forward.",
        "Sit-to-Stand":
            "Knee extension angle during a chair rise "
            f"({s}). Roughly 90 deg seated with the feet flat, approaching "
            "180 deg standing tall; higher is a more complete stand. The rise "
            "should begin with a forward trunk lean to transfer momentum, "
            "and both legs should push evenly.",
        "Free Movement":
            "No single joint angle — this is a whole-body reaching task scored "
            "on hand travel, workspace and symmetry.",
        "Endless Runner":
            "No single joint angle — whole-body posture task: lateral trunk "
            "lean to steer, hip rise to jump, hip drop / knee flexion to crouch.",
    }.get(exercise_name, "")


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


def compute_angle_bilateral(exercise_name, joints, calib=None):
    """Measure BOTH sides of a side-specific exercise.

    Returns {"left", "right", "limiting", "used", "symmetry"}:
      left/right : each side's angle (or None if that limb isn't tracked)
      limiting   : the side that has travelled LESS toward the target
      used       : that limiting side's angle
      symmetry   : 0..1, how equal the two sides are (1.0 = identical)

    Rep validation runs on the LIMITING side, so a bilateral repetition only
    counts when BOTH limbs reached the target. Averaging the two would let a
    strong limb mask a weak one — the opposite of what bilateral training is
    for, and clinically misleading.
    """
    cfg = EXERCISES.get(exercise_name)
    if cfg is None:
        return {"left": None, "right": None, "limiting": None,
                "used": None, "symmetry": None}

    def one(sd):
        fn = cfg["angle_fn"]
        try:
            if exercise_name.startswith("Neck"):
                return fn(joints, sd, calib)
            return fn(joints, sd)
        except Exception:
            return None

    left, right = one("Left"), one("Right")
    if left is None and right is None:
        return {"left": None, "right": None, "limiting": None,
                "used": None, "symmetry": None}
    if left is None or right is None:
        only = "Right" if left is None else "Left"
        return {"left": left, "right": right, "limiting": only,
                "used": right if left is None else left, "symmetry": None}

    direction = cfg.get("direction", "increase")
    if direction == "decrease":
        # smaller angle = further through the movement, so the LARGER angle lags
        limiting = "Left" if left > right else "Right"
    elif direction in ("bidirectional", "sweep"):
        limiting = "Left" if abs(left) < abs(right) else "Right"
    else:                                   # 'increase'
        limiting = "Left" if left < right else "Right"

    used = left if limiting == "Left" else right
    hi, lo = max(abs(left), abs(right)), min(abs(left), abs(right))
    symmetry = round(lo / hi, 3) if hi > 1e-6 else 1.0

    return {"left": round(left, 2), "right": round(right, 2),
            "limiting": limiting, "used": used, "symmetry": symmetry}


def check_compensation(exercise_name, joints, side, calib):
    """Dispatch: returns (compensated, message)."""
    cfg = EXERCISES.get(exercise_name)
    if cfg is None or not calib:
        return False, ""
    return cfg["comp_fn"](joints, side, calib)
