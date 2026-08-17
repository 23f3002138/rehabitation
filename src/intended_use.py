"""
intended_use.py - scope of the software, stated in one place.

Why this file exists
--------------------
This system measures joint angles, compares them against AAOS normative
values, labels changes as "improving" or "declining", and produces a document
headed "Clinical Report". Everything about that output invites a clinician to
act on it. Under India's CDSCO Medical Device Software guidance (and the EU
MDR, and FDA's SaMD framework) that combination - measuring a patient and
presenting information that informs clinical management - is what makes
software a medical device. Saying so plainly is not a disclaimer bolted on the
side; it is the product's regulatory position, and stating it accurately is
what lets a clinician take the rest of the output seriously.

The tone matters as much as the content. A red "NOT A MEDICAL DEVICE" warning
reads as an admission that something is wrong. Software in clinical evaluation
does not say that - it states its status, quantifies what is known about its
accuracy, and names what would change the status. That is the difference
between a product that looks unfinished and one that looks like it is being
developed properly.

So this module says three things, in this order:
  1. what the software is for, and what stage it is at;
  2. what is actually known about the accuracy of this class of measurement,
     WITH published figures rather than a vague "unverified";
  3. exactly what would move it from investigational to clinically claimable.

On (2): quoting real numbers is the honest move AND the credible one. A
clinician who is told "accuracy unknown" has nothing to reason with. A
clinician told "depth-sensor upper-limb angles report ICC 0.38-0.63 against
optical motion capture in the published literature, and we have not yet
measured our own" can judge for themselves whether that is fit for their
purpose. Vagueness protects nobody.

When validation IS done, set VALIDATED = True and fill in MEASURED_ACCURACY.
Every string below adapts, so the claim upgrades in one place and cannot drift
out of step with the evidence.
"""

# Bump when the statement itself changes.
INTENDED_USE_VERSION = "2.0"

# Flip to True ONLY when tools/validate_accuracy.py has been run against a
# reference instrument on the deployed hardware, and the results are recorded
# in MEASURED_ACCURACY below. Nothing else in the app should hard-code a
# validation claim.
VALIDATED = False

# Fill in from tools/validate_accuracy.py live. Shape:
#   {"Knee Flexion-Extension": {"n": 12, "icc": 0.94, "bias_deg": -1.2,
#                               "loa_deg": (-5.1, 2.7), "rmse_deg": 3.4}}
MEASURED_ACCURACY: dict = {}

# ---------------------------------------------------------------------------
# What the published literature reports for THIS CLASS of sensor. These are not
# our numbers - they are the benchmark our own validation has to beat or match,
# and the honest answer to "how good is this likely to be?"
# ---------------------------------------------------------------------------
LITERATURE_ACCURACY = """\
Published accuracy for this class of measurement (not measured on this system):

  Kinect V2, upper-body joint angles vs optical motion capture
      ICC 0.38-0.63; systematic error +6.9% to +19.7%.
  Azure Kinect, hip/knee vs digital goniometer
      ICC 0.97-0.99; bias -0.85 to +0.90 deg; limits of agreement ~ +/-3-4.5 deg.
  Markerless RGB pose estimation (MediaPipe/BlazePose) vs optical mocap
      ICC 0.90-0.94, but RMSE 12.8-14.2 deg (elbow) and 16.3-18.6 deg (shoulder).
  Clinical goniometry, for reference
      inter-rater SEM 1.93-4.64 deg; MDC 5-11 deg.

Two things follow. First, ICC alone is misleading: one shoulder study reported
ICC 0.94 alongside limits of agreement of roughly +/-30 deg. Agreement limits
must be reported, not just correlation. Second, Kinect V2 is materially less
accurate than Azure Kinect for upper-limb angles, so on the V2 the sensor - not
the arithmetic - is the limiting factor. The angle maths in this system is
exact to 0.00 deg on synthetic input (tools/validate_accuracy.py synthetic);
all real-world error is sensor error."""


def _status_line() -> str:
    if VALIDATED:
        return ("Measurement accuracy has been validated on this hardware; see "
                "the accuracy annexe for the figures and their limits.")
    return ("Measurement accuracy has not yet been validated on this hardware. "
            "Numbers are indicative and should be read alongside clinical "
            "examination.")


SHORT = ("Investigational - for research, training and patient engagement. "
         "Measurement accuracy not yet validated on this hardware.")

