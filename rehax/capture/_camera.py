"""CameraCaptureServer — base for RGB-camera sensors (webcam, laptop, insta360).

Opens a real camera and runs MediaPipe Pose. The camera turns ON in `open()`;
if it can't be opened (no camera, or mediapipe/opencv not installed) it raises,
so the process exits with a clear message rather than pretending to track.
When no person is in view, `read_frame()` returns None and nothing is published.

Camera index: --camera N on the command line, or the REHAX_CAMERA env var
(default 0).
"""
from __future__ import annotations

import os

from rehax.common import SkeletonFrame
from .base import BaseCaptureServer


class CameraCaptureServer(BaseCaptureServer):
    def __init__(self, *args, **kw) -> None:
        super().__init__(*args, **kw)
        self.camera_index = int(os.environ.get("REHAX_CAMERA", "0"))
        self._mp = None

    def open(self) -> None:
        from ._mediapipe import MediaPipePose      # lazy: needs mediapipe+opencv
        self._mp = MediaPipePose(camera_index=self.camera_index)
        self._mp.open()                            # raises if the camera won't open

    def close(self) -> None:
        if self._mp is not None:
            self._mp.close()
            self._mp = None

    def read_frame(self) -> SkeletonFrame | None:
        joints = self._mp.read()
        if not joints:
            return None                            # no person in view -> nothing
        return SkeletonFrame(source_id=self.source_id, source_type=self.source_type,
                             joints=joints, unit="meters")
