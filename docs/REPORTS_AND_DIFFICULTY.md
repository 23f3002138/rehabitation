# Difficulty levels + Doctor reports

---

## Clinical accuracy — what a doctor can actually act on

Two measures in the report were not defensible and have been replaced.

### Movement smoothness: SPARC + log dimensionless jerk

The old `smoothness` was a home-grown 0–1 score with no literature behind it —
no normative range, no reliability figure, nothing to compare against. It is
replaced by the two metrics a 2024 systematic evaluation found to be the only
ones with **excellent reliability (ICC > 0.9) and low measurement error
(CV < 10%)** for upper-limb reaching in subacute stroke:

| Metric | Domain | Responds to | Why both |
|---|---|---|---|
| **SPARC** | frequency | movement straightness | **Duration-independent** — a patient who simply moves slower is not scored as less coordinated |
| **LDLJ** | time | movement duration | Answers a different question, so the pair is more informative than either alone |

Both are dimensionless and negative; closer to zero is smoother. Validated
against analytically-known signals: an ideal minimum-jerk reach scores
**−1.39** (published healthy ≈ −1.4), four sub-movements **−3.04**, a 6 Hz
tremor **−3.05**. Sensor noise does *not* move SPARC (a 10 Hz cut-off rejects
it), and halving the movement speed changes it by 0.01.

Computed **per repetition**, not per session, because a session contains rests
between reps and those gaps are not part of the movement.

### Minimal detectable change, per joint

The report used to call any change ≥5° "meaningful" for every joint. That is
not what the evidence says, and it matters: goniometric measurement error
alone is 5–10°, so a 5° shoulder change reported as improvement is telling a
clinician something the measurement cannot support.

| Joint | MDC | Source |
|---|---|---|
| Shoulder | 8.0° | ≥8° needed for 90% confidence the change is not measurement error |
| Knee flexion | 6.3° | smartphone goniometry MDC |
| Elbow / hip | 5.0–6.0° | general goniometry band (5–10°) |
| Cervical / trunk | 7.0–8.0° | upper end of the band |

Trend labels are now gated on this: a change inside ±MDC reads **stable**, and
the session-over-session chart draws the MDC as a **shaded band** around the
first session. A line that stays inside the band is explicitly labelled *"not
a demonstrable change"* — which is the single most important thing to stop a
clinician over-reading a noisy trend.

---

## Per-session clinical report (`src/session_report.py`)

Every session now writes a **printable clinical report** the moment it stops:

```
reports/report_<stamp>.html     ← the doctor-facing document
reports/exercise_<stamp>.csv    ← the analysable data behind it
reports/joints_<stamp>.csv      ← full raw skeleton (unchanged, source data)
```

Reach it from **Reports → Clinical report → 📄 Report**, or straight from the
session-complete overlay. It is a single self-contained HTML file — no CDN, no
JS libraries, no images — so it opens on any clinic PC, prints correctly, and
saves to PDF from the browser.

### What it contains

| Section | Why it's there |
|---|---|
| **What was measured** | Plain-language definition of exactly what the reported angle is, plus whether higher or lower is better for this movement |
| **Key results** | Direction-aware achievement, active ROM, valid/total reps, % of AAOS normative, duration |
| **Joint angle over time** | Inline SVG trace with every validated rep marked and numbered, the prescribed target line, and the session peak |
| **Joint tracking quality** | Per-joint visibility, split into *primary* (forms the angle) and *supporting* (reference frame / compensation) |
| **Repetition breakdown** | Per-rep peak, ROM, peak velocity, smoothness and form errors — shows consistency and fatigue |
| **Compensation & form events** | Trunk lean / shoulder hiking with timestamps, collapsed into distinct events |
| **Interpretation** | Hedged plain-language statements. Reports what was measured and how far to trust it; never diagnoses |

### Two report types — one per game, all 12 covered

Eight games measure a joint angle. Four (Balloon Popping, Goalkeeper, Monster
Blaster, Rehab Runner) do not — they are whole-body activity tasks. Running
those through the angle report produced an empty chart and a "nothing
measurable" conclusion, which made a perfectly valid session look like a failed
one. They now get their own report.

| Game | Report | Chart |
|---|---|---|
| Apple Pick, Pedal Power, Wing Flight, Step Climber, Woodpecker, Metronome, Owl Watch, Sit-Up Booster | **Exercise Session Report** | angle vs time, reps marked |
| Balloon Popping, Goalkeeper, Monster Blaster | **Whole-Body Activity Report** | reach envelope per hand, to scale |
| Rehab Runner | **Whole-Body Activity Report** | trunk-lean trace with lane thresholds |

The whole-body report measures what those tasks actually train:

- **Hand path length** per side, in metres
- **Limb Symmetry Index** (≥90% is the usual threshold) — flags one-sided use
- **Reach envelope** — the workspace each hand explored, width × height in metres
- **Overhead reaching** — % of frames each hand was above shoulder height
- **Medio-lateral CoM sway** — postural control during the task
- **Gesture counts** (runner) — jumps, squats and trunk-lean transitions, counted
  on rising edges so a held squat is one movement, not sixty

The chart is chosen by task, not by whatever data happens to exist: the runner
is a trunk-control task so it gets the lean trace; the reaching games get the
reach envelope, because lean is incidental there.

### Only the joints that measure the exercise

Driven by `exercises.measurement_joints()`. A knee report shows hip, knee and
ankle (primary) plus the spine and pelvis (supporting) — and **not** the neck,
wrists or elbows. The per-exercise CSV has exactly the same columns.

### Direction-aware results — this is the important part

