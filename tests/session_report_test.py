"""Tests for the per-session clinical report."""
import os
import sys
import csv
import math
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import exercises as EX
import session_report as SR


def make_logs(exercise, side, angles, joints_per_frame=None, warnings=None):
    """Synthesise frame_log + joint_log for a run of angles."""
    frame_log, joint_log = [], []
    req = EX.required_joints(exercise, side)
    for i, a in enumerate(angles):
        t = round(i / 30.0, 3)
        present = joints_per_frame(i) if joints_per_frame else {
            EX.JOINT_STREAM_NAMES[j]: (0.1 * i, 0.2, 2.0) for j in req
        }
        frame_log.append({
            "seq": i, "t": t, "angle": a,
            "reps": 0, "state": "READY",
            "warning": (warnings(i) if warnings else ""),
            "compensated": False,
            "req_tracked": sum(1 for j in req
                               if EX.JOINT_STREAM_NAMES.get(j) in present),
            "req_total": len(req), "n_joints": len(present),
        })
        for name, (x, y, z) in present.items():
            joint_log.append((i, t, name, x, y, z))
    return frame_log, joint_log


class TestDirectionAwareAnalysis(unittest.TestCase):
    """The single most dangerous failure mode: reporting the resting position
    as an achievement."""

    def test_decrease_exercise_reports_deepest_flexion_not_max(self):
        # Elbow: starts straight at 180, bends to 45. A naive max() would
        # report 180 and claim a 50 deg target was "exceeded".
        angles = [180 - 135 * (0.5 - 0.5 * math.cos(i / 30.0)) for i in range(200)]
        fl, jl = make_logs("Elbow Flexion-Extension", "Right", angles)
        a = SR.analyse({"exercise": "Elbow Flexion-Extension", "side": "Right",
                        "target": 50}, fl, jl, [])
        self.assertEqual(a["direction"], "decrease")
        self.assertLess(a["achieved"], 60, "must report the deepest flexion")
        self.assertNotAlmostEqual(a["achieved"], 180, places=0)
        self.assertIn("flexion", a["achieved_label"].lower())

    def test_decrease_target_met_when_angle_goes_low_enough(self):
        angles = [180.0] * 20 + [45.0] * 20
        fl, jl = make_logs("Elbow Flexion-Extension", "Right", angles)
        a = SR.analyse({"exercise": "Elbow Flexion-Extension", "side": "Right",
                        "target": 50}, fl, jl, [])
        self.assertTrue(a["met_target"])

    def test_decrease_target_missed_when_not_bent_far_enough(self):
        angles = [180.0] * 20 + [95.0] * 20
        fl, jl = make_logs("Elbow Flexion-Extension", "Right", angles)
        a = SR.analyse({"exercise": "Elbow Flexion-Extension", "side": "Right",
                        "target": 50}, fl, jl, [])
        self.assertFalse(a["met_target"])
        txt = " ".join(t for _k, t in SR.interpret(a))
        self.assertIn("short of", txt)

    def test_increase_exercise_reports_peak(self):
        angles = [5 + 130 * (0.5 - 0.5 * math.cos(i / 30.0)) for i in range(200)]
        fl, jl = make_logs("Shoulder Abduction-Adduction", "Right", angles)
        a = SR.analyse({"exercise": "Shoulder Abduction-Adduction", "side": "Right",
                        "target": 120}, fl, jl, [])
        self.assertEqual(a["direction"], "increase")
        self.assertGreater(a["achieved"], 120)
        self.assertTrue(a["met_target"])

    def test_sweep_requires_both_sides(self):
        one_way = [70 * math.sin(min(i, 47) / 30.0) for i in range(120)]
        fl, jl = make_logs("Neck Rotation", None, one_way)
        a = SR.analyse({"exercise": "Neck Rotation", "side": "Right",
                        "target": 55}, fl, jl, [])
        self.assertIn(a["direction"], ("sweep", "bidirectional"))
        self.assertFalse(a["met_target"],
                         "reaching target on one side only must not pass a sweep")

        both = [70 * math.sin(i / 30.0) for i in range(200)]
        fl, jl = make_logs("Neck Rotation", None, both)
        a2 = SR.analyse({"exercise": "Neck Rotation", "side": "Right",
                         "target": 55}, fl, jl, [])
        self.assertTrue(a2["met_target"])

    def test_normative_for_sweep_uses_per_side_not_total(self):
        """AAOS neck rotation is 60 deg PER SIDE. Comparing the both-sides
        total (140 deg) against it reads as 233% and looks superhuman."""
        angles = [70 * math.sin(i / 30.0) for i in range(200)]
        fl, jl = make_logs("Neck Rotation", None, angles)
        a = SR.analyse({"exercise": "Neck Rotation", "side": "Right",
                        "target": 55}, fl, jl, [])
        self.assertEqual(a["norm_note"], "per side")
        self.assertLess(a["pct_normative"], 150,
                        "per-side comparison must not double-count the sweep")
        self.assertGreater(a["pct_normative"], 100)


