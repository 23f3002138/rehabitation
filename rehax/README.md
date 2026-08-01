# Rehax

Modular motion-tracking + interactive rehab games. Multiple sensors feed one
fusion service; games and a clinical recorder consume the merged skeleton. Every
part runs independently, connected only by a message bus.

See `docs/design.md` for the full design and `docs/architecture.svg` for the
diagram.

```
capture/   one server per sensor   -> publishes  raw.<source_id>   (device space)
fusion/    merge + calibrate        -> publishes  fused             (world space)
games/     one app per exercise     -> subscribes fused  (relevant joints only)
recorder/  clinical logging         -> subscribes fused  (ALL joints)
common/    joints, frame model, and the message bus that links them
schema/    the SkeletonFrame contract everyone agrees on
```

## The one rule to remember

Track the whole body, always. Only drive a game from the joints that exercise
needs and that were measured with high confidence. Capture/recording and rendering
are separate paths — that is what stops games from hallucinating motion, while the
doctor still gets full-body data.

## Quick start (no hardware, one process)

```bash
cd rehax_project           # the folder that CONTAINS the `rehax` package
python -m rehax.run_demo
```

This runs capture -> fusion -> game + recorder over the in-memory bus for ~8s,
prints the reps counted and the recorder's per-joint range-of-motion summary, and
writes a session log to `session_logs/`.

## Run it for real (stdlib TCP — one terminal each, no pip needed)

Start whatever processes you want, in any order — they reconnect automatically.
Only the hub and fusion are always needed; run just the sensors you own.

```bash
# 1) the message-bus hub (always)
python -m rehax.hub

# 2) the sensors you have (each is its own process; --real uses the device)
python -m rehax.capture.kinect --real           # Kinect V2 (needs pykinect2)
python -m rehax.capture.webcam4k --real         # RGB webcam (needs mediapipe)
python -m rehax.capture.laptop_webcam --real
python -m rehax.capture.insta360 --real
python -m rehax.capture.imu_band                # IMU sim (real driver: your bands)
#   omit --real on any of them to run the built-in simulator instead

# 3) fusion (always) — merges whatever sensors are live
python -m rehax.fusion.server

# 4) optional extra consumers
python -m rehax.recorder.recorder --subject patient-123
python -m rehax.games.upper_body_demo
```

Shortcut to launch the hub + simulated sensors + fusion together (still separate
processes): `python -m rehax.run_sim_stack`.

Switching the demo to this setup is a one-line change in code: `InMemoryBus()`
becomes `TcpBus()`. No other code changes.

## Configuration

`config/devices.yaml` holds the fusion settings and the per-sensor calibration
transforms (rotation + translation into world space). Replace the example values
with the output of your extrinsic calibration step.

## Install

```bash
pip install -r requirements.txt
```

Real sensor SDKs (Azure Kinect, MediaPipe, OpenCV) are listed, commented, at the
bottom of `requirements.txt`; install them per machine as you wire up each driver.
Each `capture/*.py` marks the exact spot its SDK call goes with a `TODO(real)`.

## Tests

```bash
pytest rehax/tests
```

`test_pipeline.py` covers fusion (calibration, confidence weighting, dropping stale
/ low-confidence joints), the upper-body game (rep counting + ignoring lower-body
motion), and the recorder (keeps all joints, computes range of motion).
`test_schema.py` validates frames against the JSON schema.
