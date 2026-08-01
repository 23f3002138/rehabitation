"""Capture layer: one server per physical sensor.

Each server converts its device's native skeleton into a canonical SkeletonFrame
and publishes it on `raw.<source_id>`. Servers never talk to each other or to
games — only to the bus. Run each in its own terminal.
"""
from .base import BaseCaptureServer

__all__ = ["BaseCaptureServer"]
