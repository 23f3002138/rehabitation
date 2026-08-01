"""Backward-compatible shim. Canonical code: rehax/sensors/laptop/server.py."""
from rehax.sensors.laptop.server import LaptopServer as LaptopWebcamServer
from .base import run_capture_from_cli
__all__ = ["LaptopWebcamServer"]
if __name__ == "__main__":
    run_capture_from_cli(LaptopWebcamServer, default_id="laptop-01", default_fps=15)
