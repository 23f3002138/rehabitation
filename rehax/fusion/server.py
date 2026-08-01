"""FusionService — the one place raw streams become a single truth.

Responsibilities, in order:
  1. Collect the latest raw frame from every capture source.
  2. Time-align: ignore any source whose newest frame is older than `max_age`,
     so a stalled or laggy sensor can never inject stale positions.
  3. Calibrate: transform each source's joints into the shared world space.
  4. Combine per joint: among sources that actually measured a joint with
     enough confidence, take a confidence-weighted average. Joints nobody
     measured are left OUT — fusion never invents a joint.
  5. Publish one `fused` frame (coordinate_space='world').

Everyone downstream (games, recorder) consumes only `fused` and is fully
decoupled from how many sensors exist or which ones are online.
"""
from __future__ import annotations

import logging
import threading
import time

from rehax.common import Joint, JointSample, MessageBus, SkeletonFrame
from .calibration import Calibration

log = logging.getLogger(__name__)


class FusionService:
    def __init__(
        self,
        bus: MessageBus,
        calibration: Calibration | None = None,
        *,
        publish_hz: float = 30.0,
        max_age: float = 0.15,        # seconds a raw frame stays usable
        min_confidence: float = 0.30,  # a joint below this is ignored
        subject_id: str | None = None,
    ) -> None:
        self.bus = bus
        self.calibration = calibration or Calibration()
        self._period = 1.0 / publish_hz
        self.max_age = max_age
        self.min_confidence = min_confidence
        self.subject_id = subject_id

        # latest raw frame per source_id, with local receive time
        self._latest: dict[str, tuple[float, SkeletonFrame]] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()

    # -- ingest ----------------------------------------------------------
    def _on_raw(self, topic: str, message: dict) -> None:
        frame = SkeletonFrame.from_dict(message)
        with self._lock:
            self._latest[frame.source_id] = (time.time(), frame)

    # -- fuse ------------------------------------------------------------
    def fuse_once(self, now: float | None = None) -> SkeletonFrame:
        """Build and publish one fused frame from current inputs."""
        now = time.time() if now is None else now
        with self._lock:
            fresh = [
                frame for (recv_t, frame) in self._latest.values()
                if now - recv_t <= self.max_age
            ]

        # joint -> list of (world_pos, confidence)
        contributions: dict[Joint, list[tuple[tuple[float, float, float], float]]] = {}
        for frame in fresh:
            for joint, sample in frame.joints.items():
                if not sample.tracked or sample.confidence < self.min_confidence:
                    continue
                world = self.calibration.to_world(frame.source_id, (sample.x, sample.y, sample.z))
                contributions.setdefault(joint, []).append((world, sample.confidence))

        fused_joints: dict[Joint, JointSample] = {}
        for joint, parts in contributions.items():
            wsum = sum(c for _, c in parts)
            x = sum(p[0] * c for p, c in parts) / wsum
            y = sum(p[1] * c for p, c in parts) / wsum
            z = sum(p[2] * c for p, c in parts) / wsum
            fused_joints[joint] = JointSample(
                x=x, y=y, z=z,
                confidence=max(c for _, c in parts),  # best single-source belief
                tracked=True,
            )

        fused = SkeletonFrame(
            source_id="fusion",
            source_type="fusion",
            joints=fused_joints,
            captured_at=now,
            coordinate_space="world",
            unit="meters",
            subject_id=self.subject_id,
        )
        self.bus.publish("fused", fused.to_dict())
        return fused

    # -- run loop --------------------------------------------------------
    def start(self) -> None:
        self.bus.subscribe("raw.", self._on_raw)
        log.info("fusion started: publishing 'fused' at %.0f Hz", 1.0 / self._period)
        while not self._stop.is_set():
            tick = time.perf_counter()
            try:
                self.fuse_once()
            except Exception:
                log.exception("fuse cycle failed")
            sleep = self._period - (time.perf_counter() - tick)
            if sleep > 0:
                self._stop.wait(sleep)

    def stop(self) -> None:
        self._stop.set()


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    from rehax.common.bus import TcpBus, DEFAULT_HOST, DEFAULT_PORT

    ap = argparse.ArgumentParser(description="Rehax fusion service")
    ap.add_argument("--host", default=DEFAULT_HOST, help="hub host")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="hub port")
    ap.add_argument("--hz", type=float, default=None, help="publish rate for 'fused'")
    ap.add_argument("--config", default=None, help="path to devices.yaml")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s",
                        datefmt="%H:%M:%S")

    cfg = {}
    cfg_path = Path(args.config) if args.config else (
        Path(__file__).resolve().parents[1] / "config" / "devices.yaml")
    if cfg_path.exists():
        try:
            import yaml
            cfg = yaml.safe_load(cfg_path.read_text()) or {}
        except Exception:
            log.warning("could not read %s; using identity calibration", cfg_path)

    calibration = Calibration.from_config(cfg.get("calibration", {}))
    fcfg = cfg.get("fusion", {})
    hz = args.hz or fcfg.get("publish_hz", 30)
    FusionService(
        TcpBus(args.host, args.port), calibration,
        publish_hz=hz,
        max_age=fcfg.get("max_age", 0.15),
        min_confidence=fcfg.get("min_confidence", 0.30),
    ).start()
