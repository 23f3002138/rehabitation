"""Real RGB webcam capture (MediaPipe Pose). The camera turns ON in open().
Reports whole-body joints MediaPipe can see; None when no person is detected."""
from __future__ import annotations

from rehax.capture._camera import CameraCaptureServer


class WebcamServer(CameraCaptureServer):
    source_type = "webcam4k"
