"""
game_server.py
==============
Web application server for the Kinect Rehabilitation System.

Replaces the Tkinter GUI with a browser app (http://localhost:8765) while the
existing Python engine stays the single source of truth: exercises.py math,
movement-plane / hinge gating, ExerciseDetector validation, database + reports.

Pure standard library (no pip installs):
- Static files served from  ../web
- GET  /stream            : Server-Sent Events, one JSON packet per frame
                            (all joint coordinates in fixed sequence + state)
- GET  /api/exercises     : exercise catalog with defaults
- GET  /api/patients      : patient list        POST: add patient
- GET  /api/sessions      : recent session history
- POST /api/session       : {"action":"start"|"stop", ...}
- POST /api/source        : {"mode":"kinect"|"simulated"}

During a session every frame of every tracked joint is appended to a
sequential coordinate log and written to reports/joints_<stamp>.csv on stop.

Run:  python src/game_server.py
"""

import os
import sys
import json
import time
import csv
import traceback
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from kinect_reader import JointFrameReader, KINECT_AVAILABLE
from exercise_detector import ExerciseDetector
from database import RehabDatabase
import exercises as EX

PORT = 8765
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(ROOT, "web")
REPORTS_DIR = os.path.join(ROOT, "reports")

JOINT_ORDER = [  # fixed sequence for the coordinate stream/log (full 25-joint set)
    (0, "SpineBase"), (1, "SpineMid"), (20, "SpineShoulder"), (2, "Neck"), (3, "Head"),
    (4, "ShoulderLeft"), (5, "ElbowLeft"), (6, "WristLeft"), (7, "HandLeft"),
    (21, "HandTipLeft"), (22, "ThumbLeft"),
    (8, "ShoulderRight"), (9, "ElbowRight"), (10, "WristRight"), (11, "HandRight"),
    (23, "HandTipRight"), (24, "ThumbRight"),
    (12, "HipLeft"), (13, "KneeLeft"), (14, "AnkleLeft"), (15, "FootLeft"),
    (16, "HipRight"), (17, "KneeRight"), (18, "AnkleRight"), (19, "FootRight"),
]

MAX_LOG_ROWS = 480000  # ~10 min of 25 joints at 30 fps


# rehax message-bus hub location (host:port). Override with REHAX_HUB.
_HUB = os.environ.get("REHAX_HUB", "127.0.0.1:5570")
HUB_HOST = _HUB.partition(":")[0] or "127.0.0.1"
HUB_PORT = int(_HUB.partition(":")[2] or "5570")

_rehax_children = []


