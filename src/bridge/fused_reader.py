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

# Non-positional keys the engine expects in the joints dict, mirroring
# kinect_reader.JointFrameReader. They are negative so they cannot collide
# with a joint id.
HEAD_QUAT_KEY = -1
NECK_QUAT_KEY = -2
HAND_STATE_LEFT = -3
HAND_STATE_RIGHT = -4
SPINE_QUAT_KEY = -5

_EXTRA_TO_KEY = {
    "quat_head": HEAD_QUAT_KEY,
    "quat_neck": NECK_QUAT_KEY,
    "quat_spine_shoulder": SPINE_QUAT_KEY,
    "hand_left": HAND_STATE_LEFT,
    "hand_right": HAND_STATE_RIGHT,
}

# A joint below this confidence is treated as not measured. MediaPipe reports
# per-landmark visibility, and a landmark at 0.05 visibility is a guess the
# model itself does not believe; feeding it to the angle maths as though it
# were measured produces a confident number from nothing.
MIN_CONFIDENCE = 0.30

# Unit -> multiplier into metres, which is what every downstream calculation
# assumes. The frame declares its unit and the field was previously ignored,
# so a sensor publishing millimetres would have every torso-normalized
# threshold (jump height, lean, grasp gap) silently off by 1000x while the
# joint angles still looked plausible.
_UNIT_SCALE = {"meters": 1.0, "millimeters": 0.001}


class SensorStreamReader:
    JOINT_NAMES = dict(ID_TO_NAME)
    HEAD_QUAT_KEY = HEAD_QUAT_KEY
    NECK_QUAT_KEY = NECK_QUAT_KEY
    SPINE_QUAT_KEY = SPINE_QUAT_KEY
    HAND_STATE_LEFT = HAND_STATE_LEFT
    HAND_STATE_RIGHT = HAND_STATE_RIGHT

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
        self.status = "Waiting for sensor data..."
        self._last_rx = 0.0
        self.lock = threading.Lock()
        self._sock = None
        # Per-joint TrackingState, so the engine and the report can tell a
        # measured joint from an inferred one on a real sensor exactly as they
        # can on the built-in path.
        self.latest_tracking_states: dict[int, int] = {}
        self._connected = False
        self._ever_rx = False
        self._dropped_low_conf = 0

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
                self._connected = True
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
            self._connected = False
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
        scale = _UNIT_SCALE.get(frame.get("unit", "meters"))
        if scale is None:
            # "normalized" or an unknown unit is not convertible to metres
            # without the camera intrinsics. Reporting no joints is correct:
            # a wrong scale produces confident, wrong clinical numbers.
            with self.lock:
                self.latest_joints, self.latest_tracking_states = {}, {}
                self._last_rx = time.time()
                self.status = (f"Sensor reports unit "
                               f"{frame.get('unit')!r}, which cannot be converted "
                               f"to metres - this source cannot be measured.")
            return

        joints_by_id: dict[int, tuple] = {}
        states: dict[int, int] = {}
        dropped = 0
        for name, s in frame.get("joints", {}).items():
            jid = NAME_TO_ID.get(name)
            if jid is None:
                continue
            # Honour the producer's own quality flags. Previously every joint
            # in the frame was accepted as measured, including ones the sensor
            # explicitly marked untracked.
            conf = float(s.get("confidence", 1.0))
            tracked = bool(s.get("tracked", True))
            if not tracked or conf < MIN_CONFIDENCE:
                dropped += 1
                continue
            joints_by_id[jid] = (s["x"] * scale, s["y"] * scale, s["z"] * scale)
            states[jid] = 2 if conf >= 0.75 else 1

        # Non-positional signals (hand grasp state, joint orientations) ride
        # in `extras` and land on the same negative keys the built-in Kinect
        # driver uses, so downstream code needs no special case for source.
        for key, val in (frame.get("extras") or {}).items():
            slot = _EXTRA_TO_KEY.get(key)
            if slot is not None and isinstance(val, (list, tuple)):
                joints_by_id[slot] = tuple(val)

        with self.lock:
            self.latest_joints = joints_by_id
            self.latest_tracking_states = states
            self._last_rx = time.time()
            self._ever_rx = True
            self._dropped_low_conf = dropped
            n_pos = sum(1 for k in joints_by_id if k >= 0)
            if n_pos:
                self.status = f"Tracking ({n_pos} joints)"
            elif dropped:
                self.status = (f"Body detected but all {dropped} joints are "
                               f"low-confidence - improve lighting, or move so "
                               f"your whole body is in frame.")
            else:
                self.status = "Sensor connected. No body in view."

    # -- reader API (matches JointFrameReader) ---------------------------
    def get_frame(self):
        with self.lock:
            if self.running and (time.time() - self._last_rx) > STALE_AFTER:
                # Say WHICH link of the chain is down. "Waiting for stream" was
                # the same message whether the hub was unreachable, the sensor
                # process was not running, or the sensor was running but seeing
                # nobody - three different fixes, one indistinguishable message.
                if not self._connected:
                    self.status = (f"Not connected to the sensor hub at "
                                   f"{self._host}:{self._port}. Start it with: "
                                   f"python -m rehax.hub")
                elif not self._ever_rx:
                    self.status = (f"Connected to the hub, but nothing is "
                                   f"publishing '{self._topic}'. Start the sensor: "
                                   f"python -m rehax.sensors.<name>")
                else:
                    self.status = (f"Sensor '{self._topic}' stopped sending "
                                   f"(no frame for {time.time() - self._last_rx:.1f}s).")
                return {}, None, self.status
            return dict(self.latest_joints), self.latest_frame, self.status

    def get_tracking_states(self):
        """{joint_id: TrackingState} - 2 = measured, 1 = inferred."""
        with self.lock:
            return dict(self.latest_tracking_states)

    def set_mode(self, mode: str) -> None:
        self.mode = mode

    def set_exercise(self, exercise_name: str) -> None:
        self.exercise_name = exercise_name

    def set_side(self, side: str) -> None:
        # "Both" must be accepted. Rejecting it left self.side on whatever was
        # set before, so choosing bilateral silently measured one limb. The
        # built-in reader was fixed for this; this one was not, so the bug
        # survived on exactly the sensors a real clinic would use.
        if side in ("Left", "Right", "Both"):
            self.side = side

    def reset_tracking(self) -> None:
        with self.lock:
            self.latest_joints = {}
            self.latest_tracking_states = {}


# Backwards-compatible alias.
FusedStreamReader = SensorStreamReader
