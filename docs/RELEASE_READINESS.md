# Release readiness

An honest assessment of whether this is shippable, what was fixed, and what
still blocks a real-world release.

## Verdict

**Not ready to release as a clinical product.** It is ready to use as a
research / training / patient-engagement tool, provided its scope is stated —
which it now is, in the product itself.

The gap is not polish. It is that the software produces clinical-looking
numbers (range of motion, % of normative, "improving"/"declining") whose
accuracy has never been measured.

## Fixed in this pass

| Issue | Severity | Status |
|---|---|---|
| No statement that this is not a validated medical device | **Critical** | Fixed — `src/intended_use.py`, shown in-app, on every report, at server start, and at `/api/intended-use` |
| Body lock-on fell back to "first body found" on any exception — could silently track a **bystander** instead of the patient | **High** | Fixed — uses the literal joint index; refuses to guess when several bodies have no usable depth |
| A crash mid-session lost the **entire** recording | **High** | Fixed — joint log checkpoints to disk every 5 s; `recoverable_sessions()` lists interrupted runs |
| Movement "smoothness" was an invented score with no literature behind it | **High** | Fixed — replaced with SPARC + LDLJ |
| "≥5° = meaningful" applied to every joint, inside measurement error for most | **High** | Fixed — per-joint MDC, trend labels gated on it |
| ~2,450 lines of dead code implying a Phaser/Three.js engine and a Tkinter entry point | Medium | Moved to `legacy/` with an explanatory README |
| No way to measure the system's own accuracy | **High** | `tools/validate_accuracy.py` — synthetic + Bland-Altman vs goniometer |

Algorithm error is now verified at **0.00°** across knee, elbow and shoulder
(`validate_accuracy.py synthetic`), so any real-world error is sensor error,
not maths.

## Still blocking a clinical release

1. **Measurement accuracy is unverified.** The MDC values quoted are borrowed
   from goniometry. Run `tools/validate_accuracy.py live` on ≥10 subjects on
   the actual hardware and room setup, then update
   `clinical_metrics.MDC_DEG` with the measured values. Until then every
   accuracy figure is inherited, not earned.

2. **Regulatory status.** Software that measures a patient and informs
   treatment decisions is a regulated medical device in most jurisdictions.
   Comparable products (e.g. Rehametrics) are CE-marked with clinical
   validation studies. This has no clearance and no risk file.

3. **Patient data protection.** The database is unencrypted, there is no
   authentication on any endpoint, and patient identifiers appear in session
   notes. Deployment with real patient data needs access control, encryption
   at rest, audit logging and a lawful basis for processing.

4. **No clinical evaluation.** No evidence that using this changes any patient
   outcome. That is a study, not a code change.

5. **Single-sensor dependency.** Kinect V2 is discontinued. A production
   product needs a supported capture device.

## Reasonable next step

Release as an **internal research tool** with the current scope statement,
run the accuracy validation, and use the results to decide whether the
measurement is good enough to pursue clinical claims at all. That answer
should come before any further feature work.
