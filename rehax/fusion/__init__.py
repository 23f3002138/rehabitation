"""Fusion layer: merge every device's raw stream into one calibrated skeleton."""
from .calibration import RigidTransform, Calibration
from .server import FusionService

__all__ = ["RigidTransform", "Calibration", "FusionService"]