def ensure_hub():
    """Start the message-bus hub as a child process so that any sensor you launch
    in another terminal (e.g. `python -m rehax.sensors.kinect`) can connect and
    show up in the source dropdown. Set REHAX_AUTOSTART=0 to run the hub yourself."""
    if os.environ.get("REHAX_AUTOSTART", "1") == "0":
        return
    import socket
    import subprocess
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        hub_up = probe.connect_ex((HUB_HOST, HUB_PORT)) == 0
    finally:
        probe.close()
    if not hub_up:
        _rehax_children.append(subprocess.Popen(
            [sys.executable, "-m", "rehax.hub", "--port", str(HUB_PORT)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(0.6)
        print(f"[rehax] sensor hub on {HUB_HOST}:{HUB_PORT}")

    import atexit
    def _cleanup():
        for c in _rehax_children:
            try:
                c.terminate()
            except Exception:
                pass
    atexit.register(_cleanup)


ensure_hub()


class ActiveTopicMonitor:
    """Monitors active ZeroMQ topics to discover running sensor terminals dynamically."""
    TOPIC_LABELS = {
        "raw.kinect-01": "Kinect V2 (rehax)",
        "raw.webcam-01": "Webcam (rehax)",
        "raw.laptop-01": "Laptop Webcam (rehax)",
        "raw.insta360-01": "Insta360 (rehax)",
        "raw.imu-right-arm": "IMU Bands (rehax)",
        "raw.sim-01": "Simulator (rehax)",
    }

    def __init__(self, host=HUB_HOST, port=HUB_PORT):
        self.host = host
        self.port = port
        self.last_seen = {}
        self.lock = threading.Lock()
        self.running = True
        threading.Thread(target=self._scan_loop, daemon=True).start()

    def _scan_loop(self):
        """Subscribe to ALL topics on the hub and note which are live, so the UI
        dropdown can list the sensor terminals that are currently running."""
        import socket
        sub = (json.dumps({"op": "sub", "prefix": "raw."}) + "\n").encode("utf-8")
        while self.running:
            try:
                s = socket.create_connection((self.host, self.port), timeout=5)
                s.sendall(sub)
                reader = s.makefile("rb")
                for raw in reader:
                    if not self.running:
                        break
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        topic = json.loads(raw).get("topic", "")
                    except ValueError:
                        continue
                    if topic:
                        with self.lock:
                            self.last_seen[topic] = time.time()
            except OSError:
                pass
            if self.running:
                time.sleep(1.0)

    def get_active_sources(self):
        """The built-in Simulator is always available. Each real sensor appears
        only while its own process is running (e.g. python -m rehax.sensors.kinect)."""
        now = time.time()
        active = [{"value": "simulated", "label": "Simulator (built-in)"}]
        with self.lock:
            live = [t for t, ts in self.last_seen.items()
                    if now - ts < 1.5 and t.startswith("raw.")]
        for topic in sorted(live):
            active.append({"value": topic,
                           "label": self.TOPIC_LABELS.get(topic, f"Sensor ({topic})")})
        return active

TOPIC_MONITOR = ActiveTopicMonitor()


class Engine:
    """Headless clinical engine: sensor -> gates -> detector -> stream/state."""

    def __init__(self):
        self.db = RehabDatabase(os.path.join(ROOT, "rehab_system.db"))
        # Default to the Simulator so the app works with no hardware.
        # Tomorrow, either pick "Kinect V2" from the top-right dropdown,
        # or launch with:  set REHAB_SOURCE=kinect && python src/game_server.py
        # Only the built-in Simulator is in-process. Every real sensor - Kinect
        # included - is a separate process on the bus (python -m rehax.sensors.*)
        # and is read by topic. "kinect" is shorthand for its topic raw.kinect-01.
        env_mode = os.environ.get("REHAB_SOURCE", "simulated").strip().lower()
        if env_mode == "simulated":
            self.reader = JointFrameReader(mode="simulated")
        else:
            topic = "raw.kinect-01" if env_mode == "kinect" else env_mode
            from bridge.fused_reader import SensorStreamReader
            self.reader = SensorStreamReader(mode=topic, host=HUB_HOST, port=HUB_PORT, topic=topic)
        self.reader.start()

        self.cond = threading.Condition()
        self.seq = 0
        self.packet = "{}"

        # Session state
        self.running = False
        self.detector = None
        self.exercise = None
        self.side = "Right"
        self.target = 0.0
        self.patient_id = None
        self.calib = None
        self.calib_frames = 0
        self.monitor = None
        self.session_t0 = None
        self.joint_log = []
        self.last_summary = None

        threading.Thread(target=self._loop, daemon=True).start()

    # ------------------------------------------------------------------
    def _loop(self):
        prev_reps = 0
        prev_discarded = 0
        while True:
            t0 = time.time()
            joints, _frame, status = self.reader.get_frame()
            events = []
            angle = None
            warning = ""
            res = None

            if self.running and joints:
                # ~1.5 s "get in position / face forward" calibration window
                if self.calib_frames < 45:
                    self.calib = EX.capture_calibration(joints, self.side)
                    self.calib_frames += 1

                # Sequential coordinate log (every frame, every joint - both
                # exercise and free-movement/arcade sessions)
                if len(self.joint_log) < MAX_LOG_ROWS:
                    ts = round(time.time() - self.session_t0, 3)
                    for j_id, name in JOINT_ORDER:
                        if j_id in joints:
                            x, y, z = joints[j_id]
                            self.joint_log.append(
                                (self.seq, ts, name,
                                 round(x, 4), round(y, 4), round(z, 4)))

                if self.detector:
                    angle = EX.compute_angle(self.exercise, joints, self.side, self.calib)
                    if angle is None:
                        miss = EX.missing_joints(self.exercise, joints, self.side)
                        warning = ("Not tracked: " + ", ".join(miss)) if miss \
                            else "Head orientation not tracked"
                    else:
                        ok, msg = EX.check_movement_plane(self.exercise, joints,
                                                          self.side, self.calib)
                        if ok and self.monitor is not None:
                            ok, msg = self.monitor.check(joints, self.side)
                        if not ok:
                            self.detector.abort_current_rep("Wrong movement direction")
                            warning = msg
                        else:
                            comp, comp_msg = EX.check_compensation(
                                self.exercise, joints, self.side, self.calib)
                            res = self.detector.process_frame(
                                angle, None, compensated=comp, comp_message=comp_msg)
                            if comp:
                                warning = comp_msg

                        if self.detector.rep_count > prev_reps:
                            rep = self.detector.rep_history[-1] if self.detector.rep_history else {}
                            events.append({"type": "rep",
                                           "n": self.detector.rep_count,
                                           "valid": bool(rep.get("is_successful", True))})
                        if self.detector.discarded_count > prev_discarded:
                            events.append({"type": "discarded",
                                           "n": self.detector.discarded_count})
                        prev_reps = self.detector.rep_count
                        prev_discarded = self.detector.discarded_count
            else:
                prev_reps = prev_discarded = 0

            # Build the outgoing packet
            named = {}
            for j_id, name in JOINT_ORDER:
                if j_id in joints:
                    x, y, z = joints[j_id]
                    named[name] = [round(x, 4), round(y, 4), round(z, 4)]

            det = self.detector
            cfg = EX.EXERCISES.get(self.exercise or "", {})
            pkt = {
                "seq": self.seq,
                "t": round(time.time() - (self.session_t0 or time.time()), 3),
                "status": status,
                "mode": self.reader.mode,
                "running": self.running,
                "exercise": self.exercise,
                "side": self.side,
                "target": self.target,
                "direction": cfg.get("direction"),
                "startAngle": cfg.get("start_angle"),
                "joints": named,
                "angle": None if angle is None else round(angle, 2),
                "warning": warning,
                "events": events,
            }
            if det is not None and self.running:
                r = res or {}
                pkt.update({
                    "state": det.state,
                    "reps": det.rep_count,
                    "valid": det.success_count,
                    "discarded": det.discarded_count,
                    "feedback": det.feedback,
                    "rom": round(r.get("rom", 0.0), 2),
                    "vel": round(r.get("velocity", 0.0), 1),
                    "acc": round(r.get("acceleration", 0.0), 1),
                })

            with self.cond:
                self.seq += 1
                self.packet = json.dumps(pkt)
                self.cond.notify_all()

            time.sleep(max(0.0, (1.0 / 30.0) - (time.time() - t0)))

    # ------------------------------------------------------------------
    def start_session(self, exercise, side, target, patient_id):
        if exercise == "Free Movement":
            # Arcade / whole-body game session: no rep detector, but every
            # joint is logged and clinical motion metrics are computed on stop.
            self.exercise = "Free Movement"
            self.side = side or "Right"
            self.target = 0.0
            self.detector = None
            self.monitor = None
        elif exercise in EX.EXERCISES:
            cfg = EX.EXERCISES[exercise]
            self.exercise = exercise
            self.side = side if cfg["uses_side"] else "Right"
            self.target = float(target or cfg["default_target"])
            self.detector = ExerciseDetector(exercise, target_angle=self.target)
            self.monitor = EX.HingeStillnessMonitor.for_exercise(exercise)
            self.reader.set_exercise(exercise)
            self.reader.set_side(self.side)   # animate the chosen side in the simulator
        else:
            return {"error": f"Unknown exercise: {exercise}"}
        self.patient_id = patient_id
        self.calib = None
        self.calib_frames = 0
        self.joint_log = []
        self.session_t0 = time.time()
        self.running = True
        return {"ok": True, "target": self.target}

    # ------------------------------------------------------------------
    def _motion_metrics(self):
        """Objective clinical metrics computed from the server's own joint log
        (games cannot fake these): hand path lengths, left/right symmetry,
        center-of-mass estimate and postural sway."""
        frames = {}
        for seq, ts, name, x, y, z in self.joint_log:
            frames.setdefault(seq, {})[name] = (x, y, z)
        seqs = sorted(frames)
        if len(seqs) < 5:
            return {}

        def dist(a, b):
            return ((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2) ** 0.5

        path = {"WristLeft": 0.0, "WristRight": 0.0,
                "AnkleLeft": 0.0, "AnkleRight": 0.0}
        prev = {}
        com_x, com_y, com_z = [], [], []
        COM_W = {"SpineBase": 0.30, "SpineMid": 0.25, "SpineShoulder": 0.15,
                 "HipLeft": 0.15, "HipRight": 0.15}
        for q in seqs:
            f = frames[q]
            for name in path:
                if name in f:
                    if name in prev:
                        d = dist(f[name], prev[name])
                        if d < 0.30:          # ignore tracking glitches
                            path[name] += d
                    prev[name] = f[name]
            wsum = 0.0; cx = cy = cz = 0.0
            for name, w in COM_W.items():
                if name in f:
                    cx += f[name][0] * w; cy += f[name][1] * w; cz += f[name][2] * w
                    wsum += w
            if wsum > 0:
                com_x.append(cx / wsum); com_y.append(cy / wsum); com_z.append(cz / wsum)

        import statistics as st
        arm_sym = 0.0
        a, b = path["WristLeft"], path["WristRight"]
        if max(a, b) > 0.05:
            arm_sym = round(min(a, b) / max(a, b), 3)
        leg_sym = 0.0
        a, b = path["AnkleLeft"], path["AnkleRight"]
        if max(a, b) > 0.05:
            leg_sym = round(min(a, b) / max(a, b), 3)
        sway_ml = round(st.pstdev(com_x) * 100, 2) if len(com_x) > 2 else 0.0  # cm
        sway_ap = round(st.pstdev(com_z) * 100, 2) if len(com_z) > 2 else 0.0  # cm
        return {
            "hand_path_left_m": round(path["WristLeft"], 3),
            "hand_path_right_m": round(path["WristRight"], 3),
            "foot_path_left_m": round(path["AnkleLeft"], 3),
            "foot_path_right_m": round(path["AnkleRight"], 3),
            "arm_symmetry": arm_sym,          # 1.0 = perfectly symmetric
            "leg_symmetry": leg_sym,
            "com_sway_ml_cm": sway_ml,        # medio-lateral sway
            "com_sway_ap_cm": sway_ap,        # antero-posterior sway
        }

    def stop_session(self, game_name="", score=None, game_metrics=None):
        if not self.running:
            return {"error": "No active session"}
        self.running = False

        if self.detector is not None:
            summary = self.detector.get_session_summary()
            rom_pct = min(100.0, summary["rom"] / self.target * 100.0) if self.target else 0.0
            if summary["reps_count"] > 0:
                computed = (summary["reps_count"] * 10 + rom_pct * 0.5 +
                            summary["smoothness"] * 20 - summary["discarded_reps"] * 5)
            else:
                computed = 0.0   # no valid movement -> no points, ever
            summary["score"] = round(max(0.0, computed), 1)
        else:
            # Free-movement / arcade session
            gm = game_metrics or {}
            hits = int(gm.get("hits", 0))
            acc = float(gm.get("accuracy", 0.0))
            summary = {
                "exercise_name": "Free Movement",
                "reps_count": hits,
                "max_angle": 0.0, "min_angle": 0.0, "rom": 0.0,
                "avg_duration": 0.0,
                "success_rate": round(acc * 100.0, 1),
                "compensated_reps": 0, "discarded_reps": 0,
                "peak_velocity": 0.0, "peak_acceleration": 0.0,
                "smoothness": 1.0,
                "duration": time.time() - self.session_t0,
                "rep_history": [], "raw_trajectory": [],
                "score": round(hits * 5 + acc * 50, 1),
            }
        summary["game"] = game_name
        summary["game_metrics"] = game_metrics or {}
        summary["motion_metrics"] = self._motion_metrics()

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        os.makedirs(REPORTS_DIR, exist_ok=True)

        # Sequential joint coordinate log
        joints_csv = os.path.join(REPORTS_DIR, f"joints_{stamp}.csv")
        with open(joints_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["frame_seq", "time_s", "joint", "x_m", "y_m", "z_m"])
            w.writerows(self.joint_log)
        summary["joints_csv"] = os.path.basename(joints_csv)

        # Session summary report
        report_csv = os.path.join(REPORTS_DIR, f"session_{stamp}.csv")
        with open(report_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["SESSION SUMMARY"])
            w.writerow(["Exercise", summary["exercise_name"]])
            w.writerow(["Side", self.side])
            w.writerow(["Game", game_name or "-"])
            w.writerow(["Date", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
            w.writerow(["Repetitions", summary["reps_count"]])
            w.writerow(["Valid Reps", int(summary["reps_count"] * summary["success_rate"] / 100)])
            w.writerow(["Compensated Reps", summary["compensated_reps"]])
            w.writerow(["Discarded Reps (wrong movement)", summary["discarded_reps"]])
            w.writerow(["Max Angle (deg)", f"{summary['max_angle']:.2f}"])
            w.writerow(["Min Angle (deg)", f"{summary['min_angle']:.2f}"])
            w.writerow(["ROM (deg)", f"{summary['rom']:.2f}"])
            w.writerow(["Peak Velocity (deg/s)", f"{summary['peak_velocity']:.2f}"])
            w.writerow(["Peak Acceleration (deg/s^2)", f"{summary['peak_acceleration']:.2f}"])
            w.writerow(["Smoothness (0-1)", f"{summary['smoothness']:.3f}"])
            w.writerow(["Score", summary["score"]])
            w.writerow(["Duration (s)", f"{summary['duration']:.1f}"])
            w.writerow([])
            w.writerow(["MOTION METRICS (computed from logged joints)"])
            for k, v in summary["motion_metrics"].items():
                w.writerow([k, v])
            if summary["game_metrics"]:
                w.writerow([])
                w.writerow(["GAME METRICS"])
                for k, v in summary["game_metrics"].items():
                    w.writerow([k, v])
            w.writerow([])
            w.writerow(["REP-BY-REP"])
            w.writerow(["Rep", "MaxAngle", "MinAngle", "ROM", "PeakVel", "PeakAcc",
                        "Smoothness", "Valid", "Errors"])
            for r in summary["rep_history"]:
                w.writerow([r["rep_number"], f"{r['max_angle']:.1f}", f"{r['min_angle']:.1f}",
                            f"{r['rom']:.1f}", f"{r['peak_velocity']:.1f}",
                            f"{r['peak_acceleration']:.1f}", f"{r['smoothness']:.3f}",
                            "Yes" if r["is_successful"] else "No",
                            "; ".join(r["errors"])])
        summary["report_csv"] = os.path.basename(report_csv)

        if summary["reps_count"] > 0 and self.patient_id:
            self.db.save_session(
                patient_id=self.patient_id,
                exercise_name=summary["exercise_name"],
                reps_count=summary["reps_count"],
                max_angle=summary["max_angle"],
                min_angle=summary["min_angle"],
                avg_duration=summary["avg_duration"],
                success_rate=summary["success_rate"],
                notes=f"Side: {self.side} | Game: {game_name or '-'} | Score: {summary['score']}",
                raw_angles=summary["raw_trajectory"],
                rom=summary["rom"],
                peak_velocity=summary["peak_velocity"],
                peak_acceleration=summary["peak_acceleration"],
                smoothness=summary["smoothness"],
                compensated_reps=summary["compensated_reps"],
            )

        summary.pop("raw_trajectory", None)
        summary.pop("rep_history", None)
        self.last_summary = summary
        return summary


ENGINE = None  # created in main()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass  # keep the console clean

    # ---------------- helpers ----------------
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    # ---------------- GET ----------------
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/stream":
            return self._stream()
        if path == "/api/sources":
            return self._json({"sources": TOPIC_MONITOR.get_active_sources()})
        if path == "/api/exercises":
            return self._json([
                {"name": n, "target": c["default_target"], "start": c["start_angle"],
                 "direction": c["direction"], "usesSide": c["uses_side"],
                 "family": c["family"]}
                for n, c in EX.EXERCISES.items()])
        if path == "/api/patients":
            return self._json(ENGINE.db.get_all_patients())
        if path == "/api/sessions":
            out = []
            for p in ENGINE.db.get_all_patients():
                for s in ENGINE.db.get_patient_sessions(p["patient_id"], limit=15):
                    s["patient"] = f"{p['first_name']} {p['last_name']}"
                    out.append(s)
            out.sort(key=lambda s: s["date_time"], reverse=True)
            return self._json(out[:40])

        # static files
        if path == "/":
            path = "/index.html"
        fp = os.path.normpath(os.path.join(WEB_DIR, path.lstrip("/")))
        if fp.startswith(WEB_DIR) and os.path.isfile(fp):
            ctype = {"html": "text/html", "css": "text/css", "js": "text/javascript",
                     "svg": "image/svg+xml", "png": "image/png",
                     "ico": "image/x-icon"}.get(fp.rsplit(".", 1)[-1],
                                                "application/octet-stream")
            with open(fp, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            # Never cache the app files — the browser was serving stale JS/CSS
            # after edits, requiring a manual hard-refresh every time. These
            # headers force a fresh load on every normal reload.
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
            self.end_headers()
            self.wfile.write(body)
            return
        self._json({"error": "not found"}, 404)

    def _stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        last = -1
        try:
            while True:
                with ENGINE.cond:
                    ENGINE.cond.wait(timeout=1.0)
                    seq, pkt = ENGINE.seq, ENGINE.packet
                if seq != last:
                    last = seq
                    self.wfile.write(b"data: " + pkt.encode() + b"\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    # ---------------- POST ----------------
    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            data = self._body()
        except Exception:
            return self._json({"error": "bad json"}, 400)

        if path == "/api/session":
            action = data.get("action")
            if action == "start":
                return self._json(ENGINE.start_session(
                    data.get("exercise"), data.get("side", "Right"),
                    data.get("target"), data.get("patientId")))
            if action == "stop":
                return self._json(ENGINE.stop_session(
                    data.get("game", ""), data.get("score"),
                    data.get("metrics")))
            return self._json({"error": "unknown action"}, 400)

        if path == "/api/patients":
            pid = ENGINE.db.add_patient(data.get("firstName", "Patient"),
                                        data.get("lastName", ""))
            return self._json({"ok": True, "patientId": pid})

        if path == "/api/source":
            mode = data.get("mode", "")
            if mode == "kinect" or mode.startswith("raw."):  # any sensor process on the bus
                topic = "raw.kinect-01" if mode == "kinect" else mode
                from bridge.fused_reader import SensorStreamReader
                if hasattr(ENGINE.reader, 'stop'):
                    ENGINE.reader.stop()
                ENGINE.reader = SensorStreamReader(mode=topic, host=HUB_HOST, port=HUB_PORT, topic=topic)
                ENGINE.reader.start()
                return self._json({"ok": True, "mode": mode})
            if mode == "simulated":                          # the only built-in source
                from kinect_reader import JointFrameReader
                if hasattr(ENGINE.reader, 'stop'):
                    ENGINE.reader.stop()
                if not isinstance(ENGINE.reader, JointFrameReader):
                    ENGINE.reader = JointFrameReader(mode="simulated")
                else:
                    ENGINE.reader.set_mode("simulated")
                if not getattr(ENGINE.reader, 'running', False):
                    ENGINE.reader.start()
                return self._json({"ok": True, "mode": mode})
            return self._json({"error": "bad mode"}, 400)

        self._json({"error": "not found"}, 404)


class Server(ThreadingHTTPServer):
    """ThreadingHTTPServer that stays quiet when a browser tab closes or
    reloads mid-request. Every SSE /stream connection is a long-lived
    keep-alive socket; browsers routinely close/recycle those without
    warning, and on Windows that shows up as ConnectionAbortedError
    (WinError 10053) from the stdlib's own request-line read loop —
    outside any of our try/except blocks. That is normal, expected
    behaviour, not a bug, so we swallow it here instead of dumping a
    traceback for every tab close/refresh. Anything else still prints."""
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        exc_type = sys.exc_info()[0]
        if exc_type and issubclass(exc_type, (ConnectionAbortedError, ConnectionResetError,
                                               BrokenPipeError, TimeoutError)):
            return
        traceback.print_exc()


def main():
    global ENGINE
    ENGINE = Engine()
    server = Server(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"Kinect Rehabilitation Web App running at {url}")
    print(f"Bus endpoint: {HUB_HOST}:{HUB_PORT}")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")


if __name__ == "__main__":
    main()
