"""sensor_doctor.py - find out WHERE the motion capture chain is broken.

The symptom "it works in the simulator but not with a real sensor" has about
eight distinct causes, and the app reports most of them the same way: an empty
skeleton. This walks the whole chain, checks one link at a time, and tells you
which link failed and what to do about it.

    python tools/sensor_doctor.py                 # check everything it can
    python tools/sensor_doctor.py --kinect        # only the Kinect chain
    python tools/sensor_doctor.py --webcam        # only the webcam/MediaPipe chain
    python tools/sensor_doctor.py --bus           # only the hub + sensor processes
    python tools/sensor_doctor.py --seconds 20    # watch longer (default 10)

Run it with the patient (or you) standing 2-3 m in front of the sensor. It only
reads; it changes nothing.
"""
from __future__ import annotations

import argparse
import importlib
import os
import platform
import socket
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src"))

PASS, FAIL, WARN, INFO = "  [ok]  ", "  [FAIL]", "  [warn]", "  [info]"
_fixes: list[str] = []


def say(mark: str, msg: str) -> None:
    print(f"{mark} {msg}", flush=True)


def fail(msg: str, fix: str) -> None:
    say(FAIL, msg)
    _fixes.append(fix)


def head(title: str) -> None:
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}", flush=True)


# ---------------------------------------------------------------- environment
def check_env() -> None:
    head("1. Environment")
    say(INFO, f"Python {platform.python_version()} ({platform.architecture()[0]}) on {platform.system()} {platform.release()}")

    if platform.system() == "Windows" and platform.architecture()[0] != "64bit":
        say(WARN, "32-bit Python. pykinect2 works, but most other wheels assume 64-bit.")

    for mod, why, needed_for in (
        ("numpy", "angle maths", "everything"),
        ("cv2", "camera capture", "webcam + Kinect colour"),
        ("mediapipe", "webcam pose estimation", "webcam only"),
        ("pykinect2", "Kinect V2 SDK bindings", "Kinect only"),
        ("comtypes", "COM bridge pykinect2 needs", "Kinect only"),
    ):
        try:
            m = importlib.import_module(mod)
            say(PASS, f"{mod:12s} {getattr(m, '__version__', '')!s:10s} ({why})")
        except Exception as e:
            say(WARN, f"{mod:12s} MISSING - {why}; needed for: {needed_for}  ({type(e).__name__})")


