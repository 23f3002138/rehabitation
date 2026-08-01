"""Backward-compatible shim. Canonical code: rehax/sensors/insta360/server.py."""
from rehax.sensors.insta360.server import Insta360Server
from .base import run_capture_from_cli
__all__ = ["Insta360Server"]
if __name__ == "__main__":
    run_capture_from_cli(Insta360Server, default_id="insta360-01", default_fps=30)
