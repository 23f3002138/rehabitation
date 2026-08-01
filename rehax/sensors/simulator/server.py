"""Simulator sensor — the ONLY source of synthetic data.

Run this explicitly when you have no hardware and want to see the pipeline and
games move (a slow right-arm shoulder-flexion rep). It is a separate process, so
it never runs unless you start it — real sensors never fall back to it.

    python -m rehax.sensors.simulator
"""
from __future__ import annotations

from rehax.common import Joint, SkeletonFrame
from rehax.capture.base import BaseCaptureServer
from rehax.capture import _synthetic

_ALL = [
    Joint.SPINE_BASE, Joint.SPINE_MID, Joint.SPINE_SHOULDER, Joint.NECK, Joint.HEAD,
    Joint.SHOULDER_LEFT, Joint.ELBOW_LEFT, Joint.WRIST_LEFT, Joint.HAND_LEFT,
    Joint.SHOULDER_RIGHT, Joint.ELBOW_RIGHT, Joint.WRIST_RIGHT, Joint.HAND_RIGHT,
    Joint.HIP_LEFT, Joint.KNEE_LEFT, Joint.ANKLE_LEFT, Joint.FOOT_LEFT,
    Joint.HIP_RIGHT, Joint.KNEE_RIGHT, Joint.ANKLE_RIGHT, Joint.FOOT_RIGHT,
]


class SimulatorServer(BaseCaptureServer):
    source_type = "simulator"

    def read_frame(self) -> SkeletonFrame | None:
        joints = _synthetic.sample(_ALL, confidence=0.95, jitter=0.004)
        return SkeletonFrame(source_id=self.source_id, source_type=self.source_type,
                             joints=joints, unit="meters")