# -------------------------------------------------------------------- kinect
def check_kinect(seconds: float) -> None:
    head("2. Kinect V2 chain")
    try:
        from kinect_reader import JointFrameReader, KINECT_AVAILABLE
        from kinect_reader import KINECT_IMPORT_ERROR
    except Exception as e:
        fail(f"cannot import src/kinect_reader.py: {e}",
             "Run this from the project root: python tools/sensor_doctor.py")
        return

    if not KINECT_AVAILABLE and KINECT_IMPORT_ERROR and "Kinect20" in KINECT_IMPORT_ERROR:
        fail("pykinect2 is installed, but Kinect20.dll is missing: the Kinect for Windows "
             "SDK 2.0 (or Runtime 2.0) is not installed on this PC.",
             "Install 'Kinect for Windows SDK 2.0' from Microsoft (KinectSDK-v2.0_1409-Setup.exe), "
             "plug the sensor into a USB 3.0 port, then rerun this doctor.")
        return
    if not KINECT_AVAILABLE:
        if KINECT_IMPORT_ERROR:
            say(INFO, f"import error: {KINECT_IMPORT_ERROR}")
        fail("pykinect2 did not import, so the Kinect path is dead before it starts.",
             "pip install pykinect2 comtypes, and install the Kinect for Windows SDK 2.0. "
             "If pykinect2 is installed but still fails, apply the two patches in README "
             "section 3 (time.clock -> time.perf_counter, and the tagSTATSTG size assert).")
        return
    say(PASS, "pykinect2 imported")

    reader = JointFrameReader(mode="kinect")
    reader.start()
    say(INFO, f"watching the sensor for {seconds:.0f}s - stand 2-3 m in front of it, whole body in frame")

    t0 = time.time()
    best_n, statuses, quats, hands, states_seen = 0, set(), set(), set(), set()
    frames_with_body = 0
    samples = 0
    while time.time() - t0 < seconds:
        joints, _img, status = reader.get_frame()
        statuses.add(status)
        pos = {k: v for k, v in joints.items() if k >= 0}
        if pos:
            frames_with_body += 1
            best_n = max(best_n, len(pos))
            for k in (-1, -2, -5):
                if k in joints:
                    quats.add(k)
            for k in (-3, -4):
                if k in joints:
                    hands.add(k)
            try:
                states_seen.update(reader.get_tracking_states().values())
            except Exception:
                pass
        samples += 1
        time.sleep(0.05)
    reader.stop()

    say(INFO, "sensor status messages seen:")
    for s in sorted(statuses):
        say(INFO, f"    - {s}")

    pct = 100.0 * frames_with_body / max(1, samples)
    if frames_with_body == 0:
        fail("NO SKELETON AT ALL. The runtime started but never produced a tracked body.",
             "Check in order: (1) Kinect power adapter is connected - the USB cable alone "
             "is not enough; (2) it is on a USB 3.0 port (blue), not 2.0; (3) 'Kinect "
             "Configuration Verifier' from the SDK reports the sensor OK; (4) you are "
             "2-3 m away with your whole body visible; (5) close any other app using "
             "the Kinect (Kinect Studio, Skype) - only one process can own it.")
    else:
        say(PASS, f"skeleton seen in {pct:.0f}% of samples, best frame had {best_n}/25 joints")
        if pct < 60:
            say(WARN, "tracking is intermittent - expect reps to be missed. "
                      "Improve lighting and clear the background behind the patient.")
        if best_n < 20:
            say(WARN, f"only {best_n} joints ever tracked; exercises needing the "
                      f"missing ones cannot be measured.")

    if states_seen:
        label = {0: "NotTracked", 1: "Inferred", 2: "Tracked"}
        say(INFO, "joint quality seen: " + ", ".join(label.get(s, str(s)) for s in sorted(states_seen)))
        if 1 in states_seen and 2 not in states_seen:
            say(WARN, "every joint is INFERRED (guessed), none measured. Angles from "
                      "inferred joints are not clinically usable - fix framing/lighting.")

    if frames_with_body:
        if quats:
            say(PASS, f"joint orientations present {sorted(quats)} - neck games can work")
        else:
            fail("no head/neck orientation quaternions.",
                 "Neck Rotation (Owl Watch) is measured from head yaw and cannot work "
                 "without these. Face the sensor squarely with head and shoulders "
                 "clearly in frame. If they never appear, that Kinect build is not "
                 "reporting joint orientations.")
        if hands:
            say(PASS, f"hand-state classifier present {sorted(hands)} - grasp games can work")
        else:
            say(WARN, "no hand-state from the sensor; grasp games fall back to the "
                      "fingertip-gap heuristic, which is unreliable on real hardware.")


# -------------------------------------------------------------------- webcam
def check_webcam(seconds: float) -> None:
    head("3. Webcam / MediaPipe chain")
    try:
        from rehax.capture._mediapipe import MediaPipePose, _default_model_path
    except Exception as e:
        fail(f"cannot import the MediaPipe capture module: {e}",
             "pip install mediapipe opencv-python")
        return

    model = _default_model_path()
    if os.path.exists(model):
        say(PASS, f"pose model found: {model}")
    else:
        fail(f"pose model missing at {model}",
             "Put pose_landmarker_full.task in assets/, or set REHAX_POSE_MODEL to its path.")
        return

    pose = MediaPipePose(camera_index=0, model_path=model)
    try:
        pose.open()
    except Exception as e:
        fail(f"could not open the camera / pose graph: {e}",
             "Check no other app owns the webcam, and try --camera 1 if you have several.")
        return
    say(PASS, f"camera opened, MediaPipe API = {pose._api}")

    t0, got, tries = time.time(), 0, 0
    lowconf = 0
    while time.time() - t0 < min(seconds, 8):
        tries += 1
        try:
            js = pose.read()
        except Exception as e:
            fail(f"pose read raised {type(e).__name__}: {e}", "See the traceback above.")
            break
        if js:
            got += 1
            lowconf = sum(1 for s in js.values() if s.confidence < 0.3)
        time.sleep(0.05)
    pose.close()

    if got == 0:
        fail("camera opened but MediaPipe never detected a person.",
             "Stand fully in frame with even lighting. MediaPipe needs most of the "
             "body visible; a head-and-shoulders webcam framing will not work.")
    else:
        say(PASS, f"pose detected in {100.0 * got / max(1, tries):.0f}% of frames")
        if lowconf:
            say(WARN, f"{lowconf} landmarks below 0.30 confidence in the last frame; "
                      f"those are dropped rather than measured.")
    say(WARN, "MediaPipe world landmarks are hip-centred, NOT sensor-centred: the z "
              "axis is not distance from the camera. Depth-dependent checks are less "
              "reliable on this source than on the Kinect.")
    say(INFO, "If left/right are mirrored, flip Y_SIGN / Z_SIGN in rehax/capture/_mediapipe.py.")


