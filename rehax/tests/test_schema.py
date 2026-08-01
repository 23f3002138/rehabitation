"""Validate the example frame — and a code-built frame — against the JSON schema."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from rehax.common import Joint, JointSample, SkeletonFrame

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema" / "skeleton_frame.schema.json"
EXAMPLE_PATH = Path(__file__).resolve().parents[1] / "schema" / "skeleton_frame.example.json"


def _validator():
    jsonschema = pytest.importorskip("jsonschema")
    from jsonschema.validators import validator_for
    schema = json.loads(SCHEMA_PATH.read_text())
    # Prefer the validator named by the schema's $schema; fall back to a recent
    # draft on older jsonschema installs (the features used are draft-6+).
    cls = validator_for(schema, default=jsonschema.Draft7Validator)
    cls.check_schema(schema)
    return cls(schema)


def test_example_frame_matches_schema():
    _validator().validate(json.loads(EXAMPLE_PATH.read_text()))


def test_code_built_frame_matches_schema():
    frame = SkeletonFrame(
        source_id="kinect-01", source_type="kinect",
        joints={Joint.HEAD: JointSample(0.0, 0.7, 2.5, confidence=0.95, tracked=True)},
        subject_id="patient-123",
    )
    _validator().validate(frame.to_dict())


def test_roundtrip_preserves_data():
    frame = SkeletonFrame(
        source_id="kinect-01", source_type="kinect",
        joints={Joint.WRIST_RIGHT: JointSample(0.3, 0.1, 2.5, confidence=0.8, tracked=True)},
    )
    again = SkeletonFrame.from_dict(frame.to_dict())
    assert again.joints[Joint.WRIST_RIGHT].confidence == 0.8
    assert again.source_type == "kinect"
