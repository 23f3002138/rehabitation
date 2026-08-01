"""Real webcam skeleton capture via MediaPipe.

Prefers the modern **Tasks** PoseLandmarker API with the bundled model
`assets/pose_landmarker_full.task` (works on current mediapipe, incl. builds
that no longer ship the legacy `mp.solutions`). Falls back to `mp.solutions.pose`
if only that is available.

    pip install mediapipe opencv-python

MediaPipe world landmarks are metres with the origin between the hips. We remap
its axes (x right, y down, z toward camera) to Rehax's convention
(+x right, +y up, +z forward) and derive the spine joints MediaPipe lacks. Flip
Y_SIGN / Z_SIGN below if your camera mirrors the patient.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from rehax.common import Joint, JointSample

Y_SIGN = -1.0
Z_SIGN = -1.0

# MediaPipe PoseLandmark index -> our joint (direct correspondences).
_MP = {
    Joint.HEAD: 0,
    Joint.SHOULDER_LEFT: 11, Joint.SHOULDER_RIGHT: 12,
    Joint.ELBOW_LEFT: 13, Joint.ELBOW_RIGHT: 14,
    Joint.WRIST_LEFT: 15, Joint.WRIST_RIGHT: 16,
    Joint.HAND_LEFT: 19, Joint.HAND_RIGHT: 20,
    Joint.HAND_TIP_LEFT: 19, Joint.HAND_TIP_RIGHT: 20,
    Joint.THUMB_LEFT: 21, Joint.THUMB_RIGHT: 22,
    Joint.HIP_LEFT: 23, Joint.HIP_RIGHT: 24,
    Joint.KNEE_LEFT: 25, Joint.KNEE_RIGHT: 26,
    Joint.ANKLE_LEFT: 27, Joint.ANKLE_RIGHT: 28,
    Joint.FOOT_LEFT: 31, Joint.FOOT_RIGHT: 32,
}


def _default_model_path() -> str:
    env = os.environ.get("REHAX_POSE_MODEL")
    if env:
        return env
    here = Path(__file__).resolve()
    for base in (here.parents[2], Path.cwd()):        # <project>/assets/...
        p = base / "assets" / "pose_landmarker_full.task"
        if p.exists():
            return str(p)
    return str(here.parents[2] / "assets" / "pose_landmarker_full.task")


class MediaPipePose:
    """Owns a camera + a MediaPipe pose graph. `read()` returns joints or None."""

    def __init__(self, camera_index: int = 0, model_path: str | None = None) -> None:
        self.camera_index = camera_index
        self.model_path = model_path or _default_model_path()
        self._cap = None
        self._api = None          # "tasks" | "solutions"
        self._landmarker = None
        self._mp = None
        self._t0 = None
        self._last_ts = -1

    # -- lifecycle -------------------------------------------------------
    def open(self) -> None:
        import cv2
        import mediapipe as mp
        self._mp = mp
        self._cap = cv2.VideoCapture(self.camera_index)
        if not self._cap.isOpened():
            raise RuntimeError(f"could not open camera {self.camera_index}")

        # Prefer the Tasks API + the .task model.
        try:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
            if not os.path.exists(self.model_path):
                raise FileNotFoundError(
                    f"pose model not found: {self.model_path} "
                    f"(set REHAX_POSE_MODEL to its path)")
            opts = vision.PoseLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=self.model_path),
                running_mode=vision.RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._landmarker = vision.PoseLandmarker.create_from_options(opts)
            self._api = "tasks"
            return
        except (ImportError, AttributeError):
            pass  # this mediapipe build lacks Tasks; try legacy solutions

        pose_mod = getattr(getattr(mp, "solutions", None), "pose", None)
        if pose_mod is not None:
            self._landmarker = pose_mod.Pose(
                model_complexity=1, enable_segmentation=False,
                min_detection_confidence=0.5, min_tracking_confidence=0.5)
            self._api = "solutions"
            return

        raise RuntimeError(
            "mediapipe has neither the Tasks PoseLandmarker nor solutions.pose. "
            "Reinstall: pip install --upgrade mediapipe")

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:
                pass
            self._landmarker = None

    # -- per frame -------------------------------------------------------
    def read(self) -> dict[Joint, JointSample] | None:
        import cv2
        ok, frame = self._cap.read()
        if not ok:
            return None
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        if self._api == "tasks":
            mp = self._mp
            if self._t0 is None:
                self._t0 = time.time()
            ts_ms = int((time.time() - self._t0) * 1000)
            if ts_ms <= self._last_ts:          # VIDEO mode needs strictly-increasing ts
                ts_ms = self._last_ts + 1
            self._last_ts = ts_ms
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = self._landmarker.detect_for_video(image, ts_ms)
            worlds = getattr(res, "pose_world_landmarks", None)
            if not worlds:
                return None
            lm = worlds[0]                     # first detected person
        else:  # solutions
            res = self._landmarker.process(rgb)
            wl = getattr(res, "pose_world_landmarks", None)
            if wl is None:
                return None
            lm = wl.landmark

        joints: dict[Joint, JointSample] = {}
        for joint, idx in _MP.items():
            p = lm[idx]
            vis = float(getattr(p, "visibility", 1.0) or 1.0)
            joints[joint] = JointSample(
                x=float(p.x), y=Y_SIGN * float(p.y), z=Z_SIGN * float(p.z),
                confidence=vis, tracked=vis > 0.3)

        self._derive(joints, Joint.SPINE_SHOULDER, Joint.SHOULDER_LEFT, Joint.SHOULDER_RIGHT)
        self._derive(joints, Joint.SPINE_BASE, Joint.HIP_LEFT, Joint.HIP_RIGHT)
        self._derive(joints, Joint.SPINE_MID, Joint.SPINE_SHOULDER, Joint.SPINE_BASE)
        self._derive(joints, Joint.NECK, Joint.SPINE_SHOULDER, Joint.HEAD)
        return joints

    @staticmethod
    def _derive(joints, target, a, b) -> None:
        if a in joints and b in joints:
            ja, jb = joints[a], joints[b]
            joints[target] = JointSample(
                x=(ja.x + jb.x) / 2, y=(ja.y + jb.y) / 2, z=(ja.z + jb.z) / 2,
                confidence=min(ja.confidence, jb.confidence), tracked=True)
