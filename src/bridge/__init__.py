"""Bridge between the modular rehax capture/fusion backend and this app.

The web front end and clinical engine talk to the sensor through ONE seam:
a reader with `start()` / `get_frame()` / `set_*()`. `FusedStreamReader` is a
drop-in reader that takes its joints from rehax's merged `fused` stream instead
of a single local sensor — so the UI, exercise math, and reports are unchanged,
but the source becomes the multi-sensor (Kinect + cameras + IMU) fusion pipeline.
"""
from .fused_reader import FusedStreamReader

__all__ = ["FusedStreamReader"]
