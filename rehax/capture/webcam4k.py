"""Backward-compatible shim. Canonical code: rehax/sensors/webcam/server.py."""
from rehax.sensors.webcam.server import WebcamServer as Webcam4kServer
from .base import run_capture_from_cli
__all__ = ["Webcam4kServer"]
if __name__ == "__main__":
    run_capture_from_cli(Webcam4kServer, default_id="webcam-01", default_fps=30)
