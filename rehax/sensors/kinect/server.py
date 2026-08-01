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

    def read_frame(self) -> SkeletonFrame | None:
        joints_by_id, _frame, _status = self._reader.get_frame()
        if not joints_by_id:
            return None
        js: dict = {}
        for kid, joint in _KINECT_ID.items():
            pos = joints_by_id.get(kid)          # ignores quaternion keys (-1, -2)
            if pos is None:
                continue
            x, y, z = pos
            js[joint] = JointSample(x=float(x), y=float(y), z=float(z),
                                    confidence=0.95, tracked=True)
        if not js:
            return None
        return SkeletonFrame(source_id=self.source_id, source_type=self.source_type,
                             joints=js, unit="meters")
