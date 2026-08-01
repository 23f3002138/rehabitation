"""Real laptop webcam capture (MediaPipe Pose). Camera ON in open();
None when no person is detected."""
from __future__ import annotations

from rehax.capture._camera import CameraCaptureServer


class LaptopServer(CameraCaptureServer):
    source_type = "laptop_webcam"
