# Real-Time Kinect Upper Limb Rehabilitation System

> **This folder is the whole system.** `src/` + `web/` are the app (front end,
> engine, reports); `rehax/` is the modular multi-sensor backend. Two ways to run:
>
> **A. Standalone (single sensor)** — the classic app:
> ```powershell
> pip install numpy opencv-python
> python src\game_server.py            # simulator by default; opens http://localhost:8765
> ```
>
> **B. Real sensors as separate processes** — pure-stdlib bus, no pyzmq, no
> "fused" stream. The built-in Simulator is the default; each sensor is its own
> folder in `rehax/sensors/` and appears in the source dropdown only while its
> process runs (real sensors show nothing when no one is in view):
> ```powershell
> pip install numpy opencv-python mediapipe    # mediapipe only for a real webcam
> python src\game_server.py                    # built-in Simulator; auto-starts the bus
> python -m rehax.sensors.kinect               # a sensor you have -> appears in the dropdown
> python -m rehax.sensors.webcam               # turns the camera ON
> ```
> Details: `docs/MODULAR_BACKEND.md`.


A markerless, real-time computer vision system designed for upper-limb physiotherapy. This system tracks body movements, calculates joint angles, counts exercise repetitions, detects compensatory movements, and implements interactive physical rehabilitation games to increase patient engagement.

Developed in Python, this system supports three input backends:
1. **Microsoft Kinect V2 Sensor**: Connected via the Kinect 2.0 SDK and `pykinect2`.
2. **Standard PC Webcam (MediaPipe)**: Tracks upper-limb skeletal joints via MediaPipe Tasks Pose Landmarker.
3. **Synthetic Movement Simulator**: Generates smooth 3D joint coordinate streams representing typical rehab movements for hardware-free testing.

---

## 1. Mathematical Biomechanics

The tracking space relies on a 3D Cartesian Coordinate system $(X, Y, Z)$ measured in meters. Joint locations are denoted as $P_{\text{joint}} = (x, y, z)$.

### 1.1 Elbow Flexion/Extension Angle
The elbow angle is defined as the interior angle between the upper arm vector and the forearm vector.
* **Upper Arm Vector**: $\vec{u} = P_{\text{shoulder}} - P_{\text{elbow}}$
* **Forearm Vector**: $\vec{v} = P_{\text{wrist}} - P_{\text{elbow}}$
* **Elbow Angle ($\theta_e$)**:
  $$\theta_e = \arccos\left( \frac{\vec{u} \cdot \vec{v}}{\|\vec{u}\| \|\vec{v}\|} \right) \times \frac{180^\circ}{\pi}$$
  * A fully extended (straight) arm yields $\approx 180^\circ$.
  * A fully flexed (bent) arm yields $\approx 35^\circ - 50^\circ$.