class TestSitToStandReport(unittest.TestCase):
    def test_normative_compares_peak_extension_not_range(self):
        """A chair rise travels ~90 deg of knee movement. Scoring that against
        a 180 deg knee ROM norm reports ~49% and flags a perfectly normal
        stand as a red failure — the question is whether they reached full
        extension at the top."""
        angles = [90 + 85 * (0.5 - 0.5 * math.cos(i / 25.0)) for i in range(160)]
        fl, jl = make_logs("Sit-to-Stand", "Right", angles)
        a = SR.analyse({"exercise": "Sit-to-Stand", "side": "Right",
                        "target": 160}, fl, jl, [])
        self.assertEqual(a["norm_note"], "full extension")
        self.assertGreater(a["pct_normative"], 90,
                           "a full stand must not read as a ~50% failure")
        self.assertTrue(a["met_target"])

    def test_other_exercises_still_compare_range(self):
        angles = [5 + 100 * (0.5 - 0.5 * math.cos(i / 25.0)) for i in range(160)]
        fl, jl = make_logs("Hip Flexion-Extension", "Right", angles)
        a = SR.analyse({"exercise": "Hip Flexion-Extension", "side": "Right",
                        "target": 80}, fl, jl, [])
        self.assertEqual(a["norm_note"], "full range")

    def test_chair_stand_rate_is_reported(self):
        angles = [90 + 85 * (0.5 - 0.5 * math.cos(i / 25.0)) for i in range(300)]
        fl, jl = make_logs("Sit-to-Stand", "Right", angles)
        reps = [{"rep_number": i + 1, "max_angle": 174, "min_angle": 90, "rom": 84,
                 "peak_velocity": 40, "smoothness": 0.9, "errors": [],
                 "is_successful": True, "is_compensated": False} for i in range(5)]
        a = SR.analyse({"exercise": "Sit-to-Stand", "side": "Right",
                        "target": 160}, fl, jl, reps)
        txt = " ".join(t for _k, t in SR.interpret(a))
        self.assertIn("in 30 seconds", txt)
        self.assertIn("chair stand", txt.lower())


