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
        self.assertAlmostEqual(result["motion_ms"]["p95"], 1000/120)
        self.assertAlmostEqual(result["input_to_metal_ms"]["p95"], (1.010+1/120-1.003)*1000)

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
    def run_matrix(self, changes):
        import json
        import tempfile
        from unittest.mock import patch
        import run_p2_refresh_slots as runner

        with tempfile.TemporaryDirectory() as directory, patch.object(
                runner, "measure_slot", side_effect=changes) as slot:
            out = Path(directory)
            runner.run_pairs(None, out, float("inf"))
            summary = json.loads((out / "paired-controls" / "summary.json").read_text())
        return summary, [call.args[2:5] for call in slot.call_args_list]

    def test_control_blocks_both_workloads_on_any_outlier(self):
        summary, calls = self.run_matrix([0, 3.01, 0, 0, 0])
        self.assertEqual(calls, [("drag", n, True) for n in range(1, 6)])
        self.assertEqual(summary["AB"], {"drag": [], "scroll": []})
        self.assertIn("not NEUTRAL", summary["stop_reason"])

    def test_incomplete_control_cannot_open_comparison(self):
        from run_relative import LoadError
        summary, calls = self.run_matrix([0, LoadError("no qualified pair")])
        self.assertEqual(len(calls), 2)
        self.assertEqual(summary["aa"], [0])
        self.assertEqual(summary["AB"], {"drag": [], "scroll": []})

    def test_only_neutral_control_opens_five_slots_for_each_workload(self):
        summary, calls = self.run_matrix([-3, 3, 1, -1, 0] + [0] * 10)
        self.assertEqual(calls[5:], [(scene, n, False) for n in range(1, 6)
                                     for scene in ("drag", "scroll")])
        self.assertEqual(summary["cpu_verdict"], {"drag": "NEUTRAL", "scroll": "NEUTRAL"})

    def test_timed_imbalance_retries_whole_pair_in_same_order(self):
        import json
        import tempfile
        from unittest.mock import patch
        import run_p2_refresh_slots as runner

        def result(load):
            return {"load": {"one_core_percent": load}, "input_posts": 7200,
                    "cpu_per_attempt": .002, "common_sha256": "frozen"}

        with tempfile.TemporaryDirectory() as directory, \
                patch.object(runner, "quiet", return_value={"one_core_percent": 25}), \
                patch.object(runner, "thermal"), patch.object(runner.time, "sleep"), \
                patch.object(runner, "capture", side_effect=map(result, [23, 29, 25, 30])) as capture:
            slot = Path(directory) / "slot"
            self.assertEqual(runner.measure_slot(None, slot, "drag", 2, True, float("inf")), 0)
            self.assertEqual([c.args[1].name for c in capture.call_args_list], list("BABA"))
            self.assertTrue(all(c.args[4] == "A" and not c.kwargs["observer"]
                                for c in capture.call_args_list))
            self.assertIn("difference 6.00", (slot / "try1" / "rejection.txt").read_text())
            self.assertEqual(json.loads((slot / "qualified.json").read_text())["try"], 2)
