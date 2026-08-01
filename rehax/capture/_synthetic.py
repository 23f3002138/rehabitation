"""Demo-only synthetic skeleton generator.

Lets the whole pipeline run with no hardware attached. Every real driver marks
where its SDK call goes and, until that is wired up, borrows this pose so you can
see capture -> fusion -> game -> recorder working end to end.

Replace usages of this module with real sensor reads; nothing else changes.
"""
from __future__ import annotations

import math
import time

from rehax.common import Joint, JointSample

# A neutral standing pose (metres, +y up, person ~2.5 m from origin).
_BASE: dict[Joint, tuple[float, float, float]] = {
    Joint.SPINE_BASE:     (0.00,  0.00, 2.50),
    Joint.SPINE_MID:      (0.00,  0.30, 2.50),
    Joint.SPINE_SHOULDER: (0.00,  0.55, 2.50),
    Joint.NECK:           (0.00,  0.62, 2.50),
    Joint.HEAD:           (0.00,  0.72, 2.49),
    Joint.SHOULDER_LEFT:  (-0.19, 0.52, 2.51),
    Joint.ELBOW_LEFT:     (-0.24, 0.28, 2.53),
    Joint.WRIST_LEFT:     (-0.28, 0.05, 2.55),
    Joint.HAND_LEFT:      (-0.30, -0.02, 2.56),
    Joint.SHOULDER_RIGHT: (0.19,  0.52, 2.51),
    Joint.ELBOW_RIGHT:    (0.24,  0.28, 2.53),
    Joint.WRIST_RIGHT:    (0.28,  0.05, 2.55),
    Joint.HAND_RIGHT:     (0.30, -0.02, 2.56),
    Joint.HIP_LEFT:       (-0.10, 0.00, 2.50),
    Joint.KNEE_LEFT:      (-0.11, -0.45, 2.50),
    Joint.ANKLE_LEFT:     (-0.11, -0.90, 2.50),
    Joint.FOOT_LEFT:      (-0.11, -0.95, 2.42),
    Joint.HIP_RIGHT:      (0.10,  0.00, 2.50),
    Joint.KNEE_RIGHT:     (0.11, -0.45, 2.50),
    Joint.ANKLE_RIGHT:    (0.11, -0.90, 2.50),
    Joint.FOOT_RIGHT:     (0.11, -0.95, 2.42),
}


def demo_pose(t: float | None = None) -> dict[Joint, tuple[float, float, float]]:
    """The base pose with the right arm slowly raising (a shoulder-flexion rep),
    so downstream games have something moving to react to."""
    t = time.time() if t is None else t
    angle = 0.5 * math.pi * (0.5 + 0.5 * math.sin(t))  # 0..90 deg, ~1 rad/s
    pose = dict(_BASE)
    sx, sy, sz = _BASE[Joint.SHOULDER_RIGHT]
    upper, fore = 0.24, 0.26
    ex = sx + upper * math.sin(angle)
    ey = sy - upper * math.cos(angle)
    wx = ex + fore * math.sin(angle)
    wy = ey - fore * math.cos(angle)
    pose[Joint.ELBOW_RIGHT] = (ex, ey, sz)
    pose[Joint.WRIST_RIGHT] = (wx, wy, sz)
    pose[Joint.HAND_RIGHT] = (wx + 0.02 * math.sin(angle), wy - 0.02 * math.cos(angle), sz)
    return pose


def sample(joints, *, confidence: float, tracked: bool = True, jitter: float = 0.0,
           t: float | None = None) -> dict[Joint, JointSample]:
    """Build JointSamples for `joints` from the demo pose with a fixed
    confidence and optional positional jitter (to mimic sensor noise)."""
    import random

    pose = demo_pose(t)
    out: dict[Joint, JointSample] = {}
    for j in joints:
        if j not in pose:
            continue
        x, y, z = pose[j]
        if jitter:
            x += random.uniform(-jitter, jitter)
            y += random.uniform(-jitter, jitter)
            z += random.uniform(-jitter, jitter)
        out[j] = JointSample(x=x, y=y, z=z, confidence=confidence, tracked=tracked)
    return out