class TestJointFiltering(unittest.TestCase):
    def test_only_relevant_joints_are_reported(self):
        angles = [180 - i for i in range(60)]
        fl, jl = make_logs("Knee Flexion-Extension", "Right", angles)
        q = SR.joint_tracking_quality(jl, "Knee Flexion-Extension", "Right")
        names = {r["joint"] for r in q}
        self.assertTrue({"R.Hip", "R.Knee", "R.Ankle"} <= names)
        for irrelevant in ("Head", "Neck", "L.Wrist", "R.Wrist", "R.Elbow"):
            self.assertNotIn(irrelevant, names,
                             f"{irrelevant} is not part of a knee measurement")

    def test_primary_vs_supporting_split(self):
        q = SR.joint_tracking_quality(
            make_logs("Knee Flexion-Extension", "Right", [90] * 10)[1],
            "Knee Flexion-Extension", "Right")
        primary = {r["joint"] for r in q if r["role"] == "primary"}
        self.assertEqual(primary, {"R.Hip", "R.Knee", "R.Ankle"})

    def test_left_side_maps_to_left_joints(self):
        q = SR.joint_tracking_quality(
            make_logs("Elbow Flexion-Extension", "Left", [90] * 10)[1],
            "Elbow Flexion-Extension", "Left")
        primary = {r["joint"] for r in q if r["role"] == "primary"}
        self.assertEqual(primary, {"L.Shoulder", "L.Elbow", "L.Wrist"})

    def test_stream_names_differ_from_display_names(self):
        """Report code must join the log on stream names. If these two ever
        collapse into one, the CSV silently loses every side-specific joint."""
        p, _ = EX.measurement_joint_names("Elbow Flexion-Extension", "Right")
        stream, display = p[0]
        self.assertEqual(stream, "ShoulderRight")
        self.assertEqual(display, "R.Shoulder")

    def test_dropout_is_graded(self):
        req = EX.required_joints("Knee Flexion-Extension", "Right")
        names = [EX.JOINT_STREAM_NAMES[j] for j in req]

        def sparse(i):
            out = {n: (0.0, 0.0, 2.0) for n in names}
            if i % 2 == 0:                       # knee visible half the time
                out.pop("KneeRight", None)
            return out

        fl, jl = make_logs("Knee Flexion-Extension", "Right",
                           [90] * 100, joints_per_frame=sparse)
        q = {r["joint"]: r for r in
             SR.joint_tracking_quality(jl, "Knee Flexion-Extension", "Right")}
        self.assertEqual(q["R.Knee"]["grade"], "poor")
        self.assertEqual(q["R.Hip"]["grade"], "good")

        a = SR.analyse({"exercise": "Knee Flexion-Extension", "side": "Right",
                        "target": 90}, fl, jl, [])
        txt = " ".join(t for _k, t in SR.interpret(a))
        self.assertIn("LOW", txt, "poor tracking must be called out in the report")


class TestEventsAndChart(unittest.TestCase):
    def test_compensation_events_are_collapsed(self):
        """A 2 second lean is one event, not sixty."""
        fl, jl = make_logs("Hip Flexion-Extension", "Right", [40] * 90,
                           warnings=lambda i: "Trunk lean detected" if 20 <= i < 80 else "")
        ev = SR.compensation_events(fl)
        self.assertEqual(len(ev), 1)
        self.assertGreater(ev[0]["duration_s"], 1.0)

    def test_rep_markers_track_the_counter(self):
        fl, jl = make_logs("Hip Flexion-Extension", "Right", [40] * 60)
        for i, r in enumerate(fl):
            r["reps"] = i // 20
        self.assertEqual([m["n"] for m in SR.rep_markers(fl)], [1, 2])

    def test_chart_is_inline_svg_with_no_dependencies(self):
        angles = [5 + 100 * (0.5 - 0.5 * math.cos(i / 20.0)) for i in range(120)]
        fl, jl = make_logs("Hip Flexion-Extension", "Right", angles)
        a = SR.analyse({"exercise": "Hip Flexion-Extension", "side": "Right",
                        "target": 80}, fl, jl, [])
        svg = SR.angle_chart_svg(a)
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("<polyline", svg)
        # No network resources. (xmlns="http://www.w3.org/2000/svg" is the
        # required XML namespace declaration, not a fetch, so it is allowed.)
        for load in ("<script", "<image", "src=", "@import", "url("):
            self.assertNotIn(load, svg)

    def test_axis_labels_are_distinct_on_short_sessions(self):
        """With integer-second ticks a 4 s session renders 0s,1s,1s,2s,3s,3s,4s
        — duplicated labels that look like a rendering fault."""
        angles = [50.0 + i * 0.1 for i in range(120)]   # 4 s at 30 fps
        fl, jl = make_logs("Hip Flexion-Extension", "Right", angles)
        a = SR.analyse({"exercise": "Hip Flexion-Extension", "side": "Right",
                        "target": 80}, fl, jl, [])
        import re
        labels = re.findall(r'class="ax">([\d.]+)s</text>', SR.angle_chart_svg(a))
        self.assertEqual(len(labels), len(set(labels)),
                         f"duplicate time labels: {labels}")

    def test_empty_session_does_not_crash(self):
        a = SR.analyse({"exercise": "Hip Flexion-Extension", "side": "Right",
                        "target": 80}, [], [], [])
        self.assertEqual(a["angles"], [])
        self.assertIn("<div", SR.angle_chart_svg(a))
        notes = SR.interpret(a)
        self.assertTrue(any("No angle" in t for _k, t in notes))


