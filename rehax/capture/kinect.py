"""Backward-compatible shim. Canonical code: rehax/sensors/kinect/server.py.
Old command `python -m rehax.capture.kinect` still runs the real Kinect."""
from rehax.sensors.kinect.server import KinectServer
from .base import run_capture_from_cli
__all__ = ["KinectServer"]
if __name__ == "__main__":
    run_capture_from_cli(KinectServer, default_id="kinect-01", default_fps=30)
