import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p23_metal import metal_motion, position_id
from p23_load_study import idle_decision


class P23MetalTest(unittest.TestCase):
    def test_presented_position_changes_follow_committed_draw_and_actual_display_time(self):
        # Two visible changes one refresh apart. Replayed geometry is held;
        # one intervening drawable is never shown. Callbacks arrive out of order.
        words = [0x503232, 1, 1, 1, 1_000_000_000, 2_000_000_000, 3, 120, 0, 1, 1, 2] + [0]*20
        for seq in (1, 2, 3):
            words[12+seq*5+1] = 1_000_000_000 + seq*1_000_000
        events = []
        stamps = [1.010, 1.014, 0., 1.010+1/120]
        for i, seq in enumerate((1, None, 2, 3), start=1):
            events.append(dict(event="draw", window="w", draw=i))
            if seq is not None:
                events.append(dict(event="config", window="w", kind="g53_list_paint_offset", values=[0,-seq]))
            events.append(dict(event="committed", window="w", draw=i, drawable=i, mach=1_000_000_000+i))
        for i in (4, 2, 3, 1):
            events.append(dict(event="displayed", window="w", drawable=i, presented_host=stamps[i-1],
                               callback_mach=1_100_000_000, callback_host=1.1))
        result = metal_motion(events, struct.pack(f"<{len(words)}Q", *words), "scroll")
        self.assertEqual((result["presented"],result["changed"],result["unshown"],result["one_refresh"]), (3,2,1,1))
        self.assertEqual(result["missed_refreshes"], 0)
        self.assertEqual(result["screen_step_px"]["p95"], 4)
        self.assertEqual(result["single_step_pct"], 0)
        sampled = metal_motion(events, struct.pack(f"<{len(words)}Q", *words), "scroll", include_samples=True)
        self.assertEqual(sampled.pop("samples")["screen_step_px"], [0, 4])
        self.assertEqual(sampled, result)
        self.assertAlmostEqual(result["motion_ms"]["p95"], 1000/120)
        self.assertAlmostEqual(result["input_to_metal_ms"]["p95"], (1.010+1/120-1.003)*1000)

        events[-4]["presented_host"] += 2 / 120   # drawable 4 is now three refreshes after 1
        late = metal_motion(events, struct.pack(f"<{len(words)}Q", *words), "scroll")
        self.assertEqual((late["missed_refreshes"], late["one_refresh"]), (2, 0))

        # A released, unused drawable can emit a zero-time callback without a commit.
        events.extend([dict(event="released", reason="unused", drawable=99, window="w"),
                       dict(event="displayed", presented_host=0., drawable=99, window="w")])
        self.assertEqual(metal_motion(events, struct.pack(f"<{len(words)}Q", *words), "scroll"), late)
        events[-1]["presented_host"] = 1.011
        with self.assertRaisesRegex(ValueError, "without a matching commit"):
            metal_motion(events, struct.pack(f"<{len(words)}Q", *words), "scroll")

    def test_card_turn_and_invalid_geometry(self):
        for n in (0,1,239,240,241,479,480,7199,7200):
            step = min(n%480,480-n%480)
            self.assertEqual(position_id("drag",[80+3*step,80+1.5*step+2*(n//240)]), n)
        with self.assertRaises(ValueError):
            position_id("drag",[81.,80.])
        with self.assertRaises(ValueError):
            position_id("scroll",[0.,-1.5])

    def test_idle_stop_uses_strict_majority_and_inclusive_ceiling(self):
        self.assertFalse(idle_decision([30,30,29,31,31])["stop_B"])
        self.assertTrue(idle_decision([30,30,30.01,31,31])["stop_B"])
        with self.assertRaises(ValueError):
            idle_decision([11,11])


class P23PairProtocolTest(unittest.TestCase):
    def test_external_feeder_requires_same_child_and_executable_at_both_boundaries(self):
        from run_p2_refresh_slots import motion_feeder
        exe = Path("/example/p2-motion-feeder")
        identity = (55, "start", str(exe))
        marks = ["P2_FEEDER 66"]
        def snapshot(identity, seconds):
            return {"ps": (0, 0, {66: (identity, seconds)})}
        begin = snapshot(identity, 1.0)
        end = snapshot(identity, 2.5)
        self.assertEqual(motion_feeder(marks, begin, end, 55, exe), {"pid": 66, "cpu_s": 1.5})
        for bad in [(55, "later", str(exe)), (54, "start", str(exe)), (55, "start", "/other")]:
            with self.assertRaises(ValueError):
                motion_feeder(marks, begin, snapshot(bad, 2.5), 55, exe)
        for missing in ([], marks * 2, ["P2_FEEDER 55"]):
            with self.assertRaises(ValueError):
                motion_feeder(missing, begin, end, 55, exe)

    def test_order_and_deferred_retries(self):
        from paired_blocks import paired_blocks
        calls = []

        def measure(slot, order, attempt):
            calls.append((slot, order, attempt))
            if slot == 3 or (slot == 8 and attempt == 1):
                return None
            return 0.

        result = paired_blocks(measure)
        self.assertEqual(calls[:10], [(n, "AB" if n % 2 else "BA", 1) for n in range(1, 11)])
        self.assertEqual(calls[10:], [(3, "AB", 2), (8, "BA", 2)])
        self.assertEqual(result["qualified_slots"], [1, 2, 4, 5, 6, 7, 8, 9, 10])
        self.assertEqual(result["verdict"], "NEUTRAL")

    def test_block_verdict(self):
        from paired_blocks import block_verdict
        for n in (8, 9, 10):
            self.assertEqual(block_verdict([-3] * n), "GAIN")
            self.assertEqual(block_verdict([-3] * n, control=True), "NEUTRAL")
            self.assertEqual(block_verdict([3.001] * n), "REGRESSION")
            self.assertEqual(block_verdict([-3, 0] + [3] * (n-2)), "NEUTRAL")
            self.assertEqual(block_verdict([3.001] + [1] * (n-1)), "INCONCLUSIVE")
        self.assertEqual(block_verdict([0] * 7), "INCONCLUSIVE")
        self.assertEqual(block_verdict([0] * 9 + [float("nan")]), "INCONCLUSIVE")

    def test_qualified_control_before_both_workloads(self):
        import tempfile
        from unittest.mock import patch
        import run_p2_refresh_slots as runner
        for verdict, expected in [("NEUTRAL", ["AA-drag", "AB-drag", "AB-scroll"]),
                                  ("GAIN", ["AA-drag"]), ("INCONCLUSIVE", ["AA-drag"])]:
            with tempfile.TemporaryDirectory() as directory, patch.object(
                    runner, "compare_blocks", return_value={"verdict": verdict}) as compare:
                runner.run_pairs(None, Path(directory), float("inf"))
                self.assertEqual([c.args[1].name for c in compare.call_args_list], expected)

    def test_warmup_and_baseline_treatment_in_both_control_arms(self):
        import tempfile
        from unittest.mock import patch
        import run_p2_refresh_slots as runner

        def capture(tools, path, scene, driver, arm, seconds, observer):
            self.assertEqual((arm, seconds, driver, observer), ("A", 20, "regular", False))
            path.mkdir()
            load = 31 if path.parent.name == "slot-01-try-1" else 25
            return {"input_posts": 2400, "common_sha256": "same", "load": {"one_core_percent": load},
                    "cpu_per_attempt": .002 if path.name == "A" else .003,
                    "hardware": {"per_op": {"instructions": 100, "cycles": 150,
                                            "energy_nj": None, "cpu_s": .001 if path.name == "A" else .002}}}

        with tempfile.TemporaryDirectory() as temp, patch.object(runner, "capture", side_effect=capture) as run, \
                patch.object(runner, "thermal", return_value="No thermal warning"):
            result = runner.compare_blocks(None, Path(temp)/"AA", "drag", True, float("inf"))
        self.assertEqual(result["qualified_slots"], list(range(1, 11)))
        self.assertEqual([c.args[1].name for c in run.call_args_list[:2]], ["warmup-A", "A"])
        self.assertEqual(run.call_count, 23)
        self.assertEqual(result["verdict"], "NEUTRAL")

    def test_clock_error_disqualifies_pair_even_with_balanced_load(self):
        import json
        import tempfile
        from unittest.mock import patch
        import run_p2_refresh_slots as runner
        a = {"load": {"one_core_percent": 12}, "clock_error": "host clocks disagree"}
        b = {"load": {"one_core_percent": 12}, "common_sha256": "same", "cpu_per_attempt": .003}
        with tempfile.TemporaryDirectory() as directory, patch.object(
                runner, "motion_block", side_effect=[a, b]) as captured, patch.object(
                runner, "thermal", return_value="No thermal warning"):
            folder = Path(directory)
            self.assertIsNone(runner.measure_pair(None, folder, "drag", True, float("inf"), 3, "AB", 2))
            record = json.loads((folder / "slot-03-try-2" / "pair.json").read_text())
        self.assertEqual(captured.call_count, 2)
        self.assertEqual(record["rejected"], ["A: host clocks disagree"])
