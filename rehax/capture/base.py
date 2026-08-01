"""BaseCaptureServer — shared machinery for every REAL sensor driver.

A driver answers one question: "given the latest reading from my hardware, what
does the skeleton look like right now?" It returns a frame, or **None when there
is no body / no input** — in which case nothing is published, so no phantom
coordinates ever reach the games. Synthetic data lives ONLY in the separate
Simulator sensor (`python -m rehax.sensors.simulator`), never as a fallback.

Every sensor runs as its own process:

    python -m rehax.sensors.kinect
    python -m rehax.sensors.webcam            # turns the camera ON
    python -m rehax.sensors.simulator         # fake data, for testing only
"""
from __future__ import annotations

import abc
import argparse
import logging
import sys
import threading
import time

from rehax.common import (
    MessageBus, SkeletonFrame, TcpBus, DEFAULT_HOST, DEFAULT_PORT,
)

log = logging.getLogger(__name__)


class BaseCaptureServer(abc.ABC):
    source_type: str = "kinect"

    def __init__(
        self,
        source_id: str,
        bus: MessageBus,
        *,
        fps: float = 30.0,
        subject_id: str | None = None,
    ) -> None:
        if not self.source_type:
            raise ValueError("subclass must set `source_type`")
        self.source_id = source_id
        self.bus = bus
        self.subject_id = subject_id
        self._period = 1.0 / fps
        self._stop = threading.Event()

    # -- hardware hooks --------------------------------------------------
    def open(self) -> None:
        """Acquire the device / start its SDK. Raise on failure so the process
        exits with a clear message instead of silently publishing nothing."""

    def close(self) -> None:
        """Release the device."""

    @abc.abstractmethod
    def read_frame(self) -> SkeletonFrame | None:
        """One frame in the device's own space, or None if no body is visible.
        Returning None publishes nothing — the correct behaviour for 'no input'."""

    # -- run loop --------------------------------------------------------
    def run_once(self) -> SkeletonFrame | None:
        frame = self.read_frame()
        if frame is None:
            frame = SkeletonFrame(source_id=self.source_id, source_type=self.source_type, joints={}, unit="meters")
        frame.source_id = self.source_id
        frame.source_type = self.source_type
        frame.coordinate_space = "device"
        if frame.subject_id is None:
            frame.subject_id = self.subject_id
        self.bus.publish(f"raw.{self.source_id}", frame.to_dict())
        return frame

    def start(self) -> None:
        self.open()
        log.info("sensor '%s' (%s) publishing raw.%s at %.0f fps",
                 self.source_id, self.source_type, self.source_id, 1.0 / self._period)
        try:
            while not self._stop.is_set():
                tick = time.perf_counter()
                try:
                    self.run_once()
                except Exception:
                    log.exception("read failed on %s", self.source_id)
                sleep = self._period - (time.perf_counter() - tick)
                if sleep > 0:
                    self._stop.wait(sleep)
        finally:
            self.close()
            log.info("sensor '%s' stopped", self.source_id)

    def stop(self) -> None:
        self._stop.set()


def run_capture_from_cli(cls, *, default_id: str, default_fps: float) -> None:
    """Standard command-line entry point shared by every sensor process."""
    ap = argparse.ArgumentParser(description=f"Rehax sensor: {cls.__name__}")
    ap.add_argument("--id", default=default_id, help="source_id for this sensor")
    ap.add_argument("--fps", type=float, default=default_fps)
    ap.add_argument("--host", default=DEFAULT_HOST, help="hub host")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="hub port")
    ap.add_argument("--subject", default=None, help="patient id (optional)")
    ap.add_argument("--camera", type=int, default=None, help="camera index (camera sensors)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s",
                        datefmt="%H:%M:%S")
    bus = TcpBus(args.host, args.port)
    server = cls(args.id, bus, fps=args.fps, subject_id=args.subject)
    if args.camera is not None and hasattr(server, "camera_index"):
        server.camera_index = args.camera
    try:
        server.start()
    except KeyboardInterrupt:
        server.stop()
    except ImportError as e:
        sys.exit(f"[{args.id}] missing dependency for the real device: {e}\n"
                 f"        install it, or run the simulator: python -m rehax.sensors.simulator")
    except (RuntimeError, OSError) as e:
        sys.exit(f"[{args.id}] could not start the device: {e}")
