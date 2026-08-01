"""Run the whole pipeline in ONE process over the in-memory bus.

Same wiring as production — capture -> fusion -> game + recorder — but with
InMemoryBus instead of ZeroMQ, so you can see it work without hardware, a
broker, or five terminals. In production you swap InMemoryBus() for TcpBus()
and start each component in its own terminal (see README).

    python -m rehax.run_demo
"""
from __future__ import annotations

import json
import logging
import threading
import time

from rehax.common.bus import InMemoryBus
from rehax.sensors.simulator import SimulatorServer
from rehax.fusion.calibration import Calibration
from rehax.fusion.server import FusionService
from rehax.games.upper_body_demo import ShoulderFlexionGame
from rehax.recorder.recorder import Recorder

RUN_SECONDS = 8.0
SUBJECT = "patient-123"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    bus = InMemoryBus()

    # Example calibration (identity is fine for a same-space demo).
    calibration = Calibration()

    fusion = FusionService(bus, calibration, publish_hz=30, subject_id=SUBJECT)
    game = ShoulderFlexionGame(bus, subject_id=SUBJECT)
    recorder = Recorder(bus, out_dir="session_logs", subject_id=SUBJECT)

    game.start()
    recorder.start()

    captures = [SimulatorServer("sim-01", bus, fps=30, subject_id=SUBJECT)]

    threads = [threading.Thread(target=c.start, daemon=True) for c in captures]
    threads.append(threading.Thread(target=fusion.start, daemon=True))
    for t in threads:
        t.start()

    time.sleep(RUN_SECONDS)

    for c in captures:
        c.stop()
    fusion.stop()
    time.sleep(0.2)
    recorder.close()

    print("\n=== demo finished ===")
    print(f"shoulder-flexion reps counted: {game.reps}")
    print("recorder summary (doctor's parameters):")
    print(json.dumps(recorder.summary(), indent=2))


if __name__ == "__main__":
    main()
