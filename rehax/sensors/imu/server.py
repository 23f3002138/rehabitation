"""IMU wearable-band capture. The real driver reads your IMUs (serial/BLE) and
runs forward kinematics; that is hardware-specific, so implement read_frame for
your bands. Until then it reports no input (returns None) rather than fake data.
For hardware-free testing use `python -m rehax.sensors.simulator`."""
from __future__ import annotations

from rehax.common import Joint, MessageBus, SkeletonFrame
from rehax.capture.base import BaseCaptureServer


class ImuBandServer(BaseCaptureServer):
    source_type = "imu_band"

    _DEFAULT_BANDS = [
        Joint.SHOULDER_RIGHT, Joint.ELBOW_RIGHT, Joint.WRIST_RIGHT, Joint.HAND_RIGHT,
    ]

    def __init__(self, source_id: str, bus: MessageBus, *,
                 band_joints: list[Joint] | None = None, **kw) -> None:
        super().__init__(source_id, bus, **kw)
        self.band_joints = band_joints or list(self._DEFAULT_BANDS)

    def read_frame(self) -> SkeletonFrame | None:
        # TODO(real): quats = read_imus(); positions = forward_kinematics(quats)
        #             return SkeletonFrame(... JointSample per banded joint ...)
        return None   # no real IMU driver wired yet -> publishes nothing
