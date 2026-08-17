"""The SkeletonFrame model — an in-code mirror of skeleton_frame.schema.json.

Capture servers build frames, publish `frame.to_dict()`; consumers receive the
dict and rebuild with `SkeletonFrame.from_dict()`. Keeping serialization here
means the wire format is defined in exactly one place.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Iterable

from .joints import Joint

SCHEMA_VERSION = "1.0"

# Valid values, mirrored from the schema so we can fail fast in code too.
_SOURCE_TYPES = frozenset(
    {"kinect", "webcam4k", "insta360", "laptop_webcam", "imu_band", "simulator", "fusion"}
)
_COORD_SPACES = frozenset({"device", "world"})
_UNITS = frozenset({"meters", "millimeters", "normalized"})


@dataclass(slots=True)
class JointSample:
    """A single joint's position plus quality metadata."""

    x: float
    y: float
    z: float
    confidence: float  # 0.0..1.0
    tracked: bool      # True = measured this frame, False = inferred/occluded

    def to_dict(self) -> dict:
        return {
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "confidence": self.confidence,
            "tracked": self.tracked,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "JointSample":
        return cls(
            x=float(d["x"]),
            y=float(d["y"]),
            z=float(d["z"]),
            confidence=float(d["confidence"]),
            tracked=bool(d["tracked"]),
        )


@dataclass(slots=True)
class SkeletonFrame:
    """One skeleton at one instant, from one producer.

    `joints` is keyed by canonical `Joint`. A producer only fills in the joints
    it can actually measure; absent joints stay absent (never guessed here).
    """

    source_id: str
    source_type: str
    joints: dict[Joint, JointSample] = field(default_factory=dict)
    captured_at: float = field(default_factory=time.time)
    coordinate_space: str = "device"
    unit: str = "meters"
    subject_id: str | None = None
    frame_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    schema_version: str = SCHEMA_VERSION
    # Non-positional signals a sensor can measure but that are not joints.
    #
    # Without this the bus could only carry XYZ, so everything a real Kinect
    # knows BEYOND positions was silently dropped between the sensor process
    # and the engine:
    #
    #   "hand_left" / "hand_right"  (state, confidence) - the Kinect's own
    #       grasp classifier. Deriving grasp from HandTip/Thumb distance does
    #       not work on real hardware (those joints are usually Inferred and
    #       land on top of the hand joint, so the gap reads ~0 = closed
    #       forever). Losing this is what kills the grasp games on a real
    #       sensor while they work in the built-in simulator.
    #   "quat_head" / "quat_neck" / "quat_spine_shoulder"  (w, x, y, z)
    #       joint orientations. Neck Rotation is measured from head yaw, so
    #       without these all three neck games have nothing to measure.
    #
    # Kept as a free-form dict so a new sensor can add a signal without a
    # schema change. Consumers must treat every key as optional.
    extras: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.source_type not in _SOURCE_TYPES:
            raise ValueError(f"unknown source_type: {self.source_type!r}")
        if self.coordinate_space not in _COORD_SPACES:
            raise ValueError(f"unknown coordinate_space: {self.coordinate_space!r}")
        if self.unit not in _UNITS:
            raise ValueError(f"unknown unit: {self.unit!r}")

    # -- convenience -----------------------------------------------------
    def confident_joints(self, threshold: float) -> dict[Joint, JointSample]:
        """Joints that are tracked and at/above a confidence threshold.
        This is the filter games use so they never render a guessed limb."""
        return {
            j: s
            for j, s in self.joints.items()
            if s.tracked and s.confidence >= threshold
        }

    def subset(self, keep: Iterable[Joint]) -> "SkeletonFrame":
        """A copy carrying only `keep` joints — how a game trims a fused frame
        down to the region its exercise cares about."""
        keep = set(keep)
        clone = SkeletonFrame(
            source_id=self.source_id,
            source_type=self.source_type,
            joints={j: s for j, s in self.joints.items() if j in keep},
            captured_at=self.captured_at,
            coordinate_space=self.coordinate_space,
            unit=self.unit,
            subject_id=self.subject_id,
            frame_id=self.frame_id,
            schema_version=self.schema_version,
            extras=dict(self.extras),
        )
        return clone

    # -- serialization ---------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "frame_id": self.frame_id,
            "source_id": self.source_id,
            "source_type": self.source_type,
            "captured_at": self.captured_at,
            "coordinate_space": self.coordinate_space,
            "unit": self.unit,
            "subject_id": self.subject_id,
            "joints": {str(j): s.to_dict() for j, s in self.joints.items()},
            "extras": self.extras,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "SkeletonFrame":
        return cls(
            source_id=d["source_id"],
            source_type=d["source_type"],
            joints={
                Joint(name): JointSample.from_dict(js)
                for name, js in d["joints"].items()
            },
            captured_at=float(d["captured_at"]),
            coordinate_space=d.get("coordinate_space", "device"),
            unit=d.get("unit", "meters"),
            subject_id=d.get("subject_id"),
            frame_id=d.get("frame_id", uuid.uuid4().hex),
            schema_version=d.get("schema_version", SCHEMA_VERSION),
            extras=d.get("extras") or {},
        )
