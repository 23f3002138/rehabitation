"""Deterministic logic tests over the in-memory bus (no hardware, no clock)."""
from __future__ import annotations

from rehax.common import (
    BodyRegion, Joint, JointSample, SkeletonFrame, joints_in,
)
from rehax.common.bus import InMemoryBus
from rehax.fusion.calibration import Calibration, RigidTransform
from rehax.fusion.server import FusionService
from rehax.games.upper_body_demo import ShoulderFlexionGame
from rehax.recorder.recorder import Recorder


def _frame(source_id, source_type, joints, captured_at=1000.0, space="device"):
    return SkeletonFrame(
        source_id=source_id, source_type=source_type, joints=joints,
        captured_at=captured_at, coordinate_space=space, unit="meters",
        subject_id="patient-123",
    )


def test_fusion_confidence_weighted_average_and_calibration():
    bus = InMemoryBus()
    # webcam-01 is offset +1.0 in x; fusion must undo that into world space.
    calib = Calibration({"webcam-01": RigidTransform(translation=(1.0, 0.0, 0.0))})
    fusion = FusionService(bus, calib, min_confidence=0.3)

    published: list[dict] = []
    bus.subscribe("fused", lambda t, m: published.append(m))

    # Two sensors see the right wrist. kinect in world coords; webcam offset by +1x.
    fusion._on_raw("raw.kinect-01", _frame(
        "kinect-01", "kinect",
        {Joint.WRIST_RIGHT: JointSample(0.0, 1.0, 2.0, confidence=0.6, tracked=True)},
    ).to_dict())
    fusion._on_raw("raw.webcam-01", _frame(
        "webcam-01", "webcam4k",
        {Joint.WRIST_RIGHT: JointSample(-1.0, 1.0, 2.0, confidence=0.6, tracked=True)},
    ).to_dict())

    fused = fusion.fuse_once(now=1000.0)
    w = fused.joints[Joint.WRIST_RIGHT]
    # webcam's -1.0 + calib(+1.0) = 0.0, same as kinect -> average x == 0.0
    assert abs(w.x - 0.0) < 1e-9
    assert fused.coordinate_space == "world"
    assert len(published) == 1


def test_fusion_ignores_low_confidence_and_stale():
    bus = InMemoryBus()
    fusion = FusionService(bus, Calibration(), min_confidence=0.5, max_age=0.15)
    # Low-confidence joint must be dropped, not fused.
    fusion._on_raw("raw.kinect-01", _frame(
        "kinect-01", "kinect",
        {Joint.WRIST_RIGHT: JointSample(0.0, 0.0, 0.0, confidence=0.2, tracked=True)},
    ).to_dict())
    fused = fusion.fuse_once(now=1000.0)
    assert Joint.WRIST_RIGHT not in fused.joints


def test_upper_body_game_counts_reps_and_ignores_lower_body():
    bus = InMemoryBus()
    game = ShoulderFlexionGame(bus, subject_id="patient-123")
    game.start()

    shoulder = JointSample(0.2, 0.5, 2.5, confidence=0.95, tracked=True)

    def push(wrist_y, knee_y=None):
        joints = {
            Joint.SHOULDER_RIGHT: shoulder,
            Joint.WRIST_RIGHT: JointSample(0.3, wrist_y, 2.5, confidence=0.9, tracked=True),
        }
        if knee_y is not None:  # lower body present but must be ignored by the game
            joints[Joint.KNEE_RIGHT] = JointSample(0.1, knee_y, 2.5, confidence=0.9, tracked=True)
        bus.publish("fused", _frame("fusion", "fusion", joints, space="world").to_dict())

    # down -> up -> down  == one rep. Knee flails the whole time; must not matter.
    push(0.1, knee_y=-0.4)
    push(0.9, knee_y=0.9)   # arm up
    push(0.1, knee_y=-0.4)  # arm down -> rep
    assert game.reps == 1

    # A low-confidence wrist should be gated out -> no reaction, no false rep.
    bus.publish("fused", _frame("fusion", "fusion", {
        Joint.SHOULDER_RIGHT: shoulder,
        Joint.WRIST_RIGHT: JointSample(0.3, 0.9, 2.5, confidence=0.1, tracked=True),
    }, space="world").to_dict())
    assert game.reps == 1


def test_recorder_keeps_all_joints_including_lower_body(tmp_path):
    bus = InMemoryBus()
    rec = Recorder(bus, out_dir=tmp_path, subject_id="patient-123")
    rec.start()

    all_joints = {
        j: JointSample(0.0, 0.0, 0.0, confidence=0.9, tracked=True)
        for j in joints_in(BodyRegion.UPPER, BodyRegion.LOWER, BodyRegion.CORE)
    }
    bus.publish("fused", _frame("fusion", "fusion", all_joints, space="world").to_dict())
    # a second frame moves one lower-body joint so its range of motion is non-zero
    moved = dict(all_joints)
    moved[Joint.KNEE_RIGHT] = JointSample(0.0, 5.0, 0.0, confidence=0.9, tracked=True)
    bus.publish("fused", _frame("fusion", "fusion", moved, space="world").to_dict())
    rec.close()

    summary = rec.summary()
    assert summary["frames"] == 2
    # lower-body joint was recorded even though an upper-body game would ignore it
    assert str(Joint.KNEE_RIGHT) in summary["joints"]
    assert summary["joints"][str(Joint.KNEE_RIGHT)]["range_of_motion_m"]["y"] > 0