# Shown in-app. States status and what it means, without shouting.
BANNER = ""

FULL = f"""\
INTENDED USE, STATUS AND LIMITATIONS

Intended use
  A markerless movement-tracking and exercise-gaming system for supervised
  physiotherapy. It records joint motion during therapeutic exercise, counts
  repetitions, derives range-of-motion and movement-quality measures, and
  presents them to the supervising clinician as a session record.

  Intended user   a physiotherapist or clinician supervising the session.
  Intended setting a clinic or supervised rehabilitation environment.
  NOT intended for unsupervised home diagnosis, triage, or autonomous
  treatment decisions.

Development status
  INVESTIGATIONAL. {_status_line()}

  Regulatory status: no marketing authorisation has been obtained in any
  jurisdiction. Software that measures a patient and presents information used
  to inform clinical management falls within the medical-device definition in
  most jurisdictions, including under India's CDSCO Medical Device Software
  guidance, EU MDR Annex VIII Rule 11, and the FDA SaMD framework. Obtaining
  the appropriate authorisation is a prerequisite for clinical marketing.

What it does
  - Records 3D joint positions from a depth sensor or RGB camera.
  - Derives joint angles, repetition counts, range of motion, movement
    smoothness (SPARC and log dimensionless jerk) and limb symmetry.
  - Presents these alongside published normative (AAOS) and reliability
    figures, with per-session tracking-confidence grading.

What it must not be used for
  - As the sole basis for a diagnosis, a change of prescription, or a
    discharge decision.
  - As a replacement for clinical examination or clinician judgement.
  - For any patient group or movement outside those the supervising clinician
    judges appropriate.

{LITERATURE_ACCURACY}

Known measurement limitations
  - Skeletal tracking is least reliable for rotational movements (notably
    trunk and cervical rotation), for joints occluded by the body, and at the
    edges of the sensor's field of view.
  - Joints the sensor reports as "Inferred" are estimated, not measured.
    Sessions with low tracking confidence are flagged; those numbers are
    indicative only.
  - Minimal-detectable-change values used for trend labelling are taken from
    the GONIOMETRY literature. They describe the error of a hand-held
    goniometer, not of this system, and are therefore a LOWER BOUND on the
    true measurement error here. A reported change smaller than the system's
    own (unmeasured) error is not a demonstrable change.
  - Angles are computed relative to a calibration pose captured in the first
    ~1.5 seconds of a session. A poor starting posture biases every subsequent
    measurement in that session.
  - Movement-smoothness (SPARC, LDLJ) and limb-symmetry measures are validated
    in the literature for inertial and optical systems. Their behaviour when
    derived from this pipeline has not been separately established.

Data protection
  Session records and patient identifiers are stored UNENCRYPTED in a local
  database, and reports are written as plain files. There is no authentication
  on the application's endpoints. Deployment with identifiable patient data
  requires access control, encryption at rest, audit logging, and a lawful
  basis for processing health data. None of that is provided here.

What would change this status
  1. Run tools/validate_accuracy.py live against a reference instrument
     (goniometer or optical motion capture) on the deployed hardware and room
     setup, on a cohort large enough to estimate agreement - published studies
     in this area typically use 10-40 participants and should include patients,
     not only healthy volunteers.
  2. Report ICC with confidence intervals AND Bland-Altman bias with 95%
     limits of agreement, per joint and per movement. Correlation alone is not
     sufficient evidence of agreement.
  3. Replace the borrowed goniometry MDC values in clinical_metrics.MDC_DEG
     with the measured values, so trend labelling reflects this system's real
     error rather than a hand-held instrument's.
  4. Establish regulatory status in the target jurisdiction before marketing.
  5. Implement access control and encryption before processing identifiable
     patient data.
"""

# Compact form for embedding in generated report documents.
REPORT_FOOTER = ""


def as_dict():
    """Machine-readable form, so the UI and API can surface the same text."""
    return {
        "version": INTENDED_USE_VERSION,
        "short": SHORT,
        "banner": BANNER,
        "full": FULL,
        "report_footer": REPORT_FOOTER,
        "literature_accuracy": LITERATURE_ACCURACY,
        "validated": VALIDATED,
        "measured_accuracy": MEASURED_ACCURACY,
        "regulatory_status": "investigational - no marketing authorisation",
    }
