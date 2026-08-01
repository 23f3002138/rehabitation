"""The message bus broker. Start this once; every other process connects to it.

    python -m rehax.hub                 # 127.0.0.1:5570
    python -m rehax.hub --port 5570 --host 0.0.0.0   # allow other machines

You can start the hub before or after the sensors/fusion/UI — they all
reconnect automatically.
"""
from __future__ import annotations

import argparse

from rehax.common.bus import run_hub, DEFAULT_HOST, DEFAULT_PORT


def main() -> None:
    ap = argparse.ArgumentParser(description="Rehax message bus (broker)")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = ap.parse_args()
    run_hub(args.host, args.port)


if __name__ == "__main__":
    main()
