"""Real Kinect V2 capture as its OWN process — like the webcam.

Reuses the project's proven Kinect driver (`src/kinect_reader.py`: body lock-on,
joint smoothing, dropout holding) and republishes its skeleton on the bus as
`raw.kinect-01`. Publishes nothing when no body is tracked, so 'no input' shows
no motion. Kinect is no longer built into the game — run this to enable it:

    python -m rehax.sensors.kinect
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

try:
    from src.kinect_reader import JointFrameReader
except ImportError:
    JointFrameReader = None  # type: ignore

from rehax.common import Joint, JointSample, SkeletonFrame
from rehax.capture.base import BaseCaptureServer

# Kinect JointType integer id -> canonical Joint (kinect_reader returns int ids).
_KINECT_ID = {
    0: Joint.SPINE_BASE, 1: Joint.SPINE_MID, 2: Joint.NECK, 3: Joint.HEAD,
    4: Joint.SHOULDER_LEFT, 5: Joint.ELBOW_LEFT, 6: Joint.WRIST_LEFT, 7: Joint.HAND_LEFT,
    8: Joint.SHOULDER_RIGHT, 9: Joint.ELBOW_RIGHT, 10: Joint.WRIST_RIGHT, 11: Joint.HAND_RIGHT,
    12: Joint.HIP_LEFT, 13: Joint.KNEE_LEFT, 14: Joint.ANKLE_LEFT, 15: Joint.FOOT_LEFT,
    16: Joint.HIP_RIGHT, 17: Joint.KNEE_RIGHT, 18: Joint.ANKLE_RIGHT, 19: Joint.FOOT_RIGHT,
    20: Joint.SPINE_SHOULDER, 21: Joint.HAND_TIP_LEFT, 22: Joint.THUMB_LEFT,
    23: Joint.HAND_TIP_RIGHT, 24: Joint.THUMB_RIGHT,
}


class KinectServer(BaseCaptureServer):
    source_type = "kinect"

    def __init__(self, *args, **kw) -> None:
        super().__init__(*args, **kw)
        self._reader = None

    def open(self) -> None:
        reader_cls = JointFrameReader
        if reader_cls is None:
            src_dir = Path(__file__).resolve().parents[3] / "src"
            if str(src_dir) not in sys.path:
                sys.path.insert(0, str(src_dir))
            import importlib
            mod = importlib.import_module("kinect_reader")
            reader_cls = mod.JointFrameReader
        self._reader = reader_cls(mode="kinect")
        self._reader.start()

    def close(self) -> None:
        if self._reader is not None:
            self._reader.stop()
            self._reader = None

    # Negative keys the Kinect driver stores alongside the positional joints.
    # They are NOT joints, so they travel in SkeletonFrame.extras.
    _HEAD_QUAT, _NECK_QUAT, _SPINE_QUAT = -1, -2, -5
    _HAND_L, _HAND_R = -3, -4

    def read_frame(self) -> SkeletonFrame | None:
        joints_by_id, _frame, _status = self._reader.get_frame()
        if not joints_by_id:
            return None

        # Per-joint TrackingState from the driver: 2 = Tracked (measured),
        # 1 = Inferred (guessed by the SDK). Passing Inferred through as if it
        # were measured is how a guessed limb silently drives a clinical angle,
        # so the state travels with the sample instead of being flattened to a
        # blanket 0.95 confidence for everything.
        states = {}
        if hasattr(self._reader, "get_tracking_states"):
            try:
                states = self._reader.get_tracking_states() or {}
            except Exception:
                states = {}

        js: dict = {}
        for kid, joint in _KINECT_ID.items():
            pos = joints_by_id.get(kid)
            if pos is None:
                continue
            x, y, z = pos
            state = states.get(kid, 2)          # assume measured if unreported
            js[joint] = JointSample(
                x=float(x), y=float(y), z=float(z),
                confidence=0.95 if state == 2 else 0.45,
                tracked=(state == 2))
        if not js:
            return None

        # Everything the sensor knows that is not a position. Dropping these
        # was what left the grasp games and all three neck games dead on real
        # hardware while they worked in the built-in simulator.
        extras: dict = {}
        for key, name in ((self._HEAD_QUAT, "quat_head"),
                          (self._NECK_QUAT, "quat_neck"),
                          (self._SPINE_QUAT, "quat_spine_shoulder")):
            q = joints_by_id.get(key)
            if q is not None and len(q) == 4:
                extras[name] = [float(v) for v in q]
        for key, name in ((self._HAND_L, "hand_left"), (self._HAND_R, "hand_right")):
            hs = joints_by_id.get(key)
            if hs is not None and len(hs) == 2:
                extras[name] = [int(hs[0]), int(hs[1])]

        return SkeletonFrame(source_id=self.source_id, source_type=self.source_type,
                             joints=js, unit="meters", extras=extras)