# ----------------------------------------------------------------------- bus
def check_bus(host: str, port: int, seconds: float) -> None:
    head("4. Sensor hub (how every real sensor reaches the game)")
    try:
        with socket.create_connection((host, port), timeout=2):
            say(PASS, f"hub reachable at {host}:{port}")
    except OSError as e:
        fail(f"no hub at {host}:{port} ({e.__class__.__name__}).",
             f"Start it:  python -m rehax.hub    (or let game_server.py auto-start it). "
             f"If the sensor runs on another PC, set REHAX_HUB=host:port.")
        return

    import json
    say(INFO, f"listening {seconds:.0f}s for anything publishing on 'raw.'...")
    seen: dict[str, int] = {}
    joints_seen: dict[str, int] = {}
    extras_seen: dict[str, set] = {}
    try:
        sock = socket.create_connection((host, port), timeout=3)
        sock.sendall((json.dumps({"op": "sub", "prefix": "raw."}) + "\n").encode())
        sock.settimeout(0.5)
        # Raw recv + our own line buffer, NOT makefile(): a socket file object
        # that has timed out once cannot be read again ("cannot read from timed
        # out object"), which would report a healthy idle hub as broken.
        buf = b""
        t0 = time.time()
        while time.time() - t0 < seconds:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                continue          # idle is normal - keep waiting
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                topic = msg.get("topic", "?")
                data = msg.get("data", {})
                seen[topic] = seen.get(topic, 0) + 1
                joints_seen[topic] = max(joints_seen.get(topic, 0), len(data.get("joints", {})))
                extras_seen.setdefault(topic, set()).update((data.get("extras") or {}).keys())
        sock.close()
    except OSError as e:
        fail(f"subscribe failed: {e}", "Restart the hub.")
        return

    if not seen:
        fail("hub is up but NOTHING is publishing.",
             "Start the sensor process in its own terminal, e.g.: "
             "python -m rehax.sensors.kinect   (or .webcam / .simulator). "
             "The source dropdown in the app only lists sensors whose process is running.")
        return

    for topic, n in sorted(seen.items()):
        nj = joints_seen.get(topic, 0)
        ex = ", ".join(sorted(extras_seen.get(topic, ()))) or "none"
        if nj == 0:
            say(WARN, f"{topic}: {n} frames but 0 joints - sensor is alive and sees nobody")
        else:
            say(PASS, f"{topic}: {n} frames, up to {nj} joints, extras: {ex}")
        if nj and ex == "none":
            say(WARN, f"    {topic} sends no extras -> grasp + neck games cannot work "
                      f"from this source.")


# ------------------------------------------------------------------- engine
def check_engine() -> None:
    """Can the angle maths actually run on what the sensor gives us?"""
    head("5. Angle engine")
    try:
        import exercises as EX
    except Exception as e:
        fail(f"cannot import src/exercises.py: {e}", "Run from the project root.")
        return
    say(PASS, f"{len(EX.EXERCISES)} exercises registered")
    missing = []
    for name, cfg in EX.EXERCISES.items():
        if not callable(cfg.get("angle_fn")):
            missing.append(name)
    if missing:
        fail(f"exercises with no angle function: {missing}", "This is a code bug, report it.")
    else:
        say(PASS, "every exercise has an angle function")


def main() -> None:
    ap = argparse.ArgumentParser(description="Diagnose the motion-capture chain.")
    ap.add_argument("--kinect", action="store_true")
    ap.add_argument("--webcam", action="store_true")
    ap.add_argument("--bus", action="store_true")
    ap.add_argument("--seconds", type=float, default=10.0)
    hub = os.environ.get("REHAX_HUB", "127.0.0.1:5570")
    ap.add_argument("--host", default=hub.partition(":")[0] or "127.0.0.1")
    ap.add_argument("--port", type=int, default=int(hub.partition(":")[2] or 5570))
    a = ap.parse_args()

    only = a.kinect or a.webcam or a.bus
    print("Rehab sensor doctor - reads only, changes nothing.")
    check_env()
    if not only or a.kinect:
        check_kinect(a.seconds)
    if not only or a.webcam:
        check_webcam(a.seconds)
    if not only or a.bus:
        check_bus(a.host, a.port, min(a.seconds, 8))
    if not only:
        check_engine()

    head("Verdict")
    if not _fixes:
        print("  No blocking problem found. If motion still does not reach the games,\n"
              "  re-run while the game server is running and a session is STARTED -\n"
              "  the engine only measures between Start and Stop.")
    else:
        print(f"  {len(_fixes)} problem(s) to fix, in order:\n")
        for i, f in enumerate(_fixes, 1):
            print(f"  {i}. {f}\n")


if __name__ == "__main__":
    main()
