# Rehab Games — Architecture & UI Stack

The Games tab of the Kinect Rehabilitation Suite: 12 clinically-driven games
rendered on a single HTML5 Canvas, driven by the Python engine's validated
angles and repetitions.

    http://localhost:8765/             →  main app, "Games" tab
    http://localhost:8765/preview.html →  UI preview, no sensor/backend needed

```powershell
python src\game_server.py
```

---

## 1. What we're building the UI on

**Plain HTML5 Canvas 2D. No game engine, no framework, no build step, no CDN.**

`web/index.html` loads exactly four scripts and nothing else:

```html
<script src="avatar.js"></script>   <!-- mannequin + scene primitives -->
<script src="fx2.js"></script>      <!-- game-feel / FX / telemetry layer -->
<script src="games.js"></script>    <!-- the 12 games -->
<script src="app.js"></script>      <!-- shell, SSE stream, loop, HUD -->
```

Everything on screen — the perspective floors, the wooden mannequin, the owl,
the rocket, the goal net, the glow, the gauges — is drawn with
`CanvasRenderingContext2D` calls at a fixed logical resolution of
**1280 × 720** (`GAME_W` × `GAME_H`), scaled by CSS to fit the stage.

### Why not Phaser / Three.js / React?

| Concern | Outcome |
|---|---|
| Offline clinic use | Zero network dependency — no CDN fetch to fail on a locked-down hospital network |
| Install footprint | `pip install` + a browser. No npm, no bundler, no `node_modules` |
| Debuggability | Edit a `.js` file, press F5. Therapists can be sent a one-file patch |
| Determinism | Every pixel is our code, so clinical overlays (gauges, plane badges, ROM arcs) always land exactly where intended |
| Performance | One canvas, one `requestAnimationFrame`. Runs fine on the low-spec PCs these Kinect rigs sit on |

> **Legacy note:** `web/play.html` + `web/play.js` are a separate, older arcade
> page that *does* pull Phaser 3 and Three.js from a CDN, and `web/games3d.js`
> was an abandoned 2.5D experiment. **Neither is loaded by the main app** —
> `index.html` references no CDN at all. Earlier revisions of this document
> described that Three.js path as the live renderer; it is not. Treat
> `games.js` as the single source of truth.

### File responsibilities

| File | Lines | Role |
|---|---|---|
| `web/avatar.js` | ~470 | Scene + body primitives: `groundScene`/`floor` (perspective grid), `seg`/`ballJoint`/`headShape` (wooden-mannequin limbs), `solveIK2`/`ikLimb` (2-bone IK), `sideFigure`/`standingFigure`/`personAngles` (posed mannequins), `trackedFigure` (mannequin posed from live joints), `angleGauge` (ROM dial) |
| `web/fx2.js` | ~706 | Game feel + clinical readout: `Shake`, `Combo`, `Splash`, `Glow`, `Backdrops` (parallax), `HandTrail` (trails + reach envelope), `telemetryPanel`, `mocapBadge`, `graspChips`, `hudFrame`, `scanlines`, plus `AVATAR` sizing, the `GameDiff` difficulty model, and `makeProjector`/`projSkeleton`/`handOnly` |
| `web/games.js` | ~1900 | The 12 games. Each is a plain object; no inheritance, no classes |
| `web/app.js` | ~649 | Shell: SSE `/stream` client, skeleton canvas, coordinate console, session REST calls, the single `requestAnimationFrame` loop, HUD, sound synth, level/score |

---

## 2. The game contract

Every game is a plain object with the same five members. That is the entire API.

```js
const myGame = {
  id: "owl", icon: "🦉", title: "Owl Watch",
  desc: "...",                       // shown on the hub card
  exercise: "Neck Rotation",         // MUST match a key in exercises.py EXERCISES
  tag: "Neck", plane: "Front View (Yaw)",

  init() { /* reset state; read GameDiff here */ },
  onRep(fx) { /* fired ONLY on an engine-validated repetition */ },
  draw(ctx, s, fx, t) { /* pure renderer — no rep logic lives here */ },
};
```

Games are **pure renderers**. They never decide whether a repetition happened —
that is the Python engine's job. This is what keeps the suite clinical.

### The state object `s`

Built each frame in `app.js` from the SSE packet:

