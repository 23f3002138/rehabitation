"""Pins the real-sensor path.

Every one of these covers a bug that made a real Kinect/webcam behave
differently from the built-in simulator. The simulator ran in-process and
handed the engine everything it had; real sensors go over the bus, and the bus
used to carry joint XYZ and nothing else. These tests exist so that gap cannot
silently reopen.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src"))

from bridge.fused_reader import (  # noqa: E402
    SensorStreamReader, HEAD_QUAT_KEY, NECK_QUAT_KEY, SPINE_QUAT_KEY,
    HAND_STATE_LEFT, HAND_STATE_RIGHT, MIN_CONFIDENCE,
)


def _frame(joints=None, extras=None, unit="meters"):
    return {"unit": unit, "joints": joints or {}, "extras": extras or {}}


def _joint(x=0.0, y=0.0, z=2.5, conf=0.95, tracked=True):
    return {"x": x, "y": y, "z": z, "confidence": conf, "tracked": tracked}


@pytest.fixture()
def reader():
    return SensorStreamReader(mode="raw.test-01", topic="raw.test-01")


# --- what the bus used to throw away -------------------------------------
class TestNonPositionalSignals:
    """The engine reads grasp state and head orientation off negative keys in
    the joints dict. The bus carried neither, so the grasp games and all three
    neck games were dead on every real sensor while working in the simulator."""

    def test_hand_state_reaches_the_engine(self, reader):
        reader._ingest(_frame({"HandRight": _joint()},
                              {"hand_left": [2, 1], "hand_right": [3, 2]}))
        joints, _, _ = reader.get_frame()
        assert joints[HAND_STATE_LEFT] == (2, 1)
        assert joints[HAND_STATE_RIGHT] == (3, 2)

    def test_orientation_quaternions_reach_the_engine(self, reader):
        reader._ingest(_frame({"Head": _joint()}, {
            "quat_head": [0.92, 0.0, 0.38, 0.0],
            "quat_neck": [1.0, 0.0, 0.0, 0.0],
            "quat_spine_shoulder": [0.99, 0.0, 0.1, 0.0],
        }))
        joints, _, _ = reader.get_frame()
        assert joints[HEAD_QUAT_KEY] == (0.92, 0.0, 0.38, 0.0)
        assert joints[NECK_QUAT_KEY] == (1.0, 0.0, 0.0, 0.0)
        assert joints[SPINE_QUAT_KEY] == (0.99, 0.0, 0.1, 0.0)

    def test_head_orientation_is_actually_usable_by_the_angle_engine(self, reader):
        """End to end: a quaternion arriving over the bus must satisfy the same
        lookup the neck exercises use, or Owl Watch still cannot score."""
        import exercises as EX
        reader._ingest(_frame({"Head": _joint()}, {"quat_head": [0.92, 0.0, 0.38, 0.0]}))
        joints, _, _ = reader.get_frame()
        assert EX.get_head_orientation(joints) is not None

    def test_unknown_extras_are_ignored_not_crashed_on(self, reader):
        reader._ingest(_frame({"Head": _joint()}, {"some_future_signal": [1, 2, 3]}))
        joints, _, _ = reader.get_frame()
        assert 3 in joints  # Head still arrived


# --- measured vs guessed --------------------------------------------------
class TestJointQuality:
    """A joint the sensor itself flagged as untracked used to be accepted as a
    real measurement, so a guessed limb could drive a clinical angle."""

    def test_untracked_joint_is_dropped(self, reader):
        reader._ingest(_frame({"ElbowLeft": _joint(tracked=False)}))
        assert reader.get_frame()[0] == {}

    def test_low_confidence_joint_is_dropped(self, reader):
        reader._ingest(_frame({"ElbowLeft": _joint(conf=MIN_CONFIDENCE - 0.01)}))
        assert reader.get_frame()[0] == {}

    def test_confident_joint_is_kept(self, reader):
        reader._ingest(_frame({"ElbowLeft": _joint(conf=0.9)}))
        assert 5 in reader.get_frame()[0]

    def test_tracking_states_distinguish_measured_from_inferred(self, reader):
        reader._ingest(_frame({"ElbowLeft": _joint(conf=0.95),
                               "WristLeft": _joint(conf=0.5)}))
        states = reader.get_tracking_states()
        assert states[5] == 2   # measured
        assert states[6] == 1   # inferred

    def test_status_explains_an_all_low_confidence_body(self, reader):
        reader._ingest(_frame({"ElbowLeft": _joint(conf=0.1),
                               "WristLeft": _joint(conf=0.1)}))
        assert "low-confidence" in reader.get_frame()[2]


# --- units ----------------------------------------------------------------
class TestUnits:
    """The frame declares its unit and the field was ignored. A millimetre
    sensor would keep producing plausible-looking angles while every
    torso-normalized threshold (lean, jump, grasp gap) was off by 1000x."""

    def test_millimetres_are_converted_to_metres(self, reader):
        reader._ingest(_frame({"HandRight": _joint(300.0, -20.0, 2500.0)},
                              unit="millimeters"))
        assert reader.get_frame()[0][11] == pytest.approx((0.3, -0.02, 2.5))

    def test_unconvertible_unit_reports_nothing_rather_than_wrong_numbers(self, reader):
        reader._ingest(_frame({"HandRight": _joint()}, unit="normalized"))
        joints, _, status = reader.get_frame()
        assert joints == {}
        assert "cannot be converted" in status


# --- side selection -------------------------------------------------------
def test_bilateral_side_is_accepted(reader):
    """'Both' was rejected here (it was fixed only in the built-in reader), so
    choosing bilateral on a real sensor silently measured one limb."""
    reader.set_side("Both")
    assert reader.side == "Both"


def test_bogus_side_is_still_rejected(reader):
    reader.set_side("Sideways")
    assert reader.side == "Right"


# --- diagnosability -------------------------------------------------------
class TestStatusMessages:
    """Three different failures used to produce one indistinguishable message,
    so a user could not tell which of three different fixes they needed."""

    def test_hub_down_says_so(self, reader):
        reader.running, reader._connected = True, False
        assert "hub" in reader.get_frame()[2].lower()

    def test_hub_up_but_no_publisher_says_so(self, reader):
        reader.running, reader._connected, reader._ever_rx = True, True, False
        assert "publishing" in reader.get_frame()[2]

    def test_sensor_stopped_sending_says_so(self, reader):
        reader.running, reader._connected, reader._ever_rx = True, True, True
        assert "stopped sending" in reader.get_frame()[2]


# --- round trip through the real serializer -------------------------------
def test_extras_survive_skeletonframe_serialization():
    """SkeletonFrame is the wire format; extras must round-trip or the sensor
    process and the engine disagree about what was measured."""
    from rehax.common import Joint, JointSample, SkeletonFrame
    f = SkeletonFrame(
        source_id="k1", source_type="kinect",
        joints={Joint.HEAD: JointSample(0.0, 0.7, 2.5, 0.95, True)},
        extras={"hand_right": [3, 2], "quat_head": [0.92, 0.0, 0.38, 0.0]})
    back = SkeletonFrame.from_dict(f.to_dict())
    assert back.extras == f.extras


def test_subset_keeps_extras():
    from rehax.common import Joint, JointSample, SkeletonFrame
    f = SkeletonFrame(
        source_id="k1", source_type="kinect",
        joints={Joint.HEAD: JointSample(0.0, 0.7, 2.5, 0.95, True),
                Joint.HAND_RIGHT: JointSample(0.3, 0.0, 2.5, 0.95, True)},
        extras={"hand_right": [3, 2]})
    assert f.subset([Joint.HEAD]).extras == {"hand_right": [3, 2]}
