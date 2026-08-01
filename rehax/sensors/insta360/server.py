"""Real Insta360 capture. If the camera enumerates as a normal UVC webcam this
works through the same MediaPipe path; otherwise undistort its frame first.
Camera ON in open(); None when no person is detected."""
from __future__ import annotations

from rehax.capture._camera import CameraCaptureServer


class Insta360Server(CameraCaptureServer):
    source_type = "insta360"