| Field | Meaning |
|---|---|
| `s.p` | Normalized progress. `0..1` for increase/decrease exercises, `-1..1` for bidirectional/sweep |
| `s.angle` | Live joint angle (deg) from `exercises.py` |
| `s.target` | Prescribed target angle, already difficulty-scaled server-side |
| `s.joints` | `{ JointName: [x, y, z] }` in metres — the full 25-joint Kinect set |
| `s.handState` | `{ left, right, distLeft, distRight }` — open/closed grasp + fingertip gap in metres |
| `s.gestures` | `{ lane, lean, jump, crouch, jumpRise, crouchDrop, knee, tracked }` — whole-body posture gestures |
| `s.reps` / `s.valid` / `s.discarded` | Engine rep counters |
| `s.feedback` / `s.warning` | Coaching text and compensation warnings |
| `s.mode` | Active source: `simulated`, `kinect`, … |

`s.p` is derived by `progressOf()` in `app.js`, mirroring the engine's direction
model (`increase` / `decrease` / `bidirectional` / `sweep`).

---

## 3. The 12 games

| Game | Exercise (engine key) | Joint | View plane | Avatar |
|---|---|---|---|---|
| 🍎 Apple Pick & Drop | Elbow Flexion-Extension | Elbow | Side View | Full mannequin |
| 🚴 Pedal Power | Knee Flexion-Extension | Knee | Side View | Full mannequin |
| 🕊️ Wing Flight | Shoulder Abduction-Adduction | Shoulder | Front View | Full mannequin |
| 🪜 Step Climber | Hip Flexion-Extension | Hip | Side View | Full mannequin |
| 🪶 Woodpecker | Neck Flexion-Extension | Neck | Side View | Full mannequin |
| 🎵 Metronome | Neck Lateral Flexion | Neck | Front View | Full mannequin |
| 🦉 Owl Watch | Neck Rotation | Neck | Front View (Yaw) | Full mannequin |
| 🎈 Balloon Popping | Free Movement | Hands | Front View | **Hands only** |
| ⚽ Goalkeeper | Free Movement | Hands | Front View | **Hands only** |
| 🪑 Rise & Launch | Sit-to-Stand | Legs · Functional | Side View | **No avatar** |
| 👾 Monster Blaster | Free Movement | Hand Grasp | Front View | **Hands only** |
| 🏃 Rehab Runner | Endless Runner | Full Body | Front View | Full mannequin |

*(Woodpecker is Neck Flexion and Metronome is Neck Lateral Flexion — earlier
docs listed these as Hip Abduction and Hip Rotation, which was wrong.)*

### Viewing planes are a clinical decision, not an art one

Each game renders the patient in the plane where its joint motion is
unambiguous. Elbow, knee, hip and trunk flexion are drawn in **pure side
profile** (a forearm folding toward the shoulder is invisible head-on).
Shoulder abduction, neck lateral flexion and neck rotation are drawn
**front-on**. The active plane is stamped on the stage by `planeBadge()`.

### Two avatar modes

- **Full mannequin** — `trackedFigure()` (live joints) or a posed
  `sideFigure()`/`standingFigure()` fallback when nothing is tracked. Drawn
  beside the action so the therapist can read posture and compensation.
- **Hands only** — `handOnly()` draws a tapered forearm stub plus the hand, and
  nothing else. Used by the three Free Movement games, where the task *is*
  reaching: a torso and legs add no clinical information and clutter the play
  space.
- **No avatar** — Rise & Launch draws no figure at all. The patient is standing
  in front of the sensor performing the movement themselves; a mannequin miming
  it back adds nothing, and at a readable size it covered the telemetry panel
  and the phase rail. The camera inset (📷 in the control bar) still shows the
  live skeleton on demand.

Avatar size is centralised in `fx2.js`, so no game invents its own scale:

```js
const AVATAR = { tracked: 215, figure: 0.82, small: 0.72, trackedSmall: 185 };
```

### Projection: putting the avatar inside the play space

