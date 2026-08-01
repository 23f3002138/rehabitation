"""Canonical joint set and body regions.

The joint names here are the single source of truth. They match the enum used
in the JSON schema's `propertyNames`. Every device maps its own native skeleton
onto these names before publishing, so downstream code never has to know which
sensor a joint came from.

The naming follows the Kinect v2 25-joint model because Kinect is the reference
sensor for Rehax; other sensors map onto the same names.
"""
from __future__ import annotations

from enum import Enum


class Joint(str, Enum):
    """A canonical skeleton joint. `str` mixin lets a Joint be used directly as
    a dict key / JSON string (e.g. `frame.joints[Joint.Head]`)."""

    SPINE_BASE = "SpineBase"
    SPINE_MID = "SpineMid"
    SPINE_SHOULDER = "SpineShoulder"
    NECK = "Neck"
    HEAD = "Head"

    SHOULDER_LEFT = "ShoulderLeft"
    ELBOW_LEFT = "ElbowLeft"
    WRIST_LEFT = "WristLeft"
    HAND_LEFT = "HandLeft"
    HAND_TIP_LEFT = "HandTipLeft"
    THUMB_LEFT = "ThumbLeft"

    SHOULDER_RIGHT = "ShoulderRight"
    ELBOW_RIGHT = "ElbowRight"
    WRIST_RIGHT = "WristRight"
    HAND_RIGHT = "HandRight"
    HAND_TIP_RIGHT = "HandTipRight"
    THUMB_RIGHT = "ThumbRight"

    HIP_LEFT = "HipLeft"
    KNEE_LEFT = "KneeLeft"
    ANKLE_LEFT = "AnkleLeft"
    FOOT_LEFT = "FootLeft"

    HIP_RIGHT = "HipRight"
    KNEE_RIGHT = "KneeRight"
    ANKLE_RIGHT = "AnkleRight"
    FOOT_RIGHT = "FootRight"

    def __str__(self) -> str:  # so f-strings print "Head", not "Joint.HEAD"
        return self.value


class BodyRegion(str, Enum):
    """Coarse regions a game can subscribe to. An upper-body exercise asks for
    UPPER (and usually CORE); it never renders LOWER even though LOWER is still
    captured and recorded for the doctor's report."""

    CORE = "core"
    UPPER = "upper"
    LOWER = "lower"


# Which joints belong to which region. This is the ONE place the mapping lives.
_REGION_JOINTS: dict[BodyRegion, frozenset[Joint]] = {
    BodyRegion.CORE: frozenset({
        Joint.SPINE_BASE, Joint.SPINE_MID, Joint.SPINE_SHOULDER,
        Joint.NECK, Joint.HEAD,
    }),
    BodyRegion.UPPER: frozenset({
        Joint.SHOULDER_LEFT, Joint.ELBOW_LEFT, Joint.WRIST_LEFT,
        Joint.HAND_LEFT, Joint.HAND_TIP_LEFT, Joint.THUMB_LEFT,
        Joint.SHOULDER_RIGHT, Joint.ELBOW_RIGHT, Joint.WRIST_RIGHT,
        Joint.HAND_RIGHT, Joint.HAND_TIP_RIGHT, Joint.THUMB_RIGHT,
    }),
    BodyRegion.LOWER: frozenset({
        Joint.HIP_LEFT, Joint.KNEE_LEFT, Joint.ANKLE_LEFT, Joint.FOOT_LEFT,
        Joint.HIP_RIGHT, Joint.KNEE_RIGHT, Joint.ANKLE_RIGHT, Joint.FOOT_RIGHT,
    }),
}

# Reverse lookup, built once.
_JOINT_REGION: dict[Joint, BodyRegion] = {
    joint: region
    for region, joints in _REGION_JOINTS.items()
    for joint in joints
}


def region_of(joint: Joint) -> BodyRegion:
    """Return the body region a joint belongs to."""
    return _JOINT_REGION[joint]


def joints_in(*regions: BodyRegion) -> frozenset[Joint]:
    """Return the set of joints covered by the given regions.

    Example:
        joints_in(BodyRegion.UPPER, BodyRegion.CORE)  # what an arm game needs
    """
    result: set[Joint] = set()
    for region in regions:
        result |= _REGION_JOINTS[region]
    return frozenset(result)
