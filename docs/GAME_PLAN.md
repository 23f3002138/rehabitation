# Rehabilitation Games Plan (Rehametrics-style)

> ## ⚠️ STATUS: ORIGINAL PLAN — SUPERSEDED
>
> This is the **pre-implementation design document**, kept for rationale and
> history. Several decisions below changed during the build. For what is
> actually shipped and running, see **[`GAMES.md`](GAMES.md)**.
>
> | Planned here | Actually shipped |
> |---|---|
> | WebSocket (`websockets` lib) | **Server-Sent Events** — `GET /stream`, 30 Hz JSON, in `game_server.py` |
> | Phaser 3 | **Plain Canvas 2D** — no engine, no CDN, no build step |
> | Goal Keeper = Hip Abduction | Goalkeeper = **Free Movement** (bimanual hand reach) |
> | Balloon Lift (Shoulder Flexion) | Replaced by **Balloon Popping** (Free Movement) |
> | Windshield Wiper (Hip Rotation) | Not shipped |
> | Bobblehead Garden (Neck Flexion) | Shipped as **Woodpecker** |
> | 10 games | **11 games** (+ Sit-Up Booster, Monster Blaster) |
>
> The core principle below **did hold**: the Python engine remains the single
> source of truth, and games are pure renderers that cannot fake a rep.

Goal: browser-based (JavaScript) exercise games driven by the existing Python
Kinect engine. The Python engine remains the single source of truth for angles,
movement-plane gating, rep validation, and reports — games can never fake a rep.

## 1. Architecture

```
Kinect V2 ──> Python engine (existing)                    Browser (JS)
              kinect_reader.py  ── joints 30fps ──┐
              exercises.py      ── live angle ────┤   WebSocket    Phaser 3 /
              exercise_detector ── rep events ────┼──  (JSON) ──>  Canvas game
              database.py       <── session save ─┘               + skeleton
                                                                   overlay
```

- New module `src/game_server.py`: a WebSocket server (`websockets` lib) inside
  the existing app. Streams one JSON packet per frame:
  `{joints: {id:[x,y,z]}, angle, state, repCount, validReps, discarded,
    feedback, warning, exercise, side}`
- Games send back only `{event:"start"|"stop", exercise, target}` — all
  validation stays in Python.
- Any future Unity client can connect to the same socket.

## 2. Game catalog — one mechanic per exercise

| # | Exercise | Game | Mechanic (driven by validated angle) |
|---|----------|------|--------------------------------------|
| 1 | Elbow Flexion–Extension | **Apple Pick & Drop** | Bend elbow to pick an apple near the shoulder, extend to drop it in a basket. 1 valid rep = 1 apple. |
| 2 | Knee Flexion–Extension | **Pedal Power** | Each valid knee bend pumps a bicycle/generator; lights turn on progressively. |
| 3 | Shoulder Flexion–Extension | **Balloon Lift** | A balloon rises with the arm angle; reach target altitude (target angle) to pop stars. Trunk lean deflates it. |
| 4 | Shoulder Abduction–Adduction | **Wing Flight** | A bird's wing follows the abduction angle; keep rhythm to fly through rings. Shoulder hiking triggers turbulence. |
| 5 | Hip Flexion–Extension | **Step Climber** | Each valid hip raise climbs one stair; reach the summit flag. |
| 6 | Hip Abduction–Adduction | **Goal Keeper** | Slide a keeper sideways with leg abduction to block incoming balls. |
| 7 | Hip Int/Ext Rotation (seated) | **Windshield Wiper** | Seated shank swing wipes rain off a windshield; full sweep clears the screen. |
| 8 | Neck Flexion–Extension | **Bobblehead Garden** | Nod to water flowers below / look up to catch sun rays above. |
| 9 | Neck Lateral Flexion | **Metronome** | Tilt head side to side to keep a metronome ticking with a song. |
| 10 | Neck Rotation | **Owl Watch** | Rotate head fully side-to-side to spot mice appearing at screen edges (sweep = 1 rep, matching the engine). |

Common to all games:
- Rep counter, ROM bar, and feedback text come directly from the engine packet.
- Discarded reps (wrong movement) show a red flash + the engine's message.
- Game score = f(valid reps, ROM %, smoothness) — never client-computed reps.

## 3. Report integrity

- Sessions started from a game still run through `ExerciseDetector` and are
  saved by `database.py` with the same CSV export (reps, ROM, velocity,
  acceleration, smoothness, compensated, discarded).
- Add `game_name` and `score` columns to the sessions table.
- Score formula (transparent, shown in report):
  `score = validReps * 10 + ROM% * 0.5 + smoothness * 20 - discarded * 5`

## 4. Technology choices

- **Phaser 3** (2D game framework, CDN, no build step) for games 1–9.
- Plain Canvas for the skeleton overlay/debug view.
- `websockets` Python package for the bridge (pip install websockets).
- No Unity needed for this catalog. Unity becomes worthwhile only for a 3D
  mirrored avatar; the WebSocket protocol above would feed it unchanged.

## 5. Build order (suggested)

1. `game_server.py` bridge + browser skeleton viewer (proves the pipeline).
2. Game 3 Balloon Lift (shoulder flexion — the exercise that already works best).
3. Games 1, 4 (elbow, abduction) — same pattern, different mechanic.
4. Lower-limb games 2, 5, 6, 7 (need full-body framing guidance on screen).
5. Neck games 8, 9, 10.
6. Score column + game results in the Therapist Dashboard.

## 6. Open decisions

- Language of game UI text (English / Telugu / bilingual?).
- Session flow: therapist picks exercise+target in the Python GUI and the game
  auto-follows, or game menu drives the engine? (Recommended: therapist GUI
  drives; game auto-follows — safer clinically.)
- Fullscreen kiosk mode vs windowed browser.
