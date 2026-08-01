"""SensorStreamReader — feed the rehab engine from a rehax sensor topic on the bus.

Interface-compatible with kinect_reader.JointFrameReader, so game_server.py can
use it interchangeably. It connects to the rehax message-bus HUB over plain TCP,
subscribes to the `fused` topic, and converts each frame's canonical joint NAMES
into the integer Kinect joint IDs the engine expects.

Decoupling: this file uses only the Python standard library and knows the fused
JSON shape — it does NOT import the rehax package or any third-party library.
rehax runs as its own processes; the two are wired together only by the bus.

Wire protocol (newline-delimited JSON), matching rehax/common/bus.py:
    -> hub : {"op":"sub","prefix":"fused"}
    <- hub : {"topic":"fused","data": <SkeletonFrame dict>}

For tests you may inject any object exposing `subscribe(prefix, handler)`
(e.g. rehax's InMemoryBus) via `bus=`.
"""
from __future__ import annotations

import json
import socket
import threading
import time

NAME_TO_ID = {
    "SpineBase": 0, "SpineMid": 1, "Neck": 2, "Head": 3,
    "ShoulderLeft": 4, "ElbowLeft": 5, "WristLeft": 6, "HandLeft": 7,
    "ShoulderRight": 8, "ElbowRight": 9, "WristRight": 10, "HandRight": 11,
    "HipLeft": 12, "KneeLeft": 13, "AnkleLeft": 14, "FootLeft": 15,
    "HipRight": 16, "KneeRight": 17, "AnkleRight": 18, "FootRight": 19,
    "SpineShoulder": 20,
    "HandTipLeft": 21, "ThumbLeft": 22, "HandTipRight": 23, "ThumbRight": 24,
}
ID_TO_NAME = {v: k for k, v in NAME_TO_ID.items()}

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5570
STALE_AFTER = 0.5  # seconds without a frame before we report "no signal"


class SensorStreamReader:
    JOINT_NAMES = dict(ID_TO_NAME)
    HEAD_QUAT_KEY = -1  # fused stream carries no orientation (see docs)

    def __init__(
        self,
        mode: str = "sensor",
        exercise_name: str = "",
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        topic: str = "fused",
        bus=None,
    ) -> None:
        self.mode = mode
        self.exercise_name = exercise_name
        self.side = "Right"
        self.running = False

        self._host = host
        self._port = port
        self._topic = topic
        self._bus = bus  # injected MessageBus (tests) or None -> TCP

        self.latest_joints: dict[int, tuple] = {}
        self.latest_frame = None
        self.status = "Waiting for fused stream..."
        self._last_rx = 0.0
        self.lock = threading.Lock()
        self._sock = None

    # -- lifecycle -------------------------------------------------------
    def start(self) -> None:
        if self.running:
            return
        self.running = True
        if self._bus is not None:
            self._bus.subscribe(self._topic, lambda t, m: self._ingest(m))
        else:
            threading.Thread(target=self._tcp_loop, daemon=True).start()

    def _tcp_loop(self) -> None:
        sub = (json.dumps({"op": "sub", "prefix": self._topic}) + "\n").encode("utf-8")
        while self.running:
            try:
                sock = socket.create_connection((self._host, self._port), timeout=5)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self._sock = sock
                sock.sendall(sub)
                reader = sock.makefile("rb")
                for raw in reader:
                    if not self.running:
                        break
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        msg = json.loads(raw)
                        self._ingest(msg.get("data", {}))
                    except (ValueError, KeyError):
                        continue
            except OSError:
                pass  # hub not up yet / dropped -> retry below
            self._sock = None
            if self.running:
                time.sleep(1.0)

    def stop(self) -> None:
        self.running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        self.status = "Disconnected"

    # -- ingest ----------------------------------------------------------
    def _ingest(self, frame: dict) -> None:
        joints_by_id: dict[int, tuple] = {}
        for name, s in frame.get("joints", {}).items():
            jid = NAME_TO_ID.get(name)
            if jid is not None:
                joints_by_id[jid] = (s["x"], s["y"], s["z"])
        with self.lock:
            self.latest_joints = joints_by_id
            self._last_rx = time.time()
            self.status = (f"Tracking (fused, {len(joints_by_id)} joints)"
                           if joints_by_id else "Waiting for a sensor...")

    # -- reader API (matches JointFrameReader) ---------------------------
    def get_frame(self):
        with self.lock:
            if self.running and (time.time() - self._last_rx) > STALE_AFTER:
                self.status = "Waiting for fused stream..."
                return {}, None, self.status
            return dict(self.latest_joints), self.latest_frame, self.status

    def set_mode(self, mode: str) -> None:
        self.mode = mode

    def set_exercise(self, exercise_name: str) -> None:
        self.exercise_name = exercise_name

    def set_side(self, side: str) -> None:
        if side in ("Left", "Right"):
            self.side = side

    def reset_tracking(self) -> None:
        with self.lock:
            self.latest_joints = {}


# Backwards-compatible alias.
FusedStreamReader = SensorStreamReader