A naive report takes `max(angle)` and is **wrong for half the exercise
catalogue**. Elbow and knee flexion are `decrease` exercises: the angle starts
at ~180° with the limb straight and the achievement is how far it comes *down*.
Reporting the maximum would tell a clinician the patient reached 180° and
"exceeded" a 50° target, when 180° is simply lying still.

| Direction | Reported achievement | Compared to normative as |
|---|---|---|
| `decrease` (elbow, knee) | deepest flexion angle | full active ROM |
| `increase` (shoulder, hip, trunk) | peak angle | full active ROM |
| `bidirectional` / `sweep` (neck) | largest deviation **per side** | per-side value |

The per-side rule matters too: AAOS quotes 60° of neck rotation *each way*, so
comparing the 140° both-sides total against it reads as 233% and looks
superhuman. Both behaviours are pinned by `tests/session_report_test.py`.

### Measurement confidence

Each joint is graded on how many frames it was actually visible (≥95% good,
≥80% fair, below that poor). If any required joint drops below the fair
threshold the report leads with a **LOW confidence** banner telling the
clinician to re-position the sensor and repeat before acting on the numbers.
A clean-looking angle derived from a joint that vanished for a third of the
session is worse than no number at all.

### Why the raw coordinate CSV was unreadable

The original `joints_<stamp>.csv` is *long format*: one row per joint per
frame. A 32-second session produced **20,223 rows for 963 frames** — every
timestamp repeated 21 times — and carried **no angle column at all**. There was
nothing a person could read or plot.

`exercise_<stamp>.csv` is the analysable form: one row per frame, ~25× fewer
rows, angle first.

```
frame, time_s, angle_deg, rep_no, phase, req_joints_tracked, warning,
R.Hip_x_m, R.Hip_y_m, R.Hip_z_m, R.Knee_x_m, ...
```

It also carries a comment header naming the exercise, the target, the angle
definition, and which joints are primary vs supporting. The raw log is kept
unchanged as the full-fidelity source.

---

## Difficulty (Slow / Medium / High)

The game controls now have a **Slow / Medium / High** selector (the old
Easy/Normal/Hard, relabelled and wired). It scales the prescribed range-of-motion
target the patient must reach, clamped to the joint's normative maximum (AAOS):

| Difficulty | Target ROM | For |
|-----------|-----------|-----|
| Slow   | 70% of prescribed | early rehab, frail/geriatric, high pain |
| Medium | 100% (prescribed) | standard |
| High   | 115%, capped at joint norm | advanced / late-stage |

Example — Shoulder Flexion (prescribed 120°): Slow → 84°, Medium → 120°, High →
138° (norm 180°). The difficulty is stored with every session and shown in the
report. It flows through `/api/session` → the engine's rep validation → the DB.

*(The UI dropdown reads **Slow / Medium / Hard**; `DIFFICULTY_ALIAS` in
`game_server.py` maps `hard → high`, `easy → slow`, `normal → medium`, so the
labels and the internal band names stay in step.)*

## Difficulty also changes the games themselves

Scaling the ROM target is only the *clinical* half. The *gameplay* half lives in
`GameDiff` (`web/fx2.js`) and makes the three bands genuinely different to play —
before this existed, difficulty changed the prescribed angle but nothing on
screen.

| Knob | Slow | Medium | Hard | Drives |
|---|---|---|---|---|
| `speed` | 0.62 | 1.00 | 1.55 | projectile / drift / animation rate |
| `spawnRate` | 0.60 | 1.00 | 1.60 | respawn delay, shot spread |
| `targetScale` | 1.28 | 1.00 | 0.76 | balloon / monster size |
| `tolerance` | 1.45 | 1.00 | 0.72 | hit radius, sweep threshold |
| `toughness` | 0.60 | 1.00 | 1.70 | enemy HP, goal counts, altitude per rep |
| `targetCount` | 3 | 5 | 7 | simultaneous targets |

Concretely: Balloon Popping puts 3 large balloons on screen at Slow and 7 small
fast ones at Hard; Monster Blaster goes from 3 monsters at 60 HP to 7 at 170 HP
(so the fist must stay closed far longer — grasp endurance); Step Climber needs
6 stairs to summit at Slow and 17 at Hard.

A level ramp of +6% per level layers on top, so a long session tightens
gradually without jumping a whole band. The active band is shown on every game
stage by `GameDiff.badge()`. See [`GAMES.md`](GAMES.md) §4 for detail.

## Doctor report

Open **📄 Clinical Report (PDF)** from the Reports tab, or go to
`http://localhost:8765/report.html`. Pick a patient; the report is generated from
their sessions. It's a clean, printable clinical document (light theme) with:

- **Range of motion over time** — first vs latest vs best AROM per exercise, the
  change in degrees and %, and **% of the AAOS normative** value for that joint,
  with a per-session ROM sparkline.
- **Trend** — improving / stable / declining (≥5° = meaningful change), computed on
  the dominant side so left/right sessions aren't mixed.
- **Reps, speed & smoothness** — valid-rep %, peak velocity, movement smoothness.
- **Left/right symmetry** — Limb Symmetry Index; flagged if below the 90% target.
- **Compensation** — trunk lean / shoulder hiking counts from the engine.
- **Plain-language interpretation** per exercise, plus an overall summary.
- **Export**: 🖨 Print / Save PDF (browser print) and ⬇ CSV.

Clinical references: normative ROM = AAOS; symmetry target = LSI ≥ 90%. The report
supports — it does not replace — clinical judgement.

## Other

- `REHAB_DB=<path>` env var lets you point the server at a specific database
  (handy for testing or per-clinic databases).