### 1.2 Shoulder Flexion/Abduction Angle
Shoulder angles are measured relative to the downward torso vertical vector ($\vec{w}$) to evaluate range of motion (ROM) independently of physical height.
* **Torso Vertical Vector**: $\vec{w} = P_{\text{spine\_mid}} - P_{\text{spine\_shoulder}}$ (derived from the patient's spine coordinates to automatically compensate for leaning or slouched posture).
* **Upper Arm Vector**: $\vec{u} = P_{\text{elbow}} - P_{\text{shoulder}}$
* **Shoulder Angle ($\theta_s$)**:
  $$\theta_s = \arccos\left( \frac{\vec{u} \cdot \vec{w}}{\|\vec{u}\| \|\vec{w}\|} \right) \times \frac{180^\circ}{\pi}$$
  * Arm resting at side yields $0^\circ$.
  * Arm raised horizontal (forward or sideways) yields $90^\circ$.
  * Arm raised overhead yields $180^\circ$.

### 1.3 Kinematics Derivatives
We calculate velocity ($\omega$) and acceleration ($\alpha$) from the angle time-series to monitor movement smoothness:
* **Angular Velocity**: $\omega_t = \frac{\theta_t - \theta_{t-1}}{\Delta t}$
* **Angular Acceleration**: $\alpha_t = \frac{\omega_t - \omega_{t-1}}{\Delta t}$

---

## 2. Directory Structure

The project directory structure is laid out as follows:

```
RehabilitationSystem/
├── assets/                  # Models (e.g. pose_landmarker_full.task) and graphical assets
├── docs/                    # Technical documentation
├── src/                     # Source Code files
│   ├── main.py              # Main desktop GUI and Tkinter control center
│   ├── kinect_reader.py     # Threaded skeleton tracking interface (Kinect, MP, Sim)
│   ├── angle_calculator.py  # 3D vector math and kinematics functions
│   ├── exercise_detector.py # State machine for repetition counting & posture analysis
│   ├── game_controller.py   # Rehabilitation games mechanics (Balloon Pop, Target Reach)
│   └── database.py          # SQLite persistence adapter
├── tests/                   # Automated unit test suite
│   ├── angle_calculator_test.py
│   ├── exercise_detector_test.py
│   └── database_test.py
├── datasets/                # Saved exercise patterns
├── reports/                 # Exported session reports
├── unity/                   # Placeholders for future Unity game bindings
└── README.md                # System Documentation (This file)
```

---

## 3. Installation & Setup

### Prerequisites
* Windows 10 or 11
* Python 3.8+ (Tested on Python 3.13.1)
* *Optional for Kinect*: Microsoft Kinect SDK v2.0

### Installing Python Dependencies
Execute the following command in the workspace directory to install dependencies:
```bash
pip install numpy opencv-python pillow matplotlib mediapipe comtypes
```

### PyKinect2 Compatibility Patch
If utilizing a physical Kinect V2 sensor, the standard `pykinect2` package from PyPI contains legacy code that fails on modern Python 3.8+ versions due to `time.clock()` removal. A patch has been applied to replace:
1. `time.clock()` $\rightarrow$ `time.perf_counter()` in `PyKinectRuntime.py`
2. `assert sizeof(tagSTATSTG) == 72` $\rightarrow$ `assert sizeof(tagSTATSTG) in [72, 80]` in `PyKinectV2.py` (resolving 64-bit alignment size assertions).

---

## 4. How to Run

1. Navigate to the project source directory:
   ```bash
   cd RehabilitationSystem/src
   ```
2. Start the main desktop interface:
   ```bash
   python main.py
   ```

### 4.1 GUI Operating Instructions

* **Sidebar Panel**:
  * **Active Patient**: Register a patient under the "Patient Profiles" tab, then select them from the sidebar dropdown.
  * **Exercise Selection**: Choose any of the 10 supported exercises:
    1. Elbow Flexion–Extension (Single-Vertex Angle)
    2. Knee Flexion–Extension (Single-Vertex Angle)
    3. Shoulder Flexion–Extension (Segment-vs-Body Frame, sagittal plane)
    4. Shoulder Abduction–Adduction (Segment-vs-Body Frame, frontal plane)
    5. Hip Flexion–Extension (Segment-vs-Body Frame, sagittal plane)
    6. Hip Abduction–Adduction (Segment-vs-Body Frame, frontal plane)
    7. Hip Internal–External Rotation (Rotation About an Axis, seated shank method)
    8. Neck Flexion–Extension (Segment-vs-Body Frame, sagittal plane)
    9. Neck Lateral Flexion (Segment-vs-Body Frame, frontal plane)
    10. Neck Rotation (Head JointOrientation quaternion yaw)
  * **Body Side**: Select Right or Left limb for unilateral exercises.
  * All exercises output: live angle, ROM (θmax − θmin), angular velocity (central difference, (θt+1 − θt-1)/2Δt), angular acceleration ((θt+1 − 2θt + θt-1)/Δt²), movement smoothness (jerk-based, 0–1), compensation status (trunk lean, pelvic tilt, shoulder hiking, etc. vs a neutral-pose calibration), valid/invalid repetition, and total rep count. A per-session CSV report (summary + rep-by-rep + raw trajectory) is exported to `reports/`. The exercise mathematics live in `src/exercises.py`.
  * **Target ROM Angle**: Set the therapist's target angle constraint (e.g. $120^\circ$).
  * **Start Session**: Click to begin logging repetitions.
* **Live Tracking Tab**:
  * Visualizes the live 3D skeleton overlay.
  * Displays the rep count, current angle, form alerts (e.g., "Keep your elbow straight!"), and a dynamic mini-graph of the joint angle timeline.
* **Rehab Games Tab**:
  * Select **Balloon Pop** or **Target Reach**.
  * Hand cursor coordinates are mapped relative to the patient's shoulder. Pop balloons/reach targets to score points and automatically log exercise metrics.
* **Therapist Dashboard**:
  * Shows patient session history summaries.
  * Renders a Matplotlib progression chart tracking Range of Motion improvements over time.
  * **Trajectory Window**: Double-click any row in the history table to open a detailed overlay showing the exact angular path and timing for that session.