Free-movement games need the drawn hand to land exactly where hit-testing
happens. `makeProjector(s, key, scale)` converts Kinect metres → stage pixels,
anchored on the spine (so stepping sideways doesn't slide the player off screen)
and EMA-smoothed to kill sensor jitter. `projSkeleton()` and `handOnly()` both
draw through it, so visuals and collisions cannot drift apart.

`trackedFigure()` uses its own independent projection and is for avatars that
sit *beside* the action, not inside it.

---

## 4. Difficulty — clinical **and** mechanical

Difficulty has two halves. Both are live.

**Clinical half (server, `game_server.py::scale_target`).** Scales the
prescribed ROM target, clamped to AAOS normative ceilings so "Hard" never asks
beyond physiology.

| Band | ROM target |
|---|---|
| Slow | ×0.70 |
| Medium | ×1.00 |
| Hard | ×1.15 (clamped) |

**Gameplay half (client, `fx2.js::GameDiff`).** Scales the game itself. Synced
from the difficulty dropdown by `app.js` on open, on session start, and each
frame via `updateLevel()`.

| Knob | Slow | Medium | Hard | Drives |
|---|---|---|---|---|
| `speed` | 0.62 | 1.00 | 1.55 | projectile / drift / animation rate |
| `spawnRate` | 0.60 | 1.00 | 1.60 | respawn delay, shot spread |
| `targetScale` | 1.28 | 1.00 | 0.76 | balloon / monster size |
| `tolerance` | 1.45 | 1.00 | 0.72 | hit radius, sweep threshold |
| `toughness` | 0.60 | 1.00 | 1.70 | enemy HP, goal counts, altitude per rep |
| `targetCount` | 3 | 5 | 7 | simultaneous targets |

Observed effect:

| | Slow | Medium | Hard |
|---|---|---|---|
| Balloons on screen | 3 @ r56 | 5 @ r52 | 7 @ r34 |
| Monsters / HP each | 3 @ 60 | 5 @ 100 | 7 @ 170 |
| Stairs to summit | 6 | 10 | 17 |

A level ramp (`+6%` per level) layers on top, so a long session tightens
gradually without ever jumping a whole band. `GameDiff.badge()` is drawn on
every stage by `app.js`, so the active band is always visible.

---

## 5. Motion capture path

```
Kinect V2 / Simulator
   └─ src/kinect_reader.py      JointFrameReader — 25 joints @ 30 fps + head quaternion
        └─ src/exercises.py     angle_fn, comp_fn, movement-plane gate, hand grasp
             └─ src/exercise_detector.py   rep state machine, ROM/velocity/smoothness
                  └─ src/game_server.py    SSE /stream, 30 Hz JSON packet
                       └─ web/app.js       progressOf() → s
                            └─ web/games.js  draw(ctx, s, fx, t)
```

### Hand grasp

`exercises.py::compute_hand_grasp` measures the distance between `HandTip`/
`Thumb` and `Hand`; **< 0.10 m = closed**. Emitted on every packet as
`handState`. Monster Blaster reads it directly and falls back to computing the
fingertip gap itself if the field is absent.

### Whole-body posture gestures

`exercises.py::compute_posture_gestures` reads three whole-body movements off
the skeleton and emits them as `gestures` on every packet. This is what drives
**Rehab Runner** — the game never infers a gesture itself, it only renders and
scores what the engine reports, exactly like every other clinical measure.

| Gesture | Measured as | Threshold |
|---|---|---|
| Lane (steer) | signed lateral trunk lean in the frontal plane, vs the calibrated neutral spine | enter at **12°**, re-centre below **7°** |
| Jump | hip (`SpineBase`) rise | **10%** of torso length |
| Crouch | hip drop **or** knee flexion | **13%** of torso length, or knee ≤ **148°** |

Three properties that matter clinically:

- **Torso-normalized.** Every threshold is a fraction of the patient's own
  `SpineBase → SpineShoulder` length, so a child and a tall adult trigger on a
  proportionally equal movement without re-tuning.
- **Relative to calibrated neutral.** A patient who habitually stands leaning
  or soft-kneed still starts centred, because `posture_baseline()` snapshots
  their actual resting posture during the calibration window.
- **Lane hysteresis.** The enter/exit thresholds differ and the previous lane
  is held inside the dead-band, so the player doesn't flicker between lanes
  while hovering on the boundary. The previous frame's result is threaded back
  in via the `prev` argument (`game_server.py` keeps `self.gestures`).

Crouch deliberately fires on **either** a hip drop or clear knee flexion, so a
patient seated or with limited squat depth can still play.

### Simulator patterns

`kinect_reader.py::_simulator_loop` synthesises a full skeleton so every game is
demoable with **no Kinect attached**. Each pattern deliberately **overshoots**
its prescribed target — a pattern that peaks exactly at the target sits on the
knife-edge of `angle >= target` and gets flagged "Insufficient ROM" on every rep.

| Exercise | Pattern | Amplitude | Target |
|---|---|---|---|
| Elbow Flexion-Extension | `elbow` | 180° → 45° | 50° |
| Knee Flexion-Extension | `knee` | 180° → 60° | 90° |
| Shoulder Flexion / Abduction | `shoulder_*` | 5° → 135° | 120° |
| Hip Flexion | `hip_flexion` | 0° → 95° | 80° |
| Neck Flexion / Lateral / Rotation | `neck_*` | ±42° / ±35° / ±70° | 35° / 30° / 55° |
| Trunk Flexion (Sit-Up) | `trunk_flexion` | 0° → 75° | 60° |
| Sit-to-Stand | `sit_to_stand` | knee 86° → 175°, hip rises 0.45 m | 160° |
| Endless Runner | `endless_runner` | 12 s script: lean ±22°, hop +0.16 m, squat −0.16 m | — |
| Free Movement | `free_reach` | both arms sweep the frontal reach envelope; grasp cycles 0.03–0.17 m | — |

Every pattern name must also be registered in the `SIM_PATTERNS` dict — a
pattern branch with no dict entry is unreachable and the body simply stands
still. `free_reach` additionally applies a whole-body lateral weight shift
(applied to *every* joint, so limb lengths stay rigid) to exercise the
projector's spine anchor.

---

## 6. Render loop

One `requestAnimationFrame` in `app.js` drives everything:

```js
ctx.clearRect(...)
if (!sessionActive || !tracked)  → "Press ▶" / "Stand 2–3 m from the Kinect"
else {
  s = { ...S, p: progressOf(S), target: ... }
  currentGame.draw(ctx, s, fx, t)   // scene → avatar → targets → FX → HUD
  fx.draw(ctx)                      // confetti particles
  GameDiff.badge(ctx)               // difficulty band, drawn centrally
}
```

Inside a game's `draw()` the conventional order is:

1. Backdrop — `groundScene()` / `skyGradient()` + `Backdrops` parallax
2. `Shake.begin(ctx, t)`
3. World: props, targets, the avatar
4. `Shake.end(ctx)`
5. Post: `Glow.vignette()`, `scanlines()`, `hudFrame()`
6. `tickFX(ctx, t)` — `Splash` rings/popups, `Combo` meter, shake decay
7. Clinical HUD: `angleGauge()`, `telemetryPanel()`, `mocapBadge()`,
   `planeBadge()`, `chip()`, `label()`

---

## 7. Clinical telemetry on the stage

Beyond the game layer, each stage surfaces what the sensor is actually seeing:

- **`angleGauge()`** — live angle vs prescribed target as a ROM arc, turning green at 90% of target
- **`telemetryPanel()`** — per-game clinical readout (reach symmetry, hand path length in metres, peak trunk angle, grasp cycles, save rate)
- **`mocapBadge()`** — source + tracked-joint count: green `KINECT LIVE · 25 JOINTS`, amber `SIMULATOR`, red `NO SIGNAL`
- **`graspChips()`** — per-hand open/closed state with the raw fingertip gap in metres
- **`HandTrail.drawEnvelope()`** — the reach envelope explored this session, with an L/R symmetry percentage

---

## 8. Side selection

Games whose exercise has `uses_side: true` expose **Right / Left / Both**. Neck,
trunk and free-movement games hide the control (`uses_side: false`). The choice
is passed to `/api/session` and also drives which side the simulator animates.

---

## 9. Sessions & reports

Unchanged from the rest of the app. On start, `/api/session` opens a session and
captures a ~1.5 s calibration window ("get in position, face forward"). Every
frame of every joint is appended to a sequential log; on stop it is written to
`reports/joints_<stamp>.csv` alongside the summary CSV, and the session is
recorded through `database.py`.

### Rehab Runner (endless runner)

A Subway-Surfers-style infinite runner steered entirely by posture. It is the
only game in the suite with a **fail state**.

| Movement | Effect | Obstacle it clears |
|---|---|---|
| Lean left / right | change lane | 🚧 red block — must be dodged |
| Jump | hop | green hurdle |
| Squat / knee bend | duck | orange overhead beam |

- **3 hearts.** Colliding costs one heart and grants a ~1.6 s invulnerability
  window with a blink. Losing all three ends the run; a summary is shown and
  the next run starts on its own after 6 s, so the patient never needs a
  keyboard or mouse.
- **Only collisions cost a heart.** Missing a gesture is not punished on its
  own — a slow or partial movement never penalises the patient directly.
- **Discrete gesture windows.** A jump commits a fixed 0.78 s airtime on the
  rising edge and a squat holds for a minimum 0.34 s, so a brief or jerky
  movement still clears the obstacle even if the sensor only catches it for a
  frame or two.
- Speed ramps with distance and is scaled by `GameDiff.speed`; spawn density by
  `GameDiff.spawnRate`. Distance, coins, and per-gesture clear counts (jumps,
  squats, dodges) are surfaced in the telemetry panel.

The runner renders the live tracked skeleton — the patient's real lean and
squat *are* the on-screen feedback. Only the lane slide and the jump arc are
added by the game.

Free Movement and Endless Runner sessions run with **no rep detector**
(`self.detector = None`, see `FREE_MOVEMENT_EXERCISES` in `game_server.py`) —
they log full-body motion and report metrics instead of repetitions:

- **Computed server-side** from the joint log — `arm_symmetry`,
  `com_sway_ml_cm` (medio-lateral centre-of-mass sway),
  `hand_path_left_m` / `hand_path_right_m`.
- **Supplied by the client** in the `/api/session` stop payload — `hits`,
  `accuracy`, `avg_reaction_s`.

---

## 10. Previewing without hardware

`web/preview.html` loads the real `avatar.js` / `fx2.js` / `games.js` against a
synthetic skeleton that mirrors the Python simulator's maths. No Kinect, no
backend, no server. It has a game picker, a motion-speed slider, a grasp toggle
(auto / forced-closed / forced-open) and a difficulty dropdown that
re-initialises the current game so bands can be compared side by side.

Useful for UI work, for demos, and for checking a game renders in every state
without standing in front of a sensor.

---

## 11. Adding a game

1. Add the exercise to `EXERCISES` in `src/exercises.py` (angle fn, comp fn, direction, target, start angle).
2. Add a simulator pattern in `kinect_reader.py::_simulator_loop` **and** register its name in `SIM_PATTERNS`. Overshoot the target.
3. Append a game object to `games.js` and add it to the `GAMES` registry at the bottom.
4. Read `GameDiff` in `init()` so difficulty means something.
5. Use `AVATAR.*` for sizing — don't hard-code a scale.
6. Render in the plane where the motion is unambiguous, and call `planeBadge()`.

### Gotchas worth knowing

These are all bugs that actually shipped here:

- **Never measure a segment against `body_frame()`'s `y_hat` if that segment is the spine.** `y_hat` *is* the normalized `SpineBase → SpineShoulder` vector, so the projection is a tautology returning `0.0` for every pose. This silently broke Sit-Up Booster; `angle_trunk_flexion` now references the calibrated neutral spine, projected through the lateral axis. Pinned by `tests/exercises_test.py::TestTrunkFlexion`.
- **`sweep` exercises need both sides.** One repetition of Neck Rotation = reaching target on the left *and* the right. A game that shows one target at a time trains the wrong movement.
- **`ctx.rotate()` is roll, not yaw.** Rotating a face sprite tips it over sideways; it does not make it look left. Head turn has to be drawn with perspective (disc squash, eye/tuft occlusion).
- **`Sound` lives in `app.js`, which loads *after* `games.js`.** Guard it with `typeof Sound !== "undefined"` so `games.js` stays standalone for `preview.html`.
- **`fx` exposes `confetti()`, not `add()`.**

---

## 12. Rise & Launch — the Sit-to-Stand transfer

Replaced the old Sit-Up Booster. A crunch is a core-strength drill; **sit-to-stand
is a functional transfer** and one of the most used measures of lower-limb
function in physiotherapy (30-second chair stand, five-times sit-to-stand).

### The movement, and why the animation follows it exactly

```
seated  ->  lean forward  ->  hips lift  ->  knees extend  ->  standing
 90°         momentum          off seat       together          ~175°
             transfer
```

`sitToStandFigure()` in `avatar.js` implements this with the **feet planted and
the knee solved by 2-bone IK from the fixed ankle to a travelling hip**. It is
kept as a reusable primitive but is **not drawn in the game** — see "No avatar"
above. Animating
the knee independently would let it drift out of sync with the hip; solving it
is how the real joint behaves. The hips deliberately do not move until the
trunk has begun to lean — rising straight up without that lean is the classic
compensation, so the animation must not present it as normal.

Verified geometry: 90° knee seated → 171° standing, trunk leans 31° before the
hips move, head dips then rises, knee extension monotonic after lift-off.

### Scoring

| | |
|---|---|
| Measured angle | knee extension (hip-knee-ankle vertex) |
| Seated / standing | ~90° / ~175° |
| Direction | `increase`, target 160°, start 100° |
| Compensation | **asymmetric push-off** — >25° difference between knees, or lateral trunk shift |
| Phases | `seated` → `lean forward` → `rising` → `standing`, shown on a rail in-game |

### Normative comparison is a peak, not a range

The knee travels only ~90° during a chair rise. Scoring that against the 180°
knee ROM norm reports **49%** and flags a perfectly normal stand as a red
failure — which is exactly what the first build did. Sit-to-Stand is therefore
registered in `NORM_BASIS_BY_EXERCISE` as a **peak** comparison against 175°
(functional full extension standing), so a complete stand reads ~100%.

The report also gives the **rate** — stands per 30 seconds — because that, not
range of motion, is what the standard chair-stand tests are actually scored on.