class TestOutputs(unittest.TestCase):
    def test_build_writes_report_and_csv(self):
        angles = [180 - 130 * (0.5 - 0.5 * math.cos(i / 25.0)) for i in range(150)]
        fl, jl = make_logs("Elbow Flexion-Extension", "Right", angles)
        session = {"exercise": "Elbow Flexion-Extension", "side": "Right",
                   "target": 50, "patient": "Test Patient"}
        with tempfile.TemporaryDirectory() as d:
            out = SR.build(session, fl, jl, [], d, "TESTSTAMP")
            hp = os.path.join(d, out["html"])
            cp = os.path.join(d, out["csv"])
            self.assertTrue(os.path.isfile(hp))
            self.assertTrue(os.path.isfile(cp))

            html = open(hp, encoding="utf-8").read()
            self.assertTrue(html.startswith("<!DOCTYPE html>"))
            self.assertNotIn('src="http', html)      # fully offline
            self.assertNotIn('href="http', html)
            self.assertIn("window.print()", html)
            for section in ("What was measured", "Joint tracking quality",
                            "Interpretation", "Joint angle over time"):
                self.assertIn(section, html)

            rows = [r for r in csv.reader(open(cp, encoding="utf-8")) if r]
            header = next(r for r in rows if r and r[0] == "frame")
            self.assertIn("angle_deg", header)
            self.assertIn("rep_no", header)
            self.assertIn("R.Elbow_x_m", header)
            self.assertNotIn("Head_x_m", header)     # irrelevant joint excluded

    def test_csv_is_one_row_per_frame_not_per_joint(self):
        """The whole point of the export: the raw log is ~21 rows per frame
        with no angle, which no one can read or plot."""
        angles = [90.0] * 100
        fl, jl = make_logs("Knee Flexion-Extension", "Right", angles)
        session = {"exercise": "Knee Flexion-Extension", "side": "Right", "target": 90}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "out.csv")
            SR.write_exercise_csv(p, session, fl, jl)
            rows = [r for r in csv.reader(open(p, encoding="utf-8")) if r]
            data = rows[rows.index(next(r for r in rows if r[0] == "frame")) + 1:]
            self.assertEqual(len(data), len(fl))
            self.assertLess(len(data) * 5, len(jl) * 2)

    def test_csv_carries_the_angle_for_every_frame(self):
        angles = [float(90 + i) for i in range(40)]
        fl, jl = make_logs("Knee Flexion-Extension", "Right", angles)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "out.csv")
            SR.write_exercise_csv(p, {"exercise": "Knee Flexion-Extension",
                                      "side": "Right", "target": 90}, fl, jl)
            rows = [r for r in csv.reader(open(p, encoding="utf-8")) if r]
            hdr = next(r for r in rows if r[0] == "frame")
            ai = hdr.index("angle_deg")
            data = rows[rows.index(hdr) + 1:]
            self.assertEqual([float(r[ai]) for r in data], angles)

    def test_html_escapes_untrusted_text(self):
        fl, jl = make_logs("Hip Flexion-Extension", "Right", [40] * 30,
                           warnings=lambda i: "<script>alert(1)</script>" if i == 5 else "")
        a = SR.analyse({"exercise": "Hip Flexion-Extension", "side": "Right",
                        "target": 80, "patient": "<b>x</b>"}, fl, jl, [])
        html = SR.render_html({"patient": "<b>x</b>"}, a, SR.interpret(a))
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)


