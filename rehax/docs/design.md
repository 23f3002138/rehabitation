# Rehax — Design

## What this is

Rehax tracks a patient's full-body motion in a rehabilitation setting, drives
interactive 2D/2.5D exercise games from that motion, and records everything so a
clinician gets measurable parameters and a report. It is built as a set of small,
independent services connected by a message bus, so any part can be developed,
run, restarted, or replaced on its own.

## Core principles

**Everything is a separate process.** Each sensor, the fusion service, each game,
and the recorder run independently — typically each in its own terminal or on its
own machine. One crashing never takes another down. They share no code except the
`common` package (joints, the frame model, the bus interface).

**One contract in the middle.** Every producer and consumer speaks a single
message format — the `SkeletonFrame` (see `schema/skeleton_frame.schema.json`).
Because everyone agrees on that one shape, any capture source works with any game,
and you can add a sensor or a game without touching the rest.

**Track the whole body; render only what's relevant.** The capture and recording
path always handles every joint. A game deliberately narrows that down — first to
the body region its exercise needs, then to joints measured with enough confidence
— before it drives anything on screen. That two-step narrowing is what prevents
the avatar from "hallucinating" motion from a limb the exercise doesn't involve or
from a joint the sensors only guessed.

## The layers

**Capture** (`capture/`). One server per sensor: Kinect, 4K webcam, Insta360,
laptop webcam, and IMU bands. Each converts its device's native skeleton into the
canonical joint names and publishes frames on `raw.<source_id>` in its own "device"
coordinate space. `BaseCaptureServer` handles timing, publishing, and error
isolation so each driver only implements `read_frame()`.

**Fusion** (`fusion/`). Subscribes to every `raw.*` stream and produces one merged
truth on the `fused` topic. In order, it (1) drops any source whose newest frame is
older than `max_age` so a stalled sensor can't inject stale data, (2) calibrates
each source into a single shared "world" coordinate space, (3) combines the sources
per joint with a confidence-weighted average, and (4) leaves out any joint that no
sensor actually measured — fusion never invents a joint.

**Games** (`games/`). Each exercise is its own app subscribed only to `fused`.
`BaseGame` applies the region trim and the confidence gate; the subclass implements
`on_update()` with the game logic. The included `ShoulderFlexionGame` counts arm
raises and reacts to upper-body joints only.

**Recorder** (`recorder/`). Also subscribes to `fused`, but is not selective: it
logs every joint of every frame to a JSON-Lines file and tracks per-joint range of
motion. This is the source of the clinician's parameters and the reason lower-body
data is still captured even when an upper-body game ignores it.

## The message contract

A `SkeletonFrame` carries: a schema version and frame id; which producer made it
(`source_id`, `source_type`); a `captured_at` timestamp on a clock synced across
devices; the `coordinate_space` (`device` for raw, `world` for fused) and `unit`;
an optional `subject_id`; and a `joints` map. Each joint has `x/y/z`, a
`confidence` in 0..1, and a `tracked` flag (measured vs inferred). A producer only
includes joints it can measure — missing joints are simply absent, never guessed.

## Coordinate space and calibration

Every sensor reports in its own frame of reference, so before fusion can compare
them they must be mapped into one shared room coordinate system. Calibration stores
a rigid transform (rotation + translation) per source, produced once during setup
and loaded from `config/devices.yaml`. Fusion applies it to move each source's
joints into world space. An uncalibrated source falls back to identity so the
problem is visible rather than silently swallowed.

## Time synchronisation

Sensors run at different rates and latencies (a 60 Hz IMU, a 30 Hz Kinect, a 15 Hz
laptop camera). Every frame is stamped with `captured_at`, and fusion only uses a
source whose latest frame is within `max_age` of now. Sub-frame alignment can be
tightened later (interpolate to a common instant); the timestamp is already carried
on every frame so that upgrade needs no schema change.

## Confidence and the no-hallucination rule

Confidence is the thread that ties the safety rule together. Sensors attach a
per-joint confidence; fusion ignores anything below a floor and prefers stronger
sources; games render only joints above their own threshold. So a joint that is
occluded, out of frame, or only inferred is withheld from the game rather than
driving a wrong on-screen movement — while the recorder still keeps it for the
clinical log.

## Deployment

In development, `run_demo.py` wires the whole pipeline into one process over
`InMemoryBus`, so it runs with no hardware and no broker. In production you swap
`InMemoryBus()` for `TcpBus()` and start each component in its own terminal against
the stdlib hub (`python -m rehax.hub`). Nothing else changes — that is the payoff of the single bus
interface.

## Extending

Add a sensor by writing one `BaseCaptureServer` subclass and a calibration entry.
Add an exercise by writing one `BaseGame` subclass and declaring the body regions
it needs. No existing file has to change, because every extension talks only to the
bus through the shared frame contract.
