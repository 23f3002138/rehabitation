"""
motion_features.py
==================
Sensor-agnostic motion features for rehab games.

Works on the canonical joint dict produced by ANY capture source
(Kinect V2, webcam/MediaPipe, laptop cam, Insta360, simulator). Joints are
Kinect-style integer ids (see exercises.py) with (x, y, z) in metres.

Design goals
------------
* Low latency — O(joints) per frame, no allocations in the hot path beyond
  a few small tuples; suitable for the 30 Hz SSE packet.
* Source-agnostic — never imports a device SDK; only joint positions.
* Edge-safe — rising-edge flags (jumpEdge, crouchEdge, holdReady) fire once
  so games never double-count a held pose.
* Clinical — thresholds are torso-normalized and relative to calibration,
  matching compute_posture_gestures().
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

try:
    from exercises import (
        SPINE_BASE, SPINE_SHOULDER, SPINE_MID,
        SHOULDER_LEFT, SHOULDER_RIGHT,
        HAND_LEFT, HAND_RIGHT,
        HIP_LEFT, HIP_RIGHT,
        angle_shoulder_abduction, angle_shoulder_flexion,
        angle_hip_flexion, angle_elbow_flexion,
        compute_hand_grasp, compute_posture_gestures,
    )
except ImportError:  # pragma: no cover
    from src.exercises import (
        SPINE_BASE, SPINE_SHOULDER, SPINE_MID,
        SHOULDER_LEFT, SHOULDER_RIGHT,
        HAND_LEFT, HAND_RIGHT,
        HIP_LEFT, HIP_RIGHT,
        angle_shoulder_abduction, angle_shoulder_flexion,
        angle_hip_flexion, angle_elbow_flexion,
        compute_hand_grasp, compute_posture_gestures,
    )


# Hold must stay at ≥ this fraction of the prescribed target.
HOLD_TARGET_FRAC = 0.90
# Seconds at target before holdReady fires (Slow games can use a longer client
# timer; this is the engine's clinical minimum).
HOLD_READY_SEC = 1.0
# Bilateral scarecrow: both arms above this abduction (deg).
SCARECROW_ABD_DEG = 70.0
# Hand is "overhead" when above the shoulder by this fraction of torso length.
OVERHEAD_FRAC = 0.12
# Midline cross: hand past spine by this fraction of shoulder width.
MIDLINE_FRAC = 0.15


def _v(p):
    return np.asarray(p, dtype=float)


def _torso_len(joints, calib=None) -> float:
    if calib and calib.get("torso_len"):
        return float(calib["torso_len"])
    if SPINE_BASE in joints and SPINE_SHOULDER in joints:
        return float(np.linalg.norm(_v(joints[SPINE_SHOULDER]) - _v(joints[SPINE_BASE])))
    return 0.5


def _hand_id(side: str) -> int:
    return HAND_LEFT if side == "Left" else HAND_RIGHT


def _shoulder_id(side: str) -> int:
    return SHOULDER_LEFT if side == "Left" else SHOULDER_RIGHT


def _reach_height(joints, side: str, torso: float) -> Optional[float]:
    """Hand height above shoulder, as a fraction of torso length (can be neg)."""
    h, sh = _hand_id(side), _shoulder_id(side)
    if h not in joints or sh not in joints or torso < 1e-6:
        return None
    return float((joints[h][1] - joints[sh][1]) / torso)


def _midline_cross(joints, side: str, torso: float) -> float:
    """How far the hand has crossed the body midline (0 = at midline, + = past)."""
    h = _hand_id(side)
    if h not in joints or SPINE_MID not in joints:
        return 0.0
    # Shoulder width proxy
    width = torso * 0.4
    if SHOULDER_LEFT in joints and SHOULDER_RIGHT in joints:
        width = float(abs(joints[SHOULDER_RIGHT][0] - joints[SHOULDER_LEFT][0])) or width
    hx = float(joints[h][0])
    sx = float(joints[SPINE_MID][0])
    # Patient right is +x. Crossing midline from the right means hand x < spine x.
    if side == "Right":
        return float((sx - hx) / width)
    return float((hx - sx) / width)


def _com_x(joints) -> Optional[float]:
    if HIP_LEFT in joints and HIP_RIGHT in joints:
        return 0.5 * (float(joints[HIP_LEFT][0]) + float(joints[HIP_RIGHT][0]))
    if SPINE_BASE in joints:
        return float(joints[SPINE_BASE][0])
    return None


class MotionTracker:
    """Stateful per-session tracker. One instance per Engine."""

    __slots__ = (
        "gestures", "_prev_jump", "_prev_crouch", "_prev_hold",
        "_hold_t", "_hold_side", "_scare_t", "_last_com",
        "_step_cool", "_abd_hold_t",
    )

    def __init__(self):
        self.gestures: Dict[str, Any] = {}
        self._prev_jump = False
        self._prev_crouch = False
        self._prev_hold = False
        self._hold_t = 0.0
        self._hold_side = 0          # -1 left, 0 none, +1 right (for neck sweep holds)
        self._scare_t = 0.0
        self._last_com: Optional[float] = None
        self._step_cool = 0.0
        self._abd_hold_t = 0.0

    def reset(self):
        self.gestures = {}
        self._prev_jump = False
        self._prev_crouch = False
        self._prev_hold = False
        self._hold_t = 0.0
        self._hold_side = 0
        self._scare_t = 0.0
        self._last_com = None
        self._step_cool = 0.0
        self._abd_hold_t = 0.0

    def update(
        self,
        joints: Dict[int, Any],
        calib: Optional[dict] = None,
        *,
        angle: Optional[float] = None,
        target: Optional[float] = None,
        direction: Optional[str] = None,
        dt: float = 1.0 / 30.0,
    ) -> Dict[str, Any]:
        """Compute one frame of motion features.

        Always safe to call with empty joints — returns tracked=False.
        """
        dt = max(1e-3, min(0.1, float(dt)))  # clamp wild stalls
        out: Dict[str, Any] = {
            "tracked": False,
            "reachL": None, "reachR": None,
            "overheadL": False, "overheadR": False,
            "midlineL": 0.0, "midlineR": 0.0,
            "abdL": None, "abdR": None,
            "flexL": None, "flexR": None,
            "elbowL": None, "elbowR": None,
            "hipFlexL": None, "hipFlexR": None,
            "bilateralAbdMin": None,
            "scarecrow": False, "scarecrowSec": 0.0, "scarecrowReady": False,
            "holdSec": 0.0, "holdReady": False, "holdSide": 0,
            "jumpEdge": False, "crouchEdge": False, "stepEdge": False,
            "comSwayCm": 0.0,
            "graspL": "open", "graspR": "open",
            "distL": None, "distR": None,
        }

        if not joints or SPINE_BASE not in joints:
            self.gestures = compute_posture_gestures({}, calib, self.gestures)
            return out

        # ---- posture gestures (lean / jump / crouch) — shared with runner ----
        self.gestures = compute_posture_gestures(joints, calib, self.gestures)
        g = self.gestures
        out["tracked"] = bool(g.get("tracked"))
        out["lean"] = g.get("lean", 0.0)
        out["lane"] = g.get("lane", 0)
        out["jump"] = bool(g.get("jump"))
        out["crouch"] = bool(g.get("crouch"))
        out["jumpRise"] = g.get("jumpRise", 0.0)
        out["crouchDrop"] = g.get("crouchDrop", 0.0)
        out["knee"] = g.get("knee")

        jump = out["jump"]
        crouch = out["crouch"]
        out["jumpEdge"] = jump and not self._prev_jump
        out["crouchEdge"] = crouch and not self._prev_crouch
        self._prev_jump = jump
        self._prev_crouch = crouch

        torso = _torso_len(joints, calib)

        # ---- reach / overhead / midline (both hands) ----
        for side, key in (("Left", "L"), ("Right", "R")):
            rh = _reach_height(joints, side, torso)
            out[f"reach{key}"] = None if rh is None else round(rh, 4)
            out[f"overhead{key}"] = bool(rh is not None and rh >= OVERHEAD_FRAC)
            out[f"midline{key}"] = round(_midline_cross(joints, side, torso), 3)

        # ---- joint angles used by multiple games ----
        for side, key in (("Left", "L"), ("Right", "R")):
            out[f"abd{key}"] = _round(angle_shoulder_abduction(joints, side))
            out[f"flex{key}"] = _round(angle_shoulder_flexion(joints, side))
            out[f"elbow{key}"] = _round(angle_elbow_flexion(joints, side))
            out[f"hipFlex{key}"] = _round(angle_hip_flexion(joints, side))

        abds = [a for a in (out["abdL"], out["abdR"]) if a is not None]
        if abds:
            out["bilateralAbdMin"] = round(min(abds), 2)

        # ---- scarecrow bilateral hold ----
        scare = (
            out["abdL"] is not None and out["abdR"] is not None
            and out["abdL"] >= SCARECROW_ABD_DEG
            and out["abdR"] >= SCARECROW_ABD_DEG
        )
        if scare:
            self._scare_t += dt
        else:
            self._scare_t = 0.0
        out["scarecrow"] = scare
        out["scarecrowSec"] = round(self._scare_t, 2)
        # Fire once when crossing the ready threshold, then require release.
        scare_ready = self._scare_t >= HOLD_READY_SEC
        out["scarecrowReady"] = scare_ready and self._abd_hold_t < HOLD_READY_SEC
        if scare_ready:
            self._abd_hold_t = self._scare_t
        if not scare:
            self._abd_hold_t = 0.0

        # ---- angle hold (neck lookout, end-range holds) ----
        hold_ok = False
        hold_side = 0
        if angle is not None and target is not None and target > 0:
            thr = float(target) * HOLD_TARGET_FRAC
            if direction in ("bidirectional", "sweep"):
                hold_ok = abs(float(angle)) >= thr
                hold_side = 1 if float(angle) > 0 else (-1 if float(angle) < 0 else 0)
            elif direction == "decrease":
                hold_ok = float(angle) <= thr
            else:  # increase / None
                hold_ok = float(angle) >= thr

        if hold_ok:
            # For sweep/bidirectional, switching sides resets the hold clock.
            if hold_side and self._hold_side and hold_side != self._hold_side:
                self._hold_t = 0.0
            self._hold_side = hold_side
            self._hold_t += dt
        else:
            self._hold_t = 0.0
            self._hold_side = 0

        hold_ready = self._hold_t >= HOLD_READY_SEC
        out["holdSec"] = round(self._hold_t, 2)
        out["holdSide"] = self._hold_side
        out["holdReady"] = hold_ready and not self._prev_hold
        self._prev_hold = hold_ready

        # ---- marching step edge (alternating hip flexion peaks) ----
        self._step_cool = max(0.0, self._step_cool - dt)
        hip_l, hip_r = out["hipFlexL"], out["hipFlexR"]
        step = False
        if self._step_cool <= 0 and hip_l is not None and hip_r is not None:
            if hip_l >= 45.0 or hip_r >= 45.0:
                step = True
                self._step_cool = 0.45  # debounce ~half a march cycle
        out["stepEdge"] = step

        # ---- CoM sway (cm) frame-to-frame, for balance games ----
        com = _com_x(joints)
        if com is not None and self._last_com is not None:
            out["comSwayCm"] = round(abs(com - self._last_com) * 100.0, 2)
        if com is not None:
            self._last_com = com

        # ---- grasp (reuse engine helper) ----
        gl = compute_hand_grasp(joints, "Left")
        gr = compute_hand_grasp(joints, "Right")
        out["graspL"] = gl["state"]
        out["graspR"] = gr["state"]
        out["distL"] = gl["distance"]
        out["distR"] = gr["distance"]

        return out


def _round(v):
    return None if v is None else round(float(v), 2)


# Module-level convenience for one-shot (stateless) reads — prefer MotionTracker
# inside the live engine so edges and holds work correctly.
def compute_motion_features(joints, calib=None, **kw) -> Dict[str, Any]:
    return MotionTracker().update(joints, calib, **kw)
