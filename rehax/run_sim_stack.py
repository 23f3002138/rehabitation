"""Convenience: a hardware-free sensor on the bus — hub + the Simulator sensor.
The game auto-starts its own hub, so usually you can just run the simulator alone.

    python -m rehax.run_sim_stack

Then start the UI:  (in RehabilitationSystem)  set REHAB_SOURCE=fused & python src\\game_server.py
Ctrl-C stops every child.
"""
from __future__ import annotations

import signal
import subprocess
import sys
import time

PROCS = [
    ["-m", "rehax.hub"],
    ["-m", "rehax.sensors.simulator"],
]


def main() -> None:
    children = []
    print("starting hub + simulator (separate processes)...")
    for i, args in enumerate(PROCS):
        children.append(subprocess.Popen([sys.executable, *args]))
        time.sleep(0.6 if i == 0 else 0.3)
    print(f"up: {len(children)} processes. Start the UI with REHAB_SOURCE=fused. Ctrl-C to stop.")

    def shutdown(*_):
        for c in children:
            c.terminate()
        for c in children:
            try:
                c.wait(timeout=3)
            except subprocess.TimeoutExpired:
                c.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
