"""Extrinsic calibration — put every device into one shared 'world' space.

Each sensor reports positions in its own frame of reference. Calibration stores,
per source, a rigid transform (rotation + translation) that maps that device's
points into the room's world coordinates. This is produced once during setup
(e.g. by showing a known target to all sensors) and loaded from config.

Pure-Python 3x3 math keeps this dependency-free; swap in numpy if you prefer.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

Vec3 = tuple[float, float, float]
Mat3 = tuple[tuple[float, float, float], ...]

_IDENTITY: Mat3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _rotation_from_euler_deg(rx: float, ry: float, rz: float) -> Mat3:
    """Rotation matrix from XYZ Euler angles in degrees (R = Rz @ Ry @ Rx)."""
    ax, ay, az = map(math.radians, (rx, ry, rz))
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)
    return (
        (cy * cz, cz * sx * sy - cx * sz, cx * cz * sy + sx * sz),
        (cy * sz, cx * cz + sx * sy * sz, cx * sy * sz - cz * sx),
        (-sy,     cy * sx,                cx * cy),
    )


@dataclass(frozen=True, slots=True)
class RigidTransform:
    """world_point = R @ device_point + t."""

    rotation: Mat3 = _IDENTITY
    translation: Vec3 = (0.0, 0.0, 0.0)

    @classmethod
    def identity(cls) -> "RigidTransform":
        return cls()

    @classmethod
    def from_config(cls, cfg: dict) -> "RigidTransform":
        """Build from a config block:
            translation: [x, y, z]
            rotation_euler_deg: [rx, ry, rz]   # optional, defaults to none
        """
        t = tuple(cfg.get("translation", (0.0, 0.0, 0.0)))  # type: ignore[assignment]
        euler = cfg.get("rotation_euler_deg")
        rot = _rotation_from_euler_deg(*euler) if euler else _IDENTITY
        return cls(rotation=rot, translation=t)  # type: ignore[arg-type]

    def apply(self, p: Vec3) -> Vec3:
        r, (tx, ty, tz) = self.rotation, self.translation
        x, y, z = p
        return (
            r[0][0] * x + r[0][1] * y + r[0][2] * z + tx,
            r[1][0] * x + r[1][1] * y + r[1][2] * z + ty,
            r[2][0] * x + r[2][1] * y + r[2][2] * z + tz,
        )


@dataclass(slots=True)
class Calibration:
    """A per-source table of transforms. Unknown sources fall back to identity
    so an uncalibrated sensor still flows through (in its own coordinates) and
    the problem is visible rather than silently dropped."""

    transforms: dict[str, RigidTransform] = field(default_factory=dict)

    @classmethod
    def from_config(cls, cfg: dict) -> "Calibration":
        """cfg maps source_id -> transform config (see RigidTransform.from_config)."""
        return cls({sid: RigidTransform.from_config(block)
                    for sid, block in (cfg or {}).items()})

    def transform_for(self, source_id: str) -> RigidTransform:
        return self.transforms.get(source_id, RigidTransform.identity())

    def to_world(self, source_id: str, p: Vec3) -> Vec3:
        return self.transform_for(source_id).apply(p)
