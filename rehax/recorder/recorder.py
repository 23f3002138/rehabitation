"""Recorder — logs the FULL skeleton for clinical analysis.

Unlike a game, the recorder is not selective. It stores every joint of every
fused frame (upper and lower body alike) to a JSON-Lines file, and tracks
per-joint range-of-motion as it goes. This is the raw material the doctor's
report is built from, and the reason lower-body data is still captured even
when an upper-body game ignores it.

One JSONL line per fused frame keeps the log append-only, crash-safe, and easy
to replay later.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from rehax.common import Joint, MessageBus, SkeletonFrame

log = logging.getLogger(__name__)


@dataclass
class _JointStats:
    samples: int = 0
    min_xyz: list[float] = field(default_factory=lambda: [float("inf")] * 3)
    max_xyz: list[float] = field(default_factory=lambda: [float("-inf")] * 3)

    def update(self, x: float, y: float, z: float) -> None:
        self.samples += 1
        for i, v in enumerate((x, y, z)):
            self.min_xyz[i] = min(self.min_xyz[i], v)
            self.max_xyz[i] = max(self.max_xyz[i], v)

    def range_of_motion(self) -> dict[str, float]:
        return {
            axis: (self.max_xyz[i] - self.min_xyz[i]) if self.samples else 0.0
            for i, axis in enumerate("xyz")
        }


class Recorder:
    def __init__(
        self,
        bus: MessageBus,
        out_dir: str | Path = "session_logs",
        *,
        subject_id: str | None = None,
    ) -> None:
        self.bus = bus
        self.subject_id = subject_id
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.path = self.out_dir / f"{subject_id or 'session'}-{stamp}.jsonl"
        self._fh = self.path.open("w", encoding="utf-8")
        self._stats: dict[Joint, _JointStats] = {}
        self.frames = 0
        self._t0: float | None = None
        self._t1: float | None = None

    def _on_fused(self, topic: str, message: dict) -> None:
        frame = SkeletonFrame.from_dict(message)
        # Persist the whole frame verbatim — nothing is dropped.
        self._fh.write(json.dumps(message, separators=(",", ":")) + "\n")
        self.frames += 1
        self._t0 = frame.captured_at if self._t0 is None else self._t0
        self._t1 = frame.captured_at
        for joint, s in frame.joints.items():
            self._stats.setdefault(joint, _JointStats()).update(s.x, s.y, s.z)

    def start(self) -> None:
        self.bus.subscribe("fused", self._on_fused)
        log.info("recording -> %s", self.path)

    def summary(self) -> dict:
        """Per-joint range of motion + session totals — the doctor's parameters."""
        duration = (self._t1 - self._t0) if (self._t0 and self._t1) else 0.0
        return {
            "subject_id": self.subject_id,
            "log_file": str(self.path),
            "frames": self.frames,
            "duration_s": round(duration, 3),
            "joints": {
                str(j): {
                    "samples": st.samples,
                    "range_of_motion_m": {k: round(v, 4)
                                          for k, v in st.range_of_motion().items()},
                }
                for j, st in sorted(self._stats.items(), key=lambda kv: str(kv[0]))
            },
        }

    def close(self) -> None:
        self._fh.flush()
        self._fh.close()


if __name__ == "__main__":
    import argparse
    from rehax.common.bus import TcpBus, DEFAULT_HOST, DEFAULT_PORT
    ap = argparse.ArgumentParser(description="Rehax clinical recorder (logs ALL joints)")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--subject", default="patient")
    ap.add_argument("--out", default="session_logs")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    rec = Recorder(TcpBus(args.host, args.port), out_dir=args.out, subject_id=args.subject)
    rec.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        rec.close()
        print(json.dumps(rec.summary(), indent=2))
