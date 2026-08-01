"""Backward-compatible shim. Canonical code: rehax/sensors/imu/server.py."""
from rehax.sensors.imu.server import ImuBandServer
from .base import run_capture_from_cli
__all__ = ["ImuBandServer"]
if __name__ == "__main__":
    run_capture_from_cli(ImuBandServer, default_id="imu-right-arm", default_fps=60)
