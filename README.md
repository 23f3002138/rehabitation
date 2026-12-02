# Rehabilitation Motion Games

A markerless motion-tracking rehab system that turns physiotherapy exercises into
browser games. You move in front of a **Kinect V2** or an ordinary **webcam**; the
system tracks your skeleton, measures joint angles, counts valid repetitions, and
drives one of **27 games** with your movement. Every session is saved with a report.

No markers, no controllers, just your body.

> **Note:** This is a research and patient-engagement tool, not a certified
> medical device. Its angle measurements have not been clinically validated.

---

## Features

- **Three motion sources**
  - **Kinect V2**: full 3D skeleton (25 joints) with real depth.
  - **Webcam**: any PC or laptop camera, using Google MediaPipe Pose.
  - **Simulator** (built in): synthetic movement, so you can try everything with no hardware.
- **12 clinical exercises** with live angle, range of motion, velocity and rep counting:
  Elbow, Knee, Shoulder and Hip Flexion–Extension, Shoulder and Hip Abduction–Adduction,
  Hip Internal–External Rotation, Neck Flexion–Extension, Neck Lateral Flexion,
  Neck Rotation, Trunk Flexion (Sit-Up), and Sit-to-Stand.
- **Only valid reps score.** The engine checks each repetition for correct form and
  flags compensation such as leaning or shoulder hiking.
- **27 games**, each tied to a real movement (see below), with difficulty levels,
  sound, and a live avatar of your body.
- **Live Tracking view** with a 3D skeleton, joint coordinates, and CSV export.
- **Reports** per patient and session: range of motion over time, movement
  smoothness (SPARC / LDLJ), symmetry, and rep-by-rep detail.

## Games

| Game | Movement trained |
|---|---|
| Apple Pick & Drop, Curtain Pull, Bucket Pour | Elbow flexion–extension |
| Pedal Power | Knee flexion–extension |
| Star Catcher | Shoulder flexion |
| Wing Flight, Scarecrow Arms | Shoulder abduction |
| Step Climber, Marching Band | Hip flexion |
| Tide Pools | Hip abduction |
| Woodpecker, Yes / No Nod | Neck flexion–extension |
| Metronome | Neck lateral flexion |
| Owl Watch, Lookout Tower | Neck rotation |
| Rise & Launch | Sit-to-stand |
| Balloon Popping, Goalkeeper, Monster Blaster, High Shelf Reach, Door Knob Turn, Crossing Guard, Zip & Zip | Free reaching (both arms) |
| Rehab Runner | Running in place |
| Ice Skater | Balance and weight shift |
| Duck & Cover, Launch Pad | Squat and jump |

---

## Requirements

- Windows 10 or 11
- Python 3.10+ (tested on 3.13)
- A modern browser (Chrome or Edge)
- **Webcam mode:** any built-in or USB camera
- **Kinect mode:** Kinect V2 sensor with its PC adapter, a USB 3.0 port, and the
  [Kinect for Windows SDK 2.0](https://www.microsoft.com/en-us/download/details.aspx?id=44561)

## Installation

```powershell
git clone https://github.com/23f3002138/rehabitation.git
cd rehabitation
pip install numpy opencv-python mediapipe
```

For the Kinect, also install the SDK above, then:

```powershell
pip install pykinect2 comtypes
```

> The PyPI `pykinect2` package needs two small patches on modern Python:
> in `PyKinectRuntime.py`, change `time.clock()` to `time.perf_counter()`; in
> `PyKinectV2.py`, change `assert sizeof(tagSTATSTG) == 72` to
> `assert sizeof(tagSTATSTG) in [72, 80]`.

---

## How to run

Run every command from the `rehabitation` folder.

### 1. Start the game server

```powershell
python src\game_server.py
```

This opens **http://localhost:8765** in your browser. The **Simulator** is selected
by default, so every game already works without a sensor.

### 2. Connect a real sensor (optional)

Open a **second terminal** and start the sensor you have:

```powershell
python -m rehax.sensors.webcam      # webcam (turns the camera on)
python -m rehax.sensors.kinect      # Kinect V2
```

Within a few seconds the sensor appears in the **source dropdown** at the top right
of the page. Select it.

- **Webcam:** stand about 2 m back so your body is in view, in good light.
- **Kinect:** stand 2–3 m in front of the sensor.
- To use a different camera, run `$env:REHAX_CAMERA=1` before starting the webcam sensor.

### 3. Play

1. Open **Games** and pick a game.
2. Choose the difficulty and side (left or right).
3. Press **▶**. After a 3-2-1 countdown the session starts recording.
4. Press **▶** again to stop and see your score summary.

To measure without a game, use **Live Tracking**: add a patient, pick an exercise,
and click **Start Session**. Past sessions appear under **Reports**.

---

## Troubleshooting

Run the built-in health check. It tests the Python packages, the Kinect, the webcam
and the sensor connection, and tells you exactly what to fix:

```powershell
python tools\sensor_doctor.py
```

| Problem | Fix |
|---|---|
| Sensor not in the dropdown | Keep the sensor's terminal running; the game server must be running too. |
| "Sensor connected. No body in view." | Step back so your body is in frame; check the camera is on and well lit. |
| Kinect: `Kinect20.dll` missing | Install the Kinect for Windows SDK 2.0. |
| Left and right feel swapped | Change **View** (mirror) in the game's ⚙ settings panel. |

## Running the tests

```powershell
pip install pytest
python -m pytest tests rehax/tests
node tools\check_web_bundle.js
```

---

## How it works

```
 Kinect V2 ─┐
 Webcam ────┼─► sensor process ─► local message hub ─► game server ─► browser games
 Simulator ─┘   (rehax/sensors)    (127.0.0.1:5570)     (src/)          (web/)
```

Each sensor runs as its own process and publishes skeleton frames to a small local
hub written in pure Python. The game server reads frames from the source you
selected, computes joint angles, validates reps, and streams the results to the
browser, where the games are drawn on an HTML canvas.

**Angle maths.** Joints are 3D points in metres. The elbow angle is the angle between
the upper arm (shoulder − elbow) and the forearm (wrist − elbow):

θ = arccos( (u · v) / (|u| |v|) )

Shoulder and hip angles are measured against the patient's own trunk axis, so
leaning or slouching does not distort them. Velocity and acceleration come from
finite differences of the angle over time.

## Project structure

```
src/      game server, angle and exercise engine, reports, database
web/      browser app: games, avatar, live tracking, reports pages
rehax/    sensor processes (Kinect, webcam, simulator) and the message hub
tests/    unit tests for the engine
tools/    sensor_doctor.py health check, accuracy and web checks
assets/   MediaPipe pose model
docs/     design notes for the games, backend and reports
legacy/   old Tkinter app, kept for reference only
```
