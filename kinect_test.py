"""Standalone Kinect V2 body-tracking diagnostic (direct COM polling).
Run:  python kinect_test.py
Prints live joint coordinates once per second. Ctrl+C to stop."""

import time
import numpy as np

# Restore deprecated numpy aliases removed in NumPy 1.24+ (pykinect2 needs them)
for _alias, _type in (("object", object), ("bool", bool), ("int", int),
                      ("float", float), ("str", str)):
    if not hasattr(np, _alias):
        setattr(np, _alias, _type)

from pykinect2 import PyKinectV2, PyKinectRuntime

kinect = PyKinectRuntime.PyKinectRuntime(PyKinectV2.FrameSourceTypes_Body)
print("Kinect runtime opened. Stand 2-3 m in front of the sensor...")

last_print = 0
frames = 0
try:
    while True:
        # Try the event-driven path first, then direct COM polling
        bodies = None
        if kinect.has_new_body_frame():
            bodies = kinect.get_last_body_frame()
        else:
            body_frame = None
            try:
                body_frame = kinect._body_frame_reader.AcquireLatestFrame()
            except Exception:
                body_frame = None
            if body_frame is not None:
                try:
                    bodies = PyKinectRuntime.KinectBodyFrameData(body_frame, None, kinect.max_body_count)
                except Exception as e:
                    print("KinectBodyFrameData error:", e)
                finally:
                    body_frame = None

        if bodies is not None:
            frames += 1
            tracked = None
            for i in range(kinect.max_body_count):
                b = bodies.bodies[i]
                if b is not None and b.is_tracked:
                    tracked = b
                    break
            if time.time() - last_print >= 1.0:
                last_print = time.time()
                if tracked is None:
                    print(f"[{frames} body frames] No body tracked yet...")
                else:
                    j = tracked.joints
                    ALL_JOINTS = [
                        (PyKinectV2.JointType_SpineBase, "SpineBase"),
                        (PyKinectV2.JointType_SpineMid, "SpineMid"),
                        (PyKinectV2.JointType_SpineShoulder, "SpineShoulder"),
                        (PyKinectV2.JointType_Neck, "Neck"),
                        (PyKinectV2.JointType_Head, "Head"),
                        (PyKinectV2.JointType_ShoulderLeft, "ShoulderLeft"),
                        (PyKinectV2.JointType_ElbowLeft, "ElbowLeft"),
                        (PyKinectV2.JointType_WristLeft, "WristLeft"),
                        (PyKinectV2.JointType_ShoulderRight, "ShoulderRight"),
                        (PyKinectV2.JointType_ElbowRight, "ElbowRight"),
                        (PyKinectV2.JointType_WristRight, "WristRight"),
                        (PyKinectV2.JointType_HipLeft, "HipLeft"),
                        (PyKinectV2.JointType_KneeLeft, "KneeLeft"),
                        (PyKinectV2.JointType_AnkleLeft, "AnkleLeft"),
                        (PyKinectV2.JointType_HipRight, "HipRight"),
                        (PyKinectV2.JointType_KneeRight, "KneeRight"),
                        (PyKinectV2.JointType_AnkleRight, "AnkleRight"),
                    ]
                    print(f"\n[{frames} body frames] BODY TRACKED — all exercise joints:")
                    for idx, name in ALL_JOINTS:
                        pos = j[idx].Position
                        state = {2: "Tracked", 1: "Inferred", 0: "NotTracked"}.get(j[idx].TrackingState, "?")
                        print(f"  {name:14s} X={pos.x:+.3f}  Y={pos.y:+.3f}  Z={pos.z:+.3f}  [{state}]")
                    try:
                        q = tracked.joint_orientations[PyKinectV2.JointType_Head].Orientation
                        print(f"  {'HeadQuat':14s} w={q.w:+.3f}  x={q.x:+.3f}  y={q.y:+.3f}  z={q.z:+.3f}")
                        n = tracked.joint_orientations[PyKinectV2.JointType_Neck].Orientation
                        print(f"  {'NeckQuat':14s} w={n.w:+.3f}  x={n.x:+.3f}  y={n.y:+.3f}  z={n.z:+.3f}  (turn your head to see it change)")
                    except Exception as e:
                        print("  Orientation unavailable:", e)
        time.sleep(0.01)
except KeyboardInterrupt:
    pass
finally:
    kinect.close()
    print("Closed.")