class TestWholeBodyReport(unittest.TestCase):
    """The four games with no joint angle must still get a useful report."""

    @staticmethod
    def _wb_logs(exercise, n=120, lean=None, jump=None, crouch=None, lane=None):
        frame_log, joint_log = [], []
        for i in range(n):
            t = round(i / 30.0, 3)
            frame_log.append({
                "seq": i, "t": t, "angle": None, "reps": 0, "state": "FREE",
                "warning": "", "compensated": False,
                "req_tracked": 4, "req_total": 4, "n_joints": 21,
                "lean": (lean(i) if lean else 0.0),
                "jump": bool(jump(i)) if jump else False,
                "crouch": bool(crouch(i)) if crouch else False,
                "lane": (lane(i) if lane else 0),
            })
            sway = 0.05 * math.sin(i / 20.0)
            pose = {
                "SpineBase": (sway, 0.0, 2.0), "SpineMid": (sway, .25, 2.0),
                "SpineShoulder": (sway, .5, 2.0),
                "HipLeft": (sway - .1, 0, 2.0), "HipRight": (sway + .1, 0, 2.0),
                "ShoulderLeft": (sway - .2, .5, 2.0), "ShoulderRight": (sway + .2, .5, 2.0),
                # left hand sweeps twice as far as the right -> asymmetry
                "WristLeft": (sway - .3 + .4 * math.sin(i / 10.0), .3 + .4 * math.sin(i / 10.0), 1.8),
                "WristRight": (sway + .3 + .2 * math.sin(i / 10.0), .3 + .2 * math.sin(i / 10.0), 1.8),
            }
            for nme, p in pose.items():
                joint_log.append((i, t, nme, p[0], p[1], p[2]))
        return frame_log, joint_log

    def test_free_movement_routes_to_whole_body_report(self):
        fl, jl = self._wb_logs("Free Movement")
        with tempfile.TemporaryDirectory() as d:
            out = SR.build({"exercise": "Free Movement", "side": "Right", "target": 0},
                           fl, jl, [], d, "S")
            html = open(os.path.join(d, out["html"]), encoding="utf-8").read()
        self.assertIn("Whole-Body Activity Report", html)
        self.assertNotIn("No angle was measurable", html)

    def test_runner_routes_to_whole_body_report(self):
        fl, jl = self._wb_logs("Endless Runner")
        with tempfile.TemporaryDirectory() as d:
            out = SR.build({"exercise": "Endless Runner", "side": "Right", "target": 0},
                           fl, jl, [], d, "S")
            html = open(os.path.join(d, out["html"]), encoding="utf-8").read()
        self.assertIn("Whole-Body Activity Report", html)

    def test_angle_exercises_still_get_the_angle_report(self):
        angles = [180 - 100 * (0.5 - 0.5 * math.cos(i / 25.0)) for i in range(120)]
        fl, jl = make_logs("Elbow Flexion-Extension", "Right", angles)
        with tempfile.TemporaryDirectory() as d:
            out = SR.build({"exercise": "Elbow Flexion-Extension", "side": "Right",
                            "target": 50}, fl, jl, [], d, "S")
            html = open(os.path.join(d, out["html"]), encoding="utf-8").read()
        self.assertIn("Exercise Session Report", html)
        self.assertNotIn("Whole-Body Activity Report", html)

    def test_limb_symmetry_index_detects_asymmetry(self):
        fl, jl = self._wb_logs("Free Movement")
        a = SR.analyse_wholebody({"exercise": "Free Movement", "side": "Right"}, fl, jl)
        self.assertIsNotNone(a["lsi"])
        self.assertLess(a["lsi"], 90, "left hand moved twice as far; LSI must flag it")
        txt = " ".join(t for _k, t in SR.interpret_wholebody(a))
        self.assertIn("Limb Symmetry Index", txt)

    def test_gestures_counted_on_rising_edge_only(self):
        """A jump held for 20 frames is one jump, not twenty."""
        fl, jl = self._wb_logs("Endless Runner",
                               jump=lambda i: 10 <= i < 30 or 60 <= i < 80,
                               crouch=lambda i: 100 <= i < 115)
        a = SR.analyse_wholebody({"exercise": "Endless Runner", "side": "Right"}, fl, jl)
        self.assertEqual(a["jumps"], 2)
        self.assertEqual(a["crouches"], 1)

    def test_lane_transitions_counted(self):
        fl, jl = self._wb_logs("Endless Runner",
                               lane=lambda i: -1 if i < 40 else (0 if i < 80 else 1))
        a = SR.analyse_wholebody({"exercise": "Endless Runner", "side": "Right"}, fl, jl)
        self.assertEqual(a["lane_changes"], 3)   # 0->-1, -1->0, 0->1

    def test_runner_gets_lean_trace_reaching_gets_envelope(self):
        """The chart must match the task: lean over time for the trunk-control
        game, reach envelope for the workspace games."""
        fl, jl = self._wb_logs("Endless Runner", lean=lambda i: 20 * math.sin(i / 15.0))
        run = SR.analyse_wholebody({"exercise": "Endless Runner", "side": "Right"}, fl, jl)
        self.assertIn("trunk lean", SR.wholebody_chart_svg(run))

        fl2, jl2 = self._wb_logs("Free Movement", lean=lambda i: 20 * math.sin(i / 15.0))
        reach = SR.analyse_wholebody({"exercise": "Free Movement", "side": "Right"}, fl2, jl2)
        svg = SR.wholebody_chart_svg(reach)
        self.assertIn("reach envelope", svg)
        self.assertNotIn("trunk lean", svg)

    def test_reports_overhead_reaching(self):
        fl, jl = self._wb_logs("Free Movement")
        a = SR.analyse_wholebody({"exercise": "Free Movement", "side": "Right"}, fl, jl)
        self.assertGreaterEqual(a["overhead_left"], 0)
        self.assertLessEqual(a["overhead_left"], 100)

    def test_whole_body_report_has_no_external_deps(self):
        fl, jl = self._wb_logs("Free Movement")
        a = SR.analyse_wholebody({"exercise": "Free Movement", "side": "Right"}, fl, jl)
        html = SR.render_wholebody_html({}, a, SR.interpret_wholebody(a))
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertNotIn('src="http', html)
        self.assertIn("window.print()", html)

    def test_every_game_exercise_produces_a_report(self):
        """All twelve games must yield a report, and the right kind."""
        angle_games = ["Elbow Flexion-Extension", "Knee Flexion-Extension",
                       "Shoulder Abduction-Adduction", "Hip Flexion-Extension",
                       "Neck Flexion-Extension", "Neck Lateral Flexion",
                       "Neck Rotation", "Trunk Flexion (Sit-Up)"]
        body_games = ["Free Movement", "Endless Runner"]
        with tempfile.TemporaryDirectory() as d:
            for ex in angle_games:
                fl, jl = make_logs(ex, "Right", [40.0 + i * 0.5 for i in range(60)])
                out = SR.build({"exercise": ex, "side": "Right", "target": 50},
                               fl, jl, [], d, ex.replace(" ", "_")[:12])
                html = open(os.path.join(d, out["html"]), encoding="utf-8").read()
                self.assertIn("Exercise Session Report", html, ex)
            for ex in body_games:
                fl, jl = self._wb_logs(ex)
                out = SR.build({"exercise": ex, "side": "Right", "target": 0},
                               fl, jl, [], d, ex.replace(" ", "_")[:12])
                html = open(os.path.join(d, out["html"]), encoding="utf-8").read()
                self.assertIn("Whole-Body Activity Report", html, ex)


if __name__ == "__main__":
    unittest.main()
